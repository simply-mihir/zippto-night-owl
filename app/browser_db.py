"""Read the public aggregates with Pyodide's built-in SQLite engine."""
import gzip
import sqlite3
from pathlib import Path

import pandas as pd


class Connection:
    def __init__(self):
        path = Path(__file__).parent / "data" / "public.sqlite"
        if not path.exists():
            path.write_bytes(gzip.decompress(path.with_suffix(".bin").read_bytes()))
        self.db = sqlite3.connect(str(path))
        self.db.execute("PRAGMA query_only=ON")

    def cursor(self):
        return Cursor(self.db)


class Cursor:
    def __init__(self, db):
        self.db = db

    def execute(self, sql, values=()):
        self.result = self.db.execute(sql, values)
        return self

    def fetchall(self):
        return self.result.fetchall()

    def df(self):
        return pd.DataFrame(self.fetchall(), columns=[c[0] for c in self.result.description])
