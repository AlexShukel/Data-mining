"""Feature table for the weekly pickup forecast: one row per (series, origin week, h) with the target and
every input known at the origin.

The origin is the Monday `origin_week` w; the whole week w (up to its Sunday) is known, nothing later is.
Rolling features are computed per series on the panel and joined on (series_id, origin_week); a feature
that needs weeks before the first panel week is NaN."""
from __future__ import annotations

from functools import lru_cache

import holidays as hol
import numpy as np
import pandas as pd

from dm import baselines as bl
from dm import panel as pn

FEATURES = [
    "veh_w0", "veh_w1", "veh_w2", "veh_w3", "mean_4", "mean_13", "std_13", "max_13",
    "zero_share_13", "weeks_since_pickup", "same_week_last_year",
    "deliv_w0", "deliv_mean_4", "req_known", "req_w0",
    "woy_sin", "woy_cos", "holiday_days", "h",
]
KEYS = ["series_id", "target_week", "h", "origin_week", "split", "group", "country", "kind"]
SINCE_CAP = 52
WEEK = pd.Timedelta(weeks=1)


@lru_cache(maxsize=None)
def _calendar(country: str, year: int):
    """Public holidays of `country` in `year` and the next year; None if the package has no calendar."""
    try:
        return hol.country_holidays(country, years=[year, year + 1])
    except (NotImplementedError, KeyError):
        return None


@lru_cache(maxsize=None)
def holiday_days(country: str, week_start: pd.Timestamp) -> int:
    """Public holidays of `country` on Monday to Friday of the week starting `week_start`; 0 if unknown."""
    cal = _calendar(country, week_start.year)
    if cal is None:
        return 0
    return sum((week_start + pd.Timedelta(days=d)).date() in cal for d in range(5))


def unknown_holiday_countries(countries) -> list[str]:
    """Codes (sorted, unique) for which the holidays package has no calendar."""
    return sorted(c for c in set(countries) if _calendar(c, 2025) is None)


def _past_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Per (series_id, week_start = origin week): features from pickups and deliveries up to that week."""
    p = panel.sort_values(["series_id", "week_start"]).reset_index(drop=True)
    g = p.groupby("series_id", sort=False)
    out = p[["series_id", "week_start"]].copy()
    v = p["vehicles"].astype(float)
    for k in range(4):
        out[f"veh_w{k}"] = g["vehicles"].shift(k).astype(float)
    out["mean_4"] = out[[f"veh_w{k}" for k in range(4)]].mean(axis=1, skipna=False)
    roll = lambda s, f: getattr(s.rolling(13, min_periods=13), f)(**({"ddof": 0} if f == "std" else {}))
    for name, f in [("mean_13", "mean"), ("std_13", "std"), ("max_13", "max")]:
        out[name] = g["vehicles"].transform(lambda s, f=f: roll(s.astype(float), f))
    out["zero_share_13"] = (v == 0).astype(float).groupby(p["series_id"], sort=False).transform(
        lambda s: s.rolling(13, min_periods=13).mean())
    pos = g.cumcount()
    last = pos.where(v > 0).groupby(p["series_id"], sort=False).ffill()
    since = (pos - last).clip(upper=SINCE_CAP)
    # no pickup yet: the gap is only known to be >= pos + 1, so it is NaN until that reaches the cap
    out["weeks_since_pickup"] = since.where(last.notna(), np.where(pos + 1 >= SINCE_CAP, SINCE_CAP, np.nan))
    out["deliv_w0"] = p["deliveries"].astype(float)
    dl = p["deliveries"].astype(float).groupby(p["series_id"], sort=False)
    out["deliv_mean_4"] = dl.transform(lambda s: s.rolling(4, min_periods=4).mean())
    return out.assign(_last_year=g["vehicles"].shift(52).astype(float))


def _requests_w0(orderbook_clean: pd.DataFrame, series_map: pd.DataFrame, pairs: pd.DataFrame) -> pd.Series:
    """Cleaned requested vehicles with pickup_day in the origin week, submitted by the origin Sunday."""
    ob = orderbook_clean.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="inner")
    ob["origin_week"] = ob["pickup_day"] - pd.to_timedelta(ob["pickup_day"].dt.day_of_week, unit="D")
    ob = ob[ob["submit_day"] < ob["origin_week"] + WEEK]
    s = ob.groupby(["series_id", "origin_week"], as_index=False)["vehicles_requested"].sum()
    m = pairs.merge(s, how="left", on=["series_id", "origin_week"])
    return m["vehicles_requested"].fillna(0).astype(float)


def build_feature_table(panel: pd.DataFrame, orderbook_clean: pd.DataFrame, series_map: pd.DataFrame,
                        target_from=pn.BREAK, target_to=None) -> pd.DataFrame:
    """One row per (series, target week in [target_from, target_to], h) with keys, target and FEATURES."""
    target_to = pd.Timestamp(target_to) if target_to is not None else panel["week_start"].max()
    weeks = sorted(w for w in panel["week_start"].unique()
                   if pd.Timestamp(target_from) <= w <= target_to)
    df = bl.origins_targets(panel, weeks).rename(columns={"actual": "y"})
    df["y"] = df["y"].astype(int)
    df["y_log"] = np.log1p(df["y"])
    tw = df["target_week"].dt.isocalendar()
    df["split"] = pn.time_split(pd.DataFrame({
        "iso_year": tw["year"].astype(int), "week_start": df["target_week"]}))
    df["group"] = df["series_id"].map(bl.series_groups(panel))
    sm = series_map.drop_duplicates("series_id").set_index("series_id")
    loc_country = df["series_id"].map(sm["loc_country"])
    df["country"] = np.where(df["series_id"].str.contains(":"), df["series_id"].str.split(":").str[0],
                             loc_country)
    df["kind"] = df["series_id"].map(panel.drop_duplicates("series_id").set_index("series_id")["kind"])

    past = _past_features(panel)
    last_year = past[["series_id", "week_start", "_last_year"]].rename(
        columns={"week_start": "target_week", "_last_year": "same_week_last_year"})
    past = past.drop(columns="_last_year").rename(columns={"week_start": "origin_week"})
    df = df.merge(past, how="left", on=["series_id", "origin_week"])
    df = df.merge(last_year, how="left", on=["series_id", "target_week"])
    df["req_known"] = bl.order_book(panel, orderbook_clean, series_map, df)["forecast"].to_numpy()
    pairs = df[["series_id", "origin_week"]].drop_duplicates().reset_index(drop=True)
    pairs["req_w0"] = _requests_w0(orderbook_clean, series_map, pairs)
    df = df.merge(pairs, how="left", on=["series_id", "origin_week"])

    angle = 2 * np.pi * tw["week"].astype(int).to_numpy() / 52
    df["woy_sin"], df["woy_cos"] = np.sin(angle), np.cos(angle)
    cw = df[["country", "target_week"]].drop_duplicates()
    cw["holiday_days"] = [holiday_days(c, w) for c, w in zip(cw["country"], cw["target_week"])]
    df = df.merge(cw, how="left", on=["country", "target_week"])
    cols = KEYS + ["y", "y_log"] + [f for f in FEATURES if f not in KEYS]
    return df[cols].sort_values(
        ["series_id", "target_week", "h"]).reset_index(drop=True)
