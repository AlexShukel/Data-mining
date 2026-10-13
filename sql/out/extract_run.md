# Extract runs for the demand notebooks

## Run 2026-10-13 (round 4): fresh DEV cut, five files

Run 2026-10-13 against ALCS **DEV** with `sql/extract_08.py`, which now also runs `07_lane_history.sql`.
Copied into `data/raw/` on the analysis machine the same day (`raw.zip`). Not committed.

| query | file | rows | from | to | change vs. 2026-10-06 |
|---|---|---|---|---|---|
| 8a | `pickups_day.csv` | 13,698 | 2015-01-05 | 2026-08-28 | identical (byte for byte) |
| 8b | `deliveries_day.csv` | 25,570 | 2015-01-06 | 2026-08-28 | identical |
| 8c | `orderbook_day.csv` | 107,209 | 2015-01-02 | 2026-10-26 | +127 rows: requests submitted up to 2026-10-13 |
| 8d | `locations.csv` | 5,297 | | | +6 locations |
| 07 | `lane_month.csv` | 1,865 | 2015-02 | 2026-08 | new file; 172,482 vehicles, matches the 2026-10-05 validation count |

The transportation side (8a, 8b, 07) has not moved since the previous cut: the last actual load date on DEV is
still 2026-08-28. Only the request side grew. `lane_month.csv` has 7 columns: month, from_country, to_country,
vehicles, transportations, carriers, avg_trs_km.

Loader smoke test (`load_extracts` + `summarize_extracts`):

```
              rows  columns        from          to  missing_cells  duplicate_rows
pickups      13698        9  2015-01-05  2026-08-28           2926               0
deliveries   25570        5  2015-01-06  2026-08-28              0               0
orderbook   107209        7  2015-01-02  2026-10-26              0               0
locations     5297        9        None        None           3853               0
```

## Run 2026-10-06 (round 3)

Run 2026-10-06 against ALCS **DEV** (service `XEPDB1`, Oracle 18c XE, schema `ALCS`).
No PROD credentials were available, so these are DEV numbers. DEV volumes are not PROD volumes.
Read-only (SELECT only). The script is `sql/extract_08.py`, which runs 8a–8d from `sql/08_pickup_demand.sql` unchanged.
The CSVs are in `data/raw/` (git-ignored) and zipped as `alcs_demand_extract_dev_2026-10-06.zip` in the
Windows Downloads folder of the extract machine. They are not committed.

## Files

| query | file | rows |
|---|---|---|
| 8a | `pickups_day.csv` | 13,698 |
| 8b | `deliveries_day.csv` | 25,570 |
| 8c | `orderbook_day.csv` | 107,082 |
| 8d | `locations.csv` | 5,291 |

8a and 8b match the round 2 sizing exactly. 8c (+16) and 8d (+2) grew because DEV received new requests since
2026-10-05.

## Smoke test

`load_extracts('data/raw')` + `summarize_extracts(...)`:

```
              rows  columns        from          to  missing_cells  duplicate_rows
extract
pickups      13698        9  2015-01-05  2026-08-28           2926               0
deliveries   25570        5  2015-01-06  2026-08-28              0               0
orderbook   107082        7  2015-01-02  2026-10-19              0               0
locations     5291        9        None        None           3850               0
```

Missing cells by column:
- pickups: `avg_load_delay_days` 2926. These are days where every vehicle used the plan-date fallback, so no
  actual load date exists to compute a delay from. This is expected.
- locations: `loc_zip_region` 3291, `loc_population` 549, `loc_tz_name` 9, `loc_city` 1.
- Pickups and deliveries end on 2026-08-28, the last actual load date on DEV. The order book runs to 2026-10-19
  because it holds future planned pickups.

## Why pickups drop from ~60k (2023) to ~18k (2024)

**Short answer:** the drop is a step in **July 2023**, not at the turn of the year, and it is not a data
artefact of the 8a query. Four tables that the system writes independently show the same step at the same
time: VINs, truck trips, SPOT orders and request submissions. That points to a real fall in business volume,
or to a DEV copy that is consistently thin from mid-2023 onwards; only a PROD comparison can tell these apart.
A second effect makes later years hard to compare: the table that 8a reads is stitched together from different
source flows over time.

