# Demand sizing on DEV

Run 2026-10-05 against ALCS **DEV** (`xepdb1`) with `sql/08_pickup_demand.sql`.
**DEV volumes are not PROD volumes**; DEV looks like a recent PROD copy but completeness is unconfirmed.

Pickup day = actual load date, or the plan load date for delivered VINs without one (see 8a header).
Cancelled VINs excluded. Locations are shown by internal `loc_id` and country only.

## Rows the extract would produce

| query | rows |
|---|---|
| 8a pickups_day | 13698 |
| 8b deliveries_day | 25570 |
| 8c orderbook_day | 107066 |
| 8d locations | 5289 |

## Load locations with >= 100 vehicles since 2020-01-01

- **87** of 361 load locations with any pickup since 2020.
- They account for 173,966 of 177,286 vehicles (98.1%).

Vehicles per load location since 2020:

| vehicles_per_location | locations | vehicles |
|---|---|---|
| >= 10000 | 3 | 44842 |
| 1000-9999 | 37 | 109103 |
| 100-999 | 47 | 20021 |
| 10-99 | 78 | 2667 |
| 1-9 | 196 | 653 |

## Top 10 load locations in ISO year 2025

Top 10 = 23,442 of 24,921 vehicles picked up in 2025 (94.1%).

| rank | loc_id | country | vehicles_2025 | active_days | zero_weeks |
|---|---|---|---|---|---|
| 1 | 5448 | DE | 9747 | 211 | 3 |
| 2 | 795 | DE | 4589 | 234 | 2 |
| 3 | 5102 | DE | 3379 | 96 | 24 |
| 4 | 5105 | DE | 1550 | 47 | 35 |
| 5 | 4639 | HU | 1180 | 48 | 30 |
| 6 | 1098 | DE | 1039 | 78 | 23 |
| 7 | 272 | SK | 845 | 61 | 24 |
| 8 | 10784 | DK | 498 | 59 | 17 |
| 9 | 5092 | BE | 385 | 27 | 35 |
| 10 | 2969 | DE | 230 | 21 | 38 |

Vehicles per ISO week 2025 (rows = rank above, columns = ISO week):

| rank | w01 | w02 | w03 | w04 | w05 | w06 | w07 | w08 | w09 | w10 | w11 | w12 | w13 | w14 | w15 | w16 | w17 | w18 | w19 | w20 | w21 | w22 | w23 | w24 | w25 | w26 | w27 | w28 | w29 | w30 | w31 | w32 | w33 | w34 | w35 | w36 | w37 | w38 | w39 | w40 | w41 | w42 | w43 | w44 | w45 | w46 | w47 | w48 | w49 | w50 | w51 | w52 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 7 | 214 | 252 | 263 | 232 | 315 | 212 | 365 | 160 | 364 | 315 | 341 | 498 | 518 | 234 | 283 | 281 | 138 | 49 | 266 | 552 | 77 | 374 | 329 | 381 | 249 | 158 | 40 | 38 | 0 | 0 | 56 | 28 | 27 | 47 | 35 | 50 | 91 | 111 | 81 | 19 | 0 | 63 | 49 | 47 | 35 | 35 | 47 | 139 | 325 | 863 | 94 |
| 2 | 40 | 150 | 179 | 203 | 152 | 164 | 95 | 164 | 178 | 76 | 44 | 80 | 72 | 91 | 132 | 16 | 83 | 48 | 89 | 76 | 94 | 70 | 75 | 58 | 92 | 136 | 79 | 148 | 52 | 0 | 8 | 8 | 28 | 76 | 115 | 112 | 138 | 108 | 119 | 108 | 65 | 60 | 4 | 16 | 39 | 44 | 32 | 34 | 40 | 223 | 276 | 0 |
| 3 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 35 | 201 | 230 | 118 | 147 | 165 | 319 | 389 | 301 | 313 | 223 | 218 | 70 | 63 | 83 | 98 | 56 | 147 | 105 | 7 | 0 | 0 | 0 | 7 | 14 | 0 | 14 | 0 | 0 | 7 | 0 | 21 | 0 | 0 | 0 | 14 | 0 | 7 | 0 | 0 |
| 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 47 | 43 | 7 | 71 | 164 | 40 | 0 | 0 | 78 | 104 | 16 | 0 | 369 | 110 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 125 | 266 | 78 |
| 5 | 37 | 0 | 0 | 7 | 62 | 0 | 120 | 0 | 40 | 88 | 119 | 0 | 0 | 0 | 0 | 30 | 48 | 0 | 39 | 0 | 16 | 0 | 24 | 0 | 0 | 0 | 32 | 0 | 8 | 0 | 15 | 32 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 24 | 24 | 72 | 0 | 0 | 0 | 0 | 8 | 311 | 24 |
| 6 | 0 | 8 | 16 | 15 | 15 | 15 | 23 | 20 | 15 | 0 | 41 | 20 | 90 | 52 | 38 | 27 | 7 | 8 | 12 | 0 | 7 | 22 | 16 | 8 | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 48 | 0 | 35 | 146 | 72 | 127 | 120 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 7 | 10 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 7 | 0 | 0 | 69 | 168 | 18 | 81 | 50 | 0 | 0 | 7 | 0 | 13 | 0 | 14 | 14 | 91 | 96 | 63 | 0 | 0 | 0 | 7 | 6 | 0 | 0 | 7 | 7 | 14 | 21 | 0 | 14 | 0 | 7 | 7 | 7 | 7 | 0 | 28 | 0 | 0 | 0 |
| 8 | 7 | 45 | 13 | 13 | 43 | 13 | 26 | 0 | 11 | 15 | 0 | 3 | 4 | 25 | 21 | 12 | 0 | 0 | 5 | 0 | 7 | 0 | 7 | 0 | 0 | 10 | 0 | 14 | 55 | 21 | 4 | 0 | 0 | 0 | 7 | 0 | 7 | 0 | 18 | 9 | 9 | 4 | 0 | 0 | 21 | 4 | 2 | 7 | 24 | 0 | 5 | 7 |
| 9 | 0 | 0 | 27 | 0 | 10 | 0 | 8 | 24 | 0 | 48 | 40 | 61 | 7 | 35 | 80 | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 8 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6 | 6 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 0 |
| 10 | 0 | 0 | 3 | 0 | 0 | 0 | 7 | 13 | 12 | 2 | 0 | 0 | 0 | 0 | 0 | 6 | 0 | 0 | 2 | 3 | 0 | 6 | 7 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 14 | 128 | 22 |

