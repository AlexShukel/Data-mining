# ALCS extract for the Data Mining project (weekly pickup demand per loading location)

Oracle SQL, read-only. Four extract queries in one file produce the CSVs the notebooks read from
`data/raw/` (gitignored). Run log (date, database, row counts) in `out/extract_run.md`; the reading of the data is in
`notebooks/00_initial_reading.ipynb`.

## Files

| File | Output | Purpose |
|---|---|---|
| `08_pickup_demand.sql` 8a | `pickups_day.csv` | Vehicles picked up per loading location per day, with truck trips, distinct destinations, domestic share. |
| `08_pickup_demand.sql` 8b | `deliveries_day.csv` | Vehicles delivered per delivery location per day (backhaul side). |
| `08_pickup_demand.sql` 8c | `orderbook_day.csv` | Requested vehicles per loading location x planned pickup day x submit day x request type (order book known at any forecast origin). |
| `08_pickup_demand.sql` 8d | `locations.csv` | Location dimension: country, zip region, city, rounded coordinates, time zone. |
| `extract_08.py` | the four CSVs | Runs 8a-8d with python-oracledb and writes the four CSVs with ISO dates. |
| `archive/pricing-path/` | | Queries of the closed dealer-pricing idea. Not used. |

## Governance rules baked into the queries

- Aggregates only: counts per location per day, never individual vehicles, VINs, prices, addresses,
  or customer and carrier identities.
- Locations are public place attributes (country, zip region, city,
  coordinates rounded to 0.01 degree).
- Raw CSVs stay on the work machine and in `data/raw/`; the report carries aggregates only.

## Notes on the queries

- Load day = actual load date, or the planned date for delivered vehicles without one (`vehicles_plan_fallback`
  counts those). Cancelled vehicles (`VTRS_STATUS = 'CAN'`) are excluded.
- On requests, `TRQ_STATUS = 'CAN'` means closed (filled or expired), not cancelled, so 8c does not filter on it.
- `vehicles_ordered` in 8c is known only after the fact: never use it as a feature at the forecast origin.

## Running

```
cp .env.example .env          # fill in ORACLE_* (or export them in the shell)
pip install oracledb python-dotenv   # thin mode, no Oracle client
python3 sql/extract_08.py     # writes data/raw/*.csv
```

Runs are logged in `out/extract_run.md`. The development runs (2026-10-06, 2026-10-13) used `extract_08.py`; the production run of 2026-11-27, which notebooks 02 to 04 and the task 3 report use, ran the same four statements by hand in a SQL client (see the log).
