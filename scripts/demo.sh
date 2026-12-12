#!/bin/sh
# The whole loop on the made-up sample data (data/sample): train, forecast nine weeks one by one as if
# they arrived week by week, compare the stored forecasts with what happened, then forecast the newest week.
set -e
RAW=${RAW:-data/sample}
OUT=${OUT:-/tmp/dm-demo}
rm -rf "$OUT"
dm-train --raw "$RAW" --model "$OUT/forecaster.joblib" --until 2026-08-31
for origin in 2026-08-31 2026-09-07 2026-09-14 2026-09-21 2026-09-28 2026-10-05 2026-10-12 2026-10-19 2026-10-26; do
  dm-predict --raw "$RAW" --model "$OUT/forecaster.joblib" --out "$OUT/forecasts" --origin "$origin" | tail -1
done
dm-check --raw "$RAW" --model "$OUT/forecaster.joblib" --forecasts "$OUT/forecasts" || true
dm-train --raw "$RAW" --model "$OUT/forecaster.joblib"
dm-predict --raw "$RAW" --model "$OUT/forecaster.joblib" --out "$OUT/forecasts" --today 2026-11-24
head -9 "$OUT/forecasts/forecast_2026-W47.csv"
