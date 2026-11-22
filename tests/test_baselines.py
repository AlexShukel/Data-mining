"""Tests for dm.baselines on small synthetic panels (2 to 3 series, 65 weeks)."""
import numpy as np
import pandas as pd
import pytest

from dm import baselines as bl
from dm.panel import BREAK

START = pd.Timestamp("2024-01-01")  # a Monday
N_WEEKS = 65
WEEKS = pd.date_range(START, periods=N_WEEKS, freq="W-MON")


def make_panel() -> pd.DataFrame:
    rows = []
    for sid, kind, base in [("1", "location", 20), ("2", "location", 2), ("XX:other", "country-other", 5)]:
        for i, w in enumerate(WEEKS):
            v = base + (i * 7 + int(sid[0] == "X") * 3) % 11 if base > 2 else int(i % 9 == 0) * 8
            rows.append({"series_id": sid, "week_start": w, "vehicles": v, "kind": kind})
    p = pd.DataFrame(rows)
    iso = p["week_start"].dt.isocalendar()
    p["iso_year"], p["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    return p


def make_series_map() -> pd.DataFrame:
    return pd.DataFrame({"loc_id": [1, 2, 3], "series_id": ["1", "2", "XX:other"],
                         "kind": ["location", "location", "country-other"]})


def make_orderbook(origin: pd.Timestamp, target: pd.Timestamp) -> pd.DataFrame:
    """Rows for series 1 / loc 1 around one origin and its h=1 target week."""
    sunday = origin + pd.Timedelta(days=6)
    monday = origin + pd.Timedelta(days=7)
    return pd.DataFrame({
        "loc_id": [1, 1, 1, 1, 2],
        "pickup_day": [target + pd.Timedelta(days=1), target + pd.Timedelta(days=4), target + pd.Timedelta(days=2),
                       target + pd.Timedelta(days=7), target],  # 4th row falls in the next week
        "submit_day": [origin - pd.Timedelta(days=3), sunday, monday, origin, origin],
        "vehicles_requested": [4, 6, 10, 100, 3],
        "requests": [1, 1, 1, 1, 1],
    })


def frame(panel, origin, targets=None):
    targets = targets if targets is not None else [origin + pd.Timedelta(weeks=h) for h in bl.HORIZONS]
    df = bl.origins_targets(panel, targets)
    return df[df["origin_week"] == origin].reset_index(drop=True)


def test_origins_targets_shape_and_actual():
    p = make_panel()
    t = [WEEKS[60], WEEKS[61]]
    df = bl.origins_targets(p, t)
    assert len(df) == 3 * 2 * 4
    assert set(df.columns) >= {"series_id", "target_week", "h", "origin_week", "actual"}
    assert ((df["target_week"] - df["origin_week"]) == pd.to_timedelta(df["h"] * 7, unit="D")).all()
    row = df[(df.series_id == "1") & (df.target_week == WEEKS[61]) & (df.h == 2)].iloc[0]
    assert row["origin_week"] == WEEKS[59]
    assert row["actual"] == p[(p.series_id == "1") & (p.week_start == WEEKS[61])]["vehicles"].iloc[0]


def test_seasonal_naive_is_value_52_weeks_earlier():
    p = make_panel()
    df = bl.seasonal_naive(p, bl.origins_targets(p, [WEEKS[60], WEEKS[64]]))
    for _, r in df.iterrows():
        want = p[(p.series_id == r.series_id) & (p.week_start == r.target_week - pd.Timedelta(days=364))]["vehicles"]
        assert r["forecast"] == want.iloc[0]


def test_seasonal_naive_nan_when_panel_starts_later():
    p = make_panel()
    df = bl.seasonal_naive(p, bl.origins_targets(p, [WEEKS[51], WEEKS[52]]))
    assert df.loc[df.target_week == WEEKS[51], "forecast"].isna().all()  # needs week -1
    assert df.loc[df.target_week == WEEKS[52], "forecast"].notna().all()


def test_recent_mean_hand_computed_and_constant_over_h():
    p = make_panel()
    origin = WEEKS[58]
    df = bl.recent_mean(p, frame(p, origin))
    for sid in ["1", "2", "XX:other"]:
        v = p[(p.series_id == sid) & p.week_start.between(origin - pd.Timedelta(weeks=3), origin)]["vehicles"]
        assert len(v) == 4
        got = df[df.series_id == sid]["forecast"]
        assert got.nunique() == 1 and len(got) == 4
        assert got.iloc[0] == pytest.approx(v.mean())


def test_recent_mean_nan_with_fewer_than_four_weeks():
    p = make_panel()
    df = bl.recent_mean(p, bl.origins_targets(p, [WEEKS[3], WEEKS[4]]))
    # origin of (target 3, h=1) is week 2: only weeks 0..2 exist
    assert df.loc[(df.target_week == WEEKS[3]) & (df.h == 1), "forecast"].isna().all()
    assert df.loc[(df.target_week == WEEKS[4]) & (df.h == 1), "forecast"].notna().all()  # origin week 3


def test_orderbook_hand_computed():
    p, sm = make_panel(), make_series_map()
    origin = WEEKS[58]
    target = WEEKS[59]
    ob = make_orderbook(origin, target)
    df = bl.order_book(p, ob, sm, frame(p, origin, [target]))
    got = df.set_index("series_id")["forecast"]
    assert got["1"] == 4 + 6  # submitted by Sunday; Monday row and next-week row excluded
    assert got["2"] == 3
    assert got["XX:other"] == 0
    df2 = bl.order_book(p, ob, sm, frame(p, origin, [target]), include_origin_monday=True)
    assert df2.set_index("series_id")["forecast"]["1"] == 4 + 6 + 10


def test_no_leakage_vehicles_after_origin_do_not_change_forecasts():
    p, sm = make_panel(), make_series_map()
    origin = WEEKS[55]
    targets = [origin + pd.Timedelta(weeks=h) for h in bl.HORIZONS]
    ob = make_orderbook(origin, targets[0])
    p2 = p.copy()
    p2.loc[p2.week_start > origin, "vehicles"] += 1000
    for name, fn in [("seasonal_naive", lambda q: bl.seasonal_naive(q, frame(q, origin, targets))),
                     ("recent_mean", lambda q: bl.recent_mean(q, frame(q, origin, targets))),
                     ("order_book", lambda q: bl.order_book(q, ob, sm, frame(q, origin, targets))),
                     ("order_book_monday", lambda q: bl.order_book(q, ob, sm, frame(q, origin, targets), True))]:
        a, b = fn(p), fn(p2)
        key = ["series_id", "target_week"]
        a, b = a.sort_values(key).reset_index(drop=True), b.sort_values(key).reset_index(drop=True)
        assert a["forecast"].fillna(-1).tolist() == b["forecast"].fillna(-1).tolist(), name
        assert not np.allclose(a["actual"], b["actual"])  # the perturbation did reach the actuals


def test_orderbook_cutoff_is_end_of_origin_week_for_longer_horizons():
    p, sm = make_panel(), make_series_map()
    origin = WEEKS[57]
    target = origin + pd.Timedelta(weeks=2)
    ob = pd.DataFrame({
        "loc_id": [1, 1],
        "pickup_day": [target + pd.Timedelta(days=1), target + pd.Timedelta(days=2)],
        # early: Saturday before the h=2 origin week; late: Tuesday of the week after it (origin + 8 days)
        "submit_day": [origin - pd.Timedelta(days=2), origin + pd.Timedelta(days=8)],
        "vehicles_requested": [5, 7],
        "requests": [1, 1],
    })
    df = bl.origins_targets(p, [target])
    df = df[df["series_id"] == "1"].reset_index(drop=True)
    assert df.set_index("h")["origin_week"].to_dict() == {h: target - pd.Timedelta(weeks=h) for h in bl.HORIZONS}
    for monday in (False, True):
        got = bl.order_book(p, ob, sm, df, include_origin_monday=monday).set_index("h")["forecast"]
        assert got[2] == 5, monday   # submitted after the h=2 origin week (and its Monday): not known yet
        assert got[1] == 5 + 7, monday  # same target from the next origin: now known
        assert got[3] == 5, monday   # early request falls inside the h=3 origin week
        assert got[4] == 0, monday   # both requests come after the h=4 origin week


def test_submit_day_moved_to_monday_leaves_order_book_but_not_monday_variant():
    p, sm = make_panel(), make_series_map()
    origin, target = WEEKS[58], WEEKS[59]
    ob = make_orderbook(origin, target)
    sunday = origin + pd.Timedelta(days=6)
    assert (ob["submit_day"] == sunday).sum() == 1
    ob2 = ob.copy()
    ob2.loc[ob2["submit_day"] == sunday, "submit_day"] = origin + pd.Timedelta(days=7)
    f = lambda o, **kw: bl.order_book(p, o, sm, frame(p, origin, [target]), **kw).set_index("series_id")["forecast"]["1"]
    assert f(ob) == 10 and f(ob2) == 4
    assert f(ob2, include_origin_monday=True) == 20


def test_score_exact_values():
    df = pd.DataFrame({
        "rule": ["a"] * 5,
        "actual": [12, 12, 16, 10, 5],
        "forecast": [9, 4, 16, 14, np.nan],
    })
    s = bl.score(df, ["rule"]).iloc[0]
    assert s["n"] == 4 and s["n_dropped"] == 1
    assert s["mae"] == pytest.approx((3 + 8 + 0 + 4) / 4)
    assert s["wape"] == pytest.approx(15 / (12 + 12 + 16 + 10))
    # trucks: 9/8=1.125->1 vs 12/8=1.5->2 (floor(x+.5)): 1; 4/8=.5->1 vs 2: 1; 0; 14/8=1.75->2 vs 10/8=1.25->1: 1
    assert s["mae_trucks"] == pytest.approx((1 + 1 + 0 + 1) / 4)
    assert s["bias"] == pytest.approx((-3 - 8 + 0 + 4) / 4)


def test_score_car_error_nonzero_truck_error_zero_and_half_up():
    df = pd.DataFrame({"g": ["x", "x", "y"], "actual": [12, 12, 0], "forecast": [9, 4, 3]})
    s = bl.score(df, ["g"]).set_index("g")
    # 9 vs 12: round(1.125)=1, round(1.5)=2 -> 1 ; 4 vs 12: round(.5 half up)=1, 2 -> 1
    assert s.loc["x", "mae_trucks"] == 1.0
    df2 = pd.DataFrame({"g": ["x"], "actual": [10], "forecast": [9]})  # 1.25->1 and 1.125->1: truck error 0
    r = bl.score(df2, ["g"]).iloc[0]
    assert r["mae"] == 1.0 and r["mae_trucks"] == 0.0
    assert np.isnan(s.loc["y", "wape"])  # sum of actuals is zero


def test_score_group_with_all_nan_forecast():
    df = pd.DataFrame({"g": ["x", "y"], "actual": [3, 4], "forecast": [np.nan, 4.0]})
    s = bl.score(df, ["g"]).set_index("g")
    assert s.loc["x", "n"] == 0 and s.loc["x", "n_dropped"] == 1 and np.isnan(s.loc["x", "mae"])
    assert s.loc["y", "n"] == 1


def test_series_groups():
    p = make_panel()
    p = p[p.week_start >= BREAK - pd.Timedelta(weeks=10)]
    g = bl.series_groups(p)
    assert g["XX:other"] == "country aggregate"
    assert g["1"] == "hub"            # dense, steady
    assert g["2"] == "campaign site"  # one non-zero week in nine
    assert list(g.index) == sorted(g.index)


def test_evaluate_columns_rules_and_relative_mae():
    p, sm = make_panel(), make_series_map()
    targets = list(WEEKS[56:60])
    ob = make_orderbook(WEEKS[55], WEEKS[56])
    ev = bl.evaluate(p, ob, sm, targets)
    assert list(ev.columns) == ["rule", "series_id", "target_week", "h", "origin_week", "actual", "forecast", "group"]
    assert set(ev["rule"]) == {"seasonal_naive", "recent_mean", "order_book", "order_book_incl_monday"}
    assert len(ev) == 4 * 3 * 4 * 4
    sc = bl.score(ev, ["rule", "group", "h"])
    rel = bl.relative_mae(sc)
    ref = rel[rel["rule"] == "seasonal_naive"]
    assert (ref["mae_rel"].dropna() == 1.0).all() and ref["mae_rel"].notna().any()
    assert "mae_rel" in rel.columns and len(rel) == len(sc)


def test_relative_mae_nan_when_reference_zero():
    sc = pd.DataFrame({"rule": ["seasonal_naive", "recent_mean"], "group": ["hub", "hub"], "h": [1, 1],
                       "mae": [0.0, 2.0]})
    rel = bl.relative_mae(sc)
    assert rel["mae_rel"].isna().all()


def test_relative_mae_extra_grouping_column_keeps_rows_and_values():
    rows = []
    for split, ref_mae in [("val", 2.0), ("test", 4.0)]:
        for h in (1, 2):
            rows.append({"rule": "seasonal_naive", "group": "hub", "split": split, "h": h, "mae": ref_mae + h})
            rows.append({"rule": "recent_mean", "group": "hub", "split": split, "h": h, "mae": 3.0})
    sc = pd.DataFrame(rows)
    rel = bl.relative_mae(sc)
    assert len(rel) == len(sc)
    for _, r in rel.iterrows():
        ref = sc[(sc.rule == "seasonal_naive") & (sc.split == r["split"]) & (sc.h == r["h"])]["mae"].iloc[0]
        assert r["mae_rel"] == pytest.approx(r["mae"] / ref)
