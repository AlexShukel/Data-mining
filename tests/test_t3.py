"""End-to-end test of dm.t3 on the tiny synthetic raw directory shared through conftest."""
import json
import re
import sys

import pandas as pd
import pytest
from conftest import CITIES, write_raw

from dm import features as ft
from dm import t3

CSVS = ["feature_list", "distribution", "level_by_split", "autocorrelation", "seasonal_index",
        "holiday_effect", "outliers", "backhaul_summary", "backhaul_by_series", "feature_relevance",
        "redundant_pairs", "feature_table_size", "autocorrelation_validation",
        "relevance_within_series", "relevance_noise_floor", "relevance_noise_floor_h1",
        "holiday_effect_validation"]
FIGS = ["fig_distribution", "fig_seasonality", "fig_autocorrelation", "fig_relevance"]


@pytest.fixture(scope="module")
def dirs(tmp_path_factory):
    base = tmp_path_factory.mktemp("t3")
    raw, out, proc = base / "raw", base / "out", base / "processed"
    raw.mkdir()
    write_raw(raw)
    t3.run(raw, out, proc)
    return out, proc


def test_all_outputs_exist(dirs):
    out, _ = dirs
    for f in [f"{c}.csv" for c in CSVS] + [f"{f}.pdf" for f in FIGS] + ["numbers.json"]:
        assert (out / f).stat().st_size > 0, f


def test_features_parquet_in_processed_only(dirs):
    out, proc = dirs
    assert not list(out.glob("*.parquet"))
    f = pd.read_parquet(proc / "features.parquet")
    assert "series_id" in f.columns and set(ft.FEATURES) <= set(f.columns)


def test_feature_list_covers_inputs(dirs):
    fl = pd.read_csv(dirs[0] / "feature_list.csv")
    assert list(fl.columns) == ["name", "family", "meaning", "known_at_origin"]
    assert set(ft.FEATURES) | {"country", "kind"} == set(fl["name"])
    assert set(fl["family"]) == {"past pickups", "deliveries", "requests", "calendar", "horizon", "static"}
    assert (fl["known_at_origin"].str.startswith("yes")).all()


def test_size_table_matches_features(dirs):
    out, proc = dirs
    f = pd.read_parquet(proc / "features.parquet")
    size = pd.read_csv(out / "feature_table_size.csv")
    tot = size[(size["split"] == "all") & (size["group"] == "all")].iloc[0]
    assert tot["rows"] == len(f) and tot["inputs"] == len(ft.FEATURES)
    assert tot["rows_with_nan_input"] == int(f[ft.FEATURES].isna().any(axis=1).sum())


def test_numbers_keys(dirs):
    n = json.loads((dirs[0] / "numbers.json").read_text())
    for key in ["feature_rows_train", "feature_rows_validation", "feature_rows_test", "feature_rows_total",
                "n_inputs", "feature_rows_with_nan_input", "distribution_hub_median", "distribution_hub_skew",
                "distribution_hub_skew_log", "distribution_hub_zero_share", "level_hub_train_mean_vehicles",
                "level_hub_test_zero_share", "autocorrelation_hub_lag1", "autocorrelation_hub_lag4",
                "autocorrelation_hub_lag52", "seasonal_index_highest_week", "seasonal_index_lowest_week",
                "holiday_effect_hub_mean_y_0", "holiday_effect_hub_n_2plus", "outliers_hub_weeks_flagged",
                "outliers_hub_share_of_nonzero_weeks", "backhaul_hub_best_lag", "backhaul_hub_best_median_r",
                "relevance_hub_top1_feature", "relevance_hub_top1_mi", "relevance_hub_top1_spearman",
                "relevance_hub_top5", "redundant_pairs", "countries_without_holiday_calendar"]:
        assert key in n, key
    assert n["n_inputs"] == len(ft.FEATURES)
    assert isinstance(n["redundant_pairs"], list)
    assert len(n["relevance_hub_top5"]) == 5


