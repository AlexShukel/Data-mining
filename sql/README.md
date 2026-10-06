# ALCS extract for the Data Mining project (dealer price vs. carrier bids)

Oracle SQL. Run in order; each numbered file produces one CSV in `data/raw/`.
Nothing under `data/` is committed (gitignored).

## Order

| File | Output | Purpose |
|---|---|---|
| `00_discovery.sql` | console | Dump columns + FKs of every table used below. Run first, fix the column names marked `-- ?` in the other files. |
| `01_volume_gate.sql` | console | Phase 0 volume gate: dealer requests, bids, approved bids by year. Decides whether the project is worth doing. |
| `02_requests.sql` | `requests.csv` | One row per dealer request (grain of the acceptance model). |
| `03_request_models.sql` | `request_models.csv` | One row per request x car model with the formula's persisted estimate (grain of the price model). |
| `04_offers.sql` | `offers.csv`, `offer_prices.csv`, `offer_model_prices.csv` | Every carrier offer, every bid round, per-model bids. Labels. |
| `05_transportations.sql` | `transportations.csv` | Realised load/unload dates per vehicle. |
| `06_reference.sql` | `car_models.csv`, `route_countries.csv`, `fuel_prices.csv`, `toll_prices.csv` | Dimension tables. |
| `07_lane_history.sql` | `lane_month.csv` | Monthly volume per lane (all transportations) as a capacity-balance feature. Aggregate only. |
| `08_pickup_demand.sql` | `pickups_day.csv`, `deliveries_day.csv`, `orderbook_day.csv`, `locations.csv` | Demand forecasting: pickups per location per day, request order book by submit day, location dimension. Aggregates only, no prices or identities. |
| `extract_08.py` | the four 08 CSVs | Runs 8a-8d with python-oracledb (same env vars as `discover.py`) and writes the CSVs with ISO dates. |

## Governance rules baked into the queries

- Carrier and dealer identities are replaced by `STANDARD_HASH(id || &salt, 'SHA256')`. Choose `salt` once, keep it out of git.
- No company names, contact persons, e-mails, free-text comments, VINs, licence plates.
- Locations reduced to country code + first two zip digits + rounded lat/lon (if available).
- Dealer requests only (`TRQ_TYPE = 'DLR'`, see `out/notes.md`), 2020-01-01 onward.
- Raw CSVs stay on the work machine and in `data/raw/`; the report carries aggregates only.

## Running (SQLcl)

```
sql user/pass@alcs
SET SQLFORMAT csv
SET FEEDBACK OFF
DEFINE salt = '<random string>'
SPOOL ../data/raw/requests.csv
@02_requests.sql
SPOOL OFF
```

Or paste each query into SQL Developer and export as CSV.
