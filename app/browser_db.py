"""Aggregate the public tables in a browser without native SQL extensions."""
from pathlib import Path
from functools import cached_property

import pandas as pd
import gzip
import numpy as np


class Connection:
    def __init__(self):
        import json
        root = Path(__file__).parent / "data"
        self.gross = json.loads((root / "settings.json").read_text())["gross"]
        self.root = root
        self.orders = self._read("orders")
        self.store_nights = self._read("store_nights")
        packed = gzip.decompress((root/"buyer_counts.bin").read_bytes())
        header,body = packed.split(b"\n",1)
        self.keys = json.loads(header)
        self.counts = np.frombuffer(body,dtype="<u2").reshape(17,17,32,len(self.keys),2)

    def _read(self, name):
        return pd.read_csv(self.root / f"{name}.csv.bin", compression="gzip")

    # Only the selected Streamlit view runs in the browser. Defer the four
    # auxiliary frames until the forecast or chat actually requests them.
    @cached_property
    def history(self):
        return self._read("history")

    @cached_property
    def outcomes(self):
        return self._read("outcomes")

    @cached_property
    def amounts(self):
        return self._read("amounts")

    @cached_property
    def audiences(self):
        return self._read("audiences")

    def query(self, filters, by, bands, include_cost, groups):
        lo, hi = filters.weeks
        store = filters.store or "*"
        def selected(df):
            mask = df.city.isin(filters.cities)
            if filters.store:
                mask &= df.store_id.eq(store)
            if filters.group and "experiment_group" in df:
                mask &= df.experiment_group.eq(filters.group)
            return df[mask]

        orders = selected(self.orders)
        orders = orders[orders.week_no.between(lo, hi) & orders.hour_band.isin(filters.bands)].copy()
        costs = selected(self.store_nights)
        costs = costs[costs.week_no.between(lo, hi)]
        dims = {"week": "week_no", "store": "store_id", "group": "experiment_group"}
        if by == "period":
            orders["period"] = orders.is_night.map({True: "Night", False: "Day"})
        if not by:
            orders["total"] = "All"
        rows = []
        for dim, part in orders.groupby(dims.get(by, by or "total")):
            mask = sum(1 << bands.index(b) for b in part.hour_band.unique())
            first, last = part.week_no.min(), part.week_no.max()
            sites = (dim,) if by=="city" else filters.cities
            arm = dim if by=="group" else filters.group
            shop = dim if by=="store" else store
            keys = [i for i,(city,group,location) in enumerate(self.keys)
                    if location==shop and city in sites and (not arm or group==arm)]
            customers,repeat = self.counts[first,last,mask,keys].sum(axis=0,dtype=np.int64)
            fixed = 0
            if include_cost and part.is_night.any():
                scoped = costs
                if by in ("week", "city", "store"):
                    scoped = costs[costs[dims.get(by, by)].eq(dim)]
                fixed = scoped.store_cost.sum()
            n, gmv, refunds = part.n.sum(), part.gmv.sum(), part.refund_amount.sum()
            margin, discounts = part.margin_before_store.sum() - fixed, part.discount.sum()
            rows.append(dict(full_price=n-part.discounted.sum(),full_price_rate=100*(n-part.discounted.sum())/n,
                             no_refund=n-part.refunded_orders.sum(),no_refund_rate=100*(n-part.refunded_orders.sum())/n,
                             refund_discount=part.refunded_discounted.sum(),refund_discount_rate=100*part.refunded_discounted.sum()/n,
                             over15=n-part.within_fifteen.sum(),over10=n-part.within_ten.sum(),
                             over15_rate=100*(n-part.within_fifteen.sum())/n,over10_rate=100*(n-part.within_ten.sum())/n,
                             exact_promise=part.on_time_count.sum()-part.early_count.sum(),
                             promise_rate=100*(part.on_time_count.sum()-part.early_count.sum())/n,
                             full_mix=100*part.full_refunds.sum()/part.refunded_orders.sum() if part.refunded_orders.sum() else float("nan"),
                             partial_mix=100*part.partial_refunds.sum()/part.refunded_orders.sum() if part.refunded_orders.sum() else float("nan"),
                             early_count=part.early_count.sum(), early_rate=100*part.early_count.sum()/n,
                             full_refunds=part.full_refunds.sum(), full_rate=100*part.full_refunds.sum()/n,
                             partial_refunds=part.partial_refunds.sum(), partial_rate=100*part.partial_refunds.sum()/n,
                             gmv_per_buyer=gmv/customers,
                             dim=dim, orders=n, customers=customers, gmv=gmv, net_gmv=gmv-refunds,
                             late_refunded=part.late_refunded.sum(), joint_rate=100*part.late_refunded.sum()/n,
                             exact_ten=part.within_ten.sum()-part.under_ten.sum(),
                             exact_rate=100*(part.within_ten.sum()-part.under_ten.sum())/n,
                             fee_total=part.delivery_fee.sum(),
                             net_revenue=self.gross*(gmv-discounts)+part.delivery_fee.sum(), aov=gmv/n,
                             margin_per_order=margin/n, margin_total=margin, repeat_rate=100*repeat/customers,
                             under_ten=part.under_ten.sum(), under_rate=100*part.under_ten.sum()/n,
                             within_ten=part.within_ten.sum(), discount_total=discounts, refunded_orders=part.refunded_orders.sum(), on_time_count=part.on_time_count.sum(),
                             refund_incidence=100*part.refunded_orders.sum()/n, ten_rate=100*part.within_ten.sum()/n,
                             margin_pct=100*margin/gmv, on_time=100*part.on_time_count.sum()/n, refund_rate=100*refunds/gmv,
                             late_count=n-part.on_time_count.sum(), late_rate=100*(n-part.on_time_count.sum())/n,
                             strict15_count=part.under_fifteen.sum(), strict15_rate=100*part.under_fifteen.sum()/n,
                             fifteen_count=part.within_fifteen.sum(), fifteen_rate=100*part.within_fifteen.sum()/n,
                             discounted_count=part.discounted.sum(), discounted_rate=100*part.discounted.sum()/n,
                             discount_per_order=discounts/n,
                             subsequent=n-customers, subsequent_share=100*(n-customers)/n,
                             repeat_volume=n-customers+repeat, repeat_share=100*(n-customers+repeat)/n,
                             refund_amount=refunds, repeat_customers=repeat, orders_per_customer=n/customers,
                             delivery_minutes=part.minutes.sum()/n, discount_rate=100*discounts/gmv))
        return pd.DataFrame(rows, columns=["dim", *groups])
