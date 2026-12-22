"""Recompute the 12 answers from the raw files with the standard library only: python tests/verify_answers.py
Shares no code with sql/ or src/. Exits with an error if a figure differs from report/answer_table.md."""
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, LAUNCH, NIGHTS = ROOT / "data" / "raw", datetime(2026, 9, 28), 56


def rows(name):
    with open(RAW / name, newline="") as file:
        return list(csv.DictReader(file))


stores = {r["store_id"]: r for r in rows("stores.csv")}
rider = {int(r["hour"]): Decimal(r["rider_cost_per_order"]) for r in rows("cost_rider_by_hour.csv")}
group = {r["customer_id"]: r["experiment_group"] for r in rows("experiment_assignment.csv")}
sheet = json.loads((RAW / "cost_sheet.json").read_text(), parse_float=Decimal)

raw, first = rows("orders.csv"), {}
for r in raw:
    time = datetime.fromisoformat(r["created_at"].rstrip("Z").replace("T", " "))
    r["ist"] = time + timedelta(minutes=330) if r["created_at"].endswith("Z") else time
    r["city"] = stores[r["store_id"]]["city"]
    first.setdefault(r["order_id"], r)
real = [r for r in first.values() if r["is_test"] == "False"]
delivered = [r for r in real if r["status"] == "DELIVERED"]
refund = defaultdict(Decimal)
for r in real:
    if r["status"] == "REFUNDED":
        refund[r["order_id"].removesuffix("-R")] -= Decimal(r["gmv"])
since = [r for r in delivered if r["ist"] >= LAUNCH]
night, day = ([r for r in since if (r["ist"].hour < 4) == flag] for flag in (True, False))
cities = sorted({r["city"] for r in since})
store_cost = {c: sum(s["city"] == c and s["night_enabled"] == "True" for s in stores.values()) * NIGHTS * sheet["night_store_cost_per_store_per_night_inr"] for c in cities}


def gmv(orders):
    return sum(Decimal(r["gmv"]) for r in orders)


def margin(orders):
    return sum(sheet["gross_margin_on_goods"] * (Decimal(r["gmv"]) - Decimal(r["discount"])) + Decimal(r["delivery_fee"])
               - rider[r["ist"].hour] - sheet["packaging_cost_per_order"] for r in orders)


def on_time(orders):
    return 100 * sum(float(r["delivered_minutes"]) <= float(r["promised_minutes"]) for r in orders) / len(orders)


def refund_rate(orders):
    return 100 * sum(refund[r["order_id"]] for r in orders) / gmv(orders)


def money(value):
    return f"{'-' if value < 0 else ''}Rs {abs(value):.2f}"


net = sorted(((sum(Decimal(r["gmv"]) - refund[r["order_id"]] for r in since if r["city"] == c), c) for c in cities), reverse=True)
by_city = min(((margin([r for r in night if r["city"] == c]) - store_cost[c]) / sum(r["city"] == c for r in night), c) for c in cities)
per_customer = Counter(r["customer_id"] for r in night)
assigned, placed = Counter(group.values()), Counter(group[r["customer_id"]] for r in night)
free, control = (placed[g] / assigned[g] for g in ("free_delivery", "control"))
answers = [
    f"{len(delivered):,}",
    "; ".join(f"{i}. {c} Rs {v:,.2f}" for i, (v, c) in enumerate(net, 1)),
    f"{100 * len(night) / len(since):.2f}%",
    f"Night {money(gmv(night) / len(night))}, Day {money(gmv(day) / len(day))}",
    f"Night {on_time(night):.2f}%, Day {on_time(day):.2f}%",
    f"Night {money((margin(night) - sum(store_cost.values())) / len(night))}, Day {money(margin(day) / len(day))}",
    f"{by_city[1]}, {money(by_city[0])} per order",
    f"{100 * sum(n >= 2 for n in per_customer.values()) / len(per_customer):.2f}%",
    f"Night {refund_rate(night):.2f}%, Day {refund_rate(day):.2f}%",
    f"{len(raw) - len(first):,}",
    f"{sum(r['created_at'].endswith('Z') for r in raw):,}",
    f"Free delivery {free:.4f}, control {control:.4f}, lift {100 * (free / control - 1):+.2f}%",
]
published = [line.split(" | ")[-1].removesuffix(" |") for line in (ROOT / "report" / "answer_table.md").read_text().split("## Q1")[0].splitlines()
             if line[2:3].isdigit()]
different = [i for i, (a, b) in enumerate(zip(answers, published, strict=True), 1) if a != b]
for i, a in enumerate(answers, 1):
    print(f"Q{i}: {a}{'   DIFFERS from the answer table' if i in different else ''}")
sys.exit(1 if different else 0)
