"""Fixed replays of SQL challenges originally run outside the development suite."""
import json
import random

import pandas as pd
import pytest
import ask
import browser_db
import metrics as m


def test_query_matrix(con, monkeypatch):
    cases = {}

    def add(q, sql, kind="share"):
        if q in cases:
            return
        row = con.execute(sql).fetchone()
        if kind == "median":
            expected = f"**{row[0]:g} minutes**"
        elif kind == "rank":
            expected = f"{row[0]}: {row[1]:.2%}"
        elif kind == "count":
            expected = f"**{row[0]:,}**"
        else:
            expected = f"{row[0]:,} / {row[1]:,}"
        cases[q] = expected

    # Round 1
    rng=random.Random(51034)
    for i in range(32):
        city=rng.choice(m.CITIES)
        week=rng.randint(9,16)
        day=rng.choice(['day','night'])
        arm=rng.choice(['control','free_delivery'])
        a=arm.replace('_',' ')
        w=rng.choice(['during week','in week','in the week'])
        b='is_night' if day=='night' else 'not is_night'
        scope=f"from fct_orders where week_no={week} and {b}"
        condition,sql=rng.choice([('refunded','refund_amount>0'),('discounted','discount>0'),('on-time','is_on_time'),('late','not is_on_time')])
        order=rng.choice(['largest','lowest','smallest','highest'])
        direction='desc' if order in ('largest','highest') else 'asc'
        add(f"Which city had the {order} percentage of {condition} {day} orders {w} {week}?", f"select city, avg(({sql})::int) as value1 {scope} group by city order by value1 {direction}",'rank')
        add(f"What fraction of all {day} orders placed {w} {week} were {condition} in {city}?", f"select countif(city='{city}' and {sql}), count(*) {scope}")
        add(f"In {city}, how many users assigned to the {a} group placed a {day} order {w} {week}?",f"select count(distinct customer_id) {scope} and city='{city}' and experiment_group='{arm}'",'count')
        add(f"What percentage of {day} orders in {city} were {condition} {w} {week}?",f"select countif({sql}),count(*) {scope} and city='{city}'")
    assert len(cases) == 126

    # Round 2
    rng=random.Random(25907)
    for i in range(18):
        c=rng.choice(m.CITIES);arm=rng.choice(['control','free_delivery']);a=arm.replace('_',' ')
        w=rng.randint(9,16);period=rng.choice(['day','night']);band='is_night' if period=='night' else 'not is_night'
        area=f"city='{c}' and experiment_group='{arm}'"
        base=f"from fct_orders where {area} and week_no={w}"
        add(f"What percentage of users assigned to the {a} group in {c} placed a {period} order during week {w}?",f"select count(distinct customer_id), (select count(*) from dim_customer join dim_experiment using(customer_id) where {area}) {base} and {band}")
        add(f"How many active customers in the {a} group in {c} never ordered at night in week {w}?",f"select count(distinct customer_id)-count(distinct customer_id) filter(is_night) {base}",'count')
        add(f"How many {period} orders in {c} in the {a} arm during week {w} were both late and refunded?",f"select countif(not is_on_time and refund_amount>0) {base} and {band}",'count')
        add(f"What fraction of all {period} orders in week {w} were delivered in exactly ten minutes in {c}?",f"select countif(city='{c}' and delivered_minutes=10),count(*) from fct_orders where {band} and week_no={w}")
        add(f"What share of {period} orders in week {w} in {c} came from the {a} arm?",f"select countif(experiment_group='{arm}'),count(*) from fct_orders where {band} and week_no={w} and city='{c}'")
        add(f"Which city had the worst proportion of late {period} orders in the {a} group in week {w}?",f"select city,avg((not is_on_time)::int) as lateness from fct_orders where week_no={w} and {band} and experiment_group='{arm}' group by 1 order by lateness desc",'rank')
    assert len(cases) == 223

    # Round 3
    rng=random.Random(219870)
    for _ in range(14):
        city=rng.choice(m.CITIES)
        name=rng.choice(['Mumbai','Bengaluru','Hyderabad','Gurugram'])
        week=rng.randint(9,16);arm=rng.choice(['free_delivery','control']);a=arm.replace('_',' ')
        b=rng.randint(1,3)
        period=rng.choice(['night','day'])
        band='is_night' if period=='night' else 'not is_night'
        scope=f"from fct_orders where city='{city}' and experiment_group='{arm}' and week_no={week}"
        add(f"What fraction of orders for the {a} group in {city} during week {week} were placed between {b} AM and {b+1} AM?",f"select countif(order_hour={b}),count(*) {scope}")
        add(f"How many {period} orders were delivered within fifteen minutes during week {week} in {city} for the {a} group?",f"select countif(delivered_minutes<=15) {scope} and {band}",'count')
        add(f"How many buyers in {city} from the {a} arm ordered only at night during week {week}?",f"select count(distinct customer_id)-count(distinct customer_id) filter(not is_night) {scope}",'count')
        add(f"For the {a} group in {city} what was the {period} on-time percentage for week {week}?",f"select countif(is_on_time),count(*) {scope} and {band}")
        add(f"What percentage of all {period} orders in weeks {week-1 if week>9 else 9} to {week} were refunded in {name}?",f"select countif(refund_amount>0 and city='{name}'),count(*) from fct_orders where {band} and week_no between {max(9,week-1)} and {week}")
        add(f"Which city reported the lowest fraction of discounted {period} orders for the {a} arm during week {week}?",f"select city,avg((discount>0)::int) as v from fct_orders where week_no={week} and experiment_group='{arm}' and {band} group by 1 order by v",'rank')
    assert len(cases) == 300

    # Round 4
    rng=random.Random(199872)
    for _ in range(16):
        city=rng.choice(m.CITIES)
        week=rng.randrange(10,17)
        band=rng.choice(['day','night'])
        f='is_night' if band=='night' else 'not is_night'
        group=rng.choice(['control','free_delivery'])
        g='treatment' if group=='free_delivery' else group
        where=f"from fct_orders where week_no={week} and experiment_group='{group}' and city='{city}'"
        add(f"In week {week}, what was the median {band} delivery time for the {g} arm in {city}?",f"select median(delivered_minutes) {where} and {f}",'median')
        add(f"How many {band} orders from the {g} arm in {city} got refunded in week {week}?",f"select countif(refund_amount>0) {where} and {f}",'count')
        add(f"Which city saw the smallest percentage of on-time {band} orders in weeks {week-1} to {week}?",f"select city,avg(is_on_time::int) r from fct_orders where {f} and week_no between {week-1} and {week} group by city order by r",'rank')
        add(f"What fraction of active buyers from the {g} arm in {city} placed a {band} order in week {week}?",f"select count(distinct customer_id) filter({f}), count(distinct customer_id) {where}")
        add(f"How many {band} orders from the {g} group in {city} were delivered in under ten minutes for week {week}?",f"select countif(delivered_minutes<10) {where} and {f}",'count')
        add(f"What proportion of all {band} orders in the {g} group during week {week} were late in {city}?",f"select countif(city='{city}' and not is_on_time),count(*) from fct_orders where week_no={week} and experiment_group='{group}' and {f}")
    assert len(cases) == 385

    # Round 5
    rng=random.Random(874624)
    for _ in range(12):
        city=rng.choice(m.CITIES); w=rng.randrange(11,17)
        arm=rng.choice(['control','free_delivery']);label=arm.replace('_',' ')
        period=rng.choice(['day','night'])
        band='is_night' if period=='night' else 'not is_night'
        scope=f"from fct_orders where week_no={w} and city='{city}' and experiment_group='{arm}'"
        add(f"What percentage of all {period} orders during weeks {w-2} through {w} were on time in {city}?",f"select countif(city='{city}' and is_on_time), count(*) from fct_orders where week_no between {w-2} and {w} and {band}")
        add(f"In week {w} which city had the largest fraction of refunded {period} orders for the {label} arm?",f"select city, avg((refund_amount>0)::int) rate from fct_orders where week_no={w} and {band} and experiment_group='{arm}' group by 1 order by rate desc,city asc",'rank')
        add(f"How many active buyers from the {label} group in {city} did not place a {period} order during week {w}?",f"select count(distinct customer_id)-count(distinct customer_id) filter({band}) {scope}",'count')
        add(f"In {city}, how many {period} orders got refunded during week {w} in the {label} group?",f"select countif(refund_amount>0 and {band}) {scope}",'count')
        add(f"What was the median delivery time for {period} orders in {city} in week {w} in the {label} group?",f"select median(delivered_minutes) {scope} and {band}",'median')
        add(f"What proportion of {period} orders in {city} during week {w} for the {label} arm were late?",f"select countif(not is_on_time),count(*) {scope} and {band}")
    assert len(cases) == 450

    # Round 6
    rng=random.Random(344256)
    for _ in range(14):
        c=rng.choice(m.CITIES);w=rng.randint(9,16);a=rng.choice(['control','free_delivery']);arm=a.replace('_',' ')
        p=rng.choice(['day','night']);b="is_night" if p=='night' else "not is_night"
        area=f"city='{c}' and experiment_group='{a}'"
        post="from fct_orders where is_post_launch"
        add(f"Among all orders since launch, what fraction were late in {c} between 12 AM and 3 AM during week {w}?",f"select countif(city='{c}' and order_hour<3 and not is_on_time and week_no={w}),count(*) {post}")
        add(f"Of all {p} orders in week {w}, what proportion were delivered in under fifteen minutes in {c}?",f"select countif(delivered_minutes<15 and city='{c}'),count(*) {post} and week_no={w} and {b}")
        add(f"What fraction of all assigned customers in the {arm} arm placed a {p} order in {c} in week {w}?",f"select count(distinct customer_id),(select count(*) from dim_experiment where experiment_group='{a}') {post} and {area} and {b} and week_no={w}")
        add(f"How many {arm} users in {c} made their first {p} order in week {w}?",f"select count(*) from (select customer_id {post} and {area} and {b} group by 1 having min(week_no)={w})","count")
        if w!=9:
            add(f"How many buyers in {c} placed {p} orders in both weeks 9 and {w}?",f"select count(*) from (select customer_id {post} and city='{c}' and {b} and week_no in (9,{w}) group by 1 having count(distinct week_no)=2)","count")
        add(f"Out of all refunded {p} orders in week {w}, what percentage came from the {arm} group in {c}?",f"select countif({area}),count(*) {post} and {b} and week_no={w} and refund_amount>0")
        add(f"How many customers assigned to the {arm} group in {c} did not place any orders in week {w}?",f"select (select count(*) from dim_customer join dim_experiment using(customer_id) where {area})-count(distinct customer_id) {post} and {area} and week_no={w}","count")
    assert len(cases) == 522

    # Round 7
    rng=random.Random(683015)
    for _ in range(10):
        c=rng.choice(m.CITIES);w=rng.randint(9,16);a=rng.choice(['control','free_delivery']);arm=a.replace('_',' ')
        area=f"city='{c}' and experiment_group='{a}'"
        post="from fct_orders where is_post_launch"
        add(f"Of the orders delivered late at night, what fraction were in {c} in week {w}?",f"select countif(city='{c}' and week_no={w}),count(*) {post} and is_night and not is_on_time")
        add(f"In {c}, what proportion of assigned users in the {arm} group never placed a night order?",f"select count(*)-sum(n),count(*) from (select customer_id,coalesce(max(is_night::int),0) n from dim_customer join dim_experiment using(customer_id) left join (select customer_id,is_night {post}) using(customer_id) where {area} group by 1)")
        add(f"What proportion of all orders from 11 PM to 2 AM in week {w} were delivered on time in {c}?",f"select countif(is_on_time and city='{c}'),count(*) {post} and (order_hour>=23 or order_hour<2) and week_no={w}")
        add(f"How many users in the {arm} arm in {c} never ordered since launch?",f"select (select count(*) from dim_customer join dim_experiment using(customer_id) where {area})-count(distinct customer_id) {post} and {area}","count")
        add(f"How many orders in the {arm} group in {c} were delivered in less than fifteen minutes during week {w}?",f"select countif(delivered_minutes<15) {post} and week_no={w} and {area}","count")
        add(f"Out of all assigned users across all four cities, what percentage placed a night order in {c} during week {w}?",f"select count(distinct customer_id),(select count(*) from dim_experiment) {post} and week_no={w} and city='{c}' and is_night")
    assert len(cases) == 566


    # The opening page and Streamlit UI share this module. Keep testing
    # the extended Python fallback separately below.
    import shared_query
    expected_by_question = cases
    responses = shared_query.batch(list(expected_by_question))
    def comparable(s):
        return s.replace("*","").replace(" ","").replace(",","").replace(":","·").lower()
    for (question, expected), response in zip(expected_by_question.items(), responses, strict=True):
        assert response['ok'], (question, response)
        for target in ([expected] if isinstance(expected, str) else expected):
            assert comparable(target) in comparable(response['text']), (question, target, response)
    with m.connect() as native:
        for web, engine in [(True, browser_db.Connection()), (False, native)]:
            monkeypatch.setattr(m, "BROWSER", web)
            for q, expected in cases.items():
                reply = ask.answer(engine, q)
                assert reply.understood and expected in reply.text, (q, expected, reply.text)


