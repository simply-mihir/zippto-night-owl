"""One row per assigned user (all 42,000), zeros kept for users who never ordered."""
import duckdb
import pandas as pd

WEEKS = range(1, 9)


def user_table(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    weekly = ", ".join(f"count(*) FILTER (is_night AND week_no = {w + 8}) AS night_w{w}" for w in WEEKS)
    weekly += ", " + ", ".join(f"sum(margin_before_store) FILTER (is_night AND week_no = {w + 8}) AS margin_w{w}" for w in WEEKS)
    df = con.execute(f"""
        WITH o AS (
            SELECT customer_id, {weekly},
                count(*) FILTER (is_night)                                                    AS night_orders,
                sum(gmv) FILTER (is_night)                                                    AS night_gmv,
                sum(margin_before_store) FILTER (is_night)                                    AS night_margin,
                sum(margin_before_store - refund_margin_leak) FILTER (is_night)               AS night_margin_after_refund,
                count(*) FILTER (is_night AND is_on_time)                                     AS night_on_time,
                sum(refund_amount) FILTER (is_night)                                          AS night_refund,
                count(*) FILTER (week_no BETWEEN 13 AND 16 AND NOT is_night) AS late_day_orders,
                count(*) FILTER (is_post_launch AND NOT is_night)                             AS day_orders,
                sum(margin_before_store) FILTER (is_post_launch AND NOT is_night)             AS day_margin,
                count(*) FILTER (NOT is_post_launch)                                          AS pre_orders,
                sum(gmv) FILTER (NOT is_post_launch)                                          AS pre_gmv,
                count(*) FILTER (week_no <= 4)                                                AS pre_first_half,
                count(*) FILTER (week_no BETWEEN 5 AND 8)                                     AS pre_second_half
            FROM fct_orders GROUP BY customer_id)
        SELECT e.customer_id, e.experiment_group, c.city,
               date_diff('day', c.signup_date, e.assigned_at) AS tenure_days, o.* EXCLUDE (customer_id)
        FROM dim_experiment e JOIN dim_customer c USING (customer_id) LEFT JOIN o USING (customer_id)
        ORDER BY e.customer_id""").df()
    numeric = df.columns[4:]
    df[numeric] = df[numeric].fillna(0).astype(float)
    df["free"] = df["experiment_group"].eq("free_delivery")
    return df
