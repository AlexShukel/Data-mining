"""The deployed forecaster of course task 5: from the four extract files to a forecast table.

`train` fits the models of task 4 on every week that is over and saves them in one file. `forecast` reads
that file and the newest extracts and writes one row per series and week ahead (1 to 4):

    forecast            boosted trees (task 4), vehicles
    low, high           interval from the recent errors of the trees on counts, widened to hold the forecast
    chance_of_pickup    chance that the week has any pickup (first part of the two-part model)
    mean_last_4_weeks   the simple rule of task 2, as a reference and a fallback

`check` compares stored forecast files with the pickups that happened afterwards."""
from __future__ import annotations

import platform
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from dm import baselines as bl
from dm import features as ft
from dm import models as md
from dm import panel as pn
from dm.t2 import series_labels

TREE_SETTINGS = dict(learning_rate=0.03, max_leaf_nodes=7, min_samples_leaf=50)  # chosen on 2025 (task 4)
INPUTS = list(ft.FEATURES)
WEEK = pd.Timedelta(weeks=1)
STALE_DAYS = 10  # the extract is taken weekly; older than this and the forecast starts from an old week
REQUIRED = {
    "pickups": ["day", "loc_id", "vehicles", "truck_trips"],
    "deliveries": ["day", "loc_id", "vehicles"],
    "orderbook": ["pickup_day", "submit_day", "loc_id", "requests", "vehicles_requested"],
    "locations": ["loc_id", "loc_country"],
}
OUTPUT = ["origin_week", "target_week", "h", "series_id", "label", "group", "forecast", "low", "high",
          "chance_of_pickup", "mean_last_4_weeks"]


class Forecaster:
    """The three fitted parts behind one `fit(rows)` / `predict(rows)` on feature-table rows."""

    def __init__(self, inputs=INPUTS, settings=TREE_SETTINGS):
        self.inputs, self.settings = list(inputs), dict(settings)

    def fit(self, rows: pd.DataFrame) -> "Forecaster":
        self.trees_ = md.GBTModel(inputs=self.inputs, **self.settings).fit(rows)
        self.two_part_ = md.TwoPartModel(inputs=self.inputs, **self.settings).fit(rows)
        self.interval_ = md.ResidualInterval(md.CountGBT(inputs=self.inputs, **self.settings)).fit(rows)
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        f = self.trees_.predict(rows)["forecast"].to_numpy()
        q = self.interval_.predict(rows)
        return pd.DataFrame({
            "forecast": f,
            "low": np.floor(np.minimum(q["q10"].to_numpy(), f)),
            "high": np.ceil(np.maximum(q["q90"].to_numpy(), f)),
            "chance_of_pickup": self.two_part_.predict(rows)["p_pickup"].to_numpy()}, index=rows.index)


def check_inputs(ext: dict[str, pd.DataFrame], today=None, freshness: bool = True) -> tuple[list[str], list[str]]:
    """(errors, warnings) of the extracts. An error stops the run; a warning is printed with the forecast.
    Without `freshness` the age of the newest pickup day is not checked (training, replay of past weeks)."""
    errors, warnings = [], []
    for key, cols in REQUIRED.items():
        missing = [c for c in cols if c not in ext[key].columns]
        if missing:
            errors.append(f"{pn.RAW_FILES[key]}: missing columns {missing}")
        elif ext[key].empty:
            errors.append(f"{pn.RAW_FILES[key]}: no rows")
    if errors:
        return errors, warnings
    for key, col in (("pickups", "vehicles"), ("deliveries", "vehicles"), ("orderbook", "vehicles_requested")):
        n = int((ext[key][col] < 0).sum())
        if n:
            (errors if key == "pickups" else warnings).append(
                f"{pn.RAW_FILES[key]}: {n} rows with a negative {col}" + ("" if key == "pickups" else " (left out)"))
    if not freshness:
        return errors, warnings
    last = ext["pickups"]["day"].max()
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
    if last > today:
        errors.append(f"pickups_day.csv: last day {last.date()} is after today ({today.date()})")
    elif (today - last).days > STALE_DAYS:
        warnings.append(f"pickups end on {last.date()}, {(today - last).days} days before {today.date()}: "
                        "take a new extract")
    return errors, warnings


