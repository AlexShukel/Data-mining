"""Task 4 models: walk-forward never trains on a later week, every model returns non-negative forecasts."""
import numpy as np
import pandas as pd
import pytest

from dm import features as ft
from dm import models as md


@pytest.fixture(scope="module")
def features() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    weeks = pd.date_range("2024-01-01", periods=80, freq="7D")
    rows = []
    for sid, level, group in [("1", 60, "hub"), ("2", 5, "campaign site"), ("DE:other", 1, "country aggregate")]:
        for i, w in enumerate(weeks):
            for h in (1, 2):
                y = int(rng.poisson(level) * (rng.random() < (0.9 if level > 10 else 0.3)))
                row = {"series_id": sid, "target_week": w, "h": h, "origin_week": w - pd.Timedelta(weeks=h),
                       "split": "train" if i < 40 else ("validation" if i < 60 else "test"), "group": group,
                       "country": "DE" if sid != "2" else "PL",
                       "kind": "country-other" if ":" in sid else "location", "y": y, "y_log": np.log1p(y)}
                row.update({f: float(rng.poisson(level)) for f in ft.FEATURES if f != "h"})
                rows.append(row)
    return pd.DataFrame(rows)


def test_blocks_cover_every_evaluated_row_once(features):
    idx = np.concatenate([i for _, i in md.blocks(features)])
    assert sorted(idx) == sorted(features.index[features["split"].isin(["validation", "test"])])


def test_training_rows_end_at_the_first_origin_of_the_block(features):
    for first_origin, idx in md.blocks(features):
        train = md.training_rows(features, first_origin)
        assert train["target_week"].max() <= first_origin
        assert features.loc[idx, "origin_week"].min() == first_origin
        assert features.loc[idx, "target_week"].min() > train["target_week"].max()


@pytest.mark.parametrize("make", [
    lambda: md.RidgeModel(alpha=10), lambda: md.GBTModel(max_iter=20), lambda: md.TwoPartModel(max_iter=20),
    lambda: md.QuantileGBT(max_iter=20), lambda: md.NNModel(epochs=2, n_seeds=1),
    lambda: md.GBTModel(max_iter=20, offset="mean_4"), lambda: md.CountGBT(max_iter=20)])
def test_models_forecast_every_row_without_negatives(features, make):
    pred = md.walk_forward(features, make, refit_every=10)
    assert len(pred) == features["split"].isin(["validation", "test"]).sum()
    assert pred["forecast"].notna().all() and (pred["forecast"] >= 0).all()
    assert (pred["actual"] == features.loc[pred.index, "y"]).all()


@pytest.mark.parametrize("make", [lambda: md.QuantileGBT(max_iter=20),
                                  lambda: md.ResidualInterval(md.CountGBT(max_iter=20))])
def test_quantiles_do_not_cross(features, make):
    pred = md.walk_forward(features, make, refit_every=10)
    assert (pred["q10"] <= pred["q50"]).all() and (pred["q50"] <= pred["q90"]).all()


def test_a_value_unseen_in_training_does_not_break_prediction(features):
    train = features[features["split"] == "train"]
    new = features[features["split"] == "test"].assign(country="XX")
    for model in (md.RidgeModel(), md.GBTModel(max_iter=10)):
        assert model.fit(train).predict(new)["forecast"].notna().all()


def test_pinball_and_interval_scores():
    assert md.pinball([10], [6], 0.9)[0] == pytest.approx(3.6)
    assert md.pinball([10], [14], 0.9)[0] == pytest.approx(0.4)
    df = pd.DataFrame({"g": ["a"] * 4, "actual": [0.0, 5, 10, 20], "q10": 1.0, "q50": 5.0, "q90": 12.0})
    s = md.interval_scores(df, ["g"]).iloc[0]
    assert (s["inside"], s["below"], s["above"], s["width"]) == (0.5, 0.25, 0.25, 11.0)


def test_bootstrap_difference_has_the_sign_of_the_better_forecast(features):
    ev = features[features["split"] == "validation"]
    base = ev[md.KEYS].assign(actual=ev["y"].astype(float))
    good, bad = base.assign(forecast=base["actual"]), base.assign(forecast=base["actual"] + 5)
    out = md.bootstrap_mae_diff(good, bad, n_boot=200)
    assert (out["diff"] == -5).all() and (out["hi"] < 0).all()


def test_permutation_importance_names_every_input(features):
    _, fits = md.walk_forward(features, lambda: md.GBTModel(max_iter=20), refit_every=10, keep_models=True)
    imp = md.permutation_importance(features, fits, md.BASE_INPUTS + md.CATEGORICAL, n_repeats=1)
    assert set(imp["input"]) == set(md.BASE_INPUTS + md.CATEGORICAL)
    assert set(imp["group"]) == set(features["group"])


def test_residual_interval_uses_only_the_errors_of_the_last_window(features):
    train = features[features["split"] == "train"]
    model = md.ResidualInterval(md.CountGBT(max_iter=20), window=10).fit(train)
    recent = train[train["target_week"] > train["target_week"].max() - pd.Timedelta(weeks=10)]
    err = recent["y_log"] - np.log1p(model.base.predict(recent)["forecast"])
    assert model.by_series_.loc["1", 0.9] == pytest.approx(err[recent["series_id"] == "1"].quantile(0.9))
    new = train.tail(4).assign(series_id="unseen")
    assert model.predict(new)["q90"].notna().all()


def test_nn_uses_dataset_and_loader_and_records_loss():
    import torch
    from torch.utils.data import DataLoader, Dataset

    from dm import nn
    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, 4)).astype("float32")
    y = X.sum(axis=1)
    data = nn.FeatureRows(X, y)
    assert isinstance(data, Dataset) and len(data) == 300 and data[0][0].shape == (4,)
    batches = nn.loader(data, 64, shuffle_with=torch.Generator().manual_seed(0))
    assert isinstance(batches, DataLoader)
    assert sorted(len(yb) for _, yb in batches) == [44, 64, 64, 64, 64]  # every row once per epoch
    net, history = nn.train_network(data, nn.FeatureRows(X[:50], y[:50]), epochs=30, dropout=0.0)
    assert [h["epoch"] for h in history] == list(range(1, 31))
    assert history[-1]["train_loss"] < history[0]["train_loss"] / 5  # the loop learns
    assert history[-1]["valid_loss"] < history[0]["valid_loss"]
    assert not net.training
    again, _ = nn.train_network(data, epochs=30, dropout=0.0)
    assert np.allclose(nn.predict([net], X).numpy(), nn.predict([again], X).numpy())  # same seed, same net
