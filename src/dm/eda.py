"""Exploratory statistics for task 3 (pure functions on the weekly panel and the feature table).

`panel` is the weekly panel with `split` (history/train/validation/test) and `group` columns added. The
analysis period is the rows with split train or validation; the test period is used by no statistic here
except the row counts of `level_by_split`. The feature table has one row per (series_id, target_week, h)
with `split`, `group`, `y`, `h`, `holiday_days` and numeric input columns."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.feature_selection import mutual_info_regression

from dm.panel import BREAK

ANALYSIS = ("train", "validation")
LAGS = (1, 2, 3, 4, 8, 13, 26, 52)


def _analysis(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["split"].isin(ANALYSIS)]


def _with_all(df: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    """(group, rows) for every group, then ("all", every row)."""
    return [(g, d) for g, d in df.groupby("group", sort=True)] + [("all", df)]


def _skew(x: pd.Series) -> float:
    return float(x.skew()) if len(x) >= 3 else np.nan


def _pearson(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson r, NaN for fewer than 3 pairs or when either side is constant."""
    if len(a) < 3 or np.ptp(a) == 0 or np.ptp(b) == 0:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


def _spearman(x: pd.Series, y: pd.Series) -> float:
    ok = x.notna() & y.notna()
    x, y = x[ok], y[ok]
    if len(x) < 3 or x.nunique() < 2 or y.nunique() < 2:
        return np.nan
    return _pearson(x.rank().to_numpy(), y.rank().to_numpy())


def distribution_summary(panel: pd.DataFrame) -> pd.DataFrame:
    """Per group and `all`: rows, zero share, and over the non-zero weeks median/q1/q3/mean/max, skewness of
    the counts (`skew`) and of log1p of the counts (`skew_log`)."""
    rows = []
    for name, d in _with_all(_analysis(panel)):
        v = d["vehicles"]
        nz = v[v > 0]
        rows.append({
            "group": name, "rows": len(v), "zero_share": float((v == 0).mean()) if len(v) else np.nan,
            "median": nz.median() if len(nz) else np.nan,
            "q1": nz.quantile(0.25) if len(nz) else np.nan, "q3": nz.quantile(0.75) if len(nz) else np.nan,
            "mean": nz.mean() if len(nz) else np.nan, "max": nz.max() if len(nz) else np.nan,
            "skew": _skew(nz), "skew_log": _skew(np.log1p(nz))})
    return pd.DataFrame(rows)


def level_by_split(panel: pd.DataFrame) -> pd.DataFrame:
    """Per group and split (train, validation, test): series-weeks, mean vehicles, zero share. Counts and
    means only: the one place where test rows are summarised."""
    d = panel[panel["split"].isin([*ANALYSIS, "test"])]
    g = d.groupby(["group", "split"])["vehicles"]
    out = pd.DataFrame({"series_weeks": g.size(), "mean_vehicles": g.mean(),
                        "zero_share": g.apply(lambda v: float((v == 0).mean()))}).reset_index()
    order = {s: i for i, s in enumerate([*ANALYSIS, "test"])}
    return out.sort_values(["group", "split"], key=lambda c: c.map(order) if c.name == "split" else c,
                           ignore_index=True)


def autocorrelation(panel: pd.DataFrame, lags=LAGS) -> pd.DataFrame:
    """Median over the series of each group of the Pearson correlation of `vehicles` with itself `lag` weeks
    earlier, over pairs of weeks from BREAK to the end of the validation period. Series with a constant
    side are skipped; `series` counts those with a defined value."""
    d = _analysis(panel)
    d = d[d["week_start"] >= BREAK].sort_values(["series_id", "week_start"])
    rec = []
    for sid, s in d.groupby("series_id"):
        x = s["vehicles"].to_numpy(dtype=float)
        for lag in lags:
            if len(x) > lag:
                rec.append({"group": s["group"].iloc[0], "series_id": sid, "lag": lag,
                            "r": _pearson(x[lag:], x[:-lag])})
    r = pd.DataFrame(rec, columns=["group", "series_id", "lag", "r"]).dropna(subset=["r"])
    out = r.groupby(["group", "lag"])["r"].agg(median_r="median", series="count").reset_index()
    return out


