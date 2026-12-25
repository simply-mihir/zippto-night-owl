"""Expected values from an independent SQL reconstruction on the challenge CSVs."""
import pytest

import ask
import browser_db
import metrics as m


@pytest.fixture(scope="module", params=[False,True], ids=["native","browser"])
def engine(request):
    if request.param:
        yield True,browser_db.Connection()
    else:
        with m.connect() as db:
            yield False,db


@pytest.fixture
def db(engine,monkeypatch):
    web,connection = engine
    monkeypatch.setattr(m,"BROWSER",web)
    return connection


@pytest.mark.parametrize("question,expected",[
    ('What fraction of all discounted and refunded orders came from Hyderabad?', '190 / 1,042'),
    ('What percentage of orders that were late or refunded came from Gurugram?', '10,480 / 58,040'),
    ('Of all day orders in Bengaluru, what share had a discount but no refund?', '8,411 / 48,679'),
    ('What percentage of all waived orders were in Gurugram?', '2,854 / 15,754'),
    ('How many orders had a non-zero delivery fee in Mumbai in week 14?', '6,125'),
    ('How many control night deliveries in Hyderabad were neither late nor discounted?', '1,582'),
    ('How many day orders were late and had a partial refund in Bengaluru?', '469'),
    ('What share of all night orders with a discount were also late in week 14?', '123 / 5,317'),
    ('What percentage of refunded orders were also late?', '1,661 / 5,677'),
    ('What fraction of night orders in week 16 had a delivery fee of 25 rupees?', '1,761 / 3,538'),
    ('How many late deliveries in Mumbai were not refunded?', '15,927'),
    ('How many orders in week 10 had a discount or a full refund?', '3,936'),
    ('How many day orders arrived early but had no refund?', '77,893'),
    ('What share of all late night orders in Bengaluru were partially refunded?', '78 / 1,988'),
    ('How many orders in Hyderabad had both a refund and a discount in week 11?', '19'),
    ('How many night orders in Mumbai arrived early or exactly on promise?', '7,244'),
    ('How many late night orders were placed in week 13 by the free delivery group?', '346'),
    ('What was the net GMV of partially refunded orders during week 14?', '157,281.29'),
    ('How many people had a late delivery during the day in Mumbai?', '7,506'),
    ('What percentage of all early day orders came from the control group in Hyderabad?', '7,319 / 80,313'),
    ('How many orders had free delivery in week 11?', '2,012'),
    ('What share of all late and discounted orders came from Mumbai?', '2,896 / 9,603'),
    ('How many night orders were delivered more than 15 minutes after they were placed in week 16?', '710'),
    ('What fraction of all early deliveries came from Mumbai during week 10?', '3,912 / 101,340'),
    ('What share of all night orders arrived late or were refunded?', '6,880 / 29,343'),
    ('How many day orders came from people who never bought at night?', '113,541'),
    ('How many customers had at least one late night order in Bengaluru?', '1,485'),
])
def test_joint_queries(db,question,expected):
    reply=ask.answer(db,question)
    assert reply.understood and expected in reply.text.splitlines()[0]


def test_metric_refinement(db):
    original="What was the total GMV for night orders in Mumbai?"
    refined=ask.follow_up("and net GMV?",original,ask.answer(db,original))
    assert "4,124,152.04" in ask.answer(db,refined).text


def test_decomposition(db):
    reply=ask.answer(db,"What share of night orders were late or refunded by city?")
    assert reply.table.Orders.sum()==6880
    assert reply.table.Denominator.sum()==29343
    assert len(reply.table)==4


@pytest.mark.parametrize("question",[
    "What percent of orders were late or discounted but not refunded?",
    "How many night orders were late or refunded in Chennai?",
    "How many orders were late and refunded between 2 AM and 3 AM?",
    "How many orders were late and refunded during the morning?",
    "How many orders had a delivery fee of 20?",
    "What is the GMV of fully refunded orders in Mumbai?"
])
def test_unsupported_qualifications(db,question):
    assert not ask.answer(db,question).understood


def test_browser_csv_and_navigation():
    # Keep the simulated browser module and Streamlit resource caches isolated.
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable,"-c",r"""
import base64, io, re, sys
from pathlib import Path
sys.path.insert(0,"app")
import pandas as pd
from streamlit.testing.v1 import AppTest
import browser_db, metrics
metrics.BROWSER = True
metrics.browser_db = browser_db
at = AppTest.from_file(str(Path('app/streamlit_app.py').resolve()),default_timeout=90).run()
assert not at.exception, at.exception
html = " ".join(block.proto.body for block in at.get("html"))
encoded = re.search('data-weekly-csv="([^"]+)"',html)[1]
table = pd.read_csv(io.BytesIO(base64.b64decode(encoded)))
assert list(sorted(table.Week))==list(range(9,17))
assert table.Orders.sum()==29343
for name in ["Margin","Decision","Experiment","Daytime","Forecast","Ask the data","Audit","12 answers"]:
    at.radio[0].set_value(name).run()
    assert not at.exception, at.exception
"""],cwd=root,check=True,timeout=180)
