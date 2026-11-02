# Archived: dealer-pricing extract (path closed 2026-10-05)

These seven queries belong to the first project idea: predict the carrier clearing price for
dealer vehicle-transport requests and compare it with the production pricing formula.
The path was closed on 2026-10-05 (too few dealer requests to model; price driven by exogenous
shocks) and replaced by pickup-demand forecasting, served by `../../07_lane_history.sql` and
`../../08_pickup_demand.sql`.

Kept for reference only. Columns were validated on DEV (see `../../out/discovery.md`,
`volume_gate_dev.md`, `../../out/notes.md`); none of the queries is used by the
notebooks, the report or `extract_08.py`. `volume_gate_dev.md` is still read by
`notebooks/00_dev_sizing.ipynb` for its request-type table.

| File | Purpose |
|---|---|
| `00_discovery.sql` | Dump columns + FKs of every table used by the extract (superseded by a Python dump, output in `../../out/discovery.md`). |
| `01_volume_gate.sql` | Phase 0 volume gate: dealer requests, bids, approved bids by year. |
| `02_requests.sql` | One row per dealer request (grain of the acceptance model). |
| `03_request_models.sql` | One row per request x car model with the formula's persisted estimate. |
| `04_offers.sql` | Every carrier offer, bid round and per-model bid (labels). |
| `05_transportations.sql` | Realised load/unload dates per vehicle. |
| `06_reference.sql` | Dimension tables: car models, route countries, fuel and toll prices. |