## 8e. Vehicles per load country and year

| loc_country | yr | vehicles | load_locations | active_days |
|---|---|---|---|---|
| DE | 2023 | 35856 | 68 | 285 |
| DE | 2025 | 21407 | 38 | 278 |
| DE | 2026 | 17702 | 39 | 196 |
| DE | 2022 | 14875 | 33 | 241 |
| DE | 2024 | 8983 | 89 | 255 |
| FR | 2022 | 6802 | 20 | 182 |
| PL | 2022 | 6718 | 3 | 219 |
| FR | 2023 | 6218 | 35 | 212 |
| PL | 2017 | 5687 | 3 | 271 |
| PL | 2018 | 5579 | 2 | 254 |
| DE | 2018 | 5499 | 21 | 219 |
| ES | 2023 | 5491 | 10 | 158 |
| PL | 2023 | 5436 | 2 | 247 |
| PL | 2019 | 5118 | 2 | 248 |
| PL | 2016 | 4991 | 1 | 251 |
| PL | 2024 | 4682 | 2 | 199 |
| DE | 2020 | 4472 | 18 | 190 |
| PL | 2015 | 3451 | 1 | 210 |
| DE | 2015 | 3388 | 10 | 145 |
| BE | 2022 | 3246 | 8 | 96 |
| DE | 2017 | 3074 | 15 | 165 |
| FR | 2020 | 2785 | 14 | 77 |
| DE | 2021 | 2267 | 13 | 190 |
| FR | 2021 | 1972 | 23 | 91 |
| SK | 2023 | 1954 | 2 | 136 |
| DE | 2019 | 1938 | 10 | 179 |
| DE | 2016 | 1936 | 11 | 127 |
| PL | 2020 | 1843 | 2 | 191 |
| HU | 2026 | 1766 | 2 | 71 |
| SK | 2026 | 1664 | 1 | 96 |
| ES | 2022 | 1634 | 8 | 65 |
| BE | 2023 | 1562 | 8 | 101 |
| SI | 2022 | 1219 | 2 | 81 |
| HU | 2025 | 1159 | 1 | 48 |
| CZ | 2023 | 1128 | 5 | 94 |
| SI | 2023 | 1045 | 2 | 74 |
| DK | 2024 | 1031 | 15 | 98 |
| ES | 2020 | 969 | 4 | 40 |
| PL | 2021 | 928 | 2 | 156 |
| FR | 2024 | 903 | 22 | 111 |
| SK | 2025 | 842 | 1 | 61 |
| HU | 2023 | 755 | 2 | 55 |
| CZ | 2022 | 735 | 6 | 67 |
| BE | 2024 | 669 | 13 | 58 |
| SK | 2022 | 571 | 1 | 57 |
| DK | 2025 | 530 | 8 | 61 |
| SI | 2024 | 512 | 2 | 91 |
| BE | 2025 | 456 | 9 | 38 |
| ES | 2024 | 429 | 6 | 32 |
| DK | 2023 | 427 | 11 | 50 |
| HU | 2024 | 373 | 1 | 35 |
| HU | 2022 | 342 | 1 | 29 |
| CZ | 2024 | 260 | 3 | 30 |
| DK | 2020 | 236 | 4 | 37 |
| ES | 2019 | 209 | 1 | 8 |
| DK | 2026 | 204 | 3 | 23 |
| FR | 2015 | 193 | 2 | 7 |
| ES | 2025 | 192 | 2 | 20 |
| SI | 2019 | 161 | 1 | 3 |
| SE | 2024 | 153 | 6 | 16 |
| NL | 2023 | 143 | 6 | 19 |
| SK | 2021 | 140 | 1 | 21 |
| NL | 2024 | 112 | 13 | 21 |
| RO | 2025 | 110 | 1 | 7 |
| PT | 2022 | 106 | 3 | 9 |
| CZ | 2021 | 103 | 3 | 12 |
| SK | 2024 | 100 | 1 | 11 |
| FR | 2026 | 81 | 12 | 34 |
| SI | 2020 | 80 | 2 | 7 |
| DK | 2019 | 79 | 4 | 13 |
| ES | 2021 | 78 | 2 | 6 |
| RO | 2022 | 76 | 1 | 9 |
| CZ | 2025 | 75 | 3 | 12 |
| FR | 2025 | 71 | 15 | 25 |
| HU | 2021 | 58 | 1 | 8 |
| RO | 2020 | 54 | 1 | 6 |
| SI | 2021 | 54 | 1 | 3 |
| BE | 2026 | 52 | 5 | 9 |
| FR | 2019 | 51 | 2 | 7 |
| SI | 2026 | 48 | 1 | 6 |
| BE | 2021 | 42 | 4 | 5 |
| CZ | 2026 | 37 | 2 | 4 |
| AT | 2026 | 36 | 1 | 6 |
| SK | 2016 | 36 | 1 | 2 |
| NL | 2025 | 34 | 7 | 10 |
| BE | 2020 | 31 | 6 | 9 |
| IT | 2024 | 31 | 10 | 12 |
| NL | 2026 | 30 | 2 | 4 |
| CZ | 2020 | 22 | 2 | 3 |
| SK | 2018 | 20 | 1 | 4 |
| SE | 2025 | 19 | 1 | 3 |
| RO | 2023 | 16 | 1 | 1 |
| DK | 2016 | 13 | 2 | 2 |
| IT | 2025 | 10 | 4 | 4 |
| AT | 2022 | 9 | 1 | 1 |
| DK | 2017 | 8 | 1 | 1 |
| AT | 2023 | 7 | 1 | 1 |
| BE | 2019 | 7 | 1 | 1 |
| CZ | 2017 | 7 | 1 | 1 |
| RO | 2019 | 7 | 1 | 1 |
| BE | 2015 | 3 | 1 | 1 |
| PT | 2024 | 3 | 1 | 1 |
| IT | 2023 | 3 | 2 | 2 |
| NL | 2020 | 3 | 2 | 2 |
| IT | 2022 | 2 | 1 | 1 |
| LT | 2025 | 1 | 1 | 1 |
| RO | 2026 | 1 | 1 | 1 |
| IT | 2021 | 1 | 1 | 1 |
| FI | 2024 | 1 | 1 | 1 |
| AT | 2020 | 1 | 1 | 1 |
| ES | 2026 | 1 | 1 | 1 |
| AT | 2025 | 1 | 1 | 1 |
## Reading