def test_instant_store_metrics(con):
    drill = json.loads((m.DATA/"drill.json").read_text())
    # Direct order-grain sums, distinct counts and single-purchase counts.
    raw = con.execute("""
      WITH o AS (
        SELECT city,store_id,week_no,experiment_group,customer_id,gmv,margin_before_store,is_on_time,
               unnest(if(is_night,['All','Night'],['All','Day',hour_band])) band
        FROM fct_orders WHERE is_post_launch
      ), measures AS (
        SELECT city,store_id,coalesce(week_no,0) w,coalesce(experiment_group,'All') arm,band,
               count(*) n,sum(gmv) amount,avg(gmv) basket,sum(margin_before_store) cm,
               100*avg(is_on_time::int) timely,count(distinct customer_id) buyers
        FROM o GROUP BY city,store_id,band,CUBE(week_no,experiment_group)
      ), singles AS (
        SELECT store_id,w,arm,band,count(*) once_only FROM (
          SELECT store_id,coalesce(week_no,0) w,coalesce(experiment_group,'All') arm,band,customer_id
          FROM o GROUP BY store_id,band,customer_id,CUBE(week_no,experiment_group) HAVING count(*)=1
        ) GROUP BY ALL
      )
      SELECT city,store_id,w,arm,band,n,amount,basket,
        (cm-if(arm='All' AND band IN ('All','Night') AND night_enabled,2300*if(w=0,56,7),0))/n,
        100*(buyers-coalesce(once_only,0))/buyers,timely
      FROM measures LEFT JOIN singles USING(store_id,w,arm,band)
      JOIN dim_store USING(city,store_id)
    """).fetchall()
    assert sum(len(table) for group in drill.values() for table in group.values()) == len(raw)
    for city, store, week, arm, band, *values in raw:
        assert drill[city][store][f"{week}|{arm}|{band}"] == pytest.approx(list(map(float,values)),abs=.0051)


def test_interval_targets(con):
    frame = pd.read_csv(m.DATA.parents[1]/"report/tables/forecast_intervals.csv")
    assert frame.week.tolist()==list(range(11,17))
    for row in frame.itertuples():
        assert row.training == (row.week-9)*7
        assert row.actual == con.execute("SELECT count(*) FROM fct_orders WHERE week_no=? AND is_night",[row.week]).fetchone()[0]
        assert row.score80 == pytest.approx(row.high-row.low+10*max(0,row.low-row.actual,row.actual-row.high))


def test_quick_aggregates_reproducible(con, tmp_path):
    from zippto.quick import publish
    original = con.execute("SELECT current_setting('threads')").fetchone()[0]
    try:
        for threads in (1, 4):
            con.execute(f"SET threads={threads}")
            publish(con, tmp_path/"quick.json")
            for name in ("quick.json", "drill.json", "service.json"):
                assert (tmp_path/name).read_bytes() == (m.DATA/name).read_bytes()
    finally:
        con.execute(f"SET threads={original}")
