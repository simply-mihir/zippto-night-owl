import duckdb
import pandas as pd
import pytest

from zippto.pipeline import RAW, build


@pytest.fixture(scope="session")
def con():
    if not (RAW / "orders.csv").exists():
        pytest.skip("Requires the original challenge archive")
    with duckdb.connect() as connection:
        build(connection)
        yield connection


@pytest.fixture(scope="session")
def clean():
    """Independent pandas rebuild of the delivered orders. Shares no code with sql/."""
    if not (RAW / "orders.csv").exists():
        pytest.skip("Requires the original challenge archive")
    raw = pd.read_csv(RAW / "orders.csv")
    utc = raw["source_system"].eq("legacy_pos")
    stamp = pd.to_datetime(raw["created_at"].str.replace("T", " ").str.replace("Z", ""))
    raw["ist"] = stamp.where(~utc, stamp + pd.Timedelta(hours=5, minutes=30))
    city = {"SBEN": "Bengaluru", "SMUM": "Mumbai", "SGUR": "Gurugram", "SHYD": "Hyderabad"}
    raw["true_city"] = raw["store_id"].str[:4].map(city)
    raw = raw[~raw["is_test"]].drop_duplicates("order_id")
    refunds = raw[raw["status"].eq("REFUNDED")]
    refund_by_order = (-refunds["gmv"]).groupby(refunds["order_id"].str.removesuffix("-R")).sum()
    df = raw[raw["status"].eq("DELIVERED")].copy()
    df["refund"] = df["order_id"].map(refund_by_order).fillna(0)
    df["night"] = df["ist"].dt.hour < 4
    df["post"] = df["ist"] >= "2026-09-28"
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    df["margin"] = 0.22 * (df["gmv"] - df["discount"]) + df["delivery_fee"] - 7 - df["ist"].dt.hour.map(rider)
    return df
