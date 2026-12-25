"""Compact public sufficient statistics for browser-side query evaluation.

No row identifiers, precise purchase times or singleton transaction values.
The city and experiment group partition customers (checked during export).
"""
import json
from pathlib import Path

CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
CUTS = list(range(100, 1501, 50))


def publish(con, folder):
    # GMV comparisons are exact at the grid points. Count equality separately
    # from strict inequality, without publishing individual basket values.
    thresholds = ", ".join(f"countif(gmv<{k}), countif(gmv={k})" for k in CUTS)
    rows = con.execute(f"""
        SELECT city, week_no, is_night, experiment_group,
               count(*), sum(gmv), sum(refund_amount), sum(discount),
               sum(delivery_fee), sum(margin_before_store), sum(delivered_minutes),
               {thresholds}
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
    data = dict(assigned=[[CITIES.index(c),int(g=="free_delivery"),n] for c,g,n in assigned],amounts=amounts, late=[[CITIES.index(c),int(a=="free_delivery"),int(n),w,v] for c,a,n,w,v in audiences],
                hours=[[CITIES.index(c),int(a=="free_delivery"),w,h,v,*flags]
                       for (c,a,w,h,v),flags in zip(service["hours"],service["outcomes"],strict=True)],
                cities=CITIES,cuts=CUTS,facts=facts,cells=cells,buyers=counts,
                events=[row for row in active if row[4]],
                costs=[[CITIES.index(c),w,int(v)] for c,w,v in costs])
    (folder/"instant.json").write_text(json.dumps(data,separators=(",",":"))+"\n")


if __name__ == "__main__":
    import duckdb
    root = Path(__file__).resolve().parents[2]
    with duckdb.connect(str(root/"data/zippto.duckdb"),read_only=True) as db:
        publish(db,root/"app/data")