def seasonal_index(panel: pd.DataFrame) -> pd.DataFrame:
    """Hub group, validation year: total vehicles per ISO week 1..52 and its ratio to the average of those
    weekly totals (1.0 = an average week)."""
    d = panel[(panel["split"] == "validation") & (panel["group"] == "hub")]
    tot = d.groupby("iso_week")["vehicles"].sum().reindex(range(1, 53))
    avg = tot.mean()
    return pd.DataFrame({"iso_week": tot.index, "vehicles": tot.to_numpy(),
                         "index": tot.to_numpy() / avg if avg > 0 else np.nan})


def holiday_effect(features: pd.DataFrame) -> pd.DataFrame:
    """Per group, from the h == 1 analysis rows: mean target in weeks with 0, 1 and 2 or more holiday days,
    and the number of rows in each class (columns mean_y_0/1/2plus, n_0/1/2plus)."""
    d = _analysis(features[features["h"] == 1])
    cls = {"0": d["holiday_days"] == 0, "1": d["holiday_days"] == 1, "2plus": d["holiday_days"] >= 2}
    rows = []
    for name, g in d.groupby("group", sort=True):
        row = {"group": name}
        for k, mask in cls.items():
            y = g.loc[mask.loc[g.index], "y"]
            row[f"mean_y_{k}"] = y.mean() if len(y) else np.nan
        for k, mask in cls.items():
            row[f"n_{k}"] = int(mask.loc[g.index].sum())
        rows.append(row)
    return pd.DataFrame(rows)


def outlier_weeks(panel: pd.DataFrame, k: float = 3.0) -> pd.DataFrame:
    """Per group (country aggregates excluded), over the analysis period: weeks with
    vehicles > q3 + k * (q3 - q1) of the series' non-zero weeks. `series` counts series with a non-zero
    week; `flagged_adjacent` counts flagged weeks whose previous or next week (inside the analysis period)
    also had a pickup."""
    d = _analysis(panel)
    d = d[d["group"] != "country aggregate"].sort_values(["series_id", "week_start"])
    acc: dict[str, dict] = {}
    for sid, s in d.groupby("series_id"):
        v = s["vehicles"].to_numpy()
        nz = v[v > 0]
        if len(nz) == 0:
            continue
        q1, q3 = np.quantile(nz, [0.25, 0.75])
        flag = v > q3 + k * (q3 - q1)
        pick = v > 0
        near = np.zeros(len(v), dtype=bool)
        near[1:] |= pick[:-1]
        near[:-1] |= pick[1:]
        a = acc.setdefault(s["group"].iloc[0], dict.fromkeys(
            ["series", "weeks_nonzero", "weeks_flagged", "vehicles_total", "vehicles_in_flagged",
             "flagged_adjacent"], 0))
        a["series"] += 1
        a["weeks_nonzero"] += len(nz)
        a["weeks_flagged"] += int(flag.sum())
        a["vehicles_total"] += int(v.sum())
        a["vehicles_in_flagged"] += int(v[flag].sum())
        a["flagged_adjacent"] += int((flag & near).sum())
    rows = [{"group": g, "series": a["series"], "weeks_flagged": a["weeks_flagged"],
             "share_of_nonzero_weeks": a["weeks_flagged"] / a["weeks_nonzero"],
             "vehicles_in_flagged": a["vehicles_in_flagged"],
             "share_of_vehicles": a["vehicles_in_flagged"] / a["vehicles_total"],
             "flagged_adjacent": a["flagged_adjacent"]} for g, a in sorted(acc.items())]
    return pd.DataFrame(rows, columns=["group", "series", "weeks_flagged", "share_of_nonzero_weeks",
                                       "vehicles_in_flagged", "share_of_vehicles", "flagged_adjacent"])