- **Very concentrated.** Since 2020, 3 load locations carry a quarter of all pickups and 87 locations carry 98%.
  In 2025 the top 10 locations carry 94%. Of the 361 load locations, 274 had fewer than 100 vehicles in almost
  seven years, so a per-location model only makes sense for a few dozen sites at most.
- **Only the top 2 are continuous series.** Ranks 1-2 load in 49-50 of 52 weeks (with a visible summer break
  around weeks 30-31 and at the turn of the year). Ranks 3-10 have 17-38 zero weeks: bursty campaigns with weeks of
  several hundred vehicles and long gaps. That is intermittent demand (Croston / TSB, or forecasting campaign start
  and size), not a smooth daily series.
- **The real unit is the truckload.** Weekly counts are mostly multiples of 7 or 8, the capacity of a car
  transporter, so vehicles/day is close to trucks/day x 7-8.
- **Small total.** About 25k vehicles were picked up in 2025, roughly 3,500 truckloads a year. 8a has only 13.7k
  location-days with any pickup between 2015 and 2026, so a daily grain is mostly zeros. A weekly grain for the top
  10-40 locations is the realistic target.
- **The level is unstable.** Germany falls from 35.9k (2023) to 9.0k (2024) and recovers to 21.4k (2025). Check
  against PROD and with the business whether that is a lost contract or missing DEV data before trusting the
  history as a training set.
