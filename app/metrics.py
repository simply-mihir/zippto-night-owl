from __future__ import annotations
"""One definition per metric. The dashboard and the chat both query through here."""
from dataclasses import dataclass, field, replace
from pathlib import Path

import sys
import json

BROWSER = sys.platform == "emscripten"
if BROWSER:
    import browser_db
else:
    import duckdb
import pandas as pd

DATA = Path(__file__).parent / "data"
SETTINGS = json.loads((DATA / "settings.json").read_text())
NIGHT_BAND = "00-04 Night"
CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
BANDS = (NIGHT_BAND, "06-11 Morning", "11-16 Afternoon", "16-22 Evening", "22-24 Late evening")
GROUPS = {"free_delivery": "Free delivery", "control": "Control"}
FIRST_WEEK, LAUNCH_WEEK, LAST_WEEK = 1, 9, 16

METRICS = {
    "exact_promise": "Orders at the promised minute", "promise_rate": "Exactly at the promised minute",
    "full_mix": "Full refunds among refunded orders", "partial_mix": "Partial refunds among refunded orders",
    "early_count": "Orders before the promised minute", "early_rate": "Early deliveries",
    "partial_refunds": "Partially refunded orders", "partial_rate": "Partially refunded orders (%)",
    "full_refunds": "Fully refunded orders", "full_rate": "Fully refunded orders (%)",
    "gmv_per_buyer": "GMV per active buyer",
    "fee_total":"Delivery fees collected", "exact_ten":"Orders in exactly 10 minutes",
    "full_price":"Orders without discount","full_price_rate":"No discount",
    "no_refund":"Orders without refund","no_refund_rate":"No refund",
    "refund_discount":"Refunded and discounted orders","refund_discount_rate":"Refunded and discounted",
    "over15":"Orders over 15 minutes","over10":"Orders over 10 minutes",
    "over15_rate":"Over 15 minutes","over10_rate":"Over 10 minutes",
    "exact_rate":"Delivered in exactly 10 minutes", "late_refunded":"Late and refunded orders",
    "joint_rate":"Share of orders late and refunded",
    "late_count":"Late orders", "late_rate":"Late delivery rate",
    "discounted_count":"Discounted orders", "discounted_rate":"Orders with a discount",
    "strict15_count":"Orders under 15 minutes", "strict15_rate":"Under 15 minutes",
    "fifteen_count":"Orders within 15 minutes", "fifteen_rate":"Within 15 minutes",
    "discount_per_order":"Discount per order",
    "under_ten": "Orders under 10 minutes", "under_rate": "Under 10 minutes",
    "within_ten": "Orders within 10 minutes", "discount_total": "Total discounts",
    "refunded_orders": "Refunded orders", "refund_incidence": "Orders with a refund",
    "on_time_count": "On-time orders", "ten_rate": "Within 10 minutes",
    "margin_pct": "Margin as a share of GMV",
    "orders": "Orders", "gmv": "GMV", "net_revenue": "Net revenue", "net_gmv": "Net GMV", "aov": "Average order value",
    "margin_per_order": "Margin per order", "margin_total": "Total margin", "repeat_rate": "Repeat rate",
    "on_time": "On-time", "refund_rate": "Refund rate", "refund_amount": "Refunds", "customers": "Customers",
    "repeat_volume": "Orders by buyers with 2+ orders (including first)",
    "repeat_share": "Share of orders by buyers with 2+ orders (including first)",
    "subsequent": "Orders after each buyer’s first",
    "subsequent_share": "Share of orders after each buyer’s first",
    "repeat_customers": "Customers with 2 or more orders", "orders_per_customer": "Orders per customer",
    "delivery_minutes": "Average delivery time", "discount_rate": "Discounts as a share of GMV",
}
DIMENSIONS = {
    "city": ("City", "city"), "store": ("Store", "store_id"), "week": ("Week", "week_no"),
    "hour_band": ("Hour band", "hour_band"), "period": ("Period", "CASE WHEN is_night THEN 'Night' ELSE 'Day' END"),
    "group": ("Experiment group", "experiment_group"),
}


