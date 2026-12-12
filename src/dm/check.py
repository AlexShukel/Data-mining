"""Compare stored forecast files with the pickups that happened afterwards.

    dm-check [--raw data/raw] [--model models/forecaster.joblib] [--forecasts forecasts]

Prints one line per group: the error of the model, the error of the four-week mean on the same rows, and
how often the pickups fell inside the interval. Exit code 1 if the model is worse than the four-week mean
at the hubs or the campaign sites, which is the sign to look at the model."""
from __future__ import annotations

import argparse
import sys

from dm import deploy
from dm import panel as pn

WATCHED = ("hub", "campaign site")
MIN_WEEKS = 8  # fewer scored weeks than this say little


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--model", default="models/forecaster.joblib")
    ap.add_argument("--forecasts", default="forecasts")
    a = ap.parse_args()
    bundle = deploy.load(a.model)
    ext = pn.load_extracts(a.raw)
    series_map, _ = deploy.extend_series_map(bundle["series_map"], ext)
    _, summary = deploy.check(deploy.read_forecasts(a.forecasts), deploy.build_panel(ext, series_map),
                              bundle["groups"])
    if summary.empty:
        print("no stored forecast has a finished target week yet")
        return
    print(summary.round(2).to_string(index=False))
    worse = summary[summary["group"].isin(WATCHED) & (summary["target_weeks"] >= MIN_WEEKS)
                    & (summary["mae_model"] > summary["mae_mean_last_4_weeks"])]
    if len(worse):
        print("model worse than the four-week mean: " + ", ".join(worse["group"]))
        sys.exit(1)


if __name__ == "__main__":
    main()
