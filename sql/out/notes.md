# Notes from validating the extract SQL on ALCS DEV

Run 2026-10-05, Oracle 18c XE, schema `ALCS`, service `xepdb1`. Read-only: SELECT on data and on
`all_tab_columns` / `all_constraints` / `all_col_comments` / `all_source`. No sample rows were written anywhere.
Everything below comes from counts and from the PL/SQL source in the database (`ALS_ORD_DLR`, `ALS_TRQ`, `ALS_OFR`).

## 1. The big one: what a "dealer request" is

- The guessed filter `ALS_ORDERS.ORD_TYPE = 'DLR'` is wrong for this purpose. Dealer requests are
  **`ALS_REQUESTS.TRQ_TYPE = 'DLR'`** (`ALS_TRQ.cn_type_dealer`). All queries now filter on that.
- Flow, from `ALS_ORD_DLR`: the dealer fills a dealer order (`ORD_TYPE = 'DLR'`). Either
  - `submit_order`: books it at the fixed formula price (`estimate_price_full`). No carrier bidding, so no labels.
    142 such orders on DEV, 115 of them cancelled.
  - `submit_request_from_order`: turns it into a public request (`TRQ_TYPE = 'DLR'`, `TRQ_IS_PUBLIC = 'Y'`,
    `TRQ_SHOW_PRICE = 'Y'`, `TRQ_DEPENDS_ON_LF = 'N'`, price = formula total) and **deletes the draft order**.
    So a DLR request has no link back to a DLR order (`TRQ_ORD_ID` is null for all 159).
- Volume on DEV: 159 DLR requests (first one May 2024, 156 in 2026), 7 with any offer, 4 cleared. See
  `../archive/pricing-path/volume_gate_dev.md`. On DEV the gate fails for dealer requests by three to four orders of magnitude.
  Standard spot requests (`TRQ_TYPE = 'STD'`) are the only population near the threshold.

## 2. Tables

| Guessed | Real | Note |
|---|---|---|
| `ALS_VEHICLES` | `ALS_CARGO_VEHICLES` (`CVH_`) | VIN per cargo, `CVH_CM_ID`, `CVH_VTRS_ID`. Not used directly except as the 05 link. |
| `ALS_CAR_MAKES` | `ALS_MAKES` (`MK_`) | via `CM_MK_ID -> MK_ID`, name in `MK_NAME`. |
| `ALS_LCM_TPL` | missing | Not referenced by any query, ignored. |
| `ALS_ORDERS` | view on `ALS_ORDERS_INT` | Excludes compound orders (`CMP`, `MCMP`). FKs point at `ALS_ORDERS_INT`. |

All other tables in `discover.py` exist.

## 3. Join keys (confirmed by FK and counts)

- request -> cargo: `ALS_CARGOS.CRG_TRQ_ID = TRQ_ID`. Exactly one cargo per DLR request (159/159).
  Other request types can have several cargos (STD: 144,760 requests, 169,335 cargos).
- request -> resulting order: `ALS_ORDERS.ORD_TRQ_ID = TRQ_ID`. `TRQ_ORD_ID` is the other direction
  (parent contract order a call-off request was raised from) and is never set for DLR.
- offer -> request: `OFR_TRQ_ID`. Carrier: `NVL(OFR_REAL_COM_ID, OFR_COM_ID)` (real owner when submitted on behalf).
- offer -> order: `ALS_ORDERS.ORD_OFR_ID = OFR_ID`. `OFR_ORD_ID` is never populated (0 of 93,897).
  52 offers have more than one order; 04a keeps the count and the latest order.
- PPM -> request: `PPM_CRG_ID -> CRG_ID -> CRG_TRQ_ID`. PPM -> car model: `PPM_CM_ID`.
- bid round -> offer: `OFP_OFR_ID`. Per-model bid -> round: `OFPM_OFP_ID`; -> PPM row: `OFPM_PPM_ID`
  (car model and quantity come from the PPM row, `OFPM` has no `CM_ID` / qty of its own).
- request locations: `CRG_LOAD_LOC_ID` / `CRG_DELIVERY_LOC_ID -> ALS_LOCATIONS`. Country is `LOC_COUNTRY`,
  2-char zip region `LOC_ZIP_REGION`, `LOC_LATITUDE` / `LOC_LONGITUDE` (city point). `CRG_LOAD_ZIP` is filled
  for only 34 of 159 DLR cargos, so zip2 falls back to `LOC_ZIP_REGION`.
