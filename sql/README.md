# ALCS extract for the Data Mining project (weekly pickup demand per loading location)

Oracle SQL, read-only. Five extract queries in two files produce the CSVs the notebooks read from
`data/raw/` (gitignored). Run log (date, database, row counts) in `out/extract_run.md`; the reading of the data is in
`notebooks/00_initial_reading.ipynb`.

## Files

| File | Output | Purpose |
|---|---|---|
| `08_pickup_demand.sql` 8a | `pickups_day.csv` | Vehicles picked up per loading location per day, with truck trips, distinct destinations, domestic share. |
| `08_pickup_demand.sql` 8b | `deliveries_day.csv` | Vehicles delivered per delivery location per day (backhaul side). |
| `08_pickup_demand.sql` 8c | `orderbook_day.csv` | Requested vehicles per loading location x planned pickup day x submit day x request type (order book known at any forecast origin). |
| `08_pickup_demand.sql` 8d | `locations.csv` | Location dimension: country, zip region, city, place type, population, rounded coordinates. |
| `07_lane_history.sql` | `lane_month.csv` | Monthly vehicles per directed country-to-country lane, all order types. |
| `extract_08.py` | the four 08 CSVs + `lane_month.csv` | Runs 8a-8d and 07 with python-oracledb and writes the five CSVs with ISO dates. |
| `archive/pricing-path/` | | Queries of the closed dealer-pricing idea. Not used. |

## Governance rules baked into the queries

- Aggregates only: counts per location per day, never individual vehicles, VINs, prices, addresses,
  or customer and carrier identities.
- Locations are public place attributes (country, zip region, city, OSM place type, population,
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

Runs so far (all on DEV) are logged in `out/extract_run.md`; the latest, 2026-10-13, produced all five files. The final run against PROD is planned in task 2.
