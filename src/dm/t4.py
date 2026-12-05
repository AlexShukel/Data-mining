"""Course task 4 entry point: fits and scores the forecast models on the real extracts. Writes aggregates
only (no row-level data, no city names, no label -> loc_id mapping) to report/t4/.

Order of the run: (1) settings of every model family are chosen on the 2025 weeks (validation) only;
(2) the chosen models forecast 2025 and 2026 by walk-forward; (3) 2026 (test) is scored once.

    python -m dm.t4 [--raw data/raw] [--out report/t4] [--jobs 8]"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from dm import baselines as bl  # noqa: E402
from dm import features as ft  # noqa: E402
from dm import models as md  # noqa: E402
from dm import viz  # noqa: E402
from dm.t2 import GROUP_TITLES, GROUPS, _key, _num, build_inputs, series_labels  # noqa: E402

EVAL_SPLITS = ("validation", "test")
RULES = ("recent_mean", "seasonal_naive", "order_book", "zero")
RULE_NAMES = {"recent_mean": "mean of last 4 weeks", "seasonal_naive": "same week last year",
              "order_book": "known requests", "zero": "zero forecast"}
MODELS = ("ridge", "gbt", "nn", "two_part", "gbt_count")
MODEL_NAMES = {"ridge": "linear (ridge)", "gbt": "boosted trees", "nn": "neural network",
               "two_part": "two-part trees", "gbt_count": "trees on counts"}
GRIDS = {
    "ridge": [{"alpha": a} for a in (1.0, 10.0, 100.0, 1000.0, 10000.0, 100000.0)],
    "gbt": [{"learning_rate": lr, "max_leaf_nodes": leaves, "min_samples_leaf": leaf}
            for lr, leaves, leaf in itertools.product((0.03, 0.1), (4, 7, 15, 31), (20, 50, 100))],
    "nn": [{"hidden": hidden, "weight_decay": wd, "epochs": ep}
           for hidden, wd, ep in itertools.product(((32,), (64, 32), (128, 64)), (1e-4, 1e-2), (20, 40, 80))],
}
QUIET_2025 = 0.6  # a campaign site with at most this many vehicles a week in 2025 is "new in 2026"


def make(family: str, inputs, params: dict):
    """A factory of unfitted models of `family` ('two_part', 'gbt_count', 'interval' and 'quantile' take the tree settings)."""
    if family == "interval":
        return lambda: md.ResidualInterval(md.CountGBT(inputs=inputs, **params))
    cls = {"ridge": md.RidgeModel, "gbt": md.GBTModel, "nn": md.NNModel, "two_part": md.TwoPartModel,
           "quantile": md.QuantileGBT, "gbt_count": md.CountGBT}[family]
    return lambda: cls(inputs=inputs, **params)


def baseline_forecasts(inp: dict, features: pd.DataFrame) -> pd.DataFrame:
    """The three task-2 rules and a zero forecast on every evaluated week: rule, KEYS, actual, forecast."""
    ev_rows = features[features["split"].isin(EVAL_SPLITS)]
    weeks = sorted(ev_rows["target_week"].unique())
    ev = bl.evaluate(inp["panel"], inp["ob_clean"], inp["series_map"], weeks)
    ev = ev[ev["rule"].isin(RULES)]
    ev = pd.concat([ev, ev[ev["rule"] == "recent_mean"].assign(rule="zero", forecast=0.0)])
    split = ev_rows.drop_duplicates("target_week").set_index("target_week")["split"]
    return ev.assign(split=ev["target_week"].map(split), actual=ev["actual"].astype(float))


def best_rules(base: pd.DataFrame) -> dict[str, str]:
    """Per group, the rule with the lowest validation MAE: the bar every model is compared with."""
    s = bl.score(base[base["split"] == "validation"], ["group", "rule"])
    return {g: part.loc[part["mae"].idxmin(), "rule"] for g, part in s.groupby("group")}


def criterion(pred: pd.DataFrame, bar: pd.Series) -> float:
    """Mean over the three groups of MAE / MAE of the group's best rule (validation rows only)."""
    s = bl.score(pred[pred["split"] == "validation"], ["group"]).set_index("group")["mae"]
    return float((s / bar).mean())


