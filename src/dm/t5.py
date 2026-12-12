"""Course task 5 entry point: checks of the deployed forecaster on the real extracts. Writes aggregates only
(no row-level data, no city names, no label -> loc_id mapping) to report/t5/.

(1) The deployed forecaster is run by walk-forward over 2025 and 2026 exactly as it would run in use.
(2) The boosted trees are refitted every 1, 4, 13, 26 weeks and once a year, to see what retraining buys.
(3) The last weeks are replayed with the same functions the commands call: train, forecast weekly, check.

    python -m dm.t5 [--raw data/raw] [--out report/t5] [--jobs 8]"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402

from dm import baselines as bl  # noqa: E402
from dm import deploy  # noqa: E402
from dm import features as ft  # noqa: E402
from dm import models as md  # noqa: E402
from dm import panel as pn  # noqa: E402
from dm import viz  # noqa: E402
from dm.t2 import _key, _num, build_inputs  # noqa: E402
from dm.t4 import EVAL_SPLITS, _finish  # noqa: E402

CADENCES = {"every week": 1, "every 4 weeks": 4, "every 13 weeks": 13, "every 26 weeks": 26}
ONCE = "once, before the year"
REPLAY_WEEKS = 12  # forecast origins replayed with the deployed functions
SHOWN_WEEKS = 26   # weeks of history in the forecast figure


def _trees():
    return md.GBTModel(inputs=deploy.INPUTS, **deploy.TREE_SETTINGS)


def cadence_table(features: pd.DataFrame, jobs: int) -> pd.DataFrame:
    """MAE of the boosted trees per year and group for each retraining rhythm."""
    runs = [(name, EVAL_SPLITS, k) for name, k in CADENCES.items()]
    runs += [(ONCE, (split,), 10 ** 6) for split in EVAL_SPLITS]
    preds = Parallel(n_jobs=jobs)(delayed(md.walk_forward)(features, _trees, splits, k) for _, splits, k in runs)
    out = pd.concat([bl.score(p, ["split", "group"]).assign(retrained=name)
                     for (name, _, _), p in zip(runs, preds)], ignore_index=True)
    return out[["retrained", "split", "group", "n", "mae", "bias"]]


def deployed_scores(features: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, float]:
    """Walk-forward of the whole forecaster: error of the forecast, interval scores, and the share of rows
    where the interval had to be widened to hold the forecast."""
    pred = md.walk_forward(features, deploy.Forecaster)
    scores = bl.score(pred, ["split", "group"])
    iv = md.interval_scores(pred, ["split", "group"], lo="low", mid="forecast", hi="high")
    raw = md.walk_forward(features, lambda: md.ResidualInterval(
        md.CountGBT(inputs=deploy.INPUTS, **deploy.TREE_SETTINGS)))
    widened = float(((pred["low"] < raw["q10"].apply("floor")) | (pred["high"] > raw["q90"].apply("ceil"))).mean())
    return scores, iv, widened


def replay(raw_dir, weeks: int = REPLAY_WEEKS) -> tuple[pd.DataFrame, dict]:
    """The last `weeks` origins as they would have run: train, forecast every week, train again every
    REFIT_EVERY weeks, then check the stored files. Returns the check summary and the timings."""
    ext = pn.load_extracts(raw_dir)
    last = pn.last_complete_week(ext["pickups"]["day"].max())
    origins = [last - k * deploy.WEEK for k in range(weeks, 0, -1)]
    timing = {}
    with tempfile.TemporaryDirectory() as tmp:
        for i, origin in enumerate(origins):
            if i % md.REFIT_EVERY == 0:
                start = time.perf_counter()
                bundle = deploy.train(raw_dir, until=origin)
                path = deploy.save(bundle, Path(tmp) / "forecaster.joblib")
                timing["train_seconds"] = time.perf_counter() - start
                timing["model_file_mb"] = path.stat().st_size / 1e6
            start = time.perf_counter()
            table, _ = deploy.forecast(deploy.load(path), raw_dir, origin=origin)
            timing["forecast_seconds"] = time.perf_counter() - start
            table.to_csv(deploy.forecast_path(tmp, origin), index=False)
        stored = deploy.read_forecasts(tmp)
        series_map, _ = deploy.extend_series_map(bundle["series_map"], ext)
        _, summary = deploy.check(stored, deploy.build_panel(ext, series_map), bundle["groups"])
    return summary, timing


def newest_forecast(raw_dir) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """The forecast of the newest origin (labels only, no ids) and the recent weeks of the same series."""
    bundle = deploy.train(raw_dir)
    table, _ = deploy.forecast(bundle, raw_dir, today=pd.Timestamp(bundle["meta"]["last_week"]) + 2 * deploy.WEEK)
    ext = pn.load_extracts(raw_dir)
    panel = deploy.build_panel(ext, bundle["series_map"])
    recent = panel[panel["week_start"] > panel["week_start"].max() - SHOWN_WEEKS * deploy.WEEK]
    recent = recent.assign(label=recent["series_id"].map(bundle["labels"]))[["label", "week_start", "vehicles"]]
    return table.drop(columns="series_id"), recent, bundle["meta"]


def fig_forecast(table: pd.DataFrame, recent: pd.DataFrame, labels, path: Path | None = None):
    """What the user sees: the last weeks of a series, then the forecast of four weeks with its interval."""
    viz.use_style()
    fig, axes = plt.subplots(1, len(labels), figsize=(3.3 * len(labels), 2.7), squeeze=False)
    for ax, label in zip(axes[0], labels):
        past = recent[recent["label"] == label].sort_values("week_start")
        f = table[table["label"] == label].sort_values("h")
        ax.plot(past["week_start"], past["vehicles"], color="#333333", linewidth=1.0, label="actual")
        ax.fill_between(f["target_week"], f["low"], f["high"], color=viz.PALETTE[0], alpha=0.2, linewidth=0,
                        label="low to high")
        ax.plot(f["target_week"], f["forecast"], color=viz.PALETTE[0], marker="o", markersize=3, label="forecast")
        ax.plot(f["target_week"], f["mean_last_4_weeks"], color=viz.OTHER, linestyle="--",
                label="mean of last 4 weeks")
        ax.set_title(label)
        ax.set_ylim(0)
        ax.tick_params(axis="x", labelrotation=30, labelsize=7)
    axes[0][0].set_ylabel("vehicles per week")
    axes[0][0].legend(fontsize=7)
    return _finish(fig, path)


def shown_labels(table: pd.DataFrame, n_sites: int = 1) -> list[str]:
    """The hubs and the campaign site(s) with the largest forecast."""
    hubs = sorted(table.loc[table["group"] == "hub", "label"].unique())
    sites = (table[table["group"] == "campaign site"].groupby("label")["forecast"].sum()
             .nlargest(n_sites).index.tolist())
    return hubs + sites


def build_numbers(tables, widened, timing, meta) -> dict:
    n = {"interval_widened_share": widened, **timing, "train_rows": meta["rows"], "series": meta["series"],
         "last_week": meta["last_week"], "versions": meta["versions"], "replay_weeks": REPLAY_WEEKS}
    for r in tables["deployed_scores"].itertuples():
        n[f"mae_{r.split}_{_key(r.group)}"] = r.mae
    for r in tables["deployed_interval"].itertuples():
        for col in ("inside", "above", "below", "width"):
            n[f"interval_{col}_{r.split}_{_key(r.group)}"] = getattr(r, col)
    for r in tables["retraining"].itertuples():
        n[f"retrain_{r.retrained.replace(' ', '_').replace(',', '')}_{r.split}_{_key(r.group)}"] = r.mae
    for r in tables["replay_check"].itertuples():
        n[f"replay_{_key(r.group)}"] = {"target_weeks": r.target_weeks, "mae_model": r.mae_model,
                                         "mae_mean_last_4_weeks": r.mae_mean_last_4_weeks,
                                         "inside": r.inside, "above": r.above}
    def plain(v):
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return v if isinstance(v, str) else _num(v)
    return {k: plain(v) for k, v in n.items()}


def compute(raw_dir, jobs: int = 8) -> dict:
    inp = build_inputs(raw_dir)
    features = ft.build_feature_table(inp["panel"], inp["ob_clean"], inp["series_map"])
    scores, iv, widened = deployed_scores(features)
    summary, timing = replay(raw_dir)
    table, recent, meta = newest_forecast(raw_dir)
    tables = {"deployed_scores": scores, "deployed_interval": iv,
              "retraining": cadence_table(features, jobs), "replay_check": summary,
              "newest_forecast_hubs": table[table["group"] == "hub"]}
    return {"tables": tables, "numbers": build_numbers(tables, widened, timing, meta),
            "forecast": table, "recent": recent, "meta": meta}


def run(raw_dir, out_dir, jobs: int = 8) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = compute(raw_dir, jobs)
    for name, df in res["tables"].items():
        df.to_csv(out / f"{name}.csv", index=False, float_format="%.4f")
    fig_forecast(res["forecast"], res["recent"], shown_labels(res["forecast"]), out / "fig_forecast.pdf")
    (out / "numbers.json").write_text(json.dumps(res["numbers"], indent=2, ensure_ascii=False) + "\n")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="report/t5")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    res = run(a.raw, a.out, a.jobs)
    t = res["tables"]
    wide = t["retraining"].pivot_table(index="retrained", columns=["split", "group"], values="mae", sort=False)
    print(wide.round(1).to_string())
    print(t["deployed_interval"].round(2).to_string(index=False))
    print(t["replay_check"].round(2).to_string(index=False))
    print({k: v for k, v in res["numbers"].items() if k.endswith(("seconds", "mb", "share"))})


if __name__ == "__main__":
    main()
