# Extract runs

Log of the runs of `sql/extract_08.py`. The CSVs go to `data/raw/` (git-ignored) and are copied to the
analysis machine by hand; they are never committed. The reading of the data is in
`notebooks/00_initial_reading.ipynb`.

| date | database | pickups_day | deliveries_day | orderbook_day | locations |
|---|---|---|---|---|---|
| 2026-10-06 | DEV (`xepdb1`) | 13,698 | 25,570 | 107,082 | 5,291 |
| 2026-10-13 | DEV (`xepdb1`) | 13,698 | 25,570 | 107,209 | 5,297 |
| 2026-11-27 | PROD | 14,352 | 26,923 | 111,565 | 5,320 |

The production run was done by hand: the four statements were run in a SQL client, and the results were exported to xlsx and converted to CSV with the same column names. The last actual load date is 2026-11-25; the development files are kept locally as `data/raw-dev-2026-10-13`.

On 2026-10-13 the transport side (pickups, deliveries) was unchanged since 2026-10-06; the last actual
load date on DEV is still 2026-08-28. Only the request side grew (new requests and locations).

The 2026-10-13 run also wrote `lane_month.csv` (country-to-country flows per month) from a query that has
since been removed; the file is not used. The 2026-10-13 CSVs were re-headed locally after the column rename `vehicles_plan_date` → `vehicles_plan_fallback`.