def tune(features: pd.DataFrame, family: str, inputs, bar: pd.Series, jobs: int) -> pd.DataFrame:
    """One row per setting of GRIDS[family] with its validation MAE per group and the criterion."""
    def one(params):
        pred = md.walk_forward(features, make(family, inputs, params), eval_splits=("validation",))
        mae = bl.score(pred, ["group"]).set_index("group")["mae"]
        return {**{k: str(v) for k, v in params.items()},
                **{f"mae_{_key(g)}": mae[g] for g in GROUPS}, "criterion": criterion(pred, bar)}
    rows = Parallel(n_jobs=jobs)(delayed(one)(p) for p in GRIDS[family])
    return pd.DataFrame(rows).assign(chosen=lambda d: d["criterion"] == d["criterion"].min())


def chosen_params(family: str, table: pd.DataFrame) -> dict:
    return GRIDS[family][int(table["criterion"].idxmin())]


def whole_vehicles(df: pd.DataFrame) -> pd.DataFrame:
    """Pickups are whole vehicles: the low value is rounded down and the high value up."""
    return df.assign(q10=np.floor(df["q10"]), q90=np.ceil(df["q90"]))


def classifier_quality(two_part: pd.DataFrame, threshold: float = 0.5) -> pd.DataFrame:
    """How well the first part of the two-part model tells weeks with a pickup from empty weeks."""
    rows = []
    for (split, group), d in two_part.groupby(["split", "group"]):
        pos, flag = d["actual"] > 0, d["p_pickup"] >= threshold
        rows.append({"split": split, "group": group, "n": len(d), "share_pickup_weeks": pos.mean(),
                     "share_flagged": flag.mean(),
                     "flagged_with_pickup": (pos & flag).sum() / max(flag.sum(), 1),
                     "pickup_weeks_flagged": (pos & flag).sum() / max(pos.sum(), 1),
                     "auc": roc_auc_score(pos, d["p_pickup"]) if 0 < pos.sum() < len(d) else np.nan})
    return pd.DataFrame(rows)


def hindsight_table(preds: pd.DataFrame, panel: pd.DataFrame) -> pd.DataFrame:
    """2026 scores of the campaign sites, split by whether the site was already loading in 2025."""
    level = panel[panel["split"] == "validation"].groupby("series_id")["vehicles"].mean()
    d = preds[(preds["split"] == "test") & (preds["group"] == "campaign site")].copy()
    d["sites"] = np.where(d["series_id"].map(level) <= QUIET_2025, "new in 2026", "active in 2025")
    out = bl.score(d, ["sites", "rule"])
    n = d.drop_duplicates("series_id").groupby("sites").size()
    return out.assign(series=out["sites"].map(n))


def _finish(fig, path):
    """Save and close when a path is given; otherwise return the figure (notebooks show it)."""
    fig.tight_layout()
    if path is None:
        return fig
    fig.savefig(path)
    plt.close(fig)


def fig_scores(scores: pd.DataFrame, best: dict, path: Path | None = None):
    """MAE per group: the group's best simple rule against the four models, 2025 and 2026."""
    viz.use_style()
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.3))
    for ax, g in zip(axes, GROUPS):
        names = [best[g], *MODELS]
        x = np.arange(len(names))
        for k, (split, label, color) in enumerate((("validation", "2025 (validation)", viz.PALETTE[0]),
                                                   ("test", "2026 (test)", viz.PALETTE[1]))):
            s = scores[(scores["group"] == g) & (scores["split"] == split)].set_index("rule")["mae"]
            ax.bar(x + (k - 0.5) * 0.38, [s[n] for n in names], width=0.36, color=color, label=label)
        ax.set_xticks(x, ["best rule" if n == best[g] else MODEL_NAMES[n].replace(" ", "\n", 1)
                          for n in names], fontsize=7)
        ax.set_title(GROUP_TITLES[g])
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("mean absolute error, vehicles")
    axes[0].legend(fontsize=8)
    return _finish(fig, path)