@dataclass(frozen=True)
class Filters:
    cities: tuple[str, ...] = CITIES
    bands: tuple[str, ...] = BANDS
    weeks: tuple[int, int] = (LAUNCH_WEEK, LAST_WEEK)
    group: str | None = None
    store: str | None = None
    before_store: bool = False

    def without_group(self) -> "Filters":
        return replace(self, group=None)


@dataclass
class Result:
    data: pd.DataFrame
    store_cost_included: bool
    sql: str = field(repr=False, default="")


def quick_filters(selection):
    """Decode the same four string keys used by the static summary cube."""
    city, week, arm, band = selection
    if (city not in ("All", *CITIES) or arm not in ("All", *GROUPS)
            or band not in ("All", "Day", "Night", *BANDS)
            or week not in {"0", *map(str, range(LAUNCH_WEEK, LAST_WEEK + 1))}):
        raise ValueError("Invalid quick filter")
    return dict(weeks=(LAUNCH_WEEK, LAST_WEEK) if week == "0" else (int(week), int(week)),
                cities=[] if city == "All" else [city], group=None if arm == "All" else arm,
                bands={"All": [], "Night": [NIGHT_BAND], "Day": list(BANDS[1:])}.get(band, [band]))


def connect() -> duckdb.DuckDBPyConnection:
    if BROWSER:
        return browser_db.Connection()
    con = duckdb.connect()
    for name in ("orders", "store_nights", "buyers", "history", "outcomes", "amounts", "audiences"):
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{(DATA / name).as_posix()}.parquet')")
    con.execute("SET enable_external_access = false")
    return con


def _where(f: Filters, for_costs: bool = False) -> tuple[str, dict]:
    parts = ["list_contains($cities, city)", "week_no BETWEEN $first_week AND $last_week"]
    values = {"cities": list(f.cities), "first_week": f.weeks[0], "last_week": f.weeks[1]}
    if f.store:
        parts.append("store_id = $store")
        values["store"] = f.store
    if not for_costs:
        parts.append("list_contains($bands, hour_band)")
        values["bands"] = list(f.bands)
        if f.group:
            parts.append("experiment_group = $grp")
            values["grp"] = f.group
    return " AND ".join(parts), values