All counts below are non-cancelled VINs by year of `VTRS_PLAN_LOAD_DATE`, unless the table says otherwise.

### 1. It is not the actual-load-date fallback

| year | actual load date | plan-date fallback (DLV) | no date, dropped by 8a | total |
|---|---|---|---|---|
| 2022 | 32,427 | 3,974 | 906 | 37,307 |
| 2023 | 53,627 | 6,361 | 1,296 | 61,284 |
| 2024 | 18,211 | 27 | 576 | 18,814 |
| 2025 | 24,709 | 193 | 855 | 25,757 |

In 2024, 97% of rows have an actual load date, and 8a drops only 576 rows. The fallback matters before
2020, not here.

### 2. It is not a status shift

| year | DLV | CAN | NEW | SCH | other | total (incl. CAN) |
|---|---|---|---|---|---|---|
| 2022 | 36,401 | 8,510 | 514 | 14 | 378 | 45,817 |
| 2023 | 59,988 | 18,148 | 933 | 146 | 217 | 79,432 |
| 2024 | 18,222 | 1,775 | 476 | 114 | 2 | 20,589 |
| 2025 | 24,902 | 2,260 | 740 | 110 | 5 | 28,017 |

If anything, the cancelled share falls in 2024 (9% against 23% in 2023). Cancellations are not hiding 2024
volume.

### 3. The step is in July 2023 and appears in four tables

| month | VINs (VTRS) | truck trips (`ALS_TRANSPORTATIONS`) | SPOT orders (`ALS_ORDERS_INT`) | STD+CON requests submitted |
|---|---|---|---|---|
| 2023-03 | 8,735 | 4,112 | 3,982 | 4,763 |
| 2023-04 | 8,088 | 3,343 | 3,315 | 3,309 |
| 2023-05 | 8,888 | 3,844 | 3,910 | 4,284 |
| 2023-06 | 10,484 | 4,483 | 4,933 | 5,329 |
| 2023-07 | 4,313 | 2,552 | 2,514 | 2,703 |
| 2023-08 | 2,217 | 1,378 | 1,424 | 1,646 |
| 2023-09 | 2,490 | 1,360 | 1,467 | 1,750 |
| 2023-12 | 2,099 | 1,621 | 1,703 | 2,807 |
| 2024-03 | 2,003 | 1,296 | 1,545 | 2,535 |
| 2024-06 | 1,419 | 830 | 995 | 2,916 |

Trips by `TRS_START_DATE`, orders by `ORD_DATE_FROM`, requests by `TRQ_SUBMIT_DATE`; cancelled trips and orders
excluded. Monthly VINs for H2 2023 to 2024 sit at 0.8k–2.7k, against 5k–10k in H1 2023 and 9k–10k in
Nov–Dec 2022. The 2023 calendar total of 61k is mostly H1. So the yearly 60k → 18k is really a high period
from Nov 2022 to Jun 2023 followed by a lower level.

Yearly totals, with the same exclusions:

| year | trips | SPOT orders | STD+CON requests | vehicles requested, all types (`CRG_VEHICLE_QNTY`) |
|---|---|---|---|---|
| 2022 | 21,611 | 23,296 | 22,447 | 2,578,004 |
| 2023 | 30,657 | 31,907 | 37,298 | 750,922 |
| 2024 | 10,892 | 13,023 | 27,366 | 470,995 |
| 2025 | 5,280 | 6,777 | 32,356 | 625,282 |

Requests fall much less than pickups (−27% in 2024) and recover in 2025, but SPOT orders and trips keep
falling. Most requests are exchange postings (`TRQ_STATUS = 'CAN'` = closed), so request volume is a weak
proxy for the company's own pickups. The 2.58M vehicles requested in 2022 are dominated by STD (2.37M), which
looks like a few requests with very large quantities and is worth capping in 8c.

### 4. It is broad: locations and countries

Locations ranked by 2023 volume:

| year | top-5 of 2023 | ranks 6–20 | rest | total |
|---|---|---|---|---|
| 2022 | 10,998 | 9,637 | 16,242 | 36,877 |
| 2023 | 22,236 | 21,683 | 17,365 | 61,284 |
| 2024 | 6,311 | 4,385 | 5,945 | 16,641 |
| 2025 | 0 | 3,910 | 21,553 | 25,463 |

(2022–2025 only: plan year ≥ 2021 restricted to locations with a 2023 rank. 2024 shows 16,641 against 18,814
because about 2.2k VINs in 2024 came from locations with no 2023 pickups.)

- Of the top 5 of 2023, four are DE locations that first appear between Oct 2022 and Feb 2023 (one lasts only
  Feb–Nov 2023). The fifth is a long-running PL hub (45k VINs since 2015) that falls to 0 in 2025.
- In 2025, none of the 2023 top-5 picks up anything, and 85% of pickups come from locations outside the 2023
  top 20. The location set turns over almost completely between 2023 and 2025.
- By country, 2023 → 2024: DE 36.5k → 9.2k, FR 6.4k → 1.1k, ES 5.6k → 0.5k, CZ 1.2k → 0.3k, SK 2.0k → 0.1k,
  PL 5.5k → 4.7k (then 0 in 2025). DE recovers to 21.9k in 2025; the others do not.

### 5. `VTRS_SRC_ENTITY_TYPE`: the series is stitched from three source flows

| year | TRS (trips) | ORD (orders) | VTRQ (OEM VIN requests) | TRQ | CROU | total |
|---|---|---|---|---|---|---|
| 2019 | 2,524 | 5,691 | 0 | 0 | 0 | 8,215 |
| 2022 | 32,427 | 891 | 3,773 | 46 | 170 | 37,307 |
| 2023 | 53,572 | 4,599 | 2,963 | 52 | 98 | 61,284 |
| 2024 | 2,863 | 12,112 | 3,303 | 528 | 8 | 18,814 |
| 2025 | 1,020 | 1,984 | 22,590 | 163 | 0 | 25,757 |
| 2026 | 161 | 5,052 | 18,251 | 179 | 0 | 23,643 |

- **The VTRS table was rebuilt in August 2026.** 268,696 of 269,103 rows have a `VTRS_CREATE_DATE` in
  2026-08; the rest are new since then. `VTRS_CREATE_DATE` therefore says nothing about when a vehicle was
  booked. It also means VTRS is a derived table, filled from trips (TRS) up to 2023, from orders (ORD) in 2024
  and from OEM VIN requests (VTRQ) from Sept 2024 onwards.
- The July 2023 step lies within the TRS-sourced era, and trips and orders show it independently, so the
  switch of source flows does not cause it. But the switch probably shapes the levels after 2024: the 2025
  recovery is almost entirely VTRQ (an OEM channel that does not go through `ALS_REQUESTS`). This is why
  requests and pickups decouple from 2025.
- Vehicles per linked trip are stable at 5.8–6.4 from 2019 to 2026, so how VINs are grouped into trips did not
  change. Note that `ALS_TRANSPORTATIONS` holds about three times as many trips as are linked to a VIN
  (30.6k against 9.0k in 2023), so trip counts from that table are not pickup counts.

### What this means for the notebooks

1. Treat July 2023 as a structural break. Use either the post-break period (Aug 2023 onwards, about 3 years)
   as training history, or a model that is robust to level shifts (rolling origin with recent-window
   evaluation, per-series level).
2. The order-book feature (8c) covers a falling share of pickups after Sept 2024 because the VTRQ channel
   bypasses `ALS_REQUESTS`. Check coverage per series before relying on it, and consider a VTRQ-based order
   book (`ALS_OEM_VIN_REQUESTS`) if coverage is low.
3. Selecting locations on "≥ N vehicles since 2020" picks up locations that ended in 2023. Selecting on recent
   activity (for example, ≥ N vehicles in the last 12 months) better matches what can be forecast.
4. Still open: whether PROD shows the same July 2023 step. One query is enough to check: monthly non-cancelled
   SPOT orders 2023-01 to 2024-06 on PROD.
