"""Tests for dm.eda on small hand-built panels and feature tables."""
import numpy as np
import pandas as pd
import pytest

from dm import eda
from dm.panel import BREAK, time_split

WEEK = pd.Timedelta(days=7)


def make_panel(series: dict, start=BREAK, n=130, poison=True) -> pd.DataFrame:
    """series: sid -> (group, vehicles, deliveries); vehicles/deliveries are a callable of the week index
    (0 = start) or a list padded with zeros. Test-period rows are poisoned with large varying values."""
    def vals(spec, i):
        if spec is None:
            return 0
        return int(spec(i)) if callable(spec) else (spec[i] if i < len(spec) else 0)

    rows = []
    for sid, (group, veh, dlv) in series.items():
        for i in range(n):
            rows.append({"series_id": sid, "week_start": start + i * WEEK, "vehicles": vals(veh, i),
                         "deliveries": vals(dlv, i), "group": group,
                         "kind": "country-other" if group == "country aggregate" else "location"})
    p = pd.DataFrame(rows)
    iso = p["week_start"].dt.isocalendar()
    p["iso_year"], p["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    p["split"] = time_split(p)
    if poison:
        t = p["split"] == "test"
        p.loc[t, "vehicles"] = 1000 + 37 * np.arange(t.sum())
        p.loc[t, "deliveries"] = 500 + 91 * np.arange(t.sum())
    return p


def analysis(p):
    return p[p["split"].isin(["train", "validation"])]


def test_distribution_summary():
    p = make_panel({"a": ("hub", [1, 2, 3, 4], None), "b": ("campaign site", [5], None)})
    out = eda.distribution_summary(p).set_index("group")
    n = len(analysis(p)) // 2  # rows per series
    hub = out.loc["hub"]
    assert hub["rows"] == n
    assert hub["zero_share"] == pytest.approx(1 - 4 / n)
    assert (hub["median"], hub["q1"], hub["q3"], hub["mean"], hub["max"]) == (2.5, 1.75, 3.25, 2.5, 4)
    assert hub["skew"] == pytest.approx(0.0)
    assert hub["skew_log"] == pytest.approx(pd.Series(np.log1p([1, 2, 3, 4])).skew())
    assert out.loc["all", "rows"] == 2 * n
    assert out.loc["all", "max"] == 5  # test rows (>= 1000) are not in it
    assert np.isnan(out.loc["campaign site", "skew"])  # one non-zero week: skewness undefined


def test_level_by_split_is_only_place_with_test_rows():
    p = make_panel({"a": ("hub", lambda i: 2, None)})
    out = eda.level_by_split(p).set_index(["group", "split"])
    assert set(out.index.get_level_values("split")) == {"train", "validation", "test"}
    for s in ("train", "validation"):
        assert out.loc[("hub", s), "mean_vehicles"] == 2
        assert out.loc[("hub", s), "zero_share"] == 0
        assert out.loc[("hub", s), "series_weeks"] == (p["split"] == s).sum()
    t = p[p["split"] == "test"]
    assert out.loc[("hub", "test"), "series_weeks"] == len(t)
    assert out.loc[("hub", "test"), "mean_vehicles"] == pytest.approx(t["vehicles"].mean())


def test_autocorrelation_alternating_series():
    # history weeks (before BREAK) carry a constant 7 that must not enter the pairs
    start = BREAK - 4 * WEEK
    alt = lambda i: 7 if i < 4 else int(i % 2 == 0)
    const = lambda i: 3
    p = make_panel({"a": ("hub", alt, None), "c": ("hub", const, None)}, start=start)
    out = eda.autocorrelation(p).set_index(["group", "lag"])
    for lag in (1, 3, 13):
        assert out.loc[("hub", lag), "median_r"] == pytest.approx(-1.0)
    for lag in (2, 4, 8, 26, 52):
        assert out.loc[("hub", lag), "median_r"] == pytest.approx(1.0)
    assert (out["series"] == 1).all()  # the constant series is skipped


def test_seasonal_index():
    wk1 = lambda i: 0  # placeholder replaced below
    p = make_panel({"a": ("hub", wk1, None), "b": ("campaign site", lambda i: 50, None)})
    v = (p["split"] == "validation") & (p["series_id"] == "a")
    p.loc[v, "vehicles"] = np.where(p.loc[v, "iso_week"] == 1, 4, 1)
    out = eda.seasonal_index(p).set_index("iso_week")
    assert list(out.index) == list(range(1, 53))
    avg = (4 + 51) / 52
    assert out.loc[1, "index"] == pytest.approx(4 / avg)
    assert out.loc[2, "index"] == pytest.approx(1 / avg)
    assert out["index"].mean() == pytest.approx(1.0)


def test_holiday_effect():
    rows = []
    for split, group, y, hd, h in [
        ("train", "hub", 10, 0, 1), ("validation", "hub", 20, 0, 1), ("train", "hub", 4, 1, 1),
        ("train", "hub", 2, 2, 1), ("validation", "hub", 4, 3, 1), ("train", "hub", 99, 0, 2),
        ("test", "hub", 999, 0, 1), ("train", "campaign site", 6, 1, 1)]:
        rows.append({"split": split, "group": group, "y": y, "h": h, "holiday_days": hd})
    out = eda.holiday_effect(pd.DataFrame(rows)).set_index("group")
    hub = out.loc["hub"]
    assert (hub["mean_y_0"], hub["mean_y_1"], hub["mean_y_2plus"]) == (15, 4, 3)
    assert (hub["n_0"], hub["n_1"], hub["n_2plus"]) == (2, 1, 2)
    site = out.loc["campaign site"]
    assert site["mean_y_1"] == 6 and site["n_0"] == 0 and np.isnan(site["mean_y_0"])


def test_outlier_weeks():
    s1 = [10, 10, 10, 10, 10, 100, 10, 10, 10, 10, 10, 10]
    s2 = [10, 0, 10, 0, 10, 0, 10, 0, 10] + [0] * 11 + [200]
    p = make_panel({"a": ("hub", s1, None), "b": ("hub", s2, None),
                    "XX:other": ("country aggregate", [1, 1, 1000], None)})
    out = eda.outlier_weeks(p).set_index("group")
    assert list(out.index) == ["hub"]  # country aggregates are not examined
    r = out.loc["hub"]
    assert r["series"] == 2 and r["weeks_flagged"] == 2
    assert r["share_of_nonzero_weeks"] == pytest.approx(2 / 18)
    assert r["vehicles_in_flagged"] == 300
    assert r["share_of_vehicles"] == pytest.approx(300 / 460)
    assert r["flagged_adjacent"] == 1  # the spike in s1 sits between pickups, the one in s2 is isolated


def test_backhaul_lead_and_summary():
    d = np.random.default_rng(0).integers(1, 20, 130)
    p = make_panel({
        "a": ("hub", lambda i: d[i - 2] if i >= 2 else 0, lambda i: d[i]),
        "b": ("hub", lambda i: d[i - 2] if i >= 2 else 0, lambda i: d[i] if i < 10 else 0),  # < 20 weeks
    })
    out = eda.backhaul_lead(p)
    assert set(out["series_id"]) == {"a"}
    r = out.set_index("lag")["r"]
    assert r[2] == pytest.approx(1.0)
    assert abs(r[0]) < 0.5
    summ = eda.backhaul_summary(out).set_index(["group", "lag"])
    assert summ.loc[("hub", 2), "median_r"] == pytest.approx(1.0)
    assert summ.loc[("hub", 2), "series"] == 1


def _features(n=60, seed=0):
    rng = np.random.default_rng(seed)
    y = np.arange(n, dtype=float)
    df = pd.DataFrame({"series_id": "a", "split": "train", "group": "hub", "y": y,
                       "h": 1 + np.arange(n) % 2, "holiday_days": 0,
                       "same": y, "const": 5.0, "noise": rng.normal(size=n), "gappy": y})
    df.loc[:9, "gappy"] = np.nan
    test = df.iloc[:5].assign(split="test", y=-1.0, same=999.0)
    return pd.concat([df, test], ignore_index=True)


def test_feature_relevance():
    f = _features()
    out = eda.feature_relevance(f, ["same", "const", "noise", "gappy"])
    hub = out[(out["group"] == "hub")]
    pooled = hub[hub["h"].astype(str) == "all"].set_index("feature")
    assert pooled.loc["same", "spearman"] == pytest.approx(1.0)
    assert pooled.loc["same", "n"] == 60  # test rows excluded
    assert pooled.loc["same", "mi"] > pooled.loc["noise", "mi"]
    assert pooled.loc["const", "mi"] == 0 and np.isnan(pooled.loc["const", "spearman"])
    assert pooled.loc["gappy", "n"] == 50
    assert pooled.loc["gappy", "spearman"] == pytest.approx(1.0)
    assert set(out["group"]) == {"hub", "all"}
    assert {1, 2} <= set(hub["h"])


def test_feature_relevance_pooled_is_mean_over_horizons():
    rng = np.random.default_rng(1)
    m = 100  # target weeks; `dup` and y are the same for every h, so stacking would duplicate each point
    y, dup = rng.normal(size=m), rng.normal(size=m)
    f = pd.concat([pd.DataFrame({"series_id": "a", "split": "train", "group": "hub", "y": y, "h": h,
                                 "holiday_days": 0, "dup": dup}) for h in (1, 2, 3, 4)], ignore_index=True)
    stacked = eda._mi(f["dup"], f["y"])
    assert stacked > 0.3  # what the old pooled computation returned for an unrelated input
    out = eda.feature_relevance(f, ["dup"])
    hub = out[out["group"] == "hub"]
    per_h, pooled = hub[hub["h"] != "all"], hub[hub["h"] == "all"].iloc[0]
    assert pooled["mi"] == pytest.approx(per_h["mi"].mean()) and pooled["mi"] < 0.15
    assert pooled["spearman"] == pytest.approx(per_h["spearman"].mean())
    assert pooled["n"] == per_h["n"].sum() == 4 * m


def test_feature_relevance_tiny_sample_does_not_raise():
    f = _features(n=4)
    out = eda.feature_relevance(f, ["same"])
    assert out["mi"].isna().all()


def test_redundant_pairs():
    f = _features()
    f["twice"] = 2 * f["same"] + 1
    f["anti"] = -f["noise"] ** 3  # monotone in noise, negative
    f.loc[f["split"] == "test", "twice"] = -f["same"]  # would break the pair if test rows were used
    out = eda.redundant_pairs(f, ["same", "twice", "noise", "anti", "const"])
    pairs = {frozenset((a, b)): s for a, b, s in out[["feature_a", "feature_b", "spearman"]].itertuples(index=False)}
    assert pairs[frozenset(("same", "twice"))] == pytest.approx(1.0)
    assert pairs[frozenset(("noise", "anti"))] == pytest.approx(-1.0)
    assert len(pairs) == 2  # the constant feature has no defined correlation


def test_test_period_ignored_by_all_but_level_by_split():
    series = {"a": ("hub", lambda i: i % 5, lambda i: (i * 3) % 7),
              "b": ("campaign site", lambda i: (i % 3) * 20, lambda i: i % 4)}
    clean, dirty = make_panel(series, poison=False), make_panel(series)
    for fn in (eda.distribution_summary, eda.autocorrelation, eda.seasonal_index, eda.outlier_weeks,
               eda.backhaul_lead):
        pd.testing.assert_frame_equal(fn(clean), fn(dirty))
    assert not eda.level_by_split(clean).equals(eda.level_by_split(dirty))
