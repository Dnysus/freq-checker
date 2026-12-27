"""Read CSV or Excel inputs and save duplicate results."""
import os
from collections.abc import Iterator

import pandas as pd


def load_data(
    path: str,
    chunksize: int | None = None,
    *,
    columns: list[str] | None = None,
) -> pd.DataFrame | Iterator[pd.DataFrame]:
    """Read a table, optionally streaming CSV rows.

    CSV chunks use text keys to avoid type inference changing across chunks.
    Pass the same columns in both modes to compare text keys with a full read.
    A plain load_data(path) keeps pandas' usual type inference.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    ext = os.path.splitext(path)[1].lower()
    if chunksize is not None:
        if chunksize <= 0:
            raise ValueError("Chunk size must be positive.")
        if ext != ".csv":
            raise ValueError("Chunked reading requires CSV input.")

    if ext == ".csv":
        # Inferring each chunk separately could turn an ID like 001 into 1.
        dtype = str if columns is not None or chunksize is not None else None
        return pd.read_csv(path, chunksize=chunksize, usecols=columns, dtype=dtype)
    if ext in [".xls", ".xlsx"]:
        return pd.read_excel(path)
    raise ValueError(f"Unsupported file extension: {ext}")


def save_data(df: pd.DataFrame, path: str):
    """Save DataFrame to CSV or Excel."""
    ext = os.path.splitext(path)[1].lower()

    if ext == '.csv':
        df.to_csv(path, index=False)
    elif ext in ['.xls', '.xlsx']:
        df.to_excel(path, index=False)
    else:
        # Fallback to CSV if unknown
        new_path = path + '.csv'
        df.to_csv(new_path, index=False)
        print(f"Warning: Unknown extension '{ext}'. Saved as CSV to {new_path}")
