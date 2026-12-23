"""Pack the same four public tables for browser Streamlit without order-level data."""
import gzip
import sqlite3
import tempfile
from pathlib import Path

import pandas as pd


def pack(data):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "public.sqlite"
        db = sqlite3.connect(path)
        try:
            for name in ("orders", "store_nights", "buyers", "history"):
                frame = pd.read_parquet(data / f"{name}.parquet")
                if name == "history":
                    frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
                frame.to_sql(name, db, index=False)
            db.execute("CREATE INDEX lookup ON buyers(city,experiment_group,store_id,first_week,last_week,mask)")
            db.commit()
        finally:
            db.close()
        (data / "public.bin").write_bytes(gzip.compress(path.read_bytes(), mtime=0))


if __name__ == "__main__":
    pack(Path(__file__).resolve().parents[2] / "app" / "data")
