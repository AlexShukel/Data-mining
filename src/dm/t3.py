"""Course task 3 entry point: feature table and exploratory statistics on the real extracts. Writes the
feature table to the (git-ignored) processed directory and aggregates only (no row-level data, no city
names, no label -> loc_id mapping) to report/t3/.

    python -m dm.t3 [--raw data/raw] [--out report/t3] [--processed data/processed]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from dm import eda, viz  # noqa: E402
from dm import features as ft  # noqa: E402
from dm.t2 import (GROUP_TITLES, GROUPS, SPLITS, _key, _num, build_inputs,  # noqa: E402
                   series_labels)

GROUP_COLORS = {"hub": viz.HUB, "campaign site": viz.CAMPAIGN, "country aggregate": viz.PALETTE[2]}
AC_LAGS = (1, 4, 52)
AC_VALIDATION_LAGS = (1, 4)
NOISE_FLOOR_INPUT = "max_13"
# inputs whose pooled within-series rank correlation goes to numbers.json for every group
WITHIN_SERIES_KEYS = ("max_13", "mean_4", "veh_w0", "same_week_last_year", "req_known",
                      "deliv_mean_4", "holiday_days")
# name: (family, plain phrase, why it is known at the origin)
INPUTS = {
    "veh_w0": ("past pickups", "pickups in the last week", "pickups up to the origin Sunday"),
    "veh_w1": ("past pickups", "pickups 2 weeks back", "past pickups"),
    "veh_w2": ("past pickups", "pickups 3 weeks back", "past pickups"),
    "veh_w3": ("past pickups", "pickups 4 weeks back", "past pickups"),
    "mean_4": ("past pickups", "mean of the last 4 weeks", "past pickups only"),
    "mean_13": ("past pickups", "mean of the last 13 weeks", "past pickups only"),
    "std_13": ("past pickups", "spread of the last 13 weeks", "past pickups only"),
    "max_13": ("past pickups", "largest of the last 13 weeks", "past pickups only"),
    "zero_share_13": ("past pickups", "share of empty weeks in the last 13", "past pickups only"),
    "weeks_since_pickup": ("past pickups", "weeks since the last pickup", "past pickups only"),
    "same_week_last_year": ("past pickups", "same week last year", "a year-old pickup count"),
    "deliv_w0": ("deliveries", "deliveries in the last week", "deliveries up to the origin Sunday"),
    "deliv_mean_4": ("deliveries", "mean deliveries of the last 4 weeks", "past deliveries only"),
    "req_known": ("requests", "requests already known for the target week",
                  "only requests submitted by the origin Sunday"),
    "req_w0": ("requests", "requests of the last week",
               "only requests submitted by the origin Sunday"),
    "woy_sin": ("calendar", "position in the year (sine part)", "the target week number is fixed"),
    "woy_cos": ("calendar", "position in the year (cosine part)",
                "the target week number is fixed"),
    "holiday_days": ("calendar", "public holidays in the target week",
                     "holiday calendars are published"),
    "h": ("horizon", "weeks ahead", "chosen by the forecaster"),
}
LABEL_INPUTS = {
    "country": ("static", "country of the location or country group",
                "fixed property of the series"),
    "kind": ("static", "location series or country remainder series",
             "fixed property of the series"),
}


def feature_list() -> pd.DataFrame:
    """One row per model input (FEATURES) plus the label columns country and kind."""
    spec = {**INPUTS, **LABEL_INPUTS}
    assert set(INPUTS) == set(ft.FEATURES)
    return pd.DataFrame([{"name": k, "family": f, "meaning": p[0].upper() + p[1:] + ".",
                          "known_at_origin": f"yes, {why}"} for k, (f, p, why) in spec.items()])


def table_size(features: pd.DataFrame) -> pd.DataFrame:
    """Rows, series and rows with any NaN input per split and group (with `all` margins)."""
    nan = features[ft.FEATURES].isna().any(axis=1)
    rows = []
    for split in ("all",) + SPLITS:
        for group in ("all",) + GROUPS:
            m = ((features["split"] == split) if split != "all" else True) & (
                (features["group"] == group) if group != "all" else True)
            m = pd.Series(m, index=features.index) if not isinstance(m, pd.Series) else m
            if not m.any():
                continue
            rows.append({"split": split, "group": group, "rows": int(m.sum()),
                         "series": int(features.loc[m, "series_id"].nunique()),
                         "inputs": len(ft.FEATURES), "rows_with_nan_input": int((m & nan).sum())})
    return pd.DataFrame(rows)


def fig_distribution(panel: pd.DataFrame, path: Path) -> None:
    viz.use_style()
    d = panel[panel["split"].isin(eda.ANALYSIS) & (panel["group"] != "country aggregate")]
    v = d.loc[d["vehicles"] > 0, "vehicles"].to_numpy(dtype=float)
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.8))
    axes[0].hist(v, bins=40, color=viz.HUB)
    axes[0].set_xlabel("vehicles picked up in a week")
    axes[0].set_title("Raw counts", fontsize=9)
    axes[1].hist(np.log1p(v), bins=40, color=viz.HUB)
    axes[1].set_xlabel("log(1 + vehicles picked up in a week)")
    axes[1].set_title("After the log", fontsize=9)
    axes[0].set_ylabel("location-weeks")
    viz.thousands(axes[0])
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_seasonality(si: pd.DataFrame, path: Path) -> None:
    viz.use_style()
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ax.plot(si["iso_week"], si["index"], color=viz.HUB)
    ax.axhline(1.0, color=viz.OTHER, lw=0.9, ls="--")
    ax.set_xlabel("week of the year (2025)")
    ax.set_ylabel("pickups vs an average week")
    ax.set_xlim(1, 52)
    ax.set_ylim(bottom=0)
    ax.set_title("Hubs: seasonal index", fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_autocorrelation(ac: pd.DataFrame, path: Path) -> None:
    viz.use_style()
    fig, ax = plt.subplots(figsize=(7, 2.8))
    pos = {lag: i for i, lag in enumerate(eda.LAGS)}
    for g in GROUPS:
        d = ac[ac["group"] == g].sort_values("lag")
        if d.empty:
            continue
        ax.plot(d["lag"].map(pos), d["median_r"], marker="o", color=GROUP_COLORS[g],
                label=GROUP_TITLES[g])
    ax.set_xticks(list(pos.values()), [str(k) for k in pos])
    ax.set_xlabel("weeks back")
    ax.set_ylabel("median correlation")
    ax.axhline(0, color=viz.OTHER, lw=0.8)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_relevance(rel: pd.DataFrame, path: Path, top: int = 10) -> None:
    viz.use_style()
    pooled = rel[(rel["h"] == "all") & (rel["feature"] != "h")]
    groups = [g for g in GROUPS if g in set(pooled["group"])]
    # about 5 x 6 inches: the labels print larger when the report shows it at 2/3 of the text width
    fig, axes = plt.subplots(len(groups), 1, figsize=(5, 2.0 * len(groups)), squeeze=False)
    for ax, g in zip(axes[:, 0], groups):
        d = pooled[pooled["group"] == g].nlargest(top, "mi").iloc[::-1]
        ax.barh([INPUTS[f][1] for f in d["feature"]], d["mi"], color=GROUP_COLORS[g])
        ax.set_title(GROUP_TITLES[g], fontsize=9)
        ax.tick_params(axis="y", labelsize=8)
    axes[-1, 0].set_xlabel("mutual information with the pickups\n(higher = more informative)")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _flat(prefix: str, df: pd.DataFrame, cols, key="group") -> dict:
    return {f"{prefix}_{_key(r[key])}_{c}": r[c] for _, r in df.iterrows() for c in cols}


def build_numbers(features, tables, unknown) -> dict:
    n: dict = {"n_inputs": len(ft.FEATURES), "feature_rows_total": len(features),
               "feature_rows_with_nan_input": int(features[ft.FEATURES].isna().any(axis=1).sum())}
    for s in SPLITS:
        if (features["split"] == s).any():
            n[f"feature_rows_{s}"] = int((features["split"] == s).sum())
    n.update(_flat("distribution", tables["distribution"],
                   ["rows", "zero_share", "median", "q1", "q3", "mean", "max", "skew", "skew_log"]))
    for r in tables["level_by_split"].itertuples():
        for c in ("series_weeks", "mean_vehicles", "zero_share"):
            n[f"level_{_key(r.group)}_{r.split}_{c}"] = getattr(r, c)
    for r in tables["autocorrelation"].itertuples():
        if r.lag in AC_LAGS:
            n[f"autocorrelation_{_key(r.group)}_lag{r.lag}"] = r.median_r
    si = tables["seasonal_index"].dropna(subset=["index"])
    if len(si):
        hi, lo = si.loc[si["index"].idxmax()], si.loc[si["index"].idxmin()]
        n.update({"seasonal_index_highest_week": int(hi["iso_week"]), "seasonal_index_highest_value": hi["index"],
                  "seasonal_index_lowest_week": int(lo["iso_week"]), "seasonal_index_lowest_value": lo["index"]})
    n.update(_flat("holiday_effect", tables["holiday_effect"],
                   [f"{a}_{k}" for a in ("mean_y", "n") for k in ("0", "1", "2plus")]))
    n.update(_flat("outliers", tables["outliers"], [c for c in tables["outliers"].columns if c != "group"]))
    for g, d in tables["backhaul_summary"].groupby("group"):
        best = d.loc[d["median_r"].idxmax()]
        n[f"backhaul_{_key(g)}_best_lag"] = int(best["lag"])
        n[f"backhaul_{_key(g)}_best_median_r"] = best["median_r"]
        n[f"backhaul_{_key(g)}_series"] = int(best["series"])
    rel = tables["feature_relevance"]
    pooled = rel[(rel["h"] == "all") & (rel["feature"] != "h")]  # `h` is constant within a horizon
    for g in [*GROUPS, "all"]:
        d = pooled[pooled["group"] == g].dropna(subset=["mi"]).nlargest(5, "mi")
        for i, r in enumerate(d.itertuples(), 1):
            for c, v in (("feature", r.feature), ("mi", r.mi), ("spearman", r.spearman)):
                n[f"relevance_{_key(g)}_top{i}_{c}"] = v
        n[f"relevance_{_key(g)}_top5"] = [
            f"{r.feature} ({INPUTS[r.feature][1]}): mi {r.mi:.3f}, spearman {_num(r.spearman)}"
            for r in d.itertuples()]
    least = pooled[pooled["group"] == "all"].nsmallest(3, "mi")
    n["relevance_all_least_informative"] = [f"{r.feature}: mi {r.mi:.3f}" for r in least.itertuples()]
    rp = tables["redundant_pairs"]
    n["redundant_pairs"] = [f"{r.feature_a} ~ {r.feature_b}: spearman {r.spearman:.3f}" for r in rp.itertuples()]
    n["redundant_pairs_count"] = len(rp)
    n["countries_without_holiday_calendar"] = unknown
    n.update(supporting_numbers(tables))
    return {k: ([_num(i) for i in v] if isinstance(v, list) else _num(v)) for k, v in n.items()}


def supporting_numbers(tables) -> dict:
    """Flat keys of the statistics that separate week-to-week information from level differences:
    autocorrelation inside the validation year, within-series rank correlation (top five per group
    and selected inputs), the shuffled-input noise floor of the MI (mean over the horizons, and at
    h = 1 alone for one-week scores), holiday effect in 2025 only."""
    n: dict = {}
    for r in tables["autocorrelation_validation"].itertuples():
        if r.lag in AC_VALIDATION_LAGS:
            n[f"autocorrelation_validation_{_key(r.group)}_lag{r.lag}"] = r.median_r
    ws = tables["relevance_within_series"]
    pooled = ws[(ws["h"] == "all") & (ws["feature"] != "h")]
    for g in [*GROUPS, "all"]:
        d = pooled[pooled["group"] == g].dropna(subset=["median_spearman"])
        for i, r in enumerate(d.nlargest(5, "median_spearman").itertuples(), 1):
            n[f"within_series_{_key(g)}_top{i}_feature"] = r.feature
            n[f"within_series_{_key(g)}_top{i}_median_spearman"] = r.median_spearman
        val = d.set_index("feature")["median_spearman"]
        for f in WITHIN_SERIES_KEYS:
            if f in val.index:
                n[f"within_series_{_key(g)}_{f}"] = val[f]
    nf = tables["relevance_noise_floor"]
    n["noise_floor_feature"] = NOISE_FLOOR_INPUT
    n["noise_floor_n_shuffles"] = int(nf["n_shuffles"].iloc[0]) if len(nf) else 0
    n.update(_flat("noise_floor", nf, ["mean_mi", "max_mi"]))
    n.update(_flat("noise_floor_h1", tables["relevance_noise_floor_h1"], ["mean_mi", "max_mi"]))
    n.update(_flat("holiday_effect_validation", tables["holiday_effect_validation"],
                   [f"{a}_{k}" for a in ("mean_y", "n") for k in ("0", "1", "2plus")]))
    return n


def run(raw_dir, out_dir, processed_dir) -> dict:
    out, proc = Path(out_dir), Path(processed_dir)
    out.mkdir(parents=True, exist_ok=True)
    proc.mkdir(parents=True, exist_ok=True)
    inp = build_inputs(raw_dir)
    panel, groups = inp["panel"], inp["groups"]
    panel = panel.assign(group=panel["series_id"].map(groups))
    labels = series_labels(panel, groups)

    features = ft.build_feature_table(panel, inp["ob_clean"], inp["series_map"])
    features.to_parquet(proc / "features.parquet", index=False)

    bh = eda.backhaul_lead(panel)
    tables = {
        "distribution": eda.distribution_summary(panel), "level_by_split": eda.level_by_split(panel),
        "autocorrelation": eda.autocorrelation(panel), "seasonal_index": eda.seasonal_index(panel),
        "holiday_effect": eda.holiday_effect(features), "outliers": eda.outlier_weeks(panel),
        "backhaul_summary": eda.backhaul_summary(bh),
        "feature_relevance": eda.feature_relevance(features, ft.FEATURES),
        "redundant_pairs": eda.redundant_pairs(features, ft.FEATURES),
        "feature_table_size": table_size(features),
        "autocorrelation_validation": eda.autocorrelation(panel, period="validation"),
        "relevance_within_series": eda.within_series_relevance(features, ft.FEATURES),
        "relevance_noise_floor": eda.relevance_noise_floor(features, NOISE_FLOOR_INPUT),
        "relevance_noise_floor_h1": eda.relevance_noise_floor(features, NOISE_FLOOR_INPUT,
                                                              horizons=[1]),
        "holiday_effect_validation": eda.holiday_effect(features, splits=("validation",))}
    for name, df in tables.items():
        df.round(4).to_csv(out / f"{name}.csv", index=False)
    feature_list().to_csv(out / "feature_list.csv", index=False)
    by_series = bh.assign(series=bh["series_id"].map(labels)).drop(columns="series_id")
    by_series[["series", "group", "lag", "r"]].round(4).to_csv(out / "backhaul_by_series.csv", index=False)

    fig_distribution(panel, out / "fig_distribution.pdf")
    fig_seasonality(tables["seasonal_index"], out / "fig_seasonality.pdf")
    fig_autocorrelation(tables["autocorrelation"], out / "fig_autocorrelation.pdf")
    fig_relevance(tables["feature_relevance"], out / "fig_relevance.pdf")

    unknown = ft.unknown_holiday_countries(features["country"].dropna().unique())
    numbers = build_numbers(features, tables, unknown)
    (out / "numbers.json").write_text(json.dumps(numbers, indent=2, ensure_ascii=False) + "\n")
    return numbers


def print_summary(n: dict) -> None:
    per_split = ", ".join(f"{s} {n[f'feature_rows_{s}']}" for s in SPLITS if f'feature_rows_{s}' in n)
    print(f"feature table: {n['feature_rows_total']} rows ({per_split}),"
          f" {n['n_inputs']} inputs, {n['feature_rows_with_nan_input']} rows with a NaN input")
    for g in GROUPS:
        if f"distribution_{_key(g)}_median" in n:
            print(f"{g}: median non-zero week {n[f'distribution_{_key(g)}_median']}, zero share "
                  f"{n[f'distribution_{_key(g)}_zero_share']}, skew {n[f'distribution_{_key(g)}_skew']} -> "
                  f"{n[f'distribution_{_key(g)}_skew_log']} after log")
        print(f"  top inputs: {n.get(f'relevance_{_key(g)}_top5')}")
    print(f"seasonal index peak week {n.get('seasonal_index_highest_week')}, "
          f"low week {n.get('seasonal_index_lowest_week')}")
    print(f"redundant pairs: {n['redundant_pairs_count']}; no holiday calendar: "
          f"{n['countries_without_holiday_calendar']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="report/t3")
    ap.add_argument("--processed", default="data/processed")
    a = ap.parse_args()
    print_summary(run(a.raw, a.out, a.processed))


if __name__ == "__main__":
    main()
