"""Additions after the reports, for the project review: dimensionality reduction of the inputs (PCA),
clustering of the series, a second error measure (RMSE) for every model, and the loss curve of the
neural network. Writes aggregates only to report/extras/.

    python -m dm.extras [--raw data/raw] [--out report/extras] [--jobs 6]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score

from dm import features as ft
from dm import models as md
from dm import t4, viz
from dm.t2 import GROUP_TITLES, GROUPS, build_inputs

# Settings chosen in task 4 on the 2025 weeks (report/t4/numbers.json)
CHOSEN = {"gbt": {"learning_rate": 0.03, "max_leaf_nodes": 7, "min_samples_leaf": 50},
          "ridge": {"alpha": 1000.0},
          "nn": {"hidden": (128, 64), "weight_decay": 1e-4, "epochs": 20}}
INPUTS = list(ft.FEATURES)
MODELS = ("ridge", "gbt", "nn", "two_part", "gbt_count")
PROFILE = ["log_mean", "empty_share", "variation", "autocorrelation"]
COLORS = dict(zip(GROUPS, (viz.HUB, viz.CAMPAIGN, viz.OTHER)))


# ---------------------------------------------------------------- PCA of the inputs
def pca_inputs(features: pd.DataFrame) -> dict:
    """PCA of the numeric inputs. The scaling and the components are fitted on the training rows only;
    the validation rows are projected with them. Counts go through log(1 + count) first, as for the
    linear model and the network of task 4."""
    scaler = md.RidgeModel(inputs=INPUTS)
    train = features[features["split"] == "train"]
    shown = features[features["split"].isin(["train", "validation"])]
    n = len(INPUTS)
    pca = PCA().fit(scaler._fit_inputs(train)[:, :n])
    share = pca.explained_variance_ratio_
    variance = pd.DataFrame({"component": np.arange(1, n + 1), "share": share, "cumulative": share.cumsum()})
    loadings = pd.DataFrame(pca.components_[:4].T, index=INPUTS, columns=["PC1", "PC2", "PC3", "PC4"])
    scores = pd.DataFrame(pca.transform(scaler._inputs(shown)[:, :n])[:, :2], columns=["PC1", "PC2"])
    scores["group"] = shown["group"].to_numpy()
    return {"variance": variance, "loadings": loadings.rename_axis("input").reset_index(), "scores": scores}


def fig_pca(res: dict, path: Path | None = None):
    var, scores = res["variance"], res["scores"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.5, 3.8))
    a.bar(var["component"], var["share"], color=viz.HUB, width=0.7)
    a.plot(var["component"], var["cumulative"], color="#333", marker="o", ms=3, lw=1)
    a.axhline(0.9, color="#999", lw=0.8, ls="--")
    a.set(xlabel="component", ylabel="share of the variance", title="Variance by component (line: cumulative)")
    a.set_xticks(var["component"][::2])
    for g in reversed(GROUPS):
        part = scores[scores["group"] == g]
        b.scatter(part["PC1"], part["PC2"], s=4, alpha=0.35, color=COLORS[g], label=GROUP_TITLES[g], lw=0)
    b.set(xlabel=f"PC1 ({var['share'][0]:.0%})", ylabel=f"PC2 ({var['share'][1]:.0%})",
          title="Rows of 2023 to 2025 on the first two components")
    leg = b.legend(frameon=False, markerscale=3, fontsize=8)
    for h in leg.legend_handles:
        h.set_alpha(1)
    return _finish(fig, path)


# ---------------------------------------------------------------- clustering of the series
def series_profile(panel: pd.DataFrame, groups: pd.Series) -> pd.DataFrame:
    """Four numbers per series from the weeks before 2026 (training and validation): size, share of
    empty weeks, variation (spread / mean) and how closely a week follows the week before."""
    past = panel[panel["split"].isin(["train", "validation"])].sort_values("week_start")
    rows = {}
    for sid, part in past.groupby("series_id"):
        v = part["vehicles"].to_numpy(dtype=float)
        ac = np.corrcoef(v[1:], v[:-1])[0, 1] if v.std() > 0 else 0.0
        rows[sid] = {"log_mean": np.log1p(v.mean()), "empty_share": (v == 0).mean(),
                     "variation": v.std() / v.mean() if v.mean() > 0 else 0.0, "autocorrelation": ac}
    return pd.DataFrame.from_dict(rows, orient="index").assign(group=groups).dropna(subset=["group"])


def cluster_series(profile: pd.DataFrame, k: int = 3) -> dict:
    """k-means on the standardised profile. Returns the silhouette for k = 2..6, the clusters for `k`,
    their cross table with the groups of task 2 and the adjusted Rand index (1 = the same grouping)."""
    Z = (profile[PROFILE] - profile[PROFILE].mean()) / profile[PROFILE].std()
    fit = lambda n: KMeans(n_clusters=n, n_init=20, random_state=0).fit_predict(Z)
    silhouette = pd.DataFrame([{"k": n, "silhouette": silhouette_score(Z, fit(n))} for n in range(2, 7)])
    raw = pd.Series(fit(k), index=profile.index)
    order = profile.groupby(raw)["log_mean"].mean().sort_values(ascending=False).index  # largest first
    cluster = raw.map({c: f"cluster {i + 1}" for i, c in enumerate(order)})
    pcs = PCA(n_components=2).fit(Z)
    xy = pd.DataFrame(pcs.transform(Z), index=profile.index, columns=["x", "y"])
    return {"silhouette": silhouette,
            "members": profile.assign(cluster=cluster, x=xy["x"], y=xy["y"]),
            "cross": pd.crosstab(cluster, profile["group"]).reindex(columns=list(GROUPS), fill_value=0),
            "centres": profile.groupby(cluster)[PROFILE].mean(),
            "rand": adjusted_rand_score(profile["group"], cluster),
            "plane_share": float(pcs.explained_variance_ratio_.sum())}


def fig_clusters(res: dict, path: Path | None = None):
    m = res["members"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.5, 3.8))
    a.plot(res["silhouette"]["k"], res["silhouette"]["silhouette"], marker="o", color=viz.HUB)
    a.set(xlabel="number of clusters", ylabel="silhouette (higher = clearer clusters)",
          title="How many clusters?")
    a.set_xticks(res["silhouette"]["k"])
    markers = dict(zip(GROUPS, ("s", "^", "o")))
    for i, c in enumerate(sorted(m["cluster"].unique())):
        for g in GROUPS:
            part = m[(m["cluster"] == c) & (m["group"] == g)]
            b.scatter(part["x"], part["y"], marker=markers[g], s=42, color=viz.PALETTE[i],
                      edgecolor="white", lw=0.6)
    handles = [plt.Line2D([], [], marker=markers[g], ls="", color="#555", label=GROUP_TITLES[g]) for g in GROUPS]
    handles += [plt.Line2D([], [], marker="o", ls="", color=viz.PALETTE[i], label=c)
                for i, c in enumerate(sorted(m["cluster"].unique()))]
    b.legend(handles=handles, frameon=False, fontsize=8)
    b.set(xlabel="first component of the profile", ylabel="second component",
          title="Series: colour = cluster, shape = group")
    return _finish(fig, path)


# ---------------------------------------------------------------- more than one error measure
def score_metrics(preds: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """MAE, RMSE, WAPE (sum of absolute errors / sum of pickups) and bias (mean forecast - actual)."""
    err = preds["forecast"] - preds["actual"]
    d = preds[by].assign(abs_err=err.abs(), sq_err=err ** 2, err=err, actual=preds["actual"])
    g = d.groupby(by)
    out = pd.DataFrame({"n": g.size(), "mae": g["abs_err"].mean(), "rmse": np.sqrt(g["sq_err"].mean()),
                        "wape": g["abs_err"].sum() / g["actual"].sum(), "bias": g["err"].mean()})
    return out.reset_index()


def all_forecasts(inp: dict, features: pd.DataFrame, jobs: int = 6) -> pd.DataFrame:
    """Walk-forward forecasts of the five models of task 4 (chosen settings, refit every four weeks) and of
    the simple rules, for 2025 and 2026: rule, keys, actual, forecast."""
    params = {"ridge": CHOSEN["ridge"], "gbt": CHOSEN["gbt"], "nn": CHOSEN["nn"],
              "two_part": CHOSEN["gbt"], "gbt_count": CHOSEN["gbt"]}
    runs = Parallel(n_jobs=min(jobs, len(MODELS)))(
        delayed(md.walk_forward)(features, t4.make(m, INPUTS, params[m]), t4.EVAL_SPLITS) for m in MODELS)
    cols = ["rule", *md.KEYS, "actual", "forecast"]
    base = t4.baseline_forecasts(inp, features)
    return pd.concat([base[cols]] + [r.assign(rule=m)[cols] for m, r in zip(MODELS, runs)], ignore_index=True)


def metrics_table(preds: pd.DataFrame) -> pd.DataFrame:
    names = {**t4.RULE_NAMES, **t4.MODEL_NAMES, "zero": "always zero"}
    out = score_metrics(preds, ["split", "group", "rule"])
    out["name"] = out["rule"].map(names).fillna(out["rule"])
    out["is_model"] = out["rule"].isin(MODELS)
    return out


def rank_agreement(metrics: pd.DataFrame) -> pd.DataFrame:
    """Per year and group: the best entry by MAE and by RMSE, and the rank correlation of the two orders."""
    rows = []
    for (split, group), part in metrics.groupby(["split", "group"]):
        rows.append({"split": split, "group": group,
                     "best_by_mae": part.loc[part["mae"].idxmin(), "name"],
                     "best_by_rmse": part.loc[part["rmse"].idxmin(), "name"],
                     "rank_correlation": part["mae"].corr(part["rmse"], method="spearman")})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- loss curve of the network
def loss_curve(features: pd.DataFrame, epochs: int = 60) -> pd.DataFrame:
    """Loss of the network of task 4 after every epoch: on its training rows (weeks to the end of 2024)
    and on the 2025 rows, which are only watched. Mean and spread over the three seeds."""
    train = features[features["split"] == "train"]
    valid = features[features["split"] == "validation"]
    model = md.NNModel(inputs=INPUTS, **{**CHOSEN["nn"], "epochs": epochs}).fit(train, valid)
    h = pd.DataFrame(model.history_)
    return h.groupby("epoch")[["train_loss", "valid_loss"]].agg(["mean", "min", "max"]).pipe(
        lambda d: d.set_axis([f"{a}_{b}" for a, b in d.columns], axis=1)).reset_index()


def fig_loss(curve: pd.DataFrame, path: Path | None = None):
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for col, color, label in (("train_loss", viz.HUB, "training rows (2023 to 2024)"),
                              ("valid_loss", viz.CAMPAIGN, "2025 rows (only watched)")):
        ax.plot(curve["epoch"], curve[f"{col}_mean"], color=color, label=label)
        ax.fill_between(curve["epoch"], curve[f"{col}_min"], curve[f"{col}_max"], color=color, alpha=0.18, lw=0)
    ax.axvline(CHOSEN["nn"]["epochs"], color="#999", lw=0.8, ls="--")
    ax.text(CHOSEN["nn"]["epochs"] + 0.6, ax.get_ylim()[1] * 0.97, "epochs used in task 4", fontsize=8,
            va="top", color="#555")
    ax.set(xlabel="epoch", ylabel="squared error on the log scale", title="Neural network: loss after every epoch")
    ax.legend(frameon=False, fontsize=8, loc="center right")
    return _finish(fig, path)


def _finish(fig, path):
    fig.tight_layout()
    if path is not None:
        fig.savefig(path, dpi=150)
        plt.close(fig)
    return fig


# ---------------------------------------------------------------- run
def compute(raw_dir, jobs: int = 6) -> dict:
    inp = build_inputs(raw_dir)
    features = ft.build_feature_table(inp["panel"], inp["ob_clean"], inp["series_map"])
    pca = pca_inputs(features)
    clusters = cluster_series(series_profile(inp["panel"], inp["groups"]))
    metrics = metrics_table(all_forecasts(inp, features, jobs))
    curve = loss_curve(features)
    var = pca["variance"]
    best_epoch = int(curve.loc[curve["valid_loss_mean"].idxmin(), "epoch"])
    numbers = {
        "pca_inputs": len(INPUTS),
        "pca_share_pc1": float(var["share"][0]), "pca_share_pc2": float(var["share"][1]),
        "pca_components_for_90": int((var["cumulative"] < 0.9).sum() + 1),
        "pca_components_for_95": int((var["cumulative"] < 0.95).sum() + 1),
        "cluster_rand": float(clusters["rand"]),
        "cluster_best_k": int(clusters["silhouette"].loc[clusters["silhouette"]["silhouette"].idxmax(), "k"]),
        "loss_best_epoch_2025": best_epoch,
        "loss_valid_at_20": float(curve.loc[curve["epoch"] == 20, "valid_loss_mean"].iloc[0]),
        "loss_valid_best": float(curve["valid_loss_mean"].min()),
    }
    tables = {"pca_variance": var, "pca_loadings": pca["loadings"],
              "cluster_silhouette": clusters["silhouette"], "cluster_cross": clusters["cross"].reset_index(),
              "cluster_centres": clusters["centres"].reset_index(),
              "metrics": metrics, "metric_agreement": rank_agreement(metrics), "nn_loss_curve": curve}
    return {"tables": tables, "numbers": numbers, "pca": pca, "clusters": clusters, "curve": curve}


def run(raw_dir, out_dir, jobs: int = 6) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    res = compute(raw_dir, jobs)
    for name, df in res["tables"].items():
        df.to_csv(out / f"{name}.csv", index=False, float_format="%.4f")
    fig_pca(res["pca"], out / "fig_pca.pdf")
    fig_clusters(res["clusters"], out / "fig_clusters.pdf")
    fig_loss(res["curve"], out / "fig_loss.pdf")
    (out / "numbers.json").write_text(json.dumps(res["numbers"], indent=2) + "\n")
    return res["numbers"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="report/extras")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    print(json.dumps(run(a.raw, a.out, a.jobs), indent=2))


if __name__ == "__main__":
    main()
