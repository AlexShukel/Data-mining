"""Forecast the next four weeks for every series and write the table to a CSV file.

    dm-predict [--raw data/raw] [--model models/forecaster.joblib] [--out forecasts] [--origin 2026-11-16]"""
from __future__ import annotations

import argparse
from pathlib import Path

from dm import deploy


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw", help="folder with the four extract files")
    ap.add_argument("--model", default="models/forecaster.joblib", help="file written by dm-train")
    ap.add_argument("--out", default="forecasts", help="folder for forecast_<year>-W<week>.csv")
    ap.add_argument("--origin", default=None,
                    help="Monday of the last known week (default: last complete week of the pickups)")
    ap.add_argument("--today", default=None, help="date the freshness check is made against (default: today)")
    a = ap.parse_args()
    table, warnings = deploy.forecast(deploy.load(a.model), a.raw, a.origin, a.today)
    for w in warnings:
        print(f"warning: {w}")
    origin = table["origin_week"].iloc[0]
    path = deploy.forecast_path(a.out, origin)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    table.to_csv(path, index=False)
    by_h = table.groupby("h")["forecast"].sum().round(0).astype(int).to_dict()
    print(f"origin week {origin.date()}: {table['series_id'].nunique()} series, "
          f"vehicles forecast by week ahead {by_h}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