def fig_hub_quarters(by_quarter: pd.DataFrame, best_rule: str, path: Path | None = None):
    """Hub MAE by quarter: best simple rule against the boosted trees."""
    viz.use_style()
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    for rule, label, color in ((best_rule, RULE_NAMES[best_rule], viz.OTHER),
                               ("gbt", MODEL_NAMES["gbt"], viz.PALETTE[0])):
        d = by_quarter[by_quarter["rule"] == rule].sort_values("quarter")
        ax.plot(d["quarter"], d["mae"], marker="o", color=color, label=label)
    ax.set_ylabel("mean absolute error, vehicles")
    ax.set_ylim(0)
    ax.legend(fontsize=8)
    return _finish(fig, path)


def fig_importance(imp: pd.DataFrame, path: Path | None = None, top: int = 8):
    """Rise of the 2025 error of the boosted trees when one input is shuffled, per group."""
    viz.use_style()
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.2))
    for ax, g in zip(axes, GROUPS):
        d = imp[imp["group"] == g].nlargest(top, "mae_rise").iloc[::-1]
        ax.barh(d["input"], d["mae_rise"], color=viz.PALETTE[0])
        ax.set_title(GROUP_TITLES[g])
        ax.set_xlabel("rise of the error, vehicles")
        ax.tick_params(axis="y", labelsize=8)
        ax.grid(axis="y", visible=False)
    return _finish(fig, path)


def fig_interval(quant: pd.DataFrame, labels: dict, path: Path | None = None):
    """One-week-ahead forecast of the two hubs: actual pickups, median and the 10 % to 90 % band."""
    viz.use_style()
    d = quant[(quant["group"] == "hub") & (quant["h"] == 1)]
    sids = sorted(d["series_id"].unique(), key=lambda s: labels[s])
    fig, axes = plt.subplots(len(sids), 1, figsize=(8.2, 2.3 * len(sids)), sharex=True, squeeze=False)
    for ax, sid in zip(axes[:, 0], sids):
        s = d[d["series_id"] == sid].sort_values("target_week")
        ax.fill_between(s["target_week"], s["q10"], s["q90"], color=viz.PALETTE[0], alpha=0.2,
                        linewidth=0, label="10 % to 90 % band")
        ax.plot(s["target_week"], s["q50"], color=viz.PALETTE[0], label="median forecast")
        ax.plot(s["target_week"], s["actual"], color="#333333", linewidth=1.0, label="actual")
        ax.set_title(labels[sid])
        ax.set_ylabel("vehicles")
    axes[0, 0].legend(fontsize=8, ncol=3)
    return _finish(fig, path)


def build_numbers(features, tables, best, chosen, inputs_choice) -> dict:
    n = {"rows_validation": int((features["split"] == "validation").sum()),
         "rows_test": int((features["split"] == "test").sum()),
         "refit_every_weeks": md.REFIT_EVERY,
         "n_inputs": len(inputs_choice["inputs"]), "inputs_choice": inputs_choice["name"],
         "criterion_16_inputs": inputs_choice["criterion_16"],
         "criterion_19_inputs": inputs_choice["criterion_19"]}
    for g in GROUPS:
        n[f"best_rule_{_key(g)}"] = best[g]
    for family, params in chosen.items():
        n[f"chosen_{family}"] = {k: (list(v) if isinstance(v, tuple) else v) for k, v in params.items()}
    sc = tables["scores_by_group"]
    for r in sc.itertuples():
        for col in ("mae", "mae_trucks", "bias", "wape"):
            n[f"{col}_{r.split}_{_key(r.group)}_{r.rule}"] = getattr(r, col)
    for r in tables["scores_by_group_h"].itertuples():
        n[f"mae_{r.split}_{_key(r.group)}_{r.rule}_h{r.h}"] = r.mae
    for r in tables["vs_best_rule"].itertuples():
        for col in ("diff", "lo", "hi"):
            n[f"vs_best_{col}_{r.split}_{_key(r.group)}_{r.rule}"] = getattr(r, col)
    for r in tables["intervals"].itertuples():
        for col in ("inside", "below", "above", "width", "pinball"):
            n[f"interval_{col}_{r.split}_{_key(r.group)}_{r.rule}"] = getattr(r, col)
    for r in tables["classifier"].itertuples():
        for col in ("share_pickup_weeks", "share_flagged", "flagged_with_pickup", "pickup_weeks_flagged",
                    "auc"):
            n[f"classifier_{col}_{r.split}_{_key(r.group)}"] = getattr(r, col)
    for r in tables["hub_by_quarter"].itertuples():
        n[f"hub_mae_{r.quarter}_{r.rule}"] = r.mae
    for r in tables["hindsight"].itertuples():
        n[f"hindsight_mae_{r.sites.replace(' ', '_')}_{r.rule}"] = r.mae
        n[f"hindsight_series_{r.sites.replace(' ', '_')}"] = int(r.series)
    imp = tables["importance"]
    for g in GROUPS:
        top = imp[imp["group"] == g].nlargest(3, "mae_rise")
        n[f"importance_top_{_key(g)}"] = top["input"].tolist()
        n[f"importance_top_rise_{_key(g)}"] = top["mae_rise"].tolist()
    return {k: ([_num(i) for i in v] if isinstance(v, list) else _num(v)) for k, v in n.items()}


