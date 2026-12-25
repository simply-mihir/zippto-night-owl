"""Stamp the browser asset set so returning visitors receive new code and data together."""
import csv
import hashlib
import json
import html
import sys
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def version(read):
    manifest = read("browser-files.json")
    digest = hashlib.sha256(manifest)
    for filename in ["app/data/quick.json", "app/data/drill.json", *json.loads(manifest)]:
        digest.update(hashlib.sha256(read(filename)).digest())
    return digest.hexdigest()[:16]


def bundle(read):
    """Fetch small UTF-8 modules and report inputs in one request."""
    files = {path: read(path).decode() for path in json.loads(read("browser-files.json"))
             if not path.endswith(".bin")}
    return json.dumps(files, ensure_ascii=False, indent=1) + "\n"


def preview():
    """Use the browser engine at release time. No second parser in JavaScript."""
    sys.path.insert(0, str(ROOT/"app"))
    import ask
    import browser_db
    import metrics
    db = browser_db.Connection()
    old = metrics.BROWSER
    try:
        metrics.BROWSER = True
        rows = []
        for question in [*ask.EXAMPLES[:2], "How many day orders did night buyers place?",
                         "Forecast night orders for the next 4 weeks"]:
            reply = ask.answer(db, question)
            if not reply.understood:
                raise ValueError(question)
            answer = html.escape(reply.text.split("\n")[0].replace("**",""))
            rows.append(f"<details><summary>{html.escape(question)}</summary><p>{answer}</p></details>")
        return "".join(rows)
    finally:
        metrics.BROWSER = old
        sys.path.pop(0)


if __name__ == "__main__":
    (ROOT / "browser-text.json").write_text(bundle(lambda name: (ROOT / name).read_bytes()))
    token = version(lambda name: (ROOT / name).read_bytes())
    index = ROOT / "index.html"
    page = re.sub(r"\?release=[a-f0-9]{16}", "?release="+token, index.read_text())
    cube = (ROOT / "app/data/quick.json").read_text().strip().replace("<", r"\u003c")
    page = re.sub(r"const quickData=.*?; // embedded cube", lambda _: "const quickData="+cube+"; // embedded cube", page)
    with (ROOT / "report/tables/experiment_primary.csv").open() as file:
        effects = {row["metric"]: row for row in csv.DictReader(file)}
    lift = float(effects["Night orders per user"]["lift"])
    change = float(effects["Night margin per user, before store cost (Rs)"]["diff"])
    headline = (f"Free delivery changed night orders per user by {lift:+.2%} and night contribution "
                f"by ₹{change:+.2f} per user. Restore the ₹25 fee and test fewer stores.")
    page = re.sub(r'<div id="examples">.*?</div>', '<div id="examples">'+preview()+'</div>', page)
    index.write_text(re.sub(r'<p id="headline">.*?</p>', '<p id="headline">'+headline+'</p>', page))
    print(token)
