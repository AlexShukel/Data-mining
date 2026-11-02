#!/usr/bin/env python3
"""Run 8a-8d from sql/08_pickup_demand.sql and 07_lane_history.sql; write the five CSVs into data/raw/.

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

try:  # optional: read ORACLE_* from .env in the repo root
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parents[1] / ".env")
except ImportError:
    pass

SQL = Path(__file__).parent / "08_pickup_demand.sql"
LANE_SQL = Path(__file__).parent / "07_lane_history.sql"
FILES = {"8a": "pickups_day.csv", "8b": "deliveries_day.csv", "8c": "orderbook_day.csv", "8d": "locations.csv",
         "07": "lane_month.csv"}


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
    out["07"] = single_statement(LANE_SQL)
    return out


def single_statement(path: Path) -> str:
    """A file holding one statement: drop comment lines and the trailing ';'."""
    lines = [l.split("--")[0].rstrip() for l in path.read_text().splitlines() if not l.lstrip().startswith("--")]
    return "\n".join(l for l in lines if l.strip()).rstrip().rstrip(";")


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
