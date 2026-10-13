# ALCS extract for the Data Mining project (weekly pickup demand per loading location)

Oracle SQL, read-only. Five extract queries in two files produce the CSVs the notebooks read from
`data/raw/` (gitignored). Row counts of the real DEV run are in `out/extract_run.md`.

## Files

| File | Output | Purpose |
|---|---|---|
| `08_pickup_demand.sql` 8a | `pickups_day.csv` | Vehicles picked up per loading location per day, with truck trips, distinct destinations, domestic share. |
| `08_pickup_demand.sql` 8b | `deliveries_day.csv` | Vehicles delivered per delivery location per day (backhaul side). |
| `08_pickup_demand.sql` 8c | `orderbook_day.csv` | Requested vehicles per loading location x planned pickup day x submit day x request type (order book known at any forecast origin). |
| `08_pickup_demand.sql` 8d | `locations.csv` | Location dimension: country, zip region, city, place type, population, rounded coordinates. |
| `08_pickup_demand.sql` 8e | console | Sizing check: vehicles per load country per year (not an extract). |
| `07_lane_history.sql` | `lane_month.csv` | Monthly vehicles per directed country-to-country lane, all order types. |
| `extract_08.py` | the four 08 CSVs + `lane_month.csv` | Runs 8a-8d and 07 with python-oracledb and writes the five CSVs with ISO dates. |
| `discover.py` | `out/discovery.md` | Dumps columns and foreign keys of the tables used, for validating column names. |
| `HANDOFF.md` | | Instructions for the VPN-side agent that ran the queries on DEV (rounds 1-3). |
| `archive/pricing-path/` | | Queries of the closed dealer-pricing idea. Not used. |

## Governance rules baked into the queries

- Aggregates only: counts per location per day, never individual vehicles, VINs, prices, addresses,
  or customer and carrier identities.
- Locations are public place attributes (country, zip region, city, OSM place type, population,
  coordinates rounded to 0.01 degree).
- Raw CSVs stay on the work machine and in `data/raw/`; the report carries aggregates only.

## Running

```
export ORACLE_USER=... ORACLE_PASSWORD=... ORACLE_CONNECT_STRING=host:port/service
pip install oracledb          # thin mode, no Oracle client
python3 sql/extract_08.py     # writes data/raw/*.csv
```

Note: the DEV run of 2026-10-06 produced only the four 08 files; `lane_month.csv` (1,865 rows on DEV, validated 2026-10-05) is written on the next run, planned against PROD in task 2.
