"""Compact public sufficient statistics for browser-side query evaluation.

No row identifiers, precise purchase times or singleton transaction values.
The city and experiment group partition customers (checked during export).
"""
import json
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
    return dict(hist=hist, levels=QUANTILES, quantiles=quantiles)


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
    data = dict(medians=service['medians'],mix=[[*key(c,w,n,a),mask,k,float(gmv)] for c,w,n,a,mask,k,gmv in mix],
                assigned=[[CITIES.index(c),int(g=="free_delivery"),n] for c,g,n in assigned],amounts=amounts, late=[[CITIES.index(c),int(a=="free_delivery"),int(n),w,v] for c,a,n,w,v in audiences],
                hours=[[CITIES.index(c),int(a=="free_delivery"),w,h,v,*flags]
                       for (c,a,w,h,v),flags in zip(service["hours"],service["outcomes"],strict=True)],
                cities=CITIES,**distributions(con, facts),facts=facts,cells=cells,buyers=counts,
                events=active,
                costs=[[CITIES.index(c),w,int(v)] for c,w,v in costs])
    (folder/"instant.json").write_text(json.dumps(data,separators=(",",":"))+"\n")


if __name__ == "__main__":
    import duckdb
    root = Path(__file__).resolve().parents[2]
    with duckdb.connect(str(root/"data/zippto.duckdb"),read_only=True) as db:
        publish(db,root/"app/data")
