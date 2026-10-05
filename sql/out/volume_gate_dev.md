# Volume gate on DEV

Run 2026-10-05 against the ALCS **DEV** database (`xepdb1`) with `sql/01_volume_gate.sql`.

**DEV volumes are not PROD volumes.** DEV holds requests up to the day of the run, so it looks like a recent copy of
production, but how complete that copy is has not been confirmed. Re-run on PROD before deciding the gate.

## 1a. Dealer requests (TRQ_TYPE = 'DLR') by submit year

| yr | requests | with_published_price | with_ppm | with_any_bid | cleared | cancelled_no_winner | still_open | avg_offers_per_bid_request | avg_carriers_per_bid_request |
|---|---|---|---|---|---|---|---|---|---|
| 2024 | 3 | 3 | 3 | 2 | 1 | 2 | 0 | 1 | 1 |
| 2026 | 156 | 156 | 146 | 5 | 3 | 70 | 83 | 1 | 1 |

## 1b. All request types by submit year (context)

| trq_type | yr | requests | with_ppm | with_any_bid | cleared |
|---|---|---|---|---|---|
| CMX | 2026 | 63 | 0 | 3 | 1 |
| CON | 2020 | 2361 | 126 | 653 | 616 |
| CON | 2021 | 988 | 17 | 360 | 346 |
| CON | 2022 | 7251 | 806 | 3678 | 3564 |
| CON | 2023 | 9651 | 502 | 3995 | 3858 |
| CON | 2024 | 6862 | 91 | 2366 | 2220 |
| CON | 2025 | 4046 | 316 | 1569 | 1470 |
| CON | 2026 | 1572 | 163 | 764 | 731 |
| DLR | 2024 | 3 | 3 | 2 | 1 |
| DLR | 2026 | 156 | 146 | 5 | 3 |
| PER | 2021 | 71 | 5 | 68 | 1 |
| PER | 2022 | 138 | 11 | 137 | 1 |
| PER | 2023 | 180 | 0 | 143 | 1 |
| PER | 2024 | 532 | 0 | 341 | 9 |
| PER | 2025 | 87 | 1 | 60 | 2 |
| PER | 2026 | 55 | 2 | 37 | 0 |
| RNT | 2021 | 2 | 0 | 2 | 2 |
| RNT | 2022 | 16 | 0 | 10 | 8 |
| RNT | 2023 | 19 | 0 | 10 | 6 |
| RNT | 2024 | 1 | 0 | 1 | 0 |
| RNT | 2026 | 4 | 0 | 3 | 2 |
| STD | 2020 | 6803 | 328 | 1750 | 1142 |
| STD | 2021 | 7099 | 777 | 1468 | 841 |
| STD | 2022 | 15196 | 1333 | 4068 | 3343 |
| STD | 2023 | 27647 | 2848 | 7752 | 5917 |
| STD | 2024 | 20504 | 1335 | 4037 | 1675 |
| STD | 2025 | 28310 | 2136 | 3413 | 1401 |
| STD | 2026 | 20863 | 3364 | 2060 | 900 |
| SUP | 2021 | 1 | 1 | 0 | 0 |
| SUP | 2023 | 1 | 0 | 0 | 0 |
| TND | 2020 | 20 | 12 | 9 | 0 |
| TND | 2021 | 13 | 7 | 4 | 1 |
| TND | 2022 | 4 | 0 | 0 | 0 |
| TND | 2023 | 3 | 1 | 1 | 0 |
| TND | 2024 | 1 | 0 | 0 | 0 |
| TND | 2025 | 3 | 1 | 0 | 0 |
| TND | 2026 | 4 | 3 | 3 | 0 |
## Reading

- `with_published_price` counts PPM rows (price type VEH, 149 requests) or `TRQ_PRICE_PER_CARGO` (price type TRQ, 10).
- `cleared` = at least one offer in `MF.APR` or `CR.APR`. `still_open` = status `SUB`/`OFF` at run time.
- The dealer flow (`TRQ_TYPE = 'DLR'`) only starts in May 2024 and is essentially a 2026 product on DEV:
  159 requests, 7 with any bid, 4 cleared. That is three to four orders of magnitude below the 20-30k
  requests-with-a-bid threshold, so on these numbers the gate fails for dealer requests.
- For comparison, standard spot requests (`STD`) have ~24.5k requests with a bid since 2020 and ~15k cleared, but
  only ~12k `STD` requests carry PPM rows at all. Whether the formula PPM on non-DLR requests is the same
  `estimate_price_full` output is not established (see `notes.md`).
