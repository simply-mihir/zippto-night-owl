"""Rebuild the warehouse and the answer table: python -m zippto.pipeline"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
RAW, SQL, REPORT = ROOT / "data" / "raw", ROOT / "sql", ROOT / "report"
DB = ROOT / "data" / "zippto.duckdb"
APP_DATA = ROOT / "app" / "data"


def build(con: duckdb.DuckDBPyConnection, raw: Path = RAW) -> None:
    for script in sorted(SQL.glob("0*.sql")):
        con.execute(script.read_text().replace("${raw}", raw.as_posix()))

    issues = con.execute("SELECT * FROM dq_checks WHERE rows_found IS DISTINCT FROM 0").fetchall()
    if issues:
        raise ValueError(f"Integrity checks failed: {issues}")


def answer(con: duckdb.DuckDBPyConnection, number: int) -> tuple[list[str], list[tuple]]:
    cursor = con.execute((SQL / "answers" / f"q{number:02d}.sql").read_text())
    return [column[0] for column in cursor.description], cursor.fetchall()


def markdown_table(columns: list[str], rows: list[tuple]) -> str:
    rows = [[int(cell) if isinstance(cell, float) and cell.is_integer() else cell for cell in row] for row in rows]
    lines = [columns, ["---"] * len(columns), *rows]
    return "\n".join("| " + " | ".join(str(cell) for cell in line) + " |" for line in lines)


def summary(r: dict[int, list[tuple]]) -> list[tuple]:
    """The 12 answers in one plain table, built from the query results."""
    def pair(n, prefix="", suffix=""):
        return ", ".join(f"{period.capitalize()} {'-' if v < 0 else ''}{prefix}{abs(v):.2f}{suffix}" for period, v in r[n])
    free, control, lift = r[12][0]
    return [
        (1, "Delivered orders after cleaning", f"{r[1][0][0]:,}"),
        (2, "Net GMV by city since launch", "; ".join(f"{rank}. {city} Rs {float(v):,.2f}" for rank, city, v in r[2])),
        (3, "Night share of orders", f"{r[3][0][0]:.2f}%"),
        (4, "Average order value", pair(4, "Rs ")),
        (5, "On-time", pair(5, suffix="%")),
        (6, "Contribution margin per order", pair(6, "Rs ")),
        (7, "City with the most negative night margin", f"{r[7][0][0]}, -Rs {abs(r[7][0][1]):.2f} per order"),
        (8, "Night repeat rate", f"{r[8][0][0]:.2f}%"),
        (9, "Refund rate", pair(9, suffix="%")),
        (10, "Duplicate rows removed", f"{r[10][0][0]:,}"),
        (11, "Raw rows in UTC", f"{r[11][0][0]:,}"),
        (12, "Night orders per assigned user", f"Free delivery {free:.4f}, control {control:.4f}, lift {lift:+.2f}%"),
    ]


def write_reports(con: duckdb.DuckDBPyConnection) -> None:
    REPORT.mkdir(exist_ok=True)
    results = {n: answer(con, n)[1] for n in range(1, 13)}
    parts = ["# Business results and SQL\n\n[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [Data quality](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/data_quality.md) · [SQL source](https://github.com/simply-mihir/zippto-night-owl/tree/main/sql/answers/)\n\n"
             "The analysis covers delivered orders in four cities. Night starts at midnight and ends before 04:00 IST. "
             "Launch was 28 September 2026. Amounts are in INR. Q1 covers all 16 weeks. Q10 and Q11 count raw records.\n\n"
             "The [warehouse definitions](https://github.com/simply-mihir/zippto-night-owl/tree/main/sql/) establish the order and store-night tables. Each section pairs the returned values with the executable DuckDB query.\n"]
    parts.append("## Summary\n\n" + markdown_table(["#", "Question", "Answer"], summary(results)) + "\n")
    for number in range(1, 13):
        sql = (SQL / "answers" / f"q{number:02d}.sql").read_text().strip()
        title, query = sql.split("\n", 1)
        parts.append(f"## {title.removeprefix('-- ')}\n\n{markdown_table(*answer(con, number))}\n\n```sql\n{query}\n```\n")
    (REPORT / "answer_table.md").write_text("\n".join(parts))

    quality = ["# Data quality and reconciliation\n\n[Operating review](https://simply-mihir.github.io/zippto-night-owl/report/zippto_report.pdf) · [Results and SQL](https://github.com/simply-mihir/zippto-night-owl/blob/main/report/answer_table.md) · [Cleaning rules](https://github.com/simply-mihir/zippto-night-owl/blob/main/sql/02_clean.sql)\n\nThe reconciliation applies exclusions in sequence. The exception register counts each issue independently, so a raw row can appear more than once.\n"]
    for title, table in (("Row waterfall", "dq_waterfall"), ("Issues and corrections", "dq_issues"),
                         ("Impact on reported metrics", "dq_impact"),
                         ("Boundary audit", "dq_boundaries"), ("Integrity checks", "dq_checks")):
        cursor = con.execute(f"SELECT * FROM {table}")
        labels = [c[0].replace("_", " ").capitalize() for c in cursor.description]
        rows = [[f"{v:,}" if isinstance(v, int) and table != "dq_issues" else v for v in row] for row in cursor.fetchall()]
        quality.append(f"## {title}\n\n{markdown_table(labels, rows)}\n")
    quality.append("The first two boundary counts compare delivered orders with and without UTC conversion. "
                   "Keep refunds posted after 22 November when their delivered parent falls in scope. "
                   "The store calendar charges every enabled store even on empty nights.\n")
    (REPORT / "data_quality.md").write_text("\n".join(quality))
    con.execute("SELECT * FROM mart_unit_economics").df().round(2).to_csv(REPORT / "unit_economics.csv", index=False)


def export_app_data(con: duckdb.DuckDBPyConnection) -> None:
    from zippto.public_data import export
    from zippto.policy import NIGHT_COST, NIGHTS, STORES_PER_CITY, GROSS, PAID_FEE, PACKAGING, PLAN
    from zippto.quick import publish
    import json
    gross, cost, nights, shops = con.execute("""
        SELECT gross_margin, night_store_cost, date_diff('day',launch_date,period_end)+1,
        (SELECT count(*) / count(DISTINCT city) FROM dim_store WHERE night_enabled)
        FROM params""").fetchone()
    if (cost, nights, shops) != (NIGHT_COST, NIGHTS, STORES_PER_CITY) or gross != GROSS:
        raise ValueError("Review cost, coverage and forecast assumptions for this archive")
    if con.execute("SELECT DISTINCT packaging_cost, delivery_fee FROM fct_orders WHERE is_night AND experiment_group='control'").fetchall() != [(PACKAGING, PAID_FEE)]:
        raise ValueError("Paid fee or packaging cost differs from policy")
    config = dict(plan=PLAN, fee=PAID_FEE, gross=gross, night_cost=cost, nights=nights, stores_per_city=int(shops))
    APP_DATA.mkdir(parents=True, exist_ok=True)
    (APP_DATA / "settings.json").write_text(json.dumps(config, indent=2) + "\n")
    publish(con, APP_DATA / "quick.json")
    export(con, APP_DATA)
    from zippto.instant import publish as publish_instant
    publish_instant(con, APP_DATA)
    from zippto.browser import pack
    pack(APP_DATA)


def main() -> None:
    with duckdb.connect(str(DB)) as con:
        build(con)
        write_reports(con)
        export_app_data(con)
        print(markdown_table(["step", "action", "removed", "remaining"], con.execute("SELECT * FROM dq_waterfall").fetchall()))


if __name__ == "__main__":
    main()
