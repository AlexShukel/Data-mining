"""Tests for dm.quality on tiny synthetic extracts with one planted defect per check."""
import pandas as pd
import pytest

from dm import quality

EXTRACT_DATE = "2026-10-13"


def clean_ext() -> dict[str, pd.DataFrame]:
    pickups = pd.DataFrame({
        "day": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-01", "2024-01-03"]),
        "loc_id": [1, 1, 2, 2],
        "vehicles": [10, 8, 16, 7],
        "vehicles_plan_fallback": [0, 8, 4, 0],
        "truck_trips": [2, 1, 2, 1],
        "distinct_destinations": [3, 2, 4, 1],
        "distinct_dest_countries": [2, 1, 3, 1],
        "domestic_vehicles": [0, 2, 5, 7],
        "avg_load_delay_days": [1.0, 2.0, 0.5, 1.5],
    })
    deliveries = pd.DataFrame({
        "day": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-03"]),
        "loc_id": [1, 1, 2],
        "vehicles": [10, 8, 4],
        "vehicles_plan_fallback": [0, 8, 4],
        "truck_trips": [2, 1, 1],
    })
    orderbook = pd.DataFrame({
        "pickup_day": pd.to_datetime(["2024-01-05", "2024-01-06", "2024-01-06", "2024-01-07"]),
        "submit_day": pd.to_datetime(["2024-01-01", "2024-01-06", "2024-01-02", "2024-01-05"]),
        "loc_id": [1, 1, 2, 2],
        "request_type": ["CON", "STD", "STD", "CON"],
        "requests": [2, 1, 4, 3],
        "vehicles_requested": [22, 8, 40, 30],
        "vehicles_ordered": [11, 0, 40, 30],
    })
    locations = pd.DataFrame({
        "loc_id": [1, 2, 3],
        "loc_country": ["DE", "PL", "LT"],
        "lat": [52.5, 52.2, 54.7],
        "lon": [13.4, 21.0, 25.3],
    })
    return {"pickups": pickups, "deliveries": deliveries, "orderbook": orderbook, "locations": locations}


def defect_ext() -> dict[str, pd.DataFrame]:
    """Clean extract plus planted defects (each counted exactly in the tests)."""
    ext = clean_ext()
    p = ext["pickups"]
    p.loc[0, "avg_load_delay_days"] = float("nan")                        # 1 missing cell
    p.loc[1, "vehicles_plan_fallback"] = 9                                # fallback > vehicles
    p.loc[3, "loc_id"] = 99                                               # loc_id not in locations
    p.loc[3, "day"] = pd.Timestamp("2027-01-01")                          # after the extract date
    ext["pickups"] = pd.concat([p, p.iloc[[2]]], ignore_index=True)       # duplicate key + full row
    d = ext["deliveries"]
    d.loc[2, "truck_trips"] = 5                                           # truck_trips > vehicles
    ext["deliveries"] = d
    o = ext["orderbook"]
    o.loc[1, "submit_day"] = pd.Timestamp("2024-01-09")                   # negative lead time
    o.loc[2, "vehicles_requested"] = 480                                  # 120 per request is OK
    o.loc[3, "vehicles_requested"] = 400                                  # 133 per request > 120
    o.loc[3, "vehicles_ordered"] = 500                                    # ordered > requested
    o.loc[0, "submit_day"] = pd.Timestamp("2023-06-01")                   # lead time > 180 days
    ext["orderbook"] = o
    loc = ext["locations"]
    loc.loc[0, "lat"] = 95.0                                              # lat out of range
    loc.loc[1, "loc_country"] = "pl"                                      # bad country code
    loc.loc[2, "lon"] = float("nan")                                      # missing coordinate
    ext["locations"] = loc
    return ext


def row(df: pd.DataFrame, **match) -> pd.Series:
    sel = df
    for k, v in match.items():
        sel = sel[sel[k] == v]
    assert len(sel) == 1, match
    return sel.iloc[0]


def test_keys():
    assert quality.KEYS == {
        "pickups": ["day", "loc_id"],
        "deliveries": ["day", "loc_id"],
        "orderbook": ["pickup_day", "submit_day", "loc_id", "request_type"],
        "locations": ["loc_id"],
    }


