"""Compare a fresh challenge rebuild to the published revision, ignoring format metadata."""
import io
import json
from pathlib import Path
import re
import subprocess

import pandas as pd
import pypdfium2


def pdf_pages(data):
    with pypdfium2.PdfDocument(data) as pdf:
        return [re.sub(r"\s+", " ", page.get_textpage().get_text_range()).strip() for page in pdf]


def compare(path, before, after):
    if before == after:
        return
    if path.suffix == ".pdf":
        old, new = pdf_pages(before), pdf_pages(after)
        assert old == new, f"Changed PDF pages: {[i for i,(a,b) in enumerate(zip(old,new),1) if a != b]} ({len(old)} vs {len(new)} pages)"
    elif path.name=="buyer_counts.bin":
        import gzip
        assert gzip.decompress(before)==gzip.decompress(after), "Repeat lookup changed"
    elif path.suffix in {".parquet",".bin",".csv"}:
        def frame(raw):
            stream = io.BytesIO(raw)
            if path.suffix == ".parquet":
                return pd.read_parquet(stream)
            return pd.read_csv(stream, compression="gzip" if path.suffix == ".bin" else None)
        pd.testing.assert_frame_equal(frame(before), frame(after), check_exact=False, rtol=1e-7, atol=1e-7)
    elif path.suffix == ".json":
        assert json.loads(before) == json.loads(after), "JSON values changed"
    else:
        import difflib
        delta = difflib.unified_diff(before.decode().splitlines(), after.decode().splitlines(), n=0)
        raise AssertionError("\n".join(delta)[:800])


def main():
    tracked = subprocess.check_output(["git","ls-tree","-r","--name-only","HEAD","report","app/data"], text=True)
    expected = {Path(p) for p in tracked.splitlines() if not p.startswith("report/images/")}
    actual = {p for root in ("report","app/data") for p in Path(root).rglob("*")
              if p.is_file() and p.suffix in {".md",".csv",".parquet",".bin",".json",".pdf"}}
    assert actual == expected, actual ^ expected
    failures = []
    for path in sorted(expected):
        try:
            compare(path, subprocess.check_output(["git","show",f"HEAD:{path}"]), path.read_bytes())
        except AssertionError as error:
            failures.append(f"{path}: {str(error)[:800]}")
    if failures:
        raise AssertionError("\n".join(failures))
    print(f"Verified {len(expected)} published artifacts against the rebuild.")


if __name__ == "__main__":
    main()
