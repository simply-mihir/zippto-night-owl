"""Every answer is compared with a separate pandas calculation."""
import pandas as pd
import pytest

from zippto.pipeline import RAW, answer

STORE_COST = 16 * 56 * 2300


def rows(con, number):
    return answer(con, number)[1]


@pytest.fixture(scope="session")
def post(clean):
    return clean[clean["post"]]


def by_period(con, number):
    return dict(rows(con, number))


def test_q01(con, clean):
    assert rows(con, 1) == [(len(clean),)]


def test_q02(con, post):
    net = (post["gmv"] - post["refund"]).groupby(post["true_city"]).sum().sort_values(ascending=False)
    result = rows(con, 2)
    assert [r[1] for r in result] == list(net.index)
    assert [float(r[2]) for r in result] == pytest.approx(list(net), abs=0.01)


def test_q03(con, post):
    assert rows(con, 3)[0][0] == pytest.approx(100 * post["night"].mean(), abs=0.006)


@pytest.mark.parametrize("night,period", [(True, "night"), (False, "day")])
def test_q04_q05_q06_q09(con, post, night, period):
    part = post[post["night"].eq(night)]
    assert by_period(con, 4)[period] == pytest.approx(part["gmv"].mean(), abs=0.006)
    assert by_period(con, 5)[period] == pytest.approx(100 * (part["delivered_minutes"] <= part["promised_minutes"]).mean(), abs=0.006)
    margin = (part["margin"].sum() - (STORE_COST if night else 0)) / len(part)
    assert by_period(con, 6)[period] == pytest.approx(margin, abs=0.006)
    assert by_period(con, 9)[period] == pytest.approx(100 * part["refund"].sum() / part["gmv"].sum(), abs=0.006)


def test_q07(con, post):
    night = post[post["night"]].groupby("true_city")["margin"]
    expected = (night.sum() - STORE_COST / 4) / night.count()
    result = dict(rows(con, 7))
    assert rows(con, 7)[0][0] == expected.idxmin()
    for city, value in expected.items():
        assert result[city] == pytest.approx(value, abs=0.006)


def test_q08(con, post):
    orders = post[post["night"]].groupby("customer_id").size()
    assert rows(con, 8)[0][0] == pytest.approx(100 * (orders >= 2).mean(), abs=0.006)


def test_q10_q11(con):
    raw = pd.read_csv(RAW / "orders.csv", usecols=["order_id", "source_system"])
    assert rows(con, 10)[0][0] == raw["order_id"].duplicated().sum()
    assert rows(con, 11)[0][0] == raw["source_system"].eq("legacy_pos").sum()


def test_q12(con, post):
    groups = pd.read_csv(RAW / "experiment_assignment.csv").set_index("customer_id")["experiment_group"]
    night = post[post["night"]]
    per_user = night["customer_id"].map(groups).value_counts() / groups.value_counts()
    free, control, lift = rows(con, 12)[0]
    assert free == pytest.approx(per_user["free_delivery"], abs=0.0001)
    assert control == pytest.approx(per_user["control"], abs=0.0001)
    assert lift == pytest.approx(100 * (per_user["free_delivery"] / per_user["control"] - 1), abs=0.006)
