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


def test_autocorrelation_validation_only_removes_level_jump():
    # training weeks alternate 0/1, validation weeks alternate 100/110: over the analysis period
    # the jump in level makes neighbouring weeks look alike, inside 2025 they always differ
    p = make_panel({"a": ("hub", lambda i: i % 2, None)})
    v = p["split"] == "validation"
    p.loc[v, "vehicles"] = 100 + 10 * p.loc[v, "vehicles"]
    default = eda.autocorrelation(p)
    pd.testing.assert_frame_equal(default, eda.autocorrelation(p, period="analysis"))
    assert default.set_index("lag").loc[1, "median_r"] > 0.9
    val = eda.autocorrelation(p, period="validation").set_index("lag")
    assert val.loc[1, "median_r"] == pytest.approx(-1.0)  # by hand: each pair is 100/110 or 110/100
    assert val.loc[2, "median_r"] == pytest.approx(1.0)
    assert val.loc[1, "series"] == 1
    with pytest.raises(ValueError):
        eda.autocorrelation(p, period="test")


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


def test_holiday_effect_validation_only():
    # low training level, high validation level: the default mixes both years
    rows = [{"split": s, "group": "hub", "y": y, "h": 1, "holiday_days": hd} for s, y, hd in [
        ("train", 2, 0), ("train", 2, 0), ("train", 1, 1), ("validation", 100, 0),
        ("validation", 120, 0), ("validation", 60, 1), ("validation", 30, 2), ("test", 999, 1)]]
    f = pd.DataFrame(rows)
    default = eda.holiday_effect(f)
    pd.testing.assert_frame_equal(default, eda.holiday_effect(f, splits=("train", "validation")))
    d = default.set_index("group").loc["hub"]
    assert (d["mean_y_0"], d["mean_y_1"], d["n_0"], d["n_1"]) == (56, 30.5, 4, 2)
    v = eda.holiday_effect(f, splits=("validation",)).set_index("group").loc["hub"]
    assert (v["mean_y_0"], v["mean_y_1"], v["mean_y_2plus"]) == (110, 60, 30)
    assert (v["n_0"], v["n_1"], v["n_2plus"]) == (2, 1, 1)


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


def _two_levels(n=200, seed=0):
    """Hub series a (level 10) and b (level 1000), h = 1 and 2, plus a campaign site c with a
    constant target. `level` is the series level plus noise unrelated to y; `track` follows y
    inside every series."""
    rng = np.random.default_rng(seed)
    parts = []
    spec = [("a", "hub", 10.0), ("b", "hub", 1000.0), ("c", "campaign site", 50.0)]
    for sid, group, level in spec:
        for h in (1, 2):
            y = level + rng.normal(size=n) if sid != "c" else np.full(n, level)
            parts.append(pd.DataFrame({
                "series_id": sid, "split": np.where(np.arange(n) < n // 2, "train", "validation"),
                "group": group, "y": y, "h": h, "holiday_days": 0,
                "level": level + rng.normal(size=n), "track": y + 0.01 * rng.normal(size=n)}))
    f = pd.concat(parts, ignore_index=True)
    test = f.iloc[:50].assign(split="test", y=-1e6, level=1e6)  # would break the tests if used
    return pd.concat([f, test], ignore_index=True)


def test_within_series_relevance_ignores_level_differences():
    f = _two_levels()
    pooled = eda.feature_relevance(f, ["level", "track"])
    pooled = pooled[(pooled["group"] == "hub") & (pooled["h"] == "all")].set_index("feature")
    assert pooled.loc["level", "spearman"] > 0.7  # rewards telling series a from series b
    out = eda.within_series_relevance(f, ["level", "track"])
    assert list(out.columns) == ["group", "h", "feature", "median_spearman", "series"]
    assert set(out["group"]) == {"hub", "campaign site", "all"}
    hub = out[out["group"] == "hub"]
    per_h = hub[hub["h"] != "all"].set_index(["feature", "h"])
    pool = hub[hub["h"] == "all"].set_index("feature")
    assert abs(pool.loc["level", "median_spearman"]) < 0.15
    assert pool.loc["track", "median_spearman"] > 0.99
    assert pool.loc["level", "median_spearman"] == pytest.approx(
        per_h.loc["level", "median_spearman"].mean())
    assert pool.loc["track", "series"] == 2
    a = f[(f["series_id"] == "a") & (f["h"] == 1) & (f["split"] != "test")]
    b = f[(f["series_id"] == "b") & (f["h"] == 1) & (f["split"] != "test")]
    assert per_h.loc[("level", 1), "median_spearman"] == pytest.approx(
        np.median([eda._spearman(a["level"], a["y"]), eda._spearman(b["level"], b["y"])]))
    site = out[(out["group"] == "campaign site") & (out["h"] == "all")].set_index("feature")
    assert (site["series"] == 0).all() and site["median_spearman"].isna().all()  # constant target
    alls = out[(out["group"] == "all") & (out["h"] == 1)].set_index("feature")
    assert alls.loc["track", "series"] == 2


def test_relevance_noise_floor():
    f = _two_levels()
    f["copy"] = f["y"]
    out = eda.relevance_noise_floor(f, "copy", n_shuffles=5, random_state=3)
    assert list(out.columns) == ["group", "feature", "mean_mi", "max_mi", "n_shuffles"]
    assert set(out["group"]) == {"hub", "campaign site", "all"}
    again = eda.relevance_noise_floor(f, "copy", n_shuffles=5, random_state=3)
    pd.testing.assert_frame_equal(out, again)
    assert not out.equals(eda.relevance_noise_floor(f, "copy", n_shuffles=5, random_state=4))
    real = eda.feature_relevance(f, ["copy"])
    real = real[real["h"] == "all"].set_index("group")["mi"]
    floor = out.set_index("group")
    for g in ("hub", "all"):
        assert floor.loc[g, "mean_mi"] <= floor.loc[g, "max_mi"] < 0.15
        assert real[g] > 1.0 > 5 * floor.loc[g, "max_mi"]
    assert (out["n_shuffles"] == 5).all() and (out["feature"] == "copy").all()


def test_relevance_noise_floor_selected_horizons():
    f = _two_levels()
    f["copy"] = f["y"]
    kw = dict(n_shuffles=5, random_state=3)
    every = eda.relevance_noise_floor(f, "copy", **kw)
    pd.testing.assert_frame_equal(eda.relevance_noise_floor(f, "copy", horizons=None, **kw), every)
    one = eda.relevance_noise_floor(f, "copy", horizons=[1], **kw)
    # the same as scoring a table that only has the h == 1 rows, so the seeds give the same shuffles
    pd.testing.assert_frame_equal(one, eda.relevance_noise_floor(f[f["h"] == 1], "copy", **kw))
    assert not one.equals(every)
    both = eda.relevance_noise_floor(f, "copy", horizons=[1, 2], **kw)
    pd.testing.assert_frame_equal(both, every)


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
