"""Build and describe the location-week panel from the aggregated extracts (sql/08_pickup_demand.sql)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RAW_FILES = {
    "pickups": "pickups_day.csv",
    "deliveries": "deliveries_day.csv",
    "orderbook": "orderbook_day.csv",
    "locations": "locations.csv",
}
DATE_COLS = {"pickups": ["day"], "deliveries": ["day"], "orderbook": ["pickup_day", "submit_day"], "locations": []}
TRUCK = 7.5  # cars per transporter on these lanes (7 to 8)


def load_extracts(raw_dir: str | Path) -> dict[str, pd.DataFrame]:
    """Read the four CSVs; lower-case the columns (SQLcl writes them upper-case) and parse dates."""
    raw_dir = Path(raw_dir)
    out = {}
    for key, name in RAW_FILES.items():
        path = raw_dir / name
        if not path.exists():
            raise FileNotFoundError(f"{path} missing: run `make data` (sql/extract_08.py), see sql/README.md")
        df = pd.read_csv(path)
        df.columns = [c.strip().lower() for c in df.columns]
        for c in DATE_COLS[key]:
            df[c] = pd.to_datetime(df[c])
        out[key] = df
    return out


def summarize_extracts(ext: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for key, df in ext.items():
        dates = [c for c in DATE_COLS[key]]
        rows.append({
            "extract": key, "rows": len(df), "columns": len(df.columns),
            "from": df[dates[0]].min().date() if dates else None,
            "to": df[dates[0]].max().date() if dates else None,
            "missing_cells": int(df.isna().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()),
        })
    return pd.DataFrame(rows).set_index("extract")


def select_locations(pickups: pd.DataFrame, locations: pd.DataFrame, since=None, months=12,
                     min_vehicles=300) -> pd.DataFrame:
    """Map every loading location to a series id: its own id if it picked up >= min_vehicles in the
    last `months` months (or since `since` when given), otherwise the country aggregate 'XX:other'.
    Recent activity is used on purpose: the location set turns over almost completely between 2023 and 2025,
    so "since 2020" would select sites that no longer exist."""
    last = pickups["day"].max()
    since = pd.Timestamp(since) if since else last - pd.DateOffset(months=months)
    recent = pickups[pickups["day"] >= since].groupby("loc_id")["vehicles"].sum()
    total = pickups.groupby("loc_id")["vehicles"].sum()
    span = pickups.groupby("loc_id")["day"].agg(first="min", last="max")
    loc = locations.set_index("loc_id")
    m = (pd.DataFrame({"vehicles_total": total}).join(recent.rename("vehicles_recent"), how="left")
           .join(span).join(loc[["loc_country", "loc_city"]], how="left"))
    m["vehicles_recent"] = m["vehicles_recent"].fillna(0).astype(int)
    m["loc_country"] = m["loc_country"].fillna("??")
    keep = m["vehicles_recent"] >= min_vehicles
    m["series_id"] = np.where(keep, m.index.astype(str), m["loc_country"] + ":other")
    m["kind"] = np.where(keep, "location", "country-other")
    m.attrs["recent_since"] = since
    return m.rename_axis("loc_id").reset_index()


def to_weeks(df: pd.DataFrame, date_col: str, value_cols: list[str], series_map: pd.DataFrame) -> pd.DataFrame:
    """Daily rows -> (series_id, week_start) sums. week_start = Monday of the ISO week."""
    d = df.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="left")
    d["series_id"] = d["series_id"].fillna("unmapped")
    d["week_start"] = d[date_col] - pd.to_timedelta(d[date_col].dt.day_of_week, unit="D")
    return d.groupby(["series_id", "week_start"], as_index=False)[value_cols].sum()


def last_complete_week(last_day) -> pd.Timestamp:
    """Monday of the latest ISO week whose Sunday is on or before `last_day`."""
    d = pd.Timestamp(last_day).normalize()
    monday = d - pd.Timedelta(days=d.weekday())
    return monday if d.weekday() == 6 else monday - pd.Timedelta(days=7)


def build_weekly_panel(ext: dict[str, pd.DataFrame], series_map: pd.DataFrame,
                       start="2015-01-05", end=None) -> pd.DataFrame:
    """Full series x week grid with zeros where nothing happened. Without `end` the grid stops at the week of
    the last pickup, which may be incomplete; pass `last_complete_week(last_day)` to stop at a full week."""
    p = to_weeks(ext["pickups"], "day", ["vehicles", "truck_trips"], series_map)
    dlv = to_weeks(ext["deliveries"], "day", ["vehicles"], series_map).rename(columns={"vehicles": "deliveries"})
    end = pd.Timestamp(end) if end else p["week_start"].max()
    weeks = pd.date_range(pd.Timestamp(start), end, freq="W-MON")
    series = sorted(series_map["series_id"].unique())
    grid = pd.MultiIndex.from_product([series, weeks], names=["series_id", "week_start"]).to_frame(index=False)
    panel = (grid.merge(p, how="left", on=["series_id", "week_start"])
                 .merge(dlv, how="left", on=["series_id", "week_start"]))
    for c in ["vehicles", "truck_trips", "deliveries"]:
        panel[c] = panel[c].fillna(0).astype(int)
    iso = panel["week_start"].dt.isocalendar()
    panel["iso_year"], panel["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    panel["truckloads"] = np.ceil(panel["vehicles"] / TRUCK).astype(int)
    kind = series_map.drop_duplicates("series_id").set_index("series_id")["kind"]
    panel["kind"] = panel["series_id"].map(kind).fillna("unmapped")
    return panel


def intermittency(panel: pd.DataFrame, since="2023-08-07", active_span=True) -> pd.DataFrame:
    """Syntetos-Boylan classification per series: ADI (mean weeks between non-zero weeks) and CV^2 of
    non-zero sizes. Cut-offs 1.32 and 0.49. Hub-like = smooth or erratic (ADI < 1.32).
    `since` defaults to the first full week after the July 2023 structural break; with `active_span` the
    series is further trimmed to its own first..last non-zero week so a site that opened late is not
    penalised for the weeks before it existed."""
    x = panel[panel["week_start"] >= since]
    rows = []
    for sid, g in x.groupby("series_id"):
        g = g.sort_values("week_start")
        if active_span and (g["vehicles"] > 0).any():
            nzmask = g["vehicles"] > 0
            g = g.loc[nzmask.idxmax(): nzmask[::-1].idxmax()]
        v = g["vehicles"].to_numpy()
        nz = v[v > 0]
        n_weeks, n_nz = len(v), len(nz)
        adi = n_weeks / n_nz if n_nz else np.inf
        cv2 = (nz.std(ddof=0) / nz.mean()) ** 2 if n_nz > 1 else np.nan
        if n_nz == 0:
            cls = "empty"
        elif adi < 1.32 and cv2 < 0.49:
            cls = "smooth"
        elif adi < 1.32:
            cls = "erratic"
        elif cv2 < 0.49:
            cls = "intermittent"
        else:
            cls = "lumpy"
        rows.append({"series_id": sid, "weeks": n_weeks, "nonzero_weeks": n_nz, "zero_share": 1 - n_nz / n_weeks,
                     "total_vehicles": int(v.sum()), "mean_nonzero": nz.mean() if n_nz else 0,
                     "adi": adi, "cv2": cv2, "class": cls,
                     "truckload_multiple_share": truckload_multiple_share(nz)})
    return pd.DataFrame(rows).set_index("series_id").sort_values("total_vehicles", ascending=False)


def truckload_multiple_share(values: np.ndarray, tol=0) -> float:
    """Share of non-zero weekly counts that are a multiple of 7 or 8 (within tol)."""
    if len(values) == 0:
        return np.nan
    ok = [(min(v % 7, (-v) % 7) <= tol) or (min(v % 8, (-v) % 8) <= tol) for v in values]
    return float(np.mean(ok))


def seasonal_profile(panel: pd.DataFrame, series_ids, years) -> pd.DataFrame:
    """Mean vehicles per ISO week across `years`, normalised by each series' yearly mean (1.0 = average week)."""
    x = panel[panel["series_id"].isin(series_ids) & panel["iso_year"].isin(years) & (panel["iso_week"] <= 52)]
    yearly_mean = x.groupby(["series_id", "iso_year"])["vehicles"].transform("mean")
    x = x.assign(rel=np.where(yearly_mean > 0, x["vehicles"] / yearly_mean, np.nan))
    return x.pivot_table(index="iso_week", columns="series_id", values="rel", aggfunc="mean")