- VIN transport: request cargo vehicle `CVH_VTRS_ID -> VTRS_ID` (217/217 DLR vehicles linked);
  `VTRS_TRS_ID -> ALS_TRANSPORTATIONS`; carrier `TRS_COM_ID`; truck `VTRS_CTR_ID`.

## 4. Status codes

- Request (`ALS_TRQ`): `CRE` created, `SUB` submitted, `OFF` offered, `CAN` closed, `RO` / `RC` tender round
  open / closed. DLR on DEV: 82 `SUB`, 1 `OFF`, 76 `CAN`.
- Offer (`ALS_OFR`): `CR.*` = last action by the carrier, `MF.*` = by the requester ("manufacturer"):
  `OFR` offered, `NEG` negotiated, `APR` approved, `RJC` rejected, `CAN` cancelled (carrier only), `NEW` draft.
  **Not only `CR.APR` / `CR.NEG` / `CR.RJC` / `CAN`.** The usual winner is `MF.APR` (65,320; requester accepted
  the carrier's price); `CR.APR` (739) is the carrier accepting the requester's counter. Both have an order
  for every row except one, so winner = `MF.APR` or `CR.APR`. `CAN` is a request status, not an offer status.
- Order type `ORD_TYPE`: `SPOT`, `SUB`, `CON`, `RNT`, `DLR`, `OEM`.

## 5. Does `ALS_PRICES_PER_MODEL` hold the formula output per request?

For DLR requests with price type `VEH`, yes, with caveats:
- `gen_ppms` in `ALS_ORD_DLR` builds one PPM per car model = `round(estimate_model_price x hurry coefficient)`,
  quantity = vehicles of that model. `estimate_price_full` returns these as `model_prices` and their cargo price
  as `total_price`; `new_request_from_order` copies that into the request.
- DEV: 149 of 149 VEH requests have PPM rows, all `PPM_IS_ORIGIN = 'Y'`, all created within an hour of the
  request, none modified more than a minute after creation, and the PPM quantities sum to the cargo quantity
  for all 149. So it is the estimate at submit time, not a later recalculation.
- 17 of 150 PPM prices are not integers although `gen_ppms` rounds. The rows may have been written by
  another path (or currency conversion). Not resolved.
- Requests with price type `TRQ` (10 on DEV) have **no PPM rows**; only the total `TRQ_PRICE_PER_CARGO`.
  Price type `VEH` requests have `TRQ_PRICE_PER_CARGO` null, so the shown price is the PPM sum
  (`02.published_price_ppm_total`).
- There is no price-log or estimate-history table (`%PRICE%LOG%`, `%ESTIM%`, `%PRICE_HIST%`: none).
- For non-DLR requests PPM rows exist on only a minority of cargos (STD 13,246 of 169,335) and their origin
  is not established.

## 6. Do offers have per-model prices?

Yes: `ALS_OFFER_PRICE_PER_MODEL` (`OFPM_ID`, `OFPM_OFP_ID`, `OFPM_PPM_ID`, `OFPM_PRICE_PER_VEHICLE`).
DLR on DEV: 14 rows on 6 offers. For VEH requests the cargo-level `OFP_PRICE_PER_CARGO` is mostly empty
(4 of 18 rounds), so **labels for VEH requests have to come from 04c, not from 04b**.

Negotiation rounds: `OFP_SEQ = 1` is normally the requester's price copied into the negotiation (90,259 of
93,833 seq-1 rounds are authored by the requester company), the carrier's first bid is seq 2. For DLR the
seq-1 per-model prices equal the PPM formula price in 7 of 7 cases. 04b/04c therefore carry `bid_author`
(`CARRIER` if `OFP_COM_ID` is the offer's company, else `REQUESTER`).
`OFR_PRICE_PER_CARGO` on a winning offer equals the last round's price in 57,414 of 66,051 winners.

## 7. Which column says the price was shown to carriers?

`ALS_REQUESTS.TRQ_SHOW_PRICE` (Y/N). For DLR it is hard-coded to `Y` in `new_request_from_order` and is `Y`
for all 159, so it carries no variation inside the dealer population. `TRQ_AUTO_ACCEPT` is the related flag
for hidden-price requests (`N` for all DLR).

## 8. Column changes per file

Every `-- ?` marker has been removed; every column now exists on DEV.

- **01**: filter `TRQ_TYPE = 'DLR'`; offers by `OFR_TRQ_ID`; carriers `NVL(OFR_REAL_COM_ID, OFR_COM_ID)`;
  winner `MF.APR`/`CR.APR`, negotiating `MF.NEG`/`CR.NEG`; published price = `TRQ_PRICE_PER_CARGO` or PPM present.
  Second query merged as a `with_ppm` column. Added 1b: same counts for every request type.
- **02**: `order_id` -> replaced by `n_orders`, `n_orders_delivered` (via `ORD_TRQ_ID`); `order_status`,
  `order_total_price` dropped (no DLR order exists for a request). `dealer_hash` from
  `NVL(TRQ_REAL_COM_ID, TRQ_COM_ID)`. `trq_delivery_date_from/to` dropped (no such columns; `trip_time_h`
  added instead). `trq_expiry_date` -> `TRQ_VALID_TO` was null for all DLR, dropped. `pickup_within_days`
  from `TRQ_PICKUP_WITHIN_DAYS`. `trq_price` -> `TRQ_PRICE_PER_CARGO` + `published_price_ppm_total` +
  `n_models`. `crg_qnty` -> `TRQ_VEHICLE_QNTY`; `crg_load_factor` -> `TRQ_LOAD_FACTOR`; `crg_depends_on_lf` ->
  `TRQ_DEPENDS_ON_LF`. `auto_accept` added. Location columns renamed as in section 3.
- **03**: `ppm_qnty` -> `PPM_CURRENT_QNTY`; `ppm_created` -> `PPM_CREATE_DATE`; `PPM_CURRENCY`,
  `PPM_IS_ORIGIN` added. `cm_make` -> `ALS_MAKES.MK_NAME`; `cm_model` -> `CM_NAME`; `cm_*_mm` / `cm_weight_kg`
  -> `CM_LENGTH` / `CM_HEIGHT` / `CM_WIDTH` / `CM_WEIGHT` (units not documented; values look like mm and kg);
  `csg_id` -> `CM_CSG_ID`. `CM_LOAD_FACTOR`, `CM_FUEL_TYPE` added.
- **04a**: `ofr_created` -> `OFR_CREATE_DATE`, plus `OFR_SUBMITED_ON`; `ofr_status_date` -> `OFR_MODIFY_DATE`
  (no dedicated column) plus `OFR_CANCEL_DATE`; `ofr_delivery_date` dropped (none), replaced by `OFR_PICKUP_TIME`
  / `OFR_TRIP_TIME` (hours). Added `OFR_PRICE_KM`, `OFR_VEHICLE_QNTY`, `OFR_TRIP_TYPE`, round count and order.
- **04b**: `ofp_author_type` -> derived `bid_author`; `ofp_status` dropped (none); `OFP_PRICE_PER_DAY` added.
- **04c**: `opm_*` -> `OFPM_*`; `cm_id` and qty come from the PPM row; `bid_seq`, `bid_author` added.
- **05**: rewritten on `VTRS_*` columns, request link via `CVH_VTRS_ID`. `vt_distance_km` -> `TRS_DISTANCE`
  (whole truck trip, not per vehicle). `TRS_STATUS`, `VTRS_SRC_ENTITY_TYPE` added. Expense comment updated to `TEXP_*`.
- **06**: makes from `ALS_MAKES`; `cm_body_type` dropped (none). Route countries on `SRTC_*` incl. toll km and
  toll cost per country. **`ALS_FUEL_PRICES` is not a fuel price index**: it holds fuel-clause surcharge levels
  (`FP_ZONE` e.g. `VW_DE`, `FP_LEVEL`, `FP_LEVEL_PERCENTAGE`), 19 rows from 2023-08. **`ALS_TOLL_PRICE_LISTS`
  is ferry/bridge prices** (7 rows, units `FER1`/`BRI1`), keyed to `ALS_TOLLS`; `TL_COUNTRY_START/END` are null
  on DEV so country was dropped. Road tolls per country live in `ALS_ROUTE_COUNTRIES.SRTC_TOLL_COST`.
- **07**: countries via `VTRS_LOAD_LOC_ID` / `VTRS_DELIVERY_LOC_ID -> LOC_COUNTRY`; month from
  `VTRS_ACTUAL_LOAD_DATE`; cancelled VINs excluded; carriers = `TRS_COM_ID`; `avg_km` -> vehicle-weighted
  `TRS_DISTANCE`.

## 9. Validation (each statement wrapped in `SELECT * FROM (...) WHERE ROWNUM <= 5`, `&salt` = `'devtest'`)

| Statement | Result | Full row count on DEV |
|---|---|---|
| 01 1a dealer gate | runs | 2 |
| 01 1b all types | runs | 37 |
| 02 requests | runs | 159 |
| 03 request_models | runs | 150 |
| 04a offers | runs (after fix) | 7 |
| 04b offer_prices | runs (after fix) | 18 |
| 04c offer_model_prices | runs | 14 |
| 05 transportations | runs | 217 |
| 06 car_models | runs | 13,577 |
| 06 route_countries | runs | 361 |
| 06 fuel_prices | runs | 19 |
| 06 toll_prices | runs | 7 |
| 07 lane_month | runs | 1,865 |

Errors hit and fixed: 04a had a `;` inside an inline comment, which split the statement for any tool that
splits on `;` (ORA-00936 / ORA-00907). Columns that came back null for every DLR row were dropped
(`TRQ_VALID_TO`, `CM_IS_GENERIC` in 03, `CM_IS_ACTIVE`, `TL_COUNTRY_START/END`).

## 10. Other observations

- Only 6 of 217 DLR vehicles have a transportation / actual load date: most DLR requests never ran.
- `TRQ_LOAD_FACTOR` is null for 13 DLR requests, model attributes are missing for 13 of 150 PPM rows
  (generic or unknown models).
- `ALS_OFFERS` comments still describe `OFR_STATUS` as "Approved / Pending / Rejected"; the code constants
  in `ALS_OFR` are the authoritative list.
- 5 of 152 DLR routes have no `ALS_ROUTE_COUNTRIES` rows.

## Open questions

- Is DEV a complete copy of PROD? If yes, the dealer-only project does not pass the volume gate, and the
  question becomes whether to widen scope to `STD` requests (with a different baseline than PPM).
- Why 17 DLR PPM prices are non-integer.
- Whether PPM rows on non-DLR requests are the same formula (other code paths write PPM, not checked).

## Round 2: `08_pickup_demand.sql` (forecasting option)

All five statements run on DEV with `ROWNUM <= 5` (8a 13,698 rows, 8b 25,570, 8c 107,066, 8d 5,289, 8e 112).
Sizing is in `demand_sizing_dev.md`. Fixes made:

- **8a / 8b / 8e date.** `VTRS_ACTUAL_LOAD_DATE` is null for 51,002 of 223,369 delivered VINs (coverage under 35%
  before 2020, about 90% in 2022-2023, over 99% since 2024; by source, 70% of `ORD`-sourced VINs lack it).
  The original queries silently dropped those rows. The day is now the actual date, or the plan date for `DLV`
  VINs only (plan is within a day of actual on average). The new column `vehicles_plan_date` counts the fallback
  rows so they can be filtered out. Not-yet-loaded statuses (`NEW`, `SCH`, `UNSCH`, ...) still have no day and
  are excluded as before. Same for unload dates in 8b.
- **8c `vehicles_cancelled` was wrong.** `TRQ_STATUS = 'CAN'` is `ALS_TRQ.cn_status_closed`: it covers both
  fulfilled and expired requests (42,234 of 58,529 closed `CON` requests have a live order). It has been replaced
  by `vehicles_ordered` = vehicles of requests with a non-cancelled order via `ORD_TRQ_ID`. That is ex-post
  information: do not use it as a feature at the forecast origin.
- 8e's header said "and per top city" but it only grouped by country. The header now says what it does; the
  per-location view is in the sizing file.

Observations:
- 13 VIN/day/location groups have duplicate VTRS rows (26 rows): negligible double counting.
- 8c mixes request types. `STD` requests mostly close unfilled (24,810 of 143,724 closed `STD` requests got a
  live order), so the requested volume is far above what is realised. Use `request_type` and `vehicles_ordered`
  when relating the order book to 8a.
- 8d includes city names and population (public place attributes, as the query header says). The sizing file
  identifies locations only by `loc_id` and country.

- 2026-10-13: `vehicles_plan_date` renamed to `vehicles_plan_fallback` in 8a and 8b (it is a count of vehicles
  dated by the planned date because the actual date is missing, not a date). The 2026-10-13 CSVs were re-headed locally.
