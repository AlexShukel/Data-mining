"""Tests for dm.features on small synthetic panels (3 series, 90 weeks, a small order book)."""
import numpy as np
import pandas as pd
import pytest

from dm import baselines as bl
from dm import features as ft
from dm import panel as pn

START = pd.Timestamp("2024-01-01")  # a Monday
N_WEEKS = 90
WEEKS = pd.date_range(START, periods=N_WEEKS, freq="W-MON")
WEEK = pd.Timedelta(weeks=1)
DAY = pd.Timedelta(days=1)
ORIGIN = 70  # index of the origin week used in the hand-computed tests


def series_values() -> dict[str, list[int]]:
    dense = [10 + (i * 7) % 11 for i in range(N_WEEKS)]
    for i in (62, 66, 67, 68):  # zero weeks inside the 13-week window of ORIGIN; last pickup at 69
        dense[i] = 0
    dense[69], dense[70] = 4, 0  # week 70 itself has no pickup, week 69 has
    rare = [0] * N_WEEKS
    rare[2], rare[10] = 8, 6  # last pickup 60 weeks before ORIGIN
    other = [(i * 3) % 5 for i in range(N_WEEKS)]
    return {"1": dense, "2": rare, "FR:other": other}


def make_panel() -> pd.DataFrame:
    kinds = {"1": "location", "2": "location", "FR:other": "country-other"}
    rows = []
    for sid, vals in series_values().items():
        for i, w in enumerate(WEEKS):
            rows.append({"series_id": sid, "week_start": w, "vehicles": vals[i],
                         "deliveries": (i * 5) % 7, "kind": kinds[sid]})
    p = pd.DataFrame(rows)
    iso = p["week_start"].dt.isocalendar()
    p["iso_year"], p["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    return p


def make_series_map() -> pd.DataFrame:
    return pd.DataFrame({"loc_id": [1, 2, 3], "series_id": ["1", "2", "FR:other"],
                         "kind": ["location", "location", "country-other"],
                         "loc_country": ["DE", "AT", "FR"]})


def make_orderbook() -> pd.DataFrame:
    """Series 1 (loc 1): requests for the target week WEEKS[ORIGIN + 1] and for the origin week."""
    origin, target = WEEKS[ORIGIN], WEEKS[ORIGIN + 1]
    sunday, monday = origin + 6 * DAY, origin + 7 * DAY
    return pd.DataFrame({
        "loc_id": [1, 1, 1, 1, 1, 1],
        "pickup_day": [target + DAY, target + 4 * DAY, target + 2 * DAY,  # target week
                       origin + 2 * DAY, origin + 5 * DAY, origin + 3 * DAY],  # origin week
        "submit_day": [origin - 3 * DAY, sunday, monday,
                       origin - 10 * DAY, sunday, monday],  # last one is a Monday submission
        "vehicles_requested": [4, 6, 10, 3, 5, 100],
        "requests": [1] * 6,
    })


def build(panel=None, ob=None, **kw):
    return ft.build_feature_table(panel if panel is not None else make_panel(),
                                  ob if ob is not None else make_orderbook(), make_series_map(),
                                  target_from=kw.pop("target_from", WEEKS[ORIGIN + 1]),
                                  target_to=kw.pop("target_to", WEEKS[ORIGIN + 4]), **kw)


def row(tab, sid="1", h=1):
    return tab[(tab.series_id == sid) & (tab.h == h)].iloc[0]


def test_past_pickup_features_hand_computed():
    tab = build()
    r = row(tab)  # origin ORIGIN, target ORIGIN + 1
    assert r["origin_week"] == WEEKS[ORIGIN]
    v = series_values()["1"]
    w13 = v[ORIGIN - 12: ORIGIN + 1]
    assert [r[f"veh_w{k}"] for k in range(4)] == [v[ORIGIN], v[ORIGIN - 1], v[ORIGIN - 2], v[ORIGIN - 3]]
    assert r["veh_w0"] == 0 and r["veh_w1"] == 4 and r["veh_w2"] == 0
    assert r["mean_4"] == pytest.approx(np.mean(v[ORIGIN - 3: ORIGIN + 1]))
    assert r["mean_13"] == pytest.approx(np.mean(w13))
    assert r["std_13"] == pytest.approx(np.std(w13))  # population std
    assert r["max_13"] == max(w13)
    assert r["zero_share_13"] == pytest.approx(sum(x == 0 for x in w13) / 13)
    assert r["zero_share_13"] == pytest.approx(5 / 13)  # zero weeks 62, 66, 67, 68, 70 in weeks 58..70
    assert r["weeks_since_pickup"] == 1
    assert r["same_week_last_year"] == v[ORIGIN + 1 - 52]


def test_weeks_since_pickup_cap_and_zero():
    tab = build()
    assert row(tab, "2")["weeks_since_pickup"] == ft.SINCE_CAP  # last pickup 60 weeks before the origin
    r = row(build(target_from=WEEKS[70], target_to=WEEKS[70]))  # origin 69
    assert series_values()["1"][69] > 0 and r["weeks_since_pickup"] == 0


def test_weeks_since_pickup_after_gap():
    # series 1: pickup at week 65, zero at 66, 67, 68, pickup at 69
    t = ft.build_feature_table(make_panel(), make_orderbook(), make_series_map(),
                               target_from=WEEKS[67], target_to=WEEKS[67])
    s = t[(t.series_id == "1") & (t.h == 1)]  # origin 66: 1 week after the pickup at 65
    assert s["weeks_since_pickup"].iloc[0] == 1
    t = ft.build_feature_table(make_panel(), make_orderbook(), make_series_map(),
                               target_from=WEEKS[69], target_to=WEEKS[69])
    s = t[(t.series_id == "1")].set_index("h")["weeks_since_pickup"]  # origins 68, 67, 66, 65
    assert s.to_dict() == {1: 3, 2: 2, 3: 1, 4: 0}


def test_deliveries_features():
    r = row(build())
    d = [(i * 5) % 7 for i in range(N_WEEKS)]
    assert r["deliv_w0"] == d[ORIGIN]
    assert r["deliv_mean_4"] == pytest.approx(np.mean(d[ORIGIN - 3: ORIGIN + 1]))


def test_requests_known_and_w0():
    panel, ob, sm = make_panel(), make_orderbook(), make_series_map()
    tab = build(panel, ob)
    r = row(tab)
    assert r["target_week"] == WEEKS[ORIGIN + 1]
    # target week: submitted up to the origin Sunday: 4 + 6, the Monday submission (10) is unknown
    assert r["req_known"] == 10
    base = bl.origins_targets(panel, [WEEKS[ORIGIN + 1]])
    ref = bl.order_book(panel, ob, sm, base)
    expect = ref[(ref.series_id == "1") & (ref.h == 1)]["forecast"].iloc[0]
    assert r["req_known"] == expect
    # origin week: pickup_day in the origin week and submitted by the Sunday: 3 + 5, not the Monday one
    assert r["req_w0"] == 8
    assert row(tab, "2")["req_known"] == 0 and row(tab, "2")["req_w0"] == 0


def test_moving_submit_day_to_monday_removes_request():
    ob = make_orderbook()
    origin = WEEKS[ORIGIN]
    ob.loc[0, "submit_day"] = origin + 7 * DAY
    ob.loc[4, "submit_day"] = origin + 7 * DAY
    r = row(build(ob=ob))
    assert r["req_known"] == 6  # 4 removed
    assert r["req_w0"] == 3  # 5 removed


def test_holiday_days():
    assert ft.holiday_days("DE", pd.Timestamp("2025-12-22")) == 2  # 25 and 26 December
    assert ft.holiday_days("DE", pd.Timestamp("2025-12-15")) == 0
    # 25 and 26 December 2021 were Saturday and Sunday: weekend only
    assert ft.holiday_days("DE", pd.Timestamp("2021-12-20")) == 0
    assert ft.holiday_days("ZZ", pd.Timestamp("2025-12-22")) == 0
    assert ft.holiday_days("??", pd.Timestamp("2025-12-22")) == 0
    assert ft.unknown_holiday_countries(["DE", "ZZ", "??", "DE", "FR"]) == ["??", "ZZ"]


def test_holiday_days_year_boundary():
    # week of 2024-12-30 holds 1 January 2025 (Wednesday)
    assert ft.holiday_days("DE", pd.Timestamp("2024-12-30")) == 1


def test_holiday_column_uses_country_of_series():
    panel = make_panel()
    tab = ft.build_feature_table(panel, make_orderbook(), make_series_map(),
                                 target_from=pd.Timestamp("2024-12-23"), target_to=pd.Timestamp("2024-12-30"))
    assert set(tab["country"]) == {"DE", "AT", "FR"}
    r = tab[(tab.series_id == "1") & (tab.target_week == pd.Timestamp("2024-12-23")) & (tab.h == 1)].iloc[0]
    assert r["holiday_days"] == 2  # DE: 25 and 26 December are Wednesday and Thursday
    r = tab[(tab.series_id == "FR:other") & (tab.target_week == pd.Timestamp("2024-12-30")) & (tab.h == 1)].iloc[0]
    assert r["holiday_days"] == 1  # FR: 1 January


def test_calendar_week_features():
    r = row(build())
    iso_week = WEEKS[ORIGIN + 1].isocalendar().week
    assert r["woy_sin"] == pytest.approx(np.sin(2 * np.pi * iso_week / 52))
    assert r["woy_cos"] == pytest.approx(np.cos(2 * np.pi * iso_week / 52))


def test_no_future_information():
    panel, ob = make_panel(), make_orderbook()
    tab = build(panel, ob)
    origin = WEEKS[ORIGIN]
    changed = panel.copy()
    late = changed["week_start"] > origin
    changed.loc[late, "vehicles"] += 37
    changed.loc[late, "deliveries"] += 11
    tab2 = build(changed, ob)
    # rows of the one origin: every series, every h (targets ORIGIN + 1 .. ORIGIN + 4)
    a = tab[tab.origin_week == origin].reset_index(drop=True)
    b = tab2[tab2.origin_week == origin].reset_index(drop=True)
    assert len(a) == 12 and len(b) == 12
    pd.testing.assert_frame_equal(a[ft.FEATURES], b[ft.FEATURES])
    assert not (a["y"] == b["y"]).any()  # the target changed


def test_grid_and_labels():
    panel = make_panel()
    tab = build(panel)
    n_targets = 4
    assert len(tab) == 3 * n_targets * 4
    assert (tab["target_week"] - tab["origin_week"] == tab["h"] * WEEK).all()
    assert set(tab["h"]) == set(bl.HORIZONS)
    assert np.allclose(tab["y_log"], np.log1p(tab["y"]))
    iso = tab["target_week"].dt.isocalendar()
    exp = pn.time_split(pd.DataFrame({"iso_year": iso["year"].astype(int), "week_start": tab["target_week"]}))
    assert (tab["split"] == exp).all()
    assert set(tab["split"]) == {"validation"}  # weeks 71..74 fall in 2025
    assert set(tab["group"]) <= {"hub", "campaign site", "country aggregate"}
    assert tab.loc[tab.series_id == "FR:other", "group"].eq("country aggregate").all()
    assert set(tab.loc[tab.series_id == "FR:other", "country"]) == {"FR"}
    assert set(tab.loc[tab.series_id == "1", "country"]) == {"DE"}
    assert set(tab["kind"]) == {"location", "country-other"}
    assert all(c in tab.columns for c in ft.FEATURES)
    assert all(pd.api.types.is_numeric_dtype(tab[c]) for c in ft.FEATURES)
    assert not tab[ft.FEATURES].isna().any().any()
    y = panel.set_index(["series_id", "week_start"])["vehicles"]
    assert (tab["y"].to_numpy() == y.loc[list(zip(tab["series_id"], tab["target_week"]))].to_numpy()).all()


def test_default_target_range_and_nan_before_panel_start():
    panel = make_panel()
    tab = ft.build_feature_table(panel, make_orderbook(), make_series_map(),
                                 target_from=WEEKS[0], target_to=WEEKS[2])
    assert len(tab) == 3 * 3 * 4
    assert tab["mean_13"].isna().all() and tab["same_week_last_year"].isna().all()
    tab = ft.build_feature_table(panel, make_orderbook(), make_series_map(), target_from=WEEKS[-2])
    assert set(tab["target_week"]) == set(WEEKS[-2:])