def query(con: duckdb.DuckDBPyConnection, f: Filters, by: str | None = None) -> Result:
    """All metrics for the filtered orders, optionally split by one dimension.

    Night store cost is a cost of opening the store. It cannot be split between experiment groups, so when a
    group is selected or compared, margin is reported before store cost and the result says so.
    """
    expression = DIMENSIONS[by][1] if by else "'All'"
    cost_included = not f.before_store and f.group is None and by != "group"
    where, values = _where(f)
    cost_where = _where(f, for_costs=True)[0]
    if not cost_included or NIGHT_BAND not in f.bands:
        cost_where += " AND false"
    cost_key = {None: "'All'", "period": "'Night'", "hour_band": f"'{NIGHT_BAND}'", "group": "''"}.get(by) or DIMENSIONS[by][1]
    # Find the exact customer-count cell for each slice, avoiding double
    # counting buyers who ordered across different bands, stores or weeks.
    scope = "store_id" if by == "store" or f.store else "'*'"
    band_bit = "CASE hour_band " + " ".join(f"WHEN '{b}' THEN {1 << i}" for i,b in enumerate(BANDS)) + " END"
    sql = f"""WITH o AS (SELECT *, {expression} AS dim FROM orders WHERE {where}),
slices AS (
    SELECT dim, city, experiment_group, {scope} AS store_id,
           min(week_no) AS first_week, max(week_no) AS last_week, sum(DISTINCT {band_bit}) AS mask
    FROM o GROUP BY 1,2,3,4
),
repeats AS (
    SELECT dim, sum(customers)::BIGINT AS customers,
           sum(repeat_customers)::BIGINT AS repeat_customers,
           100.0 * sum(repeat_customers) / sum(customers) AS repeat_rate
    FROM slices JOIN buyers USING(city, experiment_group, store_id, first_week, last_week, mask)
    GROUP BY dim
),
costs AS (SELECT {cost_key} AS dim, sum(store_cost) AS store_cost FROM store_nights WHERE {cost_where} GROUP BY 1),
totals AS (SELECT dim, sum(n)::BIGINT AS orders, sum(gmv)::DOUBLE AS gmv, sum(gmv - refund_amount)::DOUBLE AS net_gmv,
                  sum({SETTINGS["gross"]} * (gmv - discount) + delivery_fee)::DOUBLE AS net_revenue,
                  sum(delivery_fee)::DOUBLE AS fee_total, sum(refunded_discounted)::BIGINT AS both_discount, sum(late_refunded)::BIGINT AS joint_count,
                  sum(refund_amount)::DOUBLE AS refunds, sum(margin_before_store) AS margin,
                  sum(early_count)::BIGINT AS early_count, sum(full_refunds)::BIGINT AS full_refunds,
                  sum(partial_refunds)::BIGINT AS partial_refunds, sum(refunded_orders)::BIGINT AS refunded_orders, sum(on_time_count)::BIGINT AS on_time_count,
                  sum(under_fifteen)::BIGINT AS strict15_count, sum(within_fifteen)::BIGINT AS fifteen_count, sum(discounted)::BIGINT AS discounted_count,
                  sum(under_ten)::BIGINT AS strict_count, 100.0 * sum(under_ten) / sum(n) AS under_rate,
                  sum(within_ten)::BIGINT AS ten_count, 100.0 * sum(within_ten) / sum(n) AS ten_rate,
                  100.0 * sum(on_time_count) / sum(n) AS on_time,
                  sum(minutes) / sum(n) AS delivery_minutes, sum(discount)::DOUBLE AS discounts
           FROM o GROUP BY dim)
SELECT dim, orders, customers, gmv, net_gmv, net_revenue, gmv / orders AS aov,
       gmv / customers AS gmv_per_buyer,
       on_time_count - early_count AS exact_promise, 100.0*(on_time_count-early_count)/orders AS promise_rate,
       100.0*full_refunds/nullif(refunded_orders,0) AS full_mix,
       100.0*partial_refunds/nullif(refunded_orders,0) AS partial_mix,
       early_count, 100.0 * early_count / orders AS early_rate,
       partial_refunds, 100.0 * partial_refunds / orders AS partial_rate,
       full_refunds, 100.0 * full_refunds / orders AS full_rate,
       fee_total, joint_count AS late_refunded, 100.0 * joint_count / orders AS joint_rate,
       ten_count - strict_count AS exact_ten, 100.0 * (ten_count-strict_count) / orders AS exact_rate,
       (margin - coalesce(store_cost, 0)) / orders AS margin_per_order,
       margin - coalesce(store_cost, 0) AS margin_total,
       orders - on_time_count AS late_count, 100.0 - on_time AS late_rate,
       orders-discounted_count AS full_price,100.0*(orders-discounted_count)/orders AS full_price_rate,
       orders-refunded_orders AS no_refund,100.0*(orders-refunded_orders)/orders AS no_refund_rate,
       both_discount AS refund_discount,100.0*both_discount/orders AS refund_discount_rate,
       orders-fifteen_count AS over15, orders-ten_count AS over10,
       100.0*(orders-fifteen_count)/orders AS over15_rate,100.0*(orders-ten_count)/orders AS over10_rate,
       strict15_count, 100.0 * strict15_count / orders AS strict15_rate,
       fifteen_count, 100.0 * fifteen_count / orders AS fifteen_rate,
       discounted_count, 100.0 * discounted_count / orders AS discounted_rate,
       discounts / orders AS discount_per_order,
       strict_count AS under_ten, under_rate, ten_count AS within_ten, discounts AS discount_total, refunded_orders, on_time_count, ten_rate, 100.0 * refunded_orders / orders AS refund_incidence,
       100.0 * (margin - coalesce(store_cost, 0)) / gmv AS margin_pct,
       repeat_rate, on_time, 100.0 * refunds / gmv AS refund_rate, refunds AS refund_amount,
       orders - customers AS subsequent, 100.0 * (orders - customers) / orders AS subsequent_share,
       orders - customers + repeat_customers AS repeat_volume,
       100.0 * (orders - customers + repeat_customers) / orders AS repeat_share,
       repeat_customers, 1.0 * orders / customers AS orders_per_customer, delivery_minutes, 100.0 * discounts / gmv AS discount_rate
FROM totals JOIN repeats USING (dim) LEFT JOIN costs USING (dim) ORDER BY dim"""
    if BROWSER:
        data = con.query(f, by, BANDS, cost_included, METRICS)
    else:
        data = con.cursor().execute(sql, values).df()
    if by == "group":
        data["dim"] = data["dim"].map(GROUPS)
    # Only server-defined enums and validated integers reach the displayed SQL.
    # Keep the executed statement parameterized.
    for key, value in values.items():
        sql = sql.replace("$" + key, repr(value))
    return Result(data, cost_included, sql)


