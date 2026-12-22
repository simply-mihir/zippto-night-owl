import pytest


def test_store_cost_is_charged_for_every_store_night(con):
    count, cost = con.execute("SELECT count(*), sum(store_cost) FROM fct_store_nights").fetchone()
    assert (count, cost) == (16 * 56, 16 * 56 * 2300)


def test_empty_store_nights_still_cost_money(con):
    con.execute("BEGIN")
    try:
        script = open("sql/03_marts.sql").read()
        con.execute("DELETE FROM orders_dedup WHERE store_id = 'SHYD00' AND created_ist::DATE = DATE '2026-10-05' AND hour(created_ist) < 4")
        con.execute(script)
        assert con.execute("SELECT orders, store_cost FROM fct_store_nights WHERE store_id = 'SHYD00' "
                           "AND night_date = DATE '2026-10-05'").fetchone() == (0, 2300)
        assert con.execute("SELECT count(*) FROM fct_store_nights").fetchone()[0] == 896
    finally:
        con.execute("ROLLBACK")


def test_mart_rolls_up_to_the_answer_table(con):
    total = con.execute("SELECT sum(orders * contribution_margin) / sum(orders) FROM mart_unit_economics "
                        "WHERE hour_band = '00-04 Night'").fetchone()[0]
    assert total == pytest.approx(-21.52, abs=0.006)