def clean_orderbook(orderbook: pd.DataFrame, max_per_request=120, max_lead_days=180) -> pd.DataFrame:
    """Drop what cannot be a real booking: negative quantities or lead times, lead times beyond
    `max_lead_days`, and rows whose vehicles-per-request exceeds `max_per_request` (the 99th percentile is
    about 120; a few exchange postings carry 10^4..10^5 vehicles and would dominate every sum)."""
    ob = orderbook.copy()
    ob["lead_days"] = (ob["pickup_day"] - ob["submit_day"]).dt.days
    per_req = ob["vehicles_requested"] / ob["requests"].clip(lower=1)
    keep = (ob["vehicles_requested"] > 0) & (ob["lead_days"] >= 0) & (ob["lead_days"] <= max_lead_days) & (per_req <= max_per_request)
    ob.attrs["dropped_rows"] = int((~keep).sum())
    ob.attrs["dropped_vehicles"] = int(ob.loc[~keep, "vehicles_requested"].sum())
    return ob[keep]


def orderbook_coverage(orderbook: pd.DataFrame, series_map: pd.DataFrame, panel: pd.DataFrame,
                       horizons_days=(0, 1, 3, 7, 14, 28), since="2023-08-07") -> pd.DataFrame:
    """For every (series, target week, horizon h in days): vehicles requested for that week whose request
    was submitted at least h days before the week's Monday, next to what was actually picked up.
    h = 0 means "known on the Monday morning of the target week". coverage = known / actual."""
    ob = orderbook.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="left").dropna(subset=["series_id"])
    ob["week_start"] = ob["pickup_day"] - pd.to_timedelta(ob["pickup_day"].dt.day_of_week, unit="D")
    ob = ob[ob["week_start"] >= since]
    actual = panel[["series_id", "week_start", "vehicles", "kind"]]
    out = []
    for k in horizons_days:
        cutoff = ob["week_start"] - pd.Timedelta(days=k)
        known = (ob[ob["submit_day"] <= cutoff]
                 .groupby(["series_id", "week_start"], as_index=False)["vehicles_requested"].sum()
                 .rename(columns={"vehicles_requested": "known"}))
        m = actual.merge(known, how="left", on=["series_id", "week_start"])
        m["known"] = m["known"].fillna(0).astype(int)
        m["horizon"] = k
        m["coverage"] = np.where(m["vehicles"] > 0, m["known"] / m["vehicles"], np.nan)
        out.append(m)
    return pd.concat(out, ignore_index=True)


def lead_time_distribution(orderbook: pd.DataFrame, clip=30) -> pd.Series:
    """Vehicles requested by lead time in days (pickup_day - submit_day), clipped at `clip`."""
    lt = (orderbook["pickup_day"] - orderbook["submit_day"]).dt.days.clip(lower=0, upper=clip)
    return orderbook.groupby(lt)["vehicles_requested"].sum().rename("vehicles")


BREAK = pd.Timestamp("2023-08-07")  # first Monday after the July 2023 level shift


def time_split(panel: pd.DataFrame, train_from=BREAK) -> pd.Series:
    """history (before train_from) / train (train_from .. 2024) / validation (2025) / test (2026).
    Default train_from is the structural break; pass '2020-01-01' or '2015-01-01' for the long history."""
    y, w = panel["iso_year"], panel["week_start"]
    return pd.Series(np.select([w < pd.Timestamp(train_from), y <= 2024, y == 2025],
                               ["history", "train", "validation"], "test"), index=panel.index, name="split")
