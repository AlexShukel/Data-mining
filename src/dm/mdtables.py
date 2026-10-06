"""Read the markdown tables that the DEV sizing run left in sql/out/ into DataFrames."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd


def read_md_tables(path: str | Path) -> dict[str, pd.DataFrame]:
    """Return {heading: table}. A table is keyed by the nearest heading above it;
    a second table under the same heading gets a ' (2)' suffix."""
    heading, rows, out = "root", [], {}

    def flush():
        nonlocal rows
        if len(rows) >= 2:
            header = rows[0]
            body = [r for r in rows[1:] if not all(re.fullmatch(r":?-+:?", c.strip()) for c in r)]
            df = pd.DataFrame(body, columns=header)
            for c in df.columns:
                cleaned = df[c].str.replace("\u202f", "", regex=False).str.replace(",", "", regex=False)
                try:
                    df[c] = pd.to_numeric(cleaned)
                except (ValueError, TypeError):
                    pass
            key = heading
            n = 2
            while key in out:
                key, n = f"{heading} ({n})", n + 1
            out[key] = df
        rows = []

    for line in Path(path).read_text().splitlines():
        if line.startswith("#"):
            flush()
            heading = line.lstrip("#").strip()
        elif line.strip().startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        else:
            flush()
    flush()
    return out
