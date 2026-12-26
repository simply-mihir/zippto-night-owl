"""Compact public sufficient statistics for browser-side query evaluation.

No row identifiers, precise purchase times or singleton transaction values.
The city and experiment group partition customers (checked during export).
"""
import json
import base64
from pathlib import Path

CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
QUANTILES = [10, 25, 50, 75, 90, 95, 99]


def distributions(con, facts):
    """Sparse integer-rupee histogram and non-additive, interpolated percentiles.

    Each histogram code is a base-36 delta between occupied rupee bins,
    followed by a count and (only if nonzero) an exact integer count.
    No buyer keys, order identifiers or per-order paise are exported.
    """
    def encode(n):
        alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
        return (encode(n//36) if n >= 36 else "") + alphabet[n % 36]
    bins = {}
    for city, w, night, arm, value, n, exact in con.execute("""
        SELECT city, week_no, is_night, experiment_group, floor(gmv)::int AS price,
               count(*), countif(gmv=floor(gmv))
        FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall():
        key = CITIES.index(city), w, int(night), int(arm == "free_delivery")
        bins.setdefault(key, []).append((value, n, exact))
    hist = []
    for row in facts:
        previous, codes = 0, []
        for value, n, exact in bins[tuple(row[:4])]:
            codes.append(encode(value-previous) + ("."+encode(n) if n>1 or exact else "") +
                         ("."+encode(exact) if exact else ""))
            previous = value
        hist.append(",".join(codes))

    # Quantiles cannot be averaged across strata. Compute requested populations
    # directly, for individual weeks and the full pre/post/all-history windows.
    levels = [p/100 for p in QUANTILES]
    values = con.execute(f"""
        WITH scopes AS (
          SELECT city, is_night, experiment_group, gmv::double AS price,
                 unnest([week_no, if(week_no<9,17,18),19]) AS window_id FROM fct_orders
        )
        SELECT window_id,city,is_night,experiment_group,quantile_cont(price,{levels})
        FROM scopes GROUP BY window_id,CUBE(city,is_night,experiment_group)
        HAVING count(*)>=20 ORDER BY ALL
    """).fetchall()
    quantiles = {}
    for win, c, b, a, qs in values:
        k = (win, CITIES.index(c) if c else 4, 2 if b is None else int(b),
             2 if not a else int(a=="free_delivery"))
        quantiles["/".join(map(str,k))] = [round(v,5) for v in qs]
    # Sorted, delta-coded histogram. Each bin has a whole-rupee lower
    # boundary, an exact-integer bit, weekday and two service flags.
    # Zero deltas encode repeated occurrences. No event order is preserved.
    index = {tuple(row[:4]): i for i,row in enumerate(facts)}
    joint = [bytearray() for _ in facts]
    previous_bin = [0]*len(facts)
    for c,w,b,g,code,count in con.execute("""
        SELECT city,week_no,is_night,experiment_group,
               floor(gmv)::bigint*56 + (isodow(order_date)-1)*8 +
               (NOT is_on_time)::int*2 + (refund_amount>0)::int*4 +
               (gmv=floor(gmv))::int AS bucket, count(*)
        FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall():
        i = index[CITIES.index(c), w, int(b), int(g=="free_delivery")]
        delta = code-previous_bin[i]
        previous_bin[i] = code
        while delta>=128:
            joint[i].append(128+(delta%128))
            delta //= 128
        joint[i].append(delta)
        joint[i].extend(bytes(count-1))
    daily = [[] for _ in facts]
    for c,w,b,g,d,n,late,ref,both,first in con.execute("""
        WITH ranked AS (
          SELECT *,row_number() OVER(PARTITION BY customer_id ORDER BY created_ist,order_id) AS seq
          FROM fct_orders
        )
        SELECT city,week_no,is_night,experiment_group,isodow(order_date),count(*),
               countif(NOT is_on_time),countif(refund_amount>0),
               countif(NOT is_on_time AND refund_amount>0),countif(seq=1)
        FROM ranked GROUP BY ALL ORDER BY ALL
    """).fetchall():
        daily[index[CITIES.index(c), w, int(b), int(g=="free_delivery")]].append([d,n,late,ref,both,first])
    return dict(joint=[base64.b64encode(buf).decode("ascii") for buf in joint],daily=daily,hist=hist, levels=QUANTILES, quantiles=quantiles)


def frequency_bins(con, counts):
    """Positive order frequencies aligned with each public buyer-window row.

    Customer IDs stay inside DuckDB. A city and arm partition buyers, while
    weeks and day/night must be combined before assigning frequency buckets.
    """
    result = {}
    for start in range(9, 17):
        rows = con.execute("""
            WITH weekly AS (
                SELECT city,experiment_group,customer_id,week_no,
                       countif(not is_night) AS d,countif(is_night) AS n
                FROM fct_orders WHERE week_no>=? GROUP BY ALL
            ), running AS (
                SELECT city,experiment_group,customer_id,week_no AS w,
                       sum(coalesce(d,0)) OVER hist AS day_n,
                       sum(coalesce(n,0)) OVER hist AS night_n
                FROM (SELECT DISTINCT city,experiment_group,customer_id FROM weekly) AS users
                CROSS JOIN range(?,17) AS t(week_no)
                LEFT JOIN weekly USING(city,experiment_group,customer_id,week_no)
                WINDOW hist AS (PARTITION BY customer_id ORDER BY week_no)
            )
            SELECT city,experiment_group,w,band,k,count(*) FROM (
                SELECT city,experiment_group,w,unnest([0,1,2]) AS band,
                       unnest([day_n,night_n,day_n+night_n]) AS k FROM running
            ) WHERE k>0 GROUP BY ALL ORDER BY ALL
        """, [start,start]).fetchall()
        for city,arm,end,band,k,count in rows:
            key = CITIES.index(city), int(arm=="free_delivery"),start,end,band
            bins = result.setdefault(key, [])
            bins.extend([0]*(int(k)-len(bins)))
            bins[int(k)-1] = count
    packed = []
    for c,a,l,h,b,total,repeat in counts:
        bins = result.get((c,a,l,h,b), [])
        if l>=9 and (sum(bins)!=total or sum(bins[1:])!=repeat):
            raise ValueError(f"Frequency mismatch at {c,a,l,h,b}")
        packed.append(bins)
    return packed


def publish(con, folder):
    rows = con.execute(f"""
        SELECT city, week_no, is_night, experiment_group,
               count(*), sum(gmv), sum(refund_amount), sum(discount),
               sum(delivery_fee), sum(margin_before_store), sum(delivered_minutes)
        FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall()
    def key(city, week, night, arm):
        return [CITIES.index(city), week, int(night), int(arm=="free_delivery")]
    facts = []
    for c,w,n,a,k,*values in rows:
        assert k>=5
        facts.append([*key(c,w,n,a),k,*[round(float(v),4) for v in values]])
    outcomes = con.execute("""
        SELECT city,week_no,is_night,experiment_group,
            CASE WHEN delivered_minutes<10 THEN 0 WHEN delivered_minutes=10 THEN 1
                 WHEN delivered_minutes<15 THEN 2 WHEN delivered_minutes=15 THEN 3 ELSE 4 END,
            sign(delivered_minutes-promised_minutes)::int, (discount>0)::int,
            CASE WHEN refund_amount=0 THEN 0 WHEN refund_amount=gmv THEN 2 ELSE 1 END,
            delivery_fee::int,count(*) FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall()
    cells = [[*key(c,w,n,a),*v] for c,w,n,a,*v in outcomes]
    costs = con.execute("""SELECT city, (night_date-date '2026-08-03')//7+1,
                              sum(store_cost) FROM fct_store_nights GROUP BY ALL ORDER BY ALL""").fetchall()
    customers = con.execute(f"""
        SELECT city,experiment_group,first_week,last_week,mask,customers,repeat_customers
        FROM read_parquet('{(folder/"buyers.parquet").as_posix()}')
        WHERE store_id='*' AND mask IN (1,30,31) ORDER BY ALL
    """).fetchall()
    counts = [[CITIES.index(c),int(a=="free_delivery"),lo,hi,{1:1,30:0,31:2}[mask],buyers,repeat]
              for c,a,lo,hi,mask,buyers,repeat in customers]
    service = json.loads((folder/"service.json").read_text())
    active = service["events"]
    audiences = con.execute(f"""SELECT city, experiment_group, is_night, week_no, late_buyers
                               FROM read_parquet('{(folder/"audiences.parquet").as_posix()}') ORDER BY ALL""").fetchall()
    amounts = con.execute(f"""SELECT week_no, outcome, n, round(gross,2), round(net,2)
                             FROM read_parquet('{(folder/"amounts.parquet").as_posix()}') ORDER BY ALL""").fetchall()
    assigned = con.execute("""SELECT city,experiment_group,count(*) FROM dim_customer
        JOIN dim_experiment USING(customer_id) GROUP BY ALL ORDER BY ALL""").fetchall()
    mix = con.execute("""
        WITH tagged AS (
           SELECT *, bit_or(if(is_night,2,1)) OVER (PARTITION BY customer_id) AS cohort
           FROM fct_orders WHERE is_post_launch
        )
        SELECT city,week_no,is_night,experiment_group,cohort,count(*),sum(gmv)
        FROM tagged GROUP BY ALL ORDER BY ALL
    """).fetchall()
    assert min(row[-2] for row in mix)>=5
    arms = con.execute("""
        SELECT e.experiment_group,count(DISTINCT f.customer_id)/count(DISTINCT e.customer_id),
               count(f.order_id)/count(DISTINCT e.customer_id),
               sum(f.margin_before_store::decimal(18,4))/count(DISTINCT e.customer_id)
        FROM dim_experiment e LEFT JOIN fct_orders f
          ON e.customer_id=f.customer_id AND f.is_night AND f.is_post_launch
        GROUP BY 1 ORDER BY 1
    """).fetchall()
    control, free = arms
    effects = (f"Free vs control conversion was {free[1]:.2%} vs {control[1]:.2%}. "
               "The conversion difference was inconclusive. "
               f"Orders per assigned user rose {free[2]/control[2]-1:.2%} "
               f"({free[2]:.4f} vs {control[2]:.4f}). Orders per night buyer were "
               f"{free[2]/free[1]:.2f} vs {control[2]/control[1]:.2f}. "
               "This does not establish a lasting habit.")
    windows = {}
    for label, start in (("first",9),("last",15)):
        paid, waived = con.execute("""
            WITH buyer AS (
              SELECT e.experiment_group arm,e.customer_id,count(f.order_id) n
              FROM dim_experiment e LEFT JOIN fct_orders f ON e.customer_id=f.customer_id
                AND f.is_night AND f.week_no BETWEEN ? AND ?
              GROUP BY ALL)
            SELECT avg(n),var_samp(n)/count(*) FROM buyer GROUP BY arm ORDER BY arm
        """,[start,start+1]).fetchall()
        import math
        ratio = waived[0]/paid[0]
        error = math.sqrt(sum(v/m**2 for m,v in [paid,waived]))
        windows[label] = [round(100*(ratio*math.exp(z*error)-1),5) for z in [0,-1.96,1.96]]
    # Release price bands only for sufficiently large groups. The client
    # checks exact matched counts before returning any sum.
    bands = con.execute("""
        SELECT city,week_no,is_night,NOT is_on_time,floor(least(min(gmv),750)/250)*250,if(max(gmv)>=750,1e9,(floor(max(gmv)/250)+1)*250),
               count(*),sum(gmv::decimal(18,2))::double
        FROM fct_orders GROUP BY city,week_no,is_night,is_on_time,floor(least(gmv,750)/250)
        HAVING count(*)>=5 ORDER BY ALL
    """).fetchall()
    # Pooled minute-of-day counts. No date, customer or price is included.
    # Delta-code the occupied minute/outcome cells, using bit 0 for late and
    # bit 1 for refunded. Repeated zero deltas encode multiplicity.
    minutes = {}
    totals = {}
    previous = {}
    for city,week,arm,code,count in con.execute("""
        SELECT city,week_no,experiment_group,
               4*(hour(created_ist)*60+minute(created_ist))+
               (NOT is_on_time)::int+2*(refund_amount>0)::int AS code,count(*)
        FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall():
        c,w,n,a = key(city,week,code<960,arm)
        slot = f"{c}/{w}/{a}"
        buffer = minutes.setdefault(slot,bytearray())
        delta = code-previous.get(slot,0)
        previous[slot] = code
        while delta>=128:
            buffer.append(128+delta%128)
            delta //= 128
        buffer.append(delta)
        buffer.extend(bytes(count-1))
        totals[c,w,n,a] = totals.get((c,w,n,a),0)+count
    assert totals == {(c,w,n,a):k for c,w,n,a,k,*_ in facts}
    # Daily hour totals are separate from the minute and outcome histograms.
    week_hours = [bytearray(168) for _ in facts]
    index = {tuple(row[:4]): i for i,row in enumerate(facts)}
    for c,w,n,a,d,h,k in con.execute("""
        SELECT city,week_no,is_night,experiment_group,isodow(order_date),order_hour,count(*)
        FROM fct_orders GROUP BY ALL ORDER BY ALL
    """).fetchall():
        week_hours[index[tuple(key(c,w,n,a))]][(d-1)*24+h] = k
    assert all(sum(buf)==row[4] for buf,row in zip(week_hours,facts,strict=True))
    assert not con.execute("""
        SELECT count(*) FROM fct_orders WHERE is_night
        AND (delivery_fee=0) != (experiment_group='free_delivery')
    """).fetchone()[0]
    data = dict(weekHours=[base64.b64encode(buf).decode("ascii") for buf in week_hours],
                minutes={k:base64.b64encode(v).decode("ascii") for k,v in minutes.items()},
                windows=windows,bands=[[CITIES.index(c),w,int(n),int(l),*r] for c,w,n,l,*r in bands],armMargin=[float(control[3]),float(free[3])],effects=effects,medians=service['medians'],mix=[[*key(c,w,n,a),mask,k,float(gmv)] for c,w,n,a,mask,k,gmv in mix],
                assigned=[[CITIES.index(c),int(g=="free_delivery"),n] for c,g,n in assigned],amounts=amounts, late=[[CITIES.index(c),int(a=="free_delivery"),int(n),w,v] for c,a,n,w,v in audiences],
                hours=[[CITIES.index(c),int(a=="free_delivery"),w,h,v,*flags]
                       for (c,a,w,h,v),flags in zip(service["hours"],service["outcomes"],strict=True)],
                cities=CITIES,**distributions(con, facts),facts=facts,cells=cells,buyers=counts,frequencies=frequency_bins(con,counts),
                events=active,
                costs=[[CITIES.index(c),w,int(v)] for c,w,v in costs])
    (folder/"instant.json").write_text(json.dumps(data,separators=(",",":"))+"\n")


if __name__ == "__main__":
    import duckdb
    root = Path(__file__).resolve().parents[2]
    with duckdb.connect(str(root/"data/zippto.duckdb"),read_only=True) as db:
        publish(db,root/"app/data")
