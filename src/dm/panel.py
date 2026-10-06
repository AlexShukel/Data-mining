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
            raise FileNotFoundError(f"{path} missing: run sql/08_pickup_demand.sql, see sql/HANDOFF.md round 3")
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


def select_locations(pickups: pd.DataFrame, locations: pd.DataFrame, since="2020-01-01",
                     min_vehicles=1000) -> pd.DataFrame:
    """Map every loading location to a series id: its own id if it has >= min_vehicles since `since`,
    otherwise the country aggregate 'XX:other'."""
    tot = pickups[pickups["day"] >= since].groupby("loc_id")["vehicles"].sum()
    loc = locations.set_index("loc_id")
    m = pd.DataFrame({"vehicles_since": tot}).join(loc[["loc_country", "loc_city"]], how="left")
    m["loc_country"] = m["loc_country"].fillna("??")
    m["series_id"] = np.where(m["vehicles_since"] >= min_vehicles, m.index.astype(str),
                              m["loc_country"] + ":other")
    m["kind"] = np.where(m["vehicles_since"] >= min_vehicles, "location", "country-other")
    return m.rename_axis("loc_id").reset_index()


def to_weeks(df: pd.DataFrame, date_col: str, value_cols: list[str], series_map: pd.DataFrame) -> pd.DataFrame:
    """Daily rows -> (series_id, week_start) sums. week_start = Monday of the ISO week."""
    d = df.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="left")
    d["series_id"] = d["series_id"].fillna("unmapped")
    d["week_start"] = d[date_col] - pd.to_timedelta(d[date_col].dt.weekday, unit="D")
    return d.groupby(["series_id", "week_start"], as_index=False)[value_cols].sum()


def build_weekly_panel(ext: dict[str, pd.DataFrame], series_map: pd.DataFrame,
                       start="2015-01-05", end=None) -> pd.DataFrame:
    """Full series x week grid with zeros where nothing happened."""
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


def intermittency(panel: pd.DataFrame, since="2020-01-01") -> pd.DataFrame:
    """Syntetos-Boylan classification per series: ADI (mean weeks between non-zero weeks) and CV^2 of
    non-zero sizes. Cut-offs 1.32 and 0.49. Hub-like = smooth or erratic (ADI < 1.32)."""
    x = panel[panel["week_start"] >= since]
    rows = []
    for sid, g in x.groupby("series_id"):
        v = g.sort_values("week_start")["vehicles"].to_numpy()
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


def orderbook_coverage(orderbook: pd.DataFrame, series_map: pd.DataFrame, panel: pd.DataFrame,
                       horizons=(1, 2, 3, 4), since="2020-01-01") -> pd.DataFrame:
    """For every (series, target week, horizon k): vehicles already requested for that week by the Monday
    k weeks before it, next to what was actually picked up. coverage = known / actual."""
    ob = orderbook.merge(series_map[["loc_id", "series_id"]], on="loc_id", how="left").dropna(subset=["series_id"])
    ob["week_start"] = ob["pickup_day"] - pd.to_timedelta(ob["pickup_day"].dt.weekday, unit="D")
    ob = ob[ob["week_start"] >= since]
    actual = panel[["series_id", "week_start", "vehicles", "kind"]]
    out = []
    for k in horizons:
        cutoff = ob["week_start"] - pd.Timedelta(weeks=k)
        known = (ob[ob["submit_day"] <= cutoff]
                 .groupby(["series_id", "week_start"], as_index=False)["vehicles_requested"].sum()
                 .rename(columns={"vehicles_requested": "known"}))
        m = actual.merge(known, how="left", on=["series_id", "week_start"])
        m["known"] = m["known"].fillna(0).astype(int)
        m["horizon"] = k
        m["coverage"] = np.where(m["vehicles"] > 0, m["known"] / m["vehicles"], np.nan)
        out.append(m)
    return pd.concat(out, ignore_index=True)


def lead_time_distribution(orderbook: pd.DataFrame) -> pd.Series:
    """Vehicles requested by lead time in days (pickup_day - submit_day), clipped at 60."""
    lt = (orderbook["pickup_day"] - orderbook["submit_day"]).dt.days.clip(lower=0, upper=60)
    return orderbook.groupby(lt)["vehicles_requested"].sum().rename("vehicles")


def time_split(panel: pd.DataFrame) -> pd.Series:
    y = panel["iso_year"]
    return pd.Series(np.select([y <= 2019, y <= 2024, y == 2025], ["history", "train", "validation"], "test"),
                     index=panel.index, name="split")
