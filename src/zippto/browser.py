"""Pack the public aggregates for browser Streamlit."""
from pathlib import Path
import gzip
import json
import numpy as np
import pandas as pd


def pack_buyers(frame):
    """Index repeat counts once at build time instead of parsing 265k browser rows."""
    columns = ["city","experiment_group","store_id"]
    keys = sorted(set(frame[columns].itertuples(index=False,name=None)))
    index = pd.MultiIndex.from_tuples(keys).get_indexer(pd.MultiIndex.from_frame(frame[columns]))
    values = frame[["customers","repeat_customers"]].to_numpy()
    if values.min()<0 or values.max()>65535 or frame.duplicated(columns+["mask","first_week","last_week"]).any():
        raise ValueError("Buyer counts require unique rows and unsigned 16-bit values")
    cube = np.zeros((17,17,32,len(keys),2),dtype="<u2")
    cube[frame.first_week,frame.last_week,frame["mask"],index]=values
    return gzip.compress(json.dumps(keys).encode()+b"\n"+cube.tobytes(),mtime=0)


def pack(data):
    for name in ("orders", "store_nights", "buyers", "history", "outcomes", "amounts", "audiences"):
        frame = pd.read_parquet(data / f"{name}.parquet")
        if name=="buyers":
            (data/"buyer_counts.bin").write_bytes(pack_buyers(frame))
        contents = frame.to_csv(index=False, date_format="%Y-%m-%d").encode()
        (data / f"{name}.csv.bin").write_bytes(gzip.compress(contents, mtime=0))


if __name__ == "__main__":
    pack(Path(__file__).resolve().parents[2] / "app" / "data")
