"""One definition per metric. The dashboard and the chat both query through here."""
from dataclasses import dataclass, field, replace
from pathlib import Path

import duckdb
import pandas as pd

DATA = Path(__file__).parent / "data"
NIGHT_BAND = "00-04 Night"
CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
BANDS = (NIGHT_BAND, "06-11 Morning", "11-16 Afternoon", "16-22 Evening", "22-24 Late evening")
GROUPS = {"free_delivery": "Free delivery", "control": "Control"}
FIRST_WEEK, LAUNCH_WEEK, LAST_WEEK = 1, 9, 16

METRICS = {
    "orders": "Orders", "gmv": "GMV", "net_gmv": "Net GMV", "aov": "Average order value",
    "margin_per_order": "Margin per order", "margin_total": "Total margin", "repeat_rate": "Repeat rate",
    "on_time": "On-time", "refund_rate": "Refund rate", "customers": "Customers",
}
DIMENSIONS = {
    "city": ("City", "city"), "store": ("Store", "store_id"), "week": ("Week", "week_no"),
    "hour_band": ("Hour band", "hour_band"), "period": ("Period", "if(is_night, 'Night', 'Day')"),
    "group": ("Experiment group", "experiment_group"),
}


@dataclass(frozen=True)
class Filters:
    cities: tuple[str, ...] = CITIES
    bands: tuple[str, ...] = BANDS
    weeks: tuple[int, int] = (LAUNCH_WEEK, LAST_WEEK)
    group: str | None = None
    store: str | None = None

    def without_group(self) -> "Filters":
        return replace(self, group=None)


@dataclass
class Result:
    data: pd.DataFrame
    store_cost_included: bool
    sql: str = field(repr=False, default="")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for name in ("orders", "store_nights"):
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
    cost_included = f.group is None and by != "group"
    where, values = _where(f)
    cost_where = _where(f, for_costs=True)[0]
    if not cost_included or NIGHT_BAND not in f.bands:
        cost_where += " AND false"
    cost_key = {None: "'All'", "period": "'Night'", "hour_band": f"'{NIGHT_BAND}'", "group": "''"}.get(by) or DIMENSIONS[by][1]
    sql = f"""WITH o AS (SELECT *, {expression} AS dim FROM orders WHERE {where}),
customer_counts AS (SELECT dim, customer_id, count(*) AS n FROM o GROUP BY ALL),
repeats AS (SELECT dim, count(*) AS customers, 100.0 * count(*) FILTER (n >= 2) / count(*) AS repeat_rate
            FROM customer_counts GROUP BY dim),
costs AS (SELECT {cost_key} AS dim, sum(store_cost) AS store_cost FROM store_nights WHERE {cost_where} GROUP BY 1),
totals AS (SELECT dim, count(*) AS orders, sum(gmv)::DOUBLE AS gmv, sum(gmv - refund_amount)::DOUBLE AS net_gmv,
                  sum(refund_amount)::DOUBLE AS refunds, sum(margin_before_store) AS margin,
                  100.0 * count(*) FILTER (is_on_time) / count(*) AS on_time
           FROM o GROUP BY dim)
SELECT dim, orders, customers, gmv, net_gmv, gmv / orders AS aov,
       (margin - coalesce(store_cost, 0)) / orders AS margin_per_order,
       margin - coalesce(store_cost, 0) AS margin_total,
       repeat_rate, on_time, 100.0 * refunds / gmv AS refund_rate
FROM totals JOIN repeats USING (dim) LEFT JOIN costs USING (dim) ORDER BY dim"""
    data = con.cursor().execute(sql, values).df()
    if by == "group":
        data["dim"] = data["dim"].map(GROUPS)
    return Result(data, cost_included, sql)


def orders_for_store(con: duckdb.DuckDBPyConnection, f: Filters, limit: int = 500) -> pd.DataFrame:
    where, values = _where(f)
    return con.cursor().execute(f"""SELECT order_id, created_ist, hour_band, experiment_group, gmv::DOUBLE AS gmv,
        discount::DOUBLE AS discount, delivery_fee::DOUBLE AS delivery_fee, refund_amount::DOUBLE AS refund_amount,
        delivered_minutes, is_on_time, margin_before_store
        FROM orders WHERE {where} ORDER BY created_ist DESC LIMIT {int(limit)}""", values).df()


def stores(con: duckdb.DuckDBPyConnection, city: str) -> list[str]:
    return [r[0] for r in con.cursor().execute("SELECT DISTINCT store_id FROM orders WHERE city = ? ORDER BY 1", [city]).fetchall()]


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
    if metric in ("gmv", "net_gmv", "aov", "margin_per_order", "margin_total"):
        return rupees(value)
    if metric in ("repeat_rate", "on_time", "refund_rate"):
        return f"{value:.2f}%"
    return f"{value:,.0f}"