def stores(con: duckdb.DuckDBPyConnection, city: str) -> list[str]:
    if BROWSER:
        return sorted(con.orders.loc[con.orders.city.eq(city), "store_id"].unique())
    return [r[0] for r in con.cursor().execute("SELECT DISTINCT store_id FROM orders WHERE city = ? ORDER BY 1", [city]).fetchall()]


def store_plan(base: pd.DataFrame, stores: dict[str, int], kept: float, fee: float = SETTINGS["fee"], extra_rider: float = 0) -> pd.DataFrame:
    """8-week night margin per city for a chosen number of stores. `kept` is the share of closed stores' orders that move.
    A fee other than Rs 25 changes the margin on each order; it does not model lost orders."""
    t = base[["city", "orders", "margin", "margin_after_refunds"]].copy()
    t["stores"] = t["city"].map(stores)
    nights = SETTINGS["nights"]
    share = t["stores"] / SETTINGS["stores_per_city"]
    served = (share + kept * (1 - share)).where(t["stores"] > 0, 0.0)
    cost, extra = t["stores"] * nights * SETTINGS["night_cost"], t["orders"] * (fee - SETTINGS["fee"] - extra_rider)
    t["value"] = (t["margin"] + extra) * served - cost
    t["value_after_refunds"] = (t["margin_after_refunds"] + extra) * served - cost
    t["orders"] = t["orders"] * served
    t["orders_per_store_night"] = (t["orders"] / nights / t["stores"]).where(t["stores"] > 0)
    return t[["city", "stores", "orders", "orders_per_store_night", "value", "value_after_refunds"]]


def rupees(value: float, decimals: int = 2) -> str:
    sign, size = "-" if value < 0 else "", abs(value)
    if size >= 1e7:
        return f"{sign}₹{size / 1e7:.2f} cr"
    if size >= 1e5:
        return f"{sign}₹{size / 1e5:.2f} lakh"
    return f"{sign}₹{size:,.{0 if size >= 1000 else decimals}f}"


def show(metric: str, value: float) -> str:
    if pd.isna(value):
        return "-"
    if metric == "gmv_per_buyer":
        return f"₹{value:,.2f}"
    if metric in ("fee_total", "discount_per_order", "discount_total", "gmv", "net_gmv", "net_revenue", "aov", "margin_per_order", "margin_total", "refund_amount"):
        return rupees(value)
    if metric in ("full_mix","partial_mix","promise_rate","early_rate","partial_rate","full_rate","no_refund_rate","full_price_rate","refund_discount_rate","over15_rate","over10_rate","exact_rate", "joint_rate", "late_rate", "discounted_rate", "strict15_rate", "fifteen_rate", "repeat_share", "subsequent_share", "margin_pct", "ten_rate", "under_rate", "refund_incidence", "repeat_rate", "on_time", "refund_rate", "discount_rate"):
        return f"{value:.2f}%"
    if metric == "orders_per_customer":
        return f"{value:.2f}"
    if metric == "delivery_minutes":
        return f"{value:.1f} minutes"
    return f"{value:,.0f}"
