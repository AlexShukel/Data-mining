"""Baseline forecast rules and rolling-origin evaluation for weekly pickups per series.

An origin is a Monday `origin_week`; the whole origin week (Monday to Sunday) is known, nothing later is.
Every rule takes the panel (and what else it needs) plus the frame from `origins_targets` and returns that
frame with a `forecast` column."""
from __future__ import annotations

import numpy as np
import pandas as pd

from dm import panel as pn

HORIZONS = (1, 2, 3, 4)
CARS_PER_TRUCK = 8
RULES = ("seasonal_naive", "recent_mean", "order_book", "order_book_incl_monday")
WEEK = pd.Timedelta(days=7)


def origins_targets(panel: pd.DataFrame, target_weeks) -> pd.DataFrame:
    """All (series, target week, h) rows with origin_week = target_week - h weeks and the actual value."""
    series = pd.DataFrame({"series_id": sorted(panel["series_id"].unique())})
    tw = pd.DataFrame({"target_week": pd.to_datetime(list(target_weeks))})
    hs = pd.DataFrame({"h": list(HORIZONS)})
    df = series.merge(tw, how="cross").merge(hs, how="cross")
    df["origin_week"] = df["target_week"] - df["h"] * WEEK
    actual = panel[["series_id", "week_start", "vehicles"]].rename(
        columns={"week_start": "target_week", "vehicles": "actual"})
    return df.merge(actual, how="left", on=["series_id", "target_week"])


def _lookup(panel: pd.DataFrame, df: pd.DataFrame, weeks: pd.Series) -> pd.Series:
    """Panel `vehicles` of (series_id, weeks) for every row of df; NaN where the week is not in the panel."""
    key = pd.DataFrame({"series_id": df["series_id"].to_numpy(), "week_start": weeks.to_numpy()})
    vals = key.merge(panel[["series_id", "week_start", "vehicles"]], how="left", on=["series_id", "week_start"])
    return pd.Series(vals["vehicles"].to_numpy(dtype=float), index=df.index)


def seasonal_naive(panel: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """Vehicles of the week 52 weeks before the target week; NaN if outside the panel or after the origin."""
    src = df["target_week"] - pd.Timedelta(days=364)
    out = df.copy()
    out["forecast"] = _lookup(panel, df, src).where(src <= df["origin_week"])
    return out


def recent_mean(panel: pd.DataFrame, df: pd.DataFrame) -> pd.DataFrame:
    """Mean vehicles of the four weeks ending with the origin week; NaN if one of them is not in the panel."""
    total = sum(_lookup(panel, df, df["origin_week"] - k * WEEK) for k in range(4))
    out = df.copy()
    out["forecast"] = total / 4
    return out


def order_book(panel: pd.DataFrame, orderbook_clean: pd.DataFrame, series_map: pd.DataFrame, df: pd.DataFrame,
               include_origin_monday: bool = False) -> pd.DataFrame:
    """Vehicles already requested for the target week and submitted by the end of the origin week.
    With include_origin_monday, requests submitted on the Monday after the origin week count too."""
    ob = orderbook_clean.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="inner")
    ob["target_week"] = ob["pickup_day"] - pd.to_timedelta(ob["pickup_day"].dt.day_of_week, unit="D")
    ob = ob.groupby(["series_id", "target_week", "submit_day"], as_index=False)["vehicles_requested"].sum()
    m = df[["series_id", "target_week", "origin_week"]].reset_index().merge(ob, how="left",
                                                                           on=["series_id", "target_week"])
    cutoff = m["origin_week"] + (8 if include_origin_monday else 7) * pd.Timedelta(days=1)
    m["req"] = m["vehicles_requested"].where(m["submit_day"] < cutoff, 0).fillna(0)
    out = df.copy()
    out["forecast"] = m.groupby("index")["req"].sum().reindex(df.index).astype(float)
    return out


def score(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """MAE, WAPE, truck MAE and bias per group; rows with NaN forecast are dropped and counted."""
    ok = df["forecast"].notna()
    err = df["forecast"] - df["actual"]
    to_trucks = lambda x: np.floor(x / CARS_PER_TRUCK + 0.5)  # round half up
    d = df[by].assign(
        abs_err=err.abs(), err=err, actual_ok=df["actual"].where(ok),
        truck_err=(to_trucks(df["forecast"]) - to_trucks(df["actual"])).abs())
    g = d.groupby(by, dropna=False)
    out = pd.DataFrame({
        "n": g["abs_err"].count(), "n_dropped": g["abs_err"].size() - g["abs_err"].count(),
        "mae": g["abs_err"].mean(), "abs_sum": g["abs_err"].sum(), "act_sum": g["actual_ok"].sum(),
        "mae_trucks": g["truck_err"].mean(), "bias": g["err"].mean()})
    out["wape"] = (out["abs_sum"] / out["act_sum"]).where(out["act_sum"] > 0)
    return out.drop(columns=["abs_sum", "act_sum"])[
        ["n", "n_dropped", "mae", "wape", "mae_trucks", "bias"]].reset_index()


def series_groups(panel: pd.DataFrame, since=pn.BREAK) -> pd.Series:
    """hub (smooth/erratic location series), campaign site (other locations), country aggregate.
    The label is computed from the whole panel since `since`, including weeks after any forecast origin, so it
    uses hindsight; it is used only to group the results, never as a forecast input."""
    cls = pn.intermittency(panel, since=since, active_span=True)["class"]
    kind = panel.drop_duplicates("series_id").set_index("series_id")["kind"].sort_index()
    hub = kind.index.map(lambda s: cls.get(s, "empty") in ("smooth", "erratic"))
    group = np.where(kind == "country-other", "country aggregate", np.where(hub, "hub", "campaign site"))
    return pd.Series(group, index=kind.index, name="group")


def evaluate(panel: pd.DataFrame, orderbook_clean: pd.DataFrame, series_map: pd.DataFrame,
             target_weeks) -> pd.DataFrame:
    """Long frame: one row per (rule, series, target week, h) with origin_week, actual, forecast, group."""
    base = origins_targets(panel, target_weeks)
    runs = {
        "seasonal_naive": seasonal_naive(panel, base),
        "recent_mean": recent_mean(panel, base),
        "order_book": order_book(panel, orderbook_clean, series_map, base),
        "order_book_incl_monday": order_book(panel, orderbook_clean, series_map, base, True),
    }
    groups = series_groups(panel)
    parts = [r.assign(rule=name) for name, r in runs.items()]
    out = pd.concat(parts, ignore_index=True)
    out["group"] = out["series_id"].map(groups)
    return out[["rule", "series_id", "target_week", "h", "origin_week", "actual", "forecast", "group"]]


def relative_mae(scores: pd.DataFrame, reference: str = "seasonal_naive") -> pd.DataFrame:
    """Add mae_rel = MAE / MAE of the reference rule for the same values of every other key column (NaN if that is 0)."""
    metrics = {"n", "n_dropped", "mae", "wape", "mae_trucks", "bias"}
    keys = [c for c in scores.columns if c != "rule" and c not in metrics]
    ref = scores.loc[scores["rule"] == reference, keys + ["mae"]].rename(columns={"mae": "_ref_mae"})
    out = (scores.merge(ref, how="left", on=keys, validate="many_to_one") if keys
           else scores.assign(_ref_mae=ref["mae"].iloc[0]))
    out["mae_rel"] = (out["mae"] / out["_ref_mae"]).where(out["_ref_mae"] > 0)
    return out.drop(columns="_ref_mae")
