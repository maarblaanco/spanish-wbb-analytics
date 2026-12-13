"""Extract: read raw FEB ranking CSVs (one or many files) into one DataFrame.

Everything is read as text on purpose. Parsing numbers is the job of
``etl.transform`` so that the raw values are never silently altered.
"""
from pathlib import Path

import pandas as pd


class ETLError(Exception):
    """Raised when the input cannot be processed reliably."""


def read_raw_csvs(path) -> pd.DataFrame:
    path = Path(path)
    files = [path] if path.is_file() else sorted(path.rglob("*.csv"))
    if not files:
        raise ETLError(f"No CSV files found in {path}. See README: 'Getting the data'.")

    frames = []
    for f in files:
        df = pd.read_csv(f, dtype=str, keep_default_na=False, sep=None,
                         engine="python", encoding="utf-8-sig")
        df["source_file"] = f.name
        # A file without a 'category' column is assumed to be named after its category.
        if "category" not in {c.strip().lower() for c in df.columns}:
            df["category"] = f.stem
        frames.append(df)
    return pd.concat(frames, ignore_index=True)
