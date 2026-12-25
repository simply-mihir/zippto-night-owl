"""Pack the public aggregates for browser Streamlit."""
from pathlib import Path
import gzip
import pandas as pd


def pack(data):
    for name in ("orders", "store_nights", "buyers", "history", "outcomes", "amounts", "audiences"):
        frame = pd.read_parquet(data / f"{name}.parquet")
        contents = frame.to_csv(index=False, date_format="%Y-%m-%d").encode()
        (data / f"{name}.csv.bin").write_bytes(gzip.compress(contents, mtime=0))


if __name__ == "__main__":
    pack(Path(__file__).resolve().parents[2] / "app" / "data")
