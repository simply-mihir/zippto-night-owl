"""Stamp the browser asset set so returning visitors receive new code and data together."""
import csv
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def version(read):
    manifest = read("browser-files.json")
    digest = hashlib.sha256(manifest)
    for filename in ["app/data/quick.json", *json.loads(manifest)]:
        digest.update(hashlib.sha256(read(filename)).digest())
    return digest.hexdigest()[:16]


def bundle(read):
    """Fetch small UTF-8 modules and report inputs in one request."""
    files = {path: read(path).decode() for path in json.loads(read("browser-files.json"))
             if not path.endswith(".bin")}
    return json.dumps(files, ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    (ROOT / "browser-text.json").write_text(bundle(lambda name: (ROOT / name).read_bytes()))
    token = version(lambda name: (ROOT / name).read_bytes())
    index = ROOT / "index.html"
    page = re.sub(r"\?release=[a-f0-9]{16}", "?release="+token, index.read_text())
    with (ROOT / "report/tables/experiment_primary.csv").open() as file:
        effects = {row["metric"]: row for row in csv.DictReader(file)}
    lift = float(effects["Night orders per user"]["lift"])
    change = float(effects["Night margin per user, before store cost (Rs)"]["diff"])
    headline = (f"Free delivery changed night orders per user by {lift:+.2%} and night contribution "
                f"by ₹{change:+.2f} per user. Restore the ₹25 fee and test fewer stores.")
    index.write_text(re.sub(r'<p id="headline">.*?</p>', '<p id="headline">'+headline+'</p>', page))
    print(token)
