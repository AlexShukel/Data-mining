#!/usr/bin/env python3
"""Run 8a-8d from sql/08_pickup_demand.sql and write the CSVs the notebooks expect into data/raw/.

Read-only. Connection via env vars (never commit them):
    ORACLE_USER, ORACLE_PASSWORD, ORACLE_CONNECT_STRING  (host:port/service)

    python3 sql/extract_08.py [out_dir]      # default data/raw
Prints the row count per file. Dates are written as YYYY-MM-DD.
"""
import csv
import datetime as dt
import os
import re
import sys
from pathlib import Path

import oracledb

SQL = Path(__file__).parent / "08_pickup_demand.sql"
FILES = {"8a": "pickups_day.csv", "8b": "deliveries_day.csv", "8c": "orderbook_day.csv", "8d": "locations.csv"}


def queries() -> dict[str, str]:
    """Split the script into its statements, keyed by the '-- 8x.' header comment above each one.
    Comment lines are dropped before splitting on ';' because some comments contain one."""
    out, key = {}, None
    lines = []
    for line in SQL.read_text().splitlines():
        m = re.match(r"-- (8[a-z])\.", line)
        if m:
            key, lines = m.group(1), []
        elif key and line.strip() and not line.lstrip().startswith("--"):
            lines.append(line)
            if line.rstrip().endswith(";"):
                out[key] = "\n".join(lines).rstrip().rstrip(";")
                key = None
    return out


def cell(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    return "" if v is None else v


def main():
    user, pwd, dsn = (os.environ.get(k) for k in ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_CONNECT_STRING"))
    if not all((user, pwd, dsn)):
        sys.exit("set ORACLE_USER / ORACLE_PASSWORD / ORACLE_CONNECT_STRING")
    out_dir = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parents[1] / "data" / "raw")
    out_dir.mkdir(parents=True, exist_ok=True)
    qs = queries()
    with oracledb.connect(user=user, password=pwd, dsn=dsn) as conn:
        cur = conn.cursor()
        cur.arraysize = 10_000
        for key, name in FILES.items():
            cur.execute(qs[key])
            n = 0
            with open(out_dir / name, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow([d[0].lower() for d in cur.description])
                for rows in iter(cur.fetchmany, []):
                    w.writerows([cell(v) for v in r] for r in rows)
                    n += len(rows)
            print(f"{key}\t{name}\t{n}")


if __name__ == "__main__":
    main()
