"""Deployed forecaster: future rows use nothing after the origin, the commands' functions run end to end."""
import numpy as np
import pandas as pd
import pytest

from conftest import write_raw
from dm import deploy
from dm import features as ft
from dm import panel as pn


@pytest.fixture(scope="module")
def raw(tmp_path_factory):
    path = tmp_path_factory.mktemp("raw")
    write_raw(path)
    return path


@pytest.fixture(scope="module")
def bundle(raw):
    return deploy.train(raw)


def test_future_rows_match_the_rows_built_once_the_weeks_are_known(raw):
    ext = pn.load_extracts(raw)
    series_map = pn.select_locations(ext["pickups"], ext["locations"], months=12, min_vehicles=300)
    ob = pn.clean_orderbook(ext["orderbook"])
    full = deploy.build_panel(ext, series_map)
    origin = full["week_start"].max() - 4 * deploy.WEEK
    ahead = deploy.future_rows(deploy.build_panel(ext, series_map, until=origin), ob, series_map)
    table = ft.build_feature_table(full, ob, series_map)
    known = table[table["origin_week"] == origin].reset_index(drop=True)
    assert len(ahead) == len(known) == 4 * full["series_id"].nunique()
    keys = ["series_id", "target_week", "h"]
    m = ahead.merge(known, on=keys, suffixes=("", "_known"))
    for f in ft.FEATURES:
        if f != "h":
            np.testing.assert_allclose(m[f], m[f + "_known"], equal_nan=True, err_msg=f)


def test_forecast_table(bundle, raw, tmp_path):
    path = deploy.save(bundle, tmp_path / "m.joblib")
    table, _ = deploy.forecast(deploy.load(path), raw, today="2026-09-01")
    assert list(table.columns) == deploy.OUTPUT
    assert len(table) == 4 * bundle["meta"]["series"]
    assert (table["origin_week"] == pd.Timestamp(bundle["meta"]["last_week"])).all()
    assert sorted(table["h"].unique()) == [1, 2, 3, 4]
    assert ((table["target_week"] - table["origin_week"]).dt.days == 7 * table["h"]).all()
    assert (table["low"] <= table["forecast"]).all() and (table["forecast"] <= table["high"]).all()
    assert table["chance_of_pickup"].between(0, 1).all() and (table["low"] >= 0).all()


def test_replay_origin_ignores_later_weeks(bundle, raw):
    origin = pd.Timestamp(bundle["meta"]["last_week"]) - 6 * deploy.WEEK
    table, warnings = deploy.forecast(bundle, raw, origin=origin)
    assert (table["origin_week"] == origin).all()
    assert not any("extract" in w for w in warnings)


def test_input_checks(raw):
    ext = pn.load_extracts(raw)
    assert deploy.check_inputs(ext, today="2026-09-01")[0] == []
    assert any("new extract" in w for w in deploy.check_inputs(ext, today="2026-10-01")[1])
    assert any("after today" in e for e in deploy.check_inputs(ext, today="2026-01-01")[0])
    bad = {**ext, "pickups": ext["pickups"].assign(vehicles=-1)}
    assert any("negative" in e for e in deploy.check_inputs(bad, today="2026-09-01")[0])
    missing = {**ext, "pickups": ext["pickups"].drop(columns="vehicles")}
    assert any("missing columns" in e for e in deploy.check_inputs(missing)[0])


def test_new_location_joins_its_country_group_or_is_left_out(bundle, raw):
    ext = pn.load_extracts(raw)
    extra = pd.DataFrame({"day": pd.to_datetime(["2026-08-03", "2026-08-04"]), "loc_id": [77, 88],
                          "vehicles": [5, 9], "truck_trips": [1, 2]})
    ext["pickups"] = pd.concat([ext["pickups"], extra], ignore_index=True)
    ext["locations"] = pd.concat([ext["locations"], pd.DataFrame(
        {"loc_id": [77, 88], "loc_country": ["PL", "XX"]})], ignore_index=True)
    assert "PL:other" in set(bundle["series_map"]["series_id"])
    mapped, note = deploy.extend_series_map(bundle["series_map"], ext)
    assert mapped.set_index("loc_id").loc[77, "series_id"] == "PL:other"
    assert 88 not in set(mapped["loc_id"])
    assert note == {"new_locations": 2, "vehicles_left_out": 9}


def test_check_scores_stored_forecasts_against_later_pickups():
    weeks = pd.to_datetime(["2026-08-03", "2026-08-10"])
    panel = pd.DataFrame({"series_id": "1", "week_start": weeks, "vehicles": [10, 30]})
    stored = pd.DataFrame({"series_id": "1", "target_week": list(weeks) + [pd.Timestamp("2026-08-17")],
                           "group": "hub", "forecast": [12.0, 20.0, 5.0], "low": [5, 5, 5],
                           "high": [15, 25, 9], "mean_last_4_weeks": [10.0, 10.0, 10.0]})
    rows, summary = deploy.check(stored, panel)
    s = summary.iloc[0]
    assert len(rows) == 2 and s["target_weeks"] == 2
    assert s["mae_model"] == 6.0 and s["mae_mean_last_4_weeks"] == 10.0
    assert s["inside"] == 0.5 and s["above"] == 0.5