def extend_series_map(saved: pd.DataFrame, ext: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    """The series list is fixed at training. A location that appears later joins the group of its country
    if the model knows that group; otherwise its pickups are left out and counted in the returned note."""
    pick = ext["pickups"]
    new_ids = sorted(set(pick["loc_id"]) - set(saved["loc_id"]))
    if not new_ids:
        return saved, {"new_locations": 0, "vehicles_left_out": 0}
    country = ext["locations"].set_index("loc_id")["loc_country"].reindex(new_ids).fillna("??")
    new = pd.DataFrame({"loc_id": new_ids, "loc_country": country.to_numpy(),
                        "series_id": (country + ":other").to_numpy(), "kind": "country-other"})
    known = new["series_id"].isin(set(saved["series_id"]))
    left_out = int(pick.loc[pick["loc_id"].isin(new.loc[~known, "loc_id"]), "vehicles"].sum())
    return (pd.concat([saved, new[known]], ignore_index=True),
            {"new_locations": len(new_ids), "vehicles_left_out": left_out})


def build_panel(ext: dict[str, pd.DataFrame], series_map: pd.DataFrame, until=None) -> pd.DataFrame:
    """Weekly panel up to the last complete week of the pickups, or up to the week `until` if that is earlier."""
    end = pn.last_complete_week(ext["pickups"]["day"].max())
    if until is not None:
        end = min(end, pd.Timestamp(until))
    panel = pn.build_weekly_panel(ext, series_map, start="2015-01-05", end=end)
    panel["split"] = pn.time_split(panel)
    return panel


def future_rows(panel: pd.DataFrame, ob_clean: pd.DataFrame, series_map: pd.DataFrame) -> pd.DataFrame:
    """Feature rows of the four weeks after the last panel week (the origin). The target weeks are added to
    the panel as empty placeholders: every input looks back from the origin, so none of them reads these."""
    origin = panel["week_start"].max()
    last = panel[panel["week_start"] == origin]
    ahead = pd.concat([last.assign(week_start=origin + h * WEEK, vehicles=0, truck_trips=0, deliveries=0,
                                   truckloads=0) for h in bl.HORIZONS], ignore_index=True)
    iso = ahead["week_start"].dt.isocalendar()
    ahead["iso_year"], ahead["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    rows = ft.build_feature_table(pd.concat([panel, ahead], ignore_index=True), ob_clean, series_map,
                                  target_from=origin + WEEK)
    rows = rows[rows["origin_week"] == origin]
    return rows.drop(columns=["y", "y_log", "split"]).reset_index(drop=True)


def train(raw_dir, until=None) -> dict:
    """Fit on every row whose target week is over. Returns the bundle that `save` writes."""
    ext = pn.load_extracts(raw_dir)
    errors, warnings = check_inputs(ext, freshness=False)
    if errors:
        raise SystemExit("input check failed:\n  " + "\n  ".join(errors))
    series_map = pn.select_locations(ext["pickups"], ext["locations"], months=12, min_vehicles=300)
    panel = build_panel(ext, series_map, until)
    groups = bl.series_groups(panel)
    rows = ft.build_feature_table(panel, pn.clean_orderbook(ext["orderbook"]), series_map)
    model = Forecaster().fit(rows)
    meta = {"trained_on": pd.Timestamp.now().isoformat(timespec="seconds"),
            "last_week": panel["week_start"].max().date().isoformat(),
            "first_target_week": rows["target_week"].min().date().isoformat(),
            "rows": len(rows), "series": int(rows["series_id"].nunique()),
            "series_by_group": groups.value_counts().to_dict(),
            "inputs": INPUTS, "settings": TREE_SETTINGS, "warnings": warnings,
            "versions": {"python": platform.python_version(), "scikit-learn": sklearn.__version__,
                         "pandas": pd.__version__, "numpy": np.__version__}}
    return {"model": model, "series_map": series_map[["loc_id", "loc_country", "series_id", "kind"]],
            "groups": groups, "labels": series_labels(panel, groups), "meta": meta}


def save(bundle: dict, path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)
    return path


def load(path) -> dict:
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"{path} missing: train the model first (dm-train)")
    bundle = joblib.load(path)
    trained = bundle["meta"]["versions"]["scikit-learn"]
    if trained != sklearn.__version__:
        raise SystemExit(f"{path} was written with scikit-learn {trained}, this environment has "
                         f"{sklearn.__version__}: train again in this environment")
    return bundle


