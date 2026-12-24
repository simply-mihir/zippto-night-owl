"""Stamp the browser asset set so returning visitors receive new code and data together."""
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


if __name__ == "__main__":
    token = version(lambda name: (ROOT / name).read_bytes())
    index = ROOT / "index.html"
    index.write_text(re.sub(r"\?release=[a-f0-9]{16}", "?release="+token, index.read_text()))
    print(token)
