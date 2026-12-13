"""Entry point: the whole loop of the forecaster on the made-up sample data in data/sample.

    python demo.py [--raw data/sample] [--out demo-output]

Steps: train on the weeks up to the end of August 2026, forecast nine weeks one by one as if they arrived
week by week, compare the stored forecasts with what happened, train again on everything and forecast the
newest week. The numbers of the sample data mean nothing; the results of the project are in the reports
and in the saved outputs of the notebooks."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))  # works without installing the package

import pandas as pd

from dm import deploy
from dm import panel as pn

FIRST_ORIGIN = "2026-08-31"
REPLAYED_WEEKS = 9
TODAY = "2026-11-24"  # the sample data ends on 2026-11-22


def write_forecast(bundle: dict, raw: str, out: Path, origin: str | None = None, today: str | None = None):
    table, warnings = deploy.forecast(bundle, raw, origin, today)
    for w in warnings:
        print(f"  warning: {w}")
    path = deploy.forecast_path(out, table["origin_week"].iloc[0])
    table.to_csv(path, index=False)
    print(f"  origin week {table['origin_week'].iloc[0].date()}: "
          f"{table['forecast'].sum():.0f} vehicles forecast over four weeks -> {Path(path).name}")
    return table


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/sample", help="folder with the four extract files")
    ap.add_argument("--out", default="demo-output", help="folder for the model file and the forecasts")
    a = ap.parse_args()
    out = Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    forecasts = out / "forecasts"
    forecasts.mkdir(parents=True)

    print(f"1. Train on the weeks up to {FIRST_ORIGIN}")
    bundle = deploy.train(a.raw, FIRST_ORIGIN)
    meta = bundle["meta"]
    print(f"  {meta['rows']} rows, {meta['series']} series {meta['series_by_group']}")
    deploy.save(bundle, out / "forecaster.joblib")

    print(f"2. Forecast {REPLAYED_WEEKS} weeks one by one")
    for origin in pd.date_range(FIRST_ORIGIN, periods=REPLAYED_WEEKS, freq="7D"):
        write_forecast(bundle, a.raw, forecasts, origin=str(origin.date()))

    print("3. Compare the stored forecasts with the pickups that happened (MAE in vehicles)")
    ext = pn.load_extracts(a.raw)
    series_map, _ = deploy.extend_series_map(bundle["series_map"], ext)
    _, summary = deploy.check(deploy.read_forecasts(forecasts), deploy.build_panel(ext, series_map),
                              bundle["groups"])
    print(summary.to_string(index=False, float_format="%.2f"))

    print("4. Train again on everything and forecast the newest week")
    bundle = deploy.train(a.raw)
    deploy.save(bundle, out / "forecaster.joblib")
    table = write_forecast(bundle, a.raw, forecasts, today=TODAY)
    print(table.head(8).to_string(index=False, float_format="%.2f"))


if __name__ == "__main__":
    main()