def test_completeness_counts_missing_cells():
    c = quality.completeness(defect_ext())
    assert list(c.columns) == ["extract", "column", "rows", "missing", "missing_share"]
    r = row(c, extract="pickups", column="avg_load_delay_days")
    assert (r["rows"], r["missing"], r["missing_share"]) == (5, 1, 0.2)
    assert row(c, extract="locations", column="lon")["missing"] == 1
    assert c["missing"].sum() == 2
    assert len(c) == 9 + 5 + 7 + 4


def test_uniqueness_counts_repeated_keys_and_rows():
    u = quality.uniqueness(defect_ext()).set_index("extract")
    assert list(u.columns) == ["rows", "duplicate_keys", "duplicate_rows"]
    assert u.loc["pickups"].tolist() == [5, 1, 1]
    assert u.loc["deliveries"].tolist() == [3, 0, 0]
    assert u.loc["orderbook", "duplicate_keys"] == 0
    assert u.loc["locations"].tolist() == [3, 0, 0]


def test_validity_counts_each_rule():
    v = quality.validity(defect_ext(), EXTRACT_DATE)
    assert list(v.columns) == ["extract", "rule", "violations", "rows"]
    got = {(r.extract, r.rule): (r.violations, r.rows) for r in v.itertuples()}
    assert got[("pickups", "0 <= vehicles_plan_fallback <= vehicles")] == (1, 5)
    assert got[("pickups", "day within 2015-01-01 and extract date")] == (1, 5)
    assert got[("pickups", "vehicles >= 1")] == (0, 5)
    assert got[("deliveries", "1 <= truck_trips <= vehicles")] == (1, 3)
    assert got[("orderbook", "submit_day <= pickup_day")] == (1, 4)
    assert got[("orderbook", "lead time <= 180 days")] == (1, 4)
    assert got[("orderbook", "vehicles_requested / requests <= 120")] == (1, 4)
    assert got[("orderbook", "0 <= vehicles_ordered <= vehicles_requested")] == (1, 4)
    assert got[("locations", "lat in [-90, 90] and lon in [-180, 180]")] == (1, 3)
    assert got[("locations", "loc_country is a two-letter upper-case code")] == (1, 3)
    assert v["violations"].sum() == 9


def test_referential_reports_unknown_locations():
    r = quality.referential(defect_ext()).set_index("extract")
    assert list(r.columns) == ["loc_ids", "loc_ids_missing_in_locations", "rows_affected",
                               "vehicles_affected"]
    assert r.loc["pickups"].tolist() == [3, 1, 1, 7]
    assert r.loc["deliveries"].tolist() == [2, 0, 0, 0]
    assert r.loc["orderbook"].tolist() == [2, 0, 0, 0]


def test_timeliness_first_and_last_dates():
    t = quality.timeliness(defect_ext())
    assert list(t.columns) == ["extract", "column", "first", "last"]
    assert len(t) == 4
    r = row(t, extract="orderbook", column="submit_day")
    assert (r["first"], r["last"]) == (pd.Timestamp("2023-06-01"), pd.Timestamp("2024-01-09"))
    r = row(t, extract="pickups", column="day")
    assert r["last"] == pd.Timestamp("2027-01-01")


def test_plan_fallback_share():
    s = quality.plan_fallback_share(clean_ext())
    assert s["pickups"] == {"vehicles": 41, "vehicles_plan_fallback": 12, "share": 12 / 41}
    assert s["deliveries"] == {"vehicles": 22, "vehicles_plan_fallback": 12, "share": 12 / 22}


def test_clean_extract_has_no_violations_anywhere():
    ext = clean_ext()
    a = quality.audit(ext, EXTRACT_DATE)
    assert set(a) == {"completeness", "uniqueness", "validity", "referential", "timeliness",
                      "plan_fallback"}
    assert a["validity"]["violations"].sum() == 0
    assert a["completeness"]["missing"].sum() == 0
    assert a["uniqueness"][["duplicate_keys", "duplicate_rows"]].to_numpy().sum() == 0
    assert a["referential"][["loc_ids_missing_in_locations", "rows_affected",
                             "vehicles_affected"]].to_numpy().sum() == 0


def test_validity_names_missing_column():
    ext = clean_ext()
    ext["pickups"] = ext["pickups"].drop(columns=["truck_trips"])
    with pytest.raises(KeyError, match="truck_trips"):
        quality.validity(ext, EXTRACT_DATE)
