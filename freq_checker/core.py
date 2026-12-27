"""Count exact duplicates in a DataFrame or a stream of DataFrames."""
import sqlite3
from collections.abc import Iterable
from contextlib import closing

import pandas as pd


def _counts(df, columns, ignore_case, trim):
    missing = [col for col in columns if col not in df.columns]
    if missing:
        raise ValueError(
            f"Column(s) '{', '.join(missing)}' not found. Available: {list(df.columns)}"
        )

    subset = df[columns].astype(str)
    for col in columns:
        if trim:
            subset[col] = subset[col].str.strip()
        if ignore_case:
            subset[col] = subset[col].str.lower()

    return subset.groupby(columns).size().reset_index(name="count")


def _merge_counts(chunks, columns):
    """Spill distinct keys to a temporary database, including per-chunk singletons."""
    # Use generated identifiers only. CSV headers and data may contain arbitrary text.
    keys = ", ".join(f"k{i}" for i in range(len(columns)))
    placeholders = ", ".join("?" for _ in range(len(columns) + 1))
    # An empty filename gives SQLite a private temporary database deleted on close.
    with closing(sqlite3.connect("")) as db:
        db.execute(f"CREATE TABLE counts ({keys}, n INTEGER, PRIMARY KEY ({keys})) WITHOUT ROWID")
        for counts in chunks:
            db.executemany(
                f"INSERT INTO counts VALUES ({placeholders}) "
                "ON CONFLICT DO UPDATE SET n = n + excluded.n",
                counts.itertuples(index=False, name=None),
            )

        # Number groups before filtering to preserve the original DataFrame index.
        result = pd.read_sql_query(
            f"SELECT * FROM (SELECT ROW_NUMBER() OVER (ORDER BY {keys}) - 1 AS idx, "
            "* FROM counts) WHERE n > 1 ORDER BY idx",
            db,
            index_col="idx",
        )
    if result.empty:
        # SQL has no values from which to infer an empty result's dtypes.
        return _counts(pd.DataFrame(columns=columns), columns, False, False)
    result.index.name = None
    result.columns = [*columns, "count"]
    return result


def find_duplicates(
    df: pd.DataFrame | Iterable[pd.DataFrame],
    columns: str | list[str],
    ignore_case: bool = False,
    trim: bool = False,
) -> pd.DataFrame:
    """Find values that appear more than once across the entire input."""
    if isinstance(columns, str):
        columns = [columns]

    if isinstance(df, pd.DataFrame):
        counts = _counts(df, columns, ignore_case, trim)
        duplicates = counts[counts["count"] > 1]
    else:
        chunks = (_counts(chunk, columns, ignore_case, trim) for chunk in df)
        duplicates = _merge_counts(chunks, columns)
    return duplicates.sort_values("count", ascending=False)
