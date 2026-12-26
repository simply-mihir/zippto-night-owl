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
    # Score the separately frozen empirical staffing band on the same target.
    lower, upper = check["staff_low"], check["staff_high"]
    outside = max(lower-actual, actual-upper, 0)
    return dict(actual=actual, staffing_inside=outside==0,
                staffing_score80=upper-lower+10*outside, policy_covered=miss==0, policy_score80=high-low+10*miss,
                errors={k:dict(forecast=v, signed=v-actual, absolute=abs(v-actual))
                        for k,v in predictions.items()})



def extend(rows, tables=TABLES):
    """Validate cumulative actuals, score frozen targets, then project a new 28 days.

    Post-launch city totals cannot identify arm-specific decay. Keep the fee
    model frozen and update only a separately labelled seasonal baseline.
    """
    import gzip
    history = tables.parents[1]/"app/data/history.csv.bin"
    series = {c: [] for c in sorted(CITIES)}
    with gzip.open(history, "rt") as f:
        for r in sorted(csv.DictReader(f), key=lambda r:r["date"]):
            values = series[r["city"]]
            if date.fromisoformat(r["date"]) != START+timedelta(days=len(values)-56):
                raise ValueError("Missing or duplicate historical city-night")
            values.append(int(r["orders"]))
    if any(len(x)!=56 for x in series.values()):
        raise ValueError("Incomplete launch history")
    incoming = list(rows)
    days,rem = divmod(len(incoming), len(CITIES))
    if rem or days<28 or days%7:
        raise ValueError("Supply at least four complete weeks including zero nights")
    incoming.sort(key=lambda r:(r["date_ist"],r["city"]))
    frozen = evaluate(incoming[:112], tables)
    for i,row in enumerate(incoming):
        day,idx = divmod(i,4)
        if (row["date_ist"]!=str(START+timedelta(days=day)) or row["city"]!=sorted(CITIES)[idx]
                or row["policy"]!="original_assignment" or row["open_stores"]!="4"
                or not (row["delivered_night_orders"] or "").isascii()
                or not row["delivered_night_orders"].isdecimal()):
            raise ValueError("Invalid city-night, policy, store footprint or order count")
        series[row["city"]].append(int(row["delivered_night_orders"]))

    def project(end):
        # Four observations per weekday, through the cutoff only.
        return {c:[sum(v[end-28+j:end:7])/4 for j in range(7)]*4 for c,v in series.items()}

    checks = []
    for cutoff in range(56,56+days-27,28):
        pred = project(cutoff)
        observed = sum(sum(v[cutoff:cutoff+28]) for v in series.values())
        error = sum(abs(x-series[c][cutoff+i]) for c in series for i,x in enumerate(pred[c]))
        checks.append(dict(start=str(START+timedelta(days=cutoff-56)), actual=observed,
                           expected=sum(map(sum,pred.values())), city_night_mae=error/112))
    return dict(frozen_first_window=frozen, observed_weeks=8+days//7,
                seasonal_checks=checks, next_start=str(START+timedelta(days=days)),
                next_28_weekday_mean=project(56+days))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("actuals",type=Path)
    parser.add_argument("--extend",action="store_true",help="score cumulative weekly updates and roll the seasonal baseline forward")
    args=parser.parse_args()
    with args.actuals.open(encoding="utf-8-sig") as f:
        print(json.dumps((extend if args.extend else evaluate)(csv.DictReader(f)),indent=2))
