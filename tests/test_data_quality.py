def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_waterfall_reconciles(con):
    rows = con.execute("SELECT rows_removed, rows_remaining FROM dq_waterfall ORDER BY step").fetchall()
    for (_, before), (removed, after) in zip(rows, rows[1:]):
        assert before - removed == after


def test_duplicate_copies_agree_on_every_business_field(con):
    assert one(con, """
        SELECT count(*) FROM (
            SELECT order_id FROM (SELECT DISTINCT order_id, customer_id, store_id, rider_id, city, created_ist, status,
                gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test FROM orders_normalised)
            GROUP BY order_id HAVING count(*) > 1)""") == 0


def test_z_suffix_and_legacy_source_identify_the_same_rows(con):
    assert one(con, "SELECT count(*) FROM orders_normalised WHERE is_utc <> (source_system = 'legacy_pos')") == 0


def test_every_refund_has_a_delivered_parent_and_never_exceeds_it(con):
    assert one(con, "SELECT count(*) FROM refunds ANTI JOIN fct_orders USING (order_id)") == 0
    assert one(con, "SELECT count(*) FROM fct_orders WHERE refund_amount > gmv") == 0


def test_store_city_matches_customer_city(con):
    assert one(con, "SELECT count(*) FROM fct_orders f JOIN dim_customer c USING (customer_id) WHERE f.city <> c.city") == 0


def test_every_raw_city_spelling_maps_to_its_store_city(con):
    aliases = {"bombay": "Mumbai", "bangalore": "Bengaluru", "blr": "Bengaluru", "gurgaon": "Gurugram", "hyd": "Hyderabad"}
    for raw, city in con.execute("SELECT DISTINCT raw_city, city FROM orders_normalised").fetchall():
        key = raw.strip().lower()
        assert aliases.get(key, key.capitalize()) == city


def test_no_night_orders_before_launch_or_at_day_only_stores(con):
    assert one(con, "SELECT count(*) FROM fct_orders WHERE is_night AND NOT is_post_launch") == 0
    assert one(con, "SELECT count(*) FROM fct_orders JOIN dim_store USING (store_id) WHERE is_night AND NOT night_enabled") == 0


def test_joins_keep_grain_and_leave_no_gaps(con):
    assert one(con, "SELECT count(*) - count(DISTINCT order_id) FROM fct_orders") == 0
    assert one(con, "SELECT count(*) FROM fct_orders WHERE rider_cost IS NULL OR experiment_group IS NULL OR city IS NULL") == 0
    assert con.execute("SELECT min(order_date) = any_value(period_start) AND max(order_date) = any_value(period_end) "
                       "FROM fct_orders, params").fetchone()[0]


def test_no_issue_survives_cleaning_and_extra_checks_find_nothing(con):
    assert con.execute("SELECT min(rows_before) > 0, max(rows_after) FROM dq_issues").fetchone() == (True, 0)
    assert con.execute("SELECT count(*), sum(rows_found) FROM dq_checks").fetchone() == (14, 0)


def test_time_boundary_audit(con):
    missed, false, late, empty = con.execute("SELECT * FROM dq_boundaries").fetchone()
    assert (missed, false, late, empty) == (8769, 3302, 36, 0)
    assert missed - false == one(con, "SELECT correct - with_mistake FROM dq_impact WHERE mistake LIKE 'Leave UTC%'")
