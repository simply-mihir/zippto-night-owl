"""Score the next disjoint 28 nights against the published, unchanged-policy forecast."""
import argparse
import csv
from datetime import date, timedelta
import json
from pathlib import Path

TABLES = Path(__file__).resolve().parents[2] / "report" / "tables"
START = date(2026, 11, 23)
CITIES = {"Bengaluru", "Hyderabad", "Gurugram", "Mumbai"}


def evaluate(rows, tables=TABLES):
    expected = {(START+timedelta(days=i), city) for i in range(28) for city in CITIES}
    actual = 0
    for row in rows:
        key = date.fromisoformat(row["date_ist"]), row["city"]
        if key not in expected:
            raise ValueError(f"Unexpected or duplicate city-night {key}")
        expected.remove(key)
        if row["policy"] != "original_assignment" or row["open_stores"] != "4":
            raise ValueError("Policy or footprint changed. Evaluate the matching scenario separately.")
        count = row["delivered_night_orders"]
        if not count.isascii() or not count.isdecimal():
            raise ValueError("Expected a non-negative order count, including explicit zeros.")
        actual += int(count)
    if expected:
        raise ValueError(f"Incomplete holdout. Missing {len(expected)} city-nights.")
    with (tables/"forecast_network.csv").open() as f:
        model, = (r for r in csv.DictReader(f) if r["scenario"]=="Offer stays as is (half free)"
                  and r["period"]=="All 28 nights")
    check = json.loads((tables/"scalars.json").read_text())["forecast_check"]
    low, high = float(model["lo80"]), float(model["hi80"])
    miss = max(low-actual, actual-high, 0)
    predictions = dict(blend=check["ensemble"], seasonal=check["seasonal"], policy=float(model["orders"]))
    return dict(actual=actual, policy_covered=miss==0, policy_score80=high-low+10*miss,
                errors={k:dict(forecast=v, signed=v-actual, absolute=abs(v-actual))
                        for k,v in predictions.items()})


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actuals",type=Path)
    with parser.parse_args().actuals.open(encoding="utf-8-sig") as f:
        print(json.dumps(evaluate(csv.DictReader(f)),indent=2))
