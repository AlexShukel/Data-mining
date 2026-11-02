#!/usr/bin/env python3
"""Dump the ALCS DEV schema needed for the extract to sql/out/discovery.md.

Read-only. Connection via env vars (never commit them):
    ORACLE_USER, ORACLE_PASSWORD, ORACLE_CONNECT_STRING  (host:port/service)

    pip install oracledb          # thin mode, no Oracle client needed
    python3 sql/discover.py
"""
import os
import sys
from pathlib import Path

import oracledb

try:  # optional: read ORACLE_* from .env in the repo root
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).parents[1] / ".env")
except ImportError:
    pass

TABLES = [
    "ALS_ORDERS", "ALS_REQUESTS", "ALS_CARGOS", "ALS_CARGO_VEHICLES", "ALS_VEHICLES",
    "ALS_OFFERS", "ALS_OFFER_PRICES", "ALS_OFFER_PRICE_PER_MODEL", "ALS_PRICES_PER_MODEL",
    "ALS_VIN_TRANSPORTATIONS", "ALS_TRANSPORTATIONS", "ALS_TRANSPORTATION_EXPENSES",
    "ALS_LOCATIONS", "ALS_SIMPLE_ROUTES", "ALS_ROUTE_COUNTRIES", "ALS_ROUTE_SEGMENTS", "ALS_ROUTE_LEGS",
    "ALS_CAR_MODELS", "ALS_CAR_SIZE_GROUPS", "ALS_CAR_MAKES",
    "ALS_FUEL_PRICES", "ALS_TOLL_PRICE_LISTS", "ALS_LCM_TPL", "ALS_COMPANIES", "ALS_COMPANY_STATS_MV",
]
CODE_COLUMNS = [  # (table, column) whose distinct values we want
    ("ALS_REQUESTS", "TRQ_STATUS"), ("ALS_OFFERS", "OFR_STATUS"), ("ALS_ORDERS", "ORD_TYPE"),
    ("ALS_ORDERS", "ORD_STATUS"), ("ALS_REQUESTS", "TRQ_PRICE_TYPE"),
]
OUT = Path(__file__).parent / "out" / "discovery.md"


def md_table(cur, title, rows=None):
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall() if rows is None else rows
    out = [f"\n### {title}\n", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join("" if v is None else str(v).replace("|", "\\|") for v in r) + " |")
    out.append(f"\n{len(rows)} rows")
    return "\n".join(out)


def main():
    user, pwd, dsn = (os.environ.get(k) for k in ("ORACLE_USER", "ORACLE_PASSWORD", "ORACLE_CONNECT_STRING"))
    if not all((user, pwd, dsn)):
        sys.exit("set ORACLE_USER / ORACLE_PASSWORD / ORACLE_CONNECT_STRING")
    conn = oracledb.connect(user=user, password=pwd, dsn=dsn)
    cur = conn.cursor()
    parts = ["# ALCS DEV schema discovery\n", f"service: `{dsn.split('/')[-1]}`"]

    cur.execute("SELECT owner, table_name FROM all_tables WHERE table_name = 'ALS_REQUESTS'")
    owners = cur.fetchall()
    parts.append(f"\nowners of ALS_REQUESTS: {owners}")
    owner = owners[0][0] if owners else user.upper()

    binds = {f"t{i}": t for i, t in enumerate(TABLES)}
    in_list = ", ".join(f":{k}" for k in binds)

    cur.execute(f"""
        SELECT table_name FROM all_tables WHERE owner = :owner AND table_name IN ({in_list})
        UNION SELECT view_name FROM all_views WHERE owner = :owner AND view_name IN ({in_list})
        UNION SELECT mview_name FROM all_mviews WHERE owner = :owner AND mview_name IN ({in_list})
        ORDER BY 1""", owner=owner, **binds)
    present = {r[0] for r in cur.fetchall()}
    parts.append("\n## Tables present / missing\n")
    parts.append("\n".join(f"- {'OK ' if t in present else 'MISSING'} {t}" for t in TABLES))

    cur.execute(f"""
        SELECT table_name, column_id, column_name, data_type, data_length, data_precision, data_scale, nullable
          FROM all_tab_columns WHERE owner = :owner AND table_name IN ({in_list})
         ORDER BY table_name, column_id""", owner=owner, **binds)
    parts.append("\n## Columns")
    rows = cur.fetchall()
    cols_desc = cur.description
    by_table = {}
    for r in rows:
        by_table.setdefault(r[0], []).append(r[1:])
    for t, trows in by_table.items():
        class _C:  # reuse md_table with a fake cursor
            description = cols_desc[1:]
            @staticmethod
            def fetchall(): return trows
        parts.append(md_table(_C, t))

    cur.execute("""
        SELECT c.table_name, c.constraint_name, cc.column_name, r.table_name AS ref_table, rc.column_name AS ref_column
          FROM all_constraints c
          JOIN all_cons_columns cc ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
          JOIN all_constraints r  ON r.owner = c.r_owner AND r.constraint_name = c.r_constraint_name
          JOIN all_cons_columns rc ON rc.owner = r.owner AND rc.constraint_name = r.constraint_name AND rc.position = cc.position
         WHERE c.owner = :owner AND c.constraint_type = 'R' AND c.table_name LIKE 'ALS_%'
         ORDER BY c.table_name, c.constraint_name, cc.position""", owner=owner)
    parts.append("\n## Foreign keys (all ALS_ tables)")
    parts.append(md_table(cur, "FK"))

    parts.append("\n## Code values")
    for t, c in CODE_COLUMNS:
        if t not in present:
            continue
        try:
            cur.execute(f"SELECT {c} AS val, COUNT(*) AS n FROM {owner}.{t} GROUP BY {c} ORDER BY 2 DESC")
            parts.append(md_table(cur, f"{t}.{c}"))
        except oracledb.Error as e:
            parts.append(f"\n### {t}.{c}\n\nerror: {e}")

    parts.append("\n## Row counts (DEV, indicative only)")
    for t in sorted(present):
        try:
            cur.execute(f"SELECT COUNT(*) FROM {owner}.{t}")
            parts.append(f"- {t}: {cur.fetchone()[0]}")
        except oracledb.Error as e:
            parts.append(f"- {t}: error {e}")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(parts) + "\n")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
