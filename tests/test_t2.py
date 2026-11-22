"""End-to-end test of dm.t2 on a tiny synthetic raw directory (upper-case headers, as SQLcl writes them)."""
import json
import sys

import pandas as pd
import pytest

from conftest import CITIES, write_raw
from dm import baselines as bl
from dm import t2

VAL_WEEKS = 52  # validation = ISO weeks 2025-01 .. 2025-52
FILES = ["quality_completeness.csv", "quality_uniqueness.csv", "quality_validity.csv",
         "quality_referential.csv", "quality_timeliness.csv", "quality_plan_fallback.csv",
         "orderbook_cleaning.csv", "split.csv", "baselines_by_group_h.csv", "baselines_by_group.csv",
         "baselines_by_series.csv", "fig_split.pdf", "fig_baselines.pdf", "numbers.json"]


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    base = tmp_path_factory.mktemp("t2")
    raw, out_dir = base / "raw", base / "out"
    raw.mkdir()
    write_raw(raw)
    t2.run(raw, out_dir, "2026-09-01")
    return out_dir


def test_all_outputs_exist(out):
    for f in FILES:
        assert (out / f).stat().st_size > 0, f


def test_numbers_keys(out):
    n = json.loads((out / "numbers.json").read_text())
    for key in ["rows_pickups", "rows_orderbook", "missing_cells_total", "columns_with_missing",
                "duplicate_keys_pickups", "validity_violations_orderbook", "validity_top_rules_orderbook",
                "plan_fallback_share_deliveries", "orderbook_rows_dropped", "orderbook_vehicles_dropped",
                "n_series_hub", "n_series_campaign_site", "n_series_country_aggregate", "panel_rows",
                "rows_validation", "weeks_train", "last_pickup_date", "mae_hub_seasonal_naive",
                "wape_hub_order_book", "mae_trucks_campaign_site_recent_mean", "best_rule_hub_h1",
                "best_rule_country_aggregate_pooled"]:
        assert key in n, key
    assert n["orderbook_rows_dropped"] == 1
    assert n["last_pickup_date"] == "2026-08-30"
    assert n["n_series_hub"] == 1 and n["n_series_campaign_site"] == 1 and n["n_series_country_aggregate"] == 1


def test_split_table(out):
    s = pd.read_csv(out / "split.csv")
    assert set(s["split"]) == {"history", "train", "validation", "test"}
    assert set(s["group"]) == {"all", "hub", "campaign site", "country aggregate"}
    v = s[(s.split == "validation") & (s.group == "all")].iloc[0]
    assert v["first_week"] == "2025-01" and v["last_week"] == "2025-52"


def test_only_validation_weeks_are_scored(out):
    s = pd.read_csv(out / "split.csv")
    val = s[s.split == "validation"].set_index("group")
    assert (val["weeks"] == VAL_WEEKS).all()
    b = pd.read_csv(out / "baselines_by_group.csv")
    assert len(b) == len(t2.RULES) * len(t2.GROUPS)
    assert set(b["rule"]) == set(t2.RULES) and set(b["group"]) == set(t2.GROUPS)
    for r in b.itertuples():
        assert r.n == VAL_WEEKS * len(bl.HORIZONS) * val.loc[r.group, "series"], (r.rule, r.group)
        assert r.n_dropped == 0, (r.rule, r.group)


def test_series_labels_are_anonymous(out):
    b = pd.read_csv(out / "baselines_by_series.csv", dtype=str)
    labels = set(b["series"])
    assert labels == {"Hub A", "Site B", "PL:other"}  # location 3 (PL) is too small for its own series
    assert not labels & {"1", "2", "3"}  # the synthetic loc_ids
    assert not any(s.strip().isdigit() for s in labels)
    assert "loc_id" not in b.columns and "series_id" not in b.columns


def test_extract_date_defaults_to_latest_submit_day(out, tmp_path, monkeypatch):
    assert json.loads((out / "numbers.json").read_text())["extract_date"] == "2026-09-01"  # given explicitly
    raw, out2 = tmp_path / "raw", tmp_path / "out"
    raw.mkdir()
    write_raw(raw)
    monkeypatch.setattr(sys, "argv", ["dm.t2", "--raw", str(raw), "--out", str(out2)])
    t2.main()
    latest = pd.to_datetime(pd.read_csv(raw / "orderbook_day.csv")["SUBMIT_DAY"]).max()
    assert str(latest.date()) == "2026-08-27"  # last hub day 2026-08-30 minus three days
    assert json.loads((out2 / "numbers.json").read_text())["extract_date"] == "2026-08-27"


def test_no_city_in_outputs(out):
    for f in out.glob("*.csv"):
        df = pd.read_csv(f)
        assert "loc_city" not in df.columns, f
    for f in list(out.glob("*.csv")) + [out / "numbers.json"]:
        text = f.read_text()
        for city in CITIES:
            assert city not in text, (f, city)