def compute(raw_dir, jobs: int = 8) -> dict:
    """Everything of the task: {"tables", "numbers", "best", "chosen", "inputs", "quantiles", "labels"}."""
    inp = build_inputs(raw_dir)
    panel, groups = inp["panel"], inp["groups"]
    labels = series_labels(panel, groups)
    features = ft.build_feature_table(panel, inp["ob_clean"], inp["series_map"])

    base = baseline_forecasts(inp, features)
    best = best_rules(base)
    val_mae = bl.score(base[base["split"] == "validation"], ["group", "rule"]).set_index(["group", "rule"])["mae"]
    bar = pd.Series({g: val_mae[(g, best[g])] for g in GROUPS})

    # (1) settings, on 2025 only: trees first, then the input list, then the other two families
    tuning = {"gbt": tune(features, "gbt", md.BASE_INPUTS, bar, jobs)}
    chosen = {"gbt": chosen_params("gbt", tuning["gbt"])}
    crit = {}
    for name, inputs in (("16", md.BASE_INPUTS), ("19", ft.FEATURES)):
        pred = md.walk_forward(features, make("gbt", inputs, chosen["gbt"]), eval_splits=("validation",))
        mae = bl.score(pred, ["group"]).set_index("group")["mae"]
        crit[name] = {"inputs": name, **{f"mae_{_key(g)}": mae[g] for g in GROUPS},
                      "criterion": criterion(pred, bar)}
    use_19 = crit["19"]["criterion"] < crit["16"]["criterion"]
    inputs = list(ft.FEATURES) if use_19 else list(md.BASE_INPUTS)
    inputs_choice = {"name": "19" if use_19 else "16", "inputs": inputs,
                     "criterion_16": crit["16"]["criterion"], "criterion_19": crit["19"]["criterion"]}
    for family in ("ridge", "nn"):
        tuning[family] = tune(features, family, inputs, bar, jobs)
        chosen[family] = chosen_params(family, tuning[family])

    # (2) walk-forward over 2025 and 2026 with the chosen settings
    specs = {"ridge": make("ridge", inputs, chosen["ridge"]), "gbt": make("gbt", inputs, chosen["gbt"]),
             "nn": make("nn", inputs, chosen["nn"]), "two_part": make("two_part", inputs, chosen["gbt"]),
             "gbt_count": make("gbt_count", inputs, chosen["gbt"]),
             "interval": make("interval", inputs, chosen["gbt"]),
             "quantile": make("quantile", inputs, chosen["gbt"])}
    results = dict(zip(specs, Parallel(n_jobs=min(jobs, len(specs)))(
        delayed(md.walk_forward)(features, mk, EVAL_SPLITS, md.REFIT_EVERY, name == "gbt")
        for name, mk in specs.items())))
    results["gbt"], gbt_fits = results["gbt"]

    # (3) scores
    cols = ["rule", *md.KEYS, "actual", "forecast"]
    preds = pd.concat([base[cols]] + [results[m].assign(rule=m)[cols] for m in MODELS], ignore_index=True)
    reference = {g: base[(base["rule"] == best[g]) & (base["group"] == g)] for g in GROUPS}
    vs = []
    for m in MODELS:
        for split in EVAL_SPLITS:
            for g in GROUPS:
                a = results[m][(results[m]["split"] == split) & (results[m]["group"] == g)]
                b = reference[g][reference[g]["split"] == split]
                vs.append(md.bootstrap_mae_diff(a, b).assign(split=split, rule=m, reference=best[g]))
    quant = whole_vehicles(results["interval"])
    ref_q = whole_vehicles(md.recent_quantiles(panel, quant[md.KEYS + ["actual"]]).dropna(subset=["q10"]))
    intervals = pd.concat([
        md.interval_scores(quant, ["split", "group"]).assign(rule="model_errors"),
        md.interval_scores(whole_vehicles(results["quantile"]), ["split", "group"]).assign(
            rule="quantile_trees"),
        md.interval_scores(ref_q, ["split", "group"]).assign(rule="last_13_weeks")])
    hub = preds[(preds["group"] == "hub") & preds["rule"].isin([best["hub"], "gbt"])]
    iso = hub["target_week"].dt.isocalendar()  # quarters of 13 ISO weeks (week 53 goes to Q4)
    hub = hub.assign(quarter=iso["year"].astype(str) + "Q" + (((iso["week"] - 1) // 13).clip(upper=3) + 1).astype(str))
    tables = {
        "scores_by_group": bl.score(preds, ["split", "group", "rule"]),
        "scores_by_group_h": bl.score(preds, ["split", "group", "rule", "h"]),
        "scores_by_series": bl.score(preds.assign(series=preds["series_id"].map(labels)),
                                     ["split", "group", "series", "rule"]),
        "vs_best_rule": pd.concat(vs, ignore_index=True),
        "intervals": intervals.reset_index(drop=True),
        "classifier": classifier_quality(results["two_part"]),
        "hub_by_quarter": bl.score(hub, ["quarter", "rule"]),
        "hindsight": hindsight_table(preds, panel),
        "importance": md.permutation_importance(features, gbt_fits, inputs + md.CATEGORICAL),
        "inputs_16_vs_19": pd.DataFrame(crit.values()),
        **{f"tuning_{k}": v for k, v in tuning.items()},
    }
    numbers = build_numbers(features, tables, best, chosen, inputs_choice)
    return {"tables": tables, "numbers": numbers, "best": best, "chosen": chosen, "inputs": inputs,
            "quantiles": quant, "labels": labels}


def run(raw_dir, out_dir, jobs: int = 8) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = compute(raw_dir, jobs)
    tables, best = res["tables"], res["best"]
    for name, df in tables.items():
        df.round(4).to_csv(out / f"{name}.csv", index=False)
    fig_scores(tables["scores_by_group"], best, out / "fig_scores.pdf")
    fig_hub_quarters(tables["hub_by_quarter"], best["hub"], out / "fig_hub_quarters.pdf")
    fig_importance(tables["importance"], out / "fig_importance.pdf")
    fig_interval(res["quantiles"], res["labels"], out / "fig_interval.pdf")
    (out / "numbers.json").write_text(json.dumps(res["numbers"], indent=2, ensure_ascii=False) + "\n")
    return res["numbers"]


def print_summary(n: dict) -> None:
    print(f"inputs: {n['n_inputs']}; chosen: " + ", ".join(
        f"{k[7:]}={v}" for k, v in n.items() if k.startswith("chosen_")))
    for split in EVAL_SPLITS:
        for g in GROUPS:
            best = n[f"best_rule_{_key(g)}"]
            row = "  ".join(f"{m} {n[f'mae_{split}_{_key(g)}_{m}']:.1f}" for m in (best, *MODELS))
            print(f"{split:10s} {g:17s} {row}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="report/t4")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    print_summary(run(a.raw, a.out, a.jobs))


if __name__ == "__main__":
    main()