def test_supporting_statistics(dirs):
    out, _ = dirs
    n = json.loads((out / "numbers.json").read_text())
    for key in ["autocorrelation_validation_hub_lag1", "autocorrelation_validation_hub_lag4",
                "within_series_hub_top1_feature", "within_series_hub_top1_median_spearman",
                "within_series_all_top1_feature", "noise_floor_feature", "noise_floor_n_shuffles",
                "noise_floor_hub_mean_mi", "noise_floor_hub_max_mi", "noise_floor_all_max_mi",
                "holiday_effect_validation_hub_mean_y_0", "holiday_effect_validation_hub_n_0",
                "holiday_effect_validation_hub_n_2plus"]:
        assert key in n, key
    for f in t3.WITHIN_SERIES_KEYS:
        assert f"within_series_hub_{f}" in n and f"within_series_all_{f}" in n, f
    assert n["noise_floor_feature"] == "max_13"
    assert n["within_series_hub_top1_feature"] != "h"
    ac = pd.read_csv(out / "autocorrelation_validation.csv")
    assert list(ac.columns) == ["group", "lag", "median_r", "series"]
    ws = pd.read_csv(out / "relevance_within_series.csv", dtype={"h": str})
    assert list(ws.columns) == ["group", "h", "feature", "median_spearman", "series"]
    assert set(ws["feature"]) == set(ft.FEATURES) and "all" in set(ws["h"])
    nf = pd.read_csv(out / "relevance_noise_floor.csv")
    assert list(nf.columns) == ["group", "feature", "mean_mi", "max_mi", "n_shuffles"]
    assert (nf["feature"] == "max_13").all() and "all" in set(nf["group"])
    hv = pd.read_csv(out / "holiday_effect_validation.csv")
    he = pd.read_csv(out / "holiday_effect.csv")
    assert list(hv.columns) == list(he.columns)
    assert (hv["n_0"] + hv["n_1"] + hv["n_2plus"] <= he["n_0"] + he["n_1"] + he["n_2plus"]).all()


def test_relevance_figure_size(dirs):
    # about 5 inches wide so that the labels print larger at two thirds of the text width
    pdf = (dirs[0] / "fig_relevance.pdf").read_bytes()
    box = re.search(rb"/MediaBox \[ 0 0 ([\d.]+) ([\d.]+) \]", pdf)
    assert float(box.group(1)) / 72 == pytest.approx(5.0)


def test_numbers_are_plain(dirs):
    text = (dirs[0] / "numbers.json").read_text()
    assert "NaN" not in text
    for v in json.loads(text).values():
        if isinstance(v, float):
            assert v == round(v, 3)


def test_test_period_not_in_statistics(dirs):
    out, _ = dirs
    n = json.loads((out / "numbers.json").read_text())
    assert n["feature_rows_test"] > 0
    rel = pd.read_csv(out / "feature_relevance.csv")
    size = pd.read_csv(out / "feature_table_size.csv")
    s = size[(size["group"] == "all") & size["split"].isin(["train", "validation"])]["rows"].sum()
    assert rel[(rel["group"] == "all") & (rel["h"] == "all")]["n"].max() <= s


def test_anonymous(dirs):
    out, _ = dirs
    labels = set(pd.read_csv(out / "backhaul_by_series.csv", dtype=str)["series"])
    assert labels <= {"Hub A", "Site B", "PL:other"}
    for f in out.glob("*.csv"):
        df = pd.read_csv(f, dtype=str)
        assert not {"series_id", "loc_id", "loc_city"} & set(df.columns), f
        text = f.read_text()
        assert not any(c in text for c in CITIES), f
    assert not any(c in (out / "numbers.json").read_text() for c in CITIES)


def test_main_writes_to_given_dirs(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    write_raw(raw)
    monkeypatch.setattr(sys, "argv", ["dm.t3", "--raw", str(raw), "--out", str(tmp_path / "o"),
                                      "--processed", str(tmp_path / "p")])
    t3.main()
    assert (tmp_path / "o" / "numbers.json").exists() and (tmp_path / "p" / "features.parquet").exists()