def backhaul_lead(panel: pd.DataFrame, lags=(0, 1, 2, 3, 4), min_weeks: int = 20) -> pd.DataFrame:
    """Per location series with at least `min_weeks` non-zero delivery weeks in the analysis period: Pearson
    r between deliveries in week t - lag and vehicles in week t, both weeks inside the analysis period.
    Columns series_id, group, lag, r (undefined correlations are left out)."""
    d = _analysis(panel)
    d = d[d["group"] != "country aggregate"].sort_values(["series_id", "week_start"])
    rec = []
    for sid, s in d.groupby("series_id"):
        if (s["deliveries"] > 0).sum() < min_weeks:
            continue
        dl, v = s["deliveries"].to_numpy(dtype=float), s["vehicles"].to_numpy(dtype=float)
        for lag in lags:
            if len(v) > lag:
                r = _pearson(dl[: len(dl) - lag], v[lag:])
                if not np.isnan(r):
                    rec.append({"series_id": sid, "group": s["group"].iloc[0], "lag": lag, "r": r})
    return pd.DataFrame(rec, columns=["series_id", "group", "lag", "r"])


def backhaul_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Median r over the series of each group per lag, with the number of series."""
    return (df.groupby(["group", "lag"])["r"].agg(median_r="median", series="count").reset_index())


def _mi(x: pd.Series, y: pd.Series, n_neighbors: int = 5) -> float:
    """Mutual information of feature and target; 0 for a constant side, NaN when too few rows."""
    if len(x) <= n_neighbors:
        return np.nan
    if x.nunique() < 2 or y.nunique() < 2:
        return 0.0
    return float(mutual_info_regression(x.to_numpy(dtype=float).reshape(-1, 1), y.to_numpy(dtype=float),
                                        n_neighbors=n_neighbors, random_state=0)[0])


def feature_relevance(features: pd.DataFrame, feature_names, target: str = "y") -> pd.DataFrame:
    """Per group and `all`, per feature, on analysis rows without NaN in the feature: Spearman correlation
    and mutual information with the target, and n, for each h and pooled (`h` = "all").

    The pooled row is the mean over the horizons of the per-horizon scores (NaN-skipping, NaN if all are
    NaN) with n summed. No score is computed on stacked horizons: inputs that do not change with h would
    be duplicated points there, which inflates a nearest-neighbour MI estimate."""
    rows = []
    for name, d in _with_all(_analysis(features)):
        per_h = []
        for h, g in d.groupby("h", sort=True):
            for f in feature_names:
                ok = g[f].notna() & g[target].notna()
                x, y = g.loc[ok, f], g.loc[ok, target]
                per_h.append({"group": name, "h": int(h), "feature": f, "spearman": _spearman(x, y),
                              "mi": _mi(x, y), "n": int(ok.sum())})
        rows += per_h
        if per_h:
            ph = pd.DataFrame(per_h)
            for f in feature_names:
                r = ph[ph["feature"] == f]
                rows.append({"group": name, "h": "all", "feature": f,
                             "spearman": r["spearman"].mean() if r["spearman"].notna().any() else np.nan,
                             "mi": r["mi"].mean() if r["mi"].notna().any() else np.nan,
                             "n": int(r["n"].sum())})
    return pd.DataFrame(rows, columns=["group", "h", "feature", "spearman", "mi", "n"])


def redundant_pairs(features: pd.DataFrame, feature_names, threshold: float = 0.9) -> pd.DataFrame:
    """Feature pairs with |Spearman| >= threshold on analysis rows (pairwise complete), strongest first."""
    d = _analysis(features)
    names = list(feature_names)
    rec = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            r = _spearman(d[a], d[b])
            if not np.isnan(r) and abs(r) >= threshold:
                rec.append({"feature_a": a, "feature_b": b, "spearman": r})
    out = pd.DataFrame(rec, columns=["feature_a", "feature_b", "spearman"])
    return out.sort_values("spearman", key=abs, ascending=False, ignore_index=True)