def forecast(bundle: dict, raw_dir, origin=None, today=None) -> tuple[pd.DataFrame, list[str]]:
    """Forecast table (OUTPUT columns) for the four weeks after the origin, and the warnings of the run.
    The origin is the last complete week of the pickups, or the earlier week `origin` (to replay the past)."""
    ext = pn.load_extracts(raw_dir)
    errors, warnings = check_inputs(ext, today, freshness=origin is None)
    if errors:
        raise SystemExit("input check failed:\n  " + "\n  ".join(errors))
    series_map, note = extend_series_map(bundle["series_map"], ext)
    if note["new_locations"]:
        warnings.append(f"{note['new_locations']} locations are new since training; "
                        f"{note['vehicles_left_out']} vehicles at locations of unknown groups are left out")
    panel = build_panel(ext, series_map, origin)
    origin_week = panel["week_start"].max()
    weeks_since = (origin_week - pd.Timestamp(bundle["meta"]["last_week"])).days // 7
    if weeks_since > md.REFIT_EVERY:
        warnings.append(f"the model was trained {weeks_since} weeks before this origin: train again "
                        f"(every {md.REFIT_EVERY} weeks)")
    rows = future_rows(panel, pn.clean_orderbook(ext["orderbook"]), series_map)
    pred = bundle["model"].predict(rows)
    out = pd.concat([rows[["origin_week", "target_week", "h", "series_id"]], pred], axis=1)
    out["label"] = out["series_id"].map(bundle["labels"])
    out["group"] = out["series_id"].map(bundle["groups"])
    out["mean_last_4_weeks"] = rows["mean_4"].to_numpy()
    out["forecast"] = out["forecast"].round(1)
    out["chance_of_pickup"] = out["chance_of_pickup"].round(2)
    return out[OUTPUT].sort_values(["group", "label", "h"]).reset_index(drop=True), warnings


def forecast_path(out_dir, origin_week) -> Path:
    iso = pd.Timestamp(origin_week).isocalendar()
    return Path(out_dir) / f"forecast_{iso.year}-W{iso.week:02d}.csv"


def read_forecasts(out_dir) -> pd.DataFrame:
    files = sorted(Path(out_dir).glob("forecast_*.csv"))
    if not files:
        raise SystemExit(f"no forecast files in {out_dir}")
    df = pd.concat([pd.read_csv(f, parse_dates=["origin_week", "target_week"], dtype={"series_id": str})
                    for f in files], ignore_index=True)
    return df


def check(stored: pd.DataFrame, panel: pd.DataFrame, groups=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Stored forecasts against the pickups that happened since. Returns the scored rows and one line per
    group: weeks, error of the model, error of the four-week mean, share of weeks inside and above the
    interval. The group of a series can change from one training to the next; with `groups` (series ->
    group of the newest model) every stored row is counted in the same group."""
    actual = panel[["series_id", "week_start", "vehicles"]].rename(
        columns={"week_start": "target_week", "vehicles": "actual"})
    d = stored.merge(actual, on=["series_id", "target_week"], how="inner")
    if groups is not None:
        d["group"] = d["series_id"].map(groups).fillna(d["group"])
    d["err_model"] = (d["forecast"] - d["actual"]).abs()
    d["err_mean_4"] = (d["mean_last_4_weeks"] - d["actual"]).abs()
    d["inside"] = ((d["actual"] >= d["low"]) & (d["actual"] <= d["high"])).astype(float)
    d["above"] = (d["actual"] > d["high"]).astype(float)
    g = d.groupby("group")
    summary = pd.DataFrame({
        "target_weeks": g["target_week"].nunique(), "rows": g.size(),
        "mae_model": g["err_model"].mean(), "mae_mean_last_4_weeks": g["err_mean_4"].mean(),
        "inside": g["inside"].mean(), "above": g["above"].mean()}).reset_index()
    return d, summary
