# Handoff: validate the ALCS extract SQL against the DEV database

You are a Claude Code agent on a machine connected to the Fracht office VPN. The agent that wrote
these files could not reach the database. Your job is to make the SQL in this folder run, without
pulling any business data into git.

## Context (30 seconds)

Master's course project (Data Mining, VU MIF): predict the carrier clearing price for dealer
vehicle-transport requests and compare it with the production pricing formula
`als_ord_dlr.estimate_price_full`. The SQL extracts labels (carrier bids), the formula's persisted
estimates, request features and reference tables. `README.md` lists the files and the governance
rules. Column names that were not confirmed from source code are marked `-- ?` and are guesses
following the ALCS prefix convention (`TRQ_` requests, `OFR_` offers, `OFP_` offer prices,
`PPM_` prices per model, `ORD_` orders, `CRG_` cargos, `LOC_` locations, `CM_` car models).

## Connection

Credentials are given to you by the user, not stored here. Export them before running anything:

```
export ORACLE_USER=... ORACLE_PASSWORD=... ORACLE_CONNECT_STRING=host:port/service
pip install oracledb        # thin mode, no Oracle client
```

This is the DEV database. Treat it as read-only: SELECT only, no DDL, no DML, no commits.

## Steps

1. `python3 sql/discover.py` writes `sql/out/discovery.md` (tables present, columns, foreign keys,
   status codes, row counts). Commit that file; it is schema metadata, not business data.
2. Using the discovery output, fix every `-- ?` column and join in `01`..`07`. Remove the `-- ?`
   marker once a column is confirmed. If a guessed column has no equivalent, drop it and note it in
   `sql/out/notes.md`. If a table is missing, find the replacement (look at the FK list and at
   `all_tab_columns` for similar names) and note the mapping.
3. Validate each query by running it with `FETCH FIRST 5 ROWS ONLY` appended (or wrap it:
   `SELECT * FROM (<query>) WHERE ROWNUM <= 5`). The SQL*Plus substitution `&salt` must be
   replaced by a literal for the test, for example `'devtest'`. Do not write the sample rows
   anywhere; only record "runs" / "error + fix" in `sql/out/notes.md`.
4. Run `01_volume_gate.sql` fully and save its result tables to `sql/out/volume_gate_dev.md`. These
   are counts per year, fine to commit. DEV volumes are not PROD volumes; say so in the file.
5. Record anything surprising in `sql/out/notes.md`: tables that do not exist, different status
   codes than `CR.APR` / `CR.NEG` / `CR.RJC` / `CAN`, the real link between a request and its
   cargo or order, whether `ALS_PRICES_PER_MODEL` really holds the formula output per request,
   whether offers have per-model prices, and which column says the price was shown to carriers.
6. Commit the corrected SQL plus `sql/out/*.md` to this branch and push. Do not push to `main`.
   Never commit CSVs, sample rows, company names, VINs or credentials.

## Round 2 (added 2026-10-05 evening)

The pricing project was declined by the business. New candidate: forecast pickups per location per day/week.
`08_pickup_demand.sql` is written on confirmed columns but not yet run. Validate 8a-8d with `ROWNUM <= 5`, then run 8e in
full and save it to `sql/out/demand_sizing_dev.md` together with: total rows 8a-8c would produce, the number of
load locations with >= 100 vehicles since 2020, and vehicles per ISO week for the top 10 load locations in 2025
(a 10 x 52 table of counts is fine to commit). Commit and push to this branch.

## Done when

- `sql/out/discovery.md`, `sql/out/notes.md`, `sql/out/volume_gate_dev.md` exist and are committed.
- Every file `01`..`07` runs on DEV with the five-row limit, or `notes.md` says exactly why not.
- No `-- ?` markers remain except where the note explains the open question.
