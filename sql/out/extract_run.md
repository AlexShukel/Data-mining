# Extract runs

Log of the runs of `sql/extract_08.py`. The CSVs go to `data/raw/` (git-ignored) and are copied to the
analysis machine by hand; they are never committed. The reading of the data is in
`notebooks/00_initial_reading.ipynb`.

| date | database | pickups_day | deliveries_day | orderbook_day | locations | lane_month |
|---|---|---|---|---|---|---|
| 2026-10-06 | DEV (`xepdb1`) | 13,698 | 25,570 | 107,082 | 5,291 | not run |
| 2026-10-13 | DEV (`xepdb1`) | 13,698 | 25,570 | 107,209 | 5,297 | 1,865 |

On 2026-10-13 the transport side (pickups, deliveries, lanes) was unchanged since 2026-10-06; the last actual
load date on DEV is still 2026-08-28. Only the request side grew (new requests and locations).

The 2026-10-13 CSVs were re-headed locally after the column rename `vehicles_plan_date` → `vehicles_plan_fallback`.
