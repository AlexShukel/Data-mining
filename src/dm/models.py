"""Forecast models of course task 4 and their walk-forward evaluation on the feature table.

Every model has `fit(train)` and `predict(rows)`, both on feature-table rows (`dm.features`), and learns
the logarithm of 1 + count (`y_log`); `predict` returns a frame with `forecast` in vehicles (never below 0).

Walk-forward: the forecast origins of the evaluated weeks are cut into blocks of `refit_every` weeks. For a
block the model is fitted on the rows whose target week is not after the first origin week of the block, so
nothing later than that origin is used, and then forecasts every row whose origin lies in the block."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from dm import features as ft

SET_ASIDE = ["mean_13", "std_13", "zero_share_13"]  # redundant with max_13 (task 3)
BASE_INPUTS = [f for f in ft.FEATURES if f not in SET_ASIDE]
CATEGORICAL = ["country", "kind"]
# counts of vehicles: the linear model and the network take them as log(1 + count), like the target
COUNT_INPUTS = ["veh_w0", "veh_w1", "veh_w2", "veh_w3", "mean_4", "mean_13", "std_13", "max_13",
                "same_week_last_year", "deliv_w0", "deliv_mean_4", "req_known", "req_w0"]
REFIT_EVERY = 4
QUANTILES = (0.1, 0.5, 0.9)
KEYS = ["series_id", "target_week", "h", "origin_week", "split", "group"]


def _to_vehicles(log_pred) -> np.ndarray:
    return np.clip(np.expm1(np.asarray(log_pred, dtype=float)), 0, None)


def _offset(df: pd.DataFrame, column) -> np.ndarray:
    """log(1 + recent level) that a model with `offset` learns the target relative to (0 without one).
    A tree cannot forecast above the largest target it was trained on; relative to the recent level it can."""
    return np.log1p(df[column].to_numpy(dtype=float)) if column else np.zeros(len(df))


class _TreeInputs:
    """Numeric inputs as they are, country and kind as pandas categories fixed at fit time."""

    def _fit_inputs(self, train: pd.DataFrame) -> pd.DataFrame:
        self.cats_ = {c: sorted(train[c].dropna().unique()) for c in CATEGORICAL}
        return self._inputs(train)

    def _inputs(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[self.inputs].astype(float).copy()
        for c in CATEGORICAL:
            known = df[c].where(df[c].isin(self.cats_[c]))  # a value not seen in training -> missing
            X[c] = pd.Categorical(known, categories=self.cats_[c])
        return X


class _ScaledInputs:
    """log(1 + count) for the count inputs, mean 0 / spread 1 from the training rows, 0/1 columns for
    country and kind (a value not seen in training gets all zeros)."""

    def _fit_inputs(self, train: pd.DataFrame) -> np.ndarray:
        self.cats_ = {c: sorted(train[c].dropna().unique()) for c in CATEGORICAL}
        num = self._numeric(train)
        self.mean_, self.std_ = num.mean(axis=0), num.std(axis=0)
        self.std_[self.std_ == 0] = 1.0
        return self._inputs(train)

    def _numeric(self, df: pd.DataFrame) -> np.ndarray:
        X = df[self.inputs].astype(float).copy()
        for c in X.columns.intersection(COUNT_INPUTS):
            X[c] = np.log1p(X[c])
        return X.to_numpy()

    def _inputs(self, df: pd.DataFrame) -> np.ndarray:
        num = (self._numeric(df) - self.mean_) / self.std_
        onehot = [(df[c].to_numpy()[:, None] == np.array(v, dtype=object)[None, :]).astype(float)
                  for c, v in self.cats_.items()]
        return np.hstack([num] + onehot)


class RidgeModel(_ScaledInputs):
    """Linear regression with an L2 penalty `alpha`."""

    def __init__(self, alpha: float = 1.0, inputs=BASE_INPUTS, offset=None):
        self.alpha, self.inputs, self.offset = alpha, list(inputs), offset

    def fit(self, train: pd.DataFrame) -> "RidgeModel":
        y = train["y_log"].to_numpy() - _offset(train, self.offset)
        self.model_ = Ridge(alpha=self.alpha).fit(self._fit_inputs(train), y)
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        log_pred = self.model_.predict(self._inputs(df)) + _offset(df, self.offset)
        return pd.DataFrame({"forecast": _to_vehicles(log_pred)}, index=df.index)


GBT_DEFAULTS = dict(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=20,
                    l2_regularization=1.0)


def _gbt_params(params: dict) -> dict:
    return {**GBT_DEFAULTS, **params, "early_stopping": False, "random_state": 0,
            "categorical_features": "from_dtype"}


class GBTModel(_TreeInputs):
    """Gradient-boosted trees (scikit-learn histogram gradient boosting), squared error on the log scale."""

    def __init__(self, inputs=BASE_INPUTS, offset=None, loss="squared_error", **params):
        self.params, self.inputs, self.offset, self.loss = params, list(inputs), offset, loss

    def fit(self, train: pd.DataFrame) -> "GBTModel":
        self.model_ = HistGradientBoostingRegressor(loss=self.loss, **_gbt_params(self.params))
        self.model_.fit(self._fit_inputs(train), train["y_log"].to_numpy() - _offset(train, self.offset))
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        log_pred = self.model_.predict(self._inputs(df)) + _offset(df, self.offset)
        return pd.DataFrame({"forecast": _to_vehicles(log_pred)}, index=df.index)


class CountGBT(_TreeInputs):
    """The same trees fitted on the counts themselves with the Poisson loss: the forecast is the average
    week to expect, where the log-scale model forecasts a typical (lower) week."""

    def __init__(self, inputs=BASE_INPUTS, **params):
        self.params, self.inputs = params, list(inputs)

    def fit(self, train: pd.DataFrame) -> "CountGBT":
        self.model_ = HistGradientBoostingRegressor(loss="poisson", **_gbt_params(self.params))
        self.model_.fit(self._fit_inputs(train), train["y"].to_numpy(dtype=float))
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame({"forecast": np.clip(self.model_.predict(self._inputs(df)), 0, None)},
                            index=df.index)


class QuantileGBT(_TreeInputs):
    """One gradient-boosted model per quantile (pinball loss). Columns q10, q50, q90 in vehicles; the
    three values of a row are sorted so that they never cross."""

    def __init__(self, inputs=BASE_INPUTS, quantiles=QUANTILES, offset=None, **params):
        self.params, self.inputs, self.quantiles = params, list(inputs), tuple(quantiles)
        self.offset = offset

    def fit(self, train: pd.DataFrame) -> "QuantileGBT":
        X, y = self._fit_inputs(train), train["y_log"].to_numpy() - _offset(train, self.offset)
        self.models_ = [HistGradientBoostingRegressor(loss="quantile", quantile=q,
                                                      **_gbt_params(self.params)).fit(X, y)
                        for q in self.quantiles]
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        X, off = self._inputs(df), _offset(df, self.offset)
        q = np.sort(np.column_stack([_to_vehicles(m.predict(X) + off) for m in self.models_]), axis=1)
        out = pd.DataFrame(q, index=df.index, columns=[f"q{round(100 * t):02d}" for t in self.quantiles])
        return out.assign(forecast=out["q50"] if "q50" in out else np.nan)


class ResidualInterval:
    """Interval around the forecast of `base` (an unfitted model) from the model's own recent errors.
    After fitting, the error of every training row of the last `window` target weeks is taken on the log
    scale (actual minus forecast). The 10 %, 50 % and 90 % points of the errors of a series are added to
    its new forecasts: columns q10, q50, q90 in vehicles, forecast = q50. A series without rows in the
    window gets the points of all series together."""

    def __init__(self, base, window: int = 52, quantiles=QUANTILES):
        self.base, self.window, self.quantiles = base, window, tuple(quantiles)

    def fit(self, train: pd.DataFrame) -> "ResidualInterval":
        self.base.fit(train)
        recent = train[train["target_week"] > train["target_week"].max() - pd.Timedelta(weeks=self.window)]
        err = recent["y_log"] - np.log1p(self.base.predict(recent)["forecast"])
        self.by_series_ = err.groupby(recent["series_id"]).quantile(list(self.quantiles)).unstack()
        self.pooled_ = err.quantile(list(self.quantiles)).to_numpy()
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        log_pred = np.log1p(self.base.predict(df)["forecast"].to_numpy())
        shift = self.by_series_.reindex(df["series_id"]).to_numpy()
        shift = np.where(np.isnan(shift), self.pooled_[None, :], shift)
        out = pd.DataFrame(_to_vehicles(log_pred[:, None] + shift), index=df.index,
                           columns=[f"q{round(100 * t):02d}" for t in self.quantiles])
        return out.assign(forecast=out["q50"])


class TwoPartModel(_TreeInputs):
    """Two gradient-boosted models: the chance that the week has any pickup (`p_pickup`), and the size of
    a week with a pickup (`size`, fitted on those weeks only). The forecast is `size` when the chance is
    at least `threshold`, otherwise 0; `forecast_expected` is chance times size."""

    def __init__(self, inputs=BASE_INPUTS, threshold: float = 0.5, offset=None, **params):
        self.params, self.inputs, self.threshold, self.offset = params, list(inputs), threshold, offset

    def fit(self, train: pd.DataFrame) -> "TwoPartModel":
        X, pos = self._fit_inputs(train), (train["y"] > 0).to_numpy()
        self.clf_ = HistGradientBoostingClassifier(**_gbt_params(self.params)).fit(X, pos)
        self.reg_ = HistGradientBoostingRegressor(loss="squared_error", **_gbt_params(self.params))
        self.reg_.fit(X[pos], (train["y_log"].to_numpy() - _offset(train, self.offset))[pos])
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        X = self._inputs(df)
        p = self.clf_.predict_proba(X)[:, list(self.clf_.classes_).index(True)]
        size = _to_vehicles(self.reg_.predict(X) + _offset(df, self.offset))
        return pd.DataFrame({"forecast": np.where(p >= self.threshold, size, 0.0), "p_pickup": p,
                             "size": size, "forecast_expected": p * size}, index=df.index)


class NNModel(_ScaledInputs):
    """Small fully connected network (PyTorch): two hidden layers with ReLU and dropout, squared error
    on the log scale, Adam. The forecast is the mean of `n_seeds` networks that differ only in the seed."""

    def __init__(self, inputs=BASE_INPUTS, hidden=(64, 32), dropout=0.1, weight_decay=1e-4, lr=1e-3,
                 epochs=40, batch_size=256, n_seeds=3, offset=None, loss="squared_error"):
        self.loss = loss
        self.inputs, self.hidden, self.dropout, self.offset = list(inputs), tuple(hidden), dropout, offset
        self.weight_decay, self.lr, self.epochs = weight_decay, lr, epochs
        self.batch_size, self.n_seeds = batch_size, n_seeds

    def _net(self, n_in: int):
        from torch import nn
        layers, prev = [], n_in
        for width in self.hidden:
            layers += [nn.Linear(prev, width), nn.ReLU(), nn.Dropout(self.dropout)]
            prev = width
        return nn.Sequential(*layers, nn.Linear(prev, 1))

    def fit(self, train: pd.DataFrame) -> "NNModel":
        import torch
        torch.set_num_threads(1)
        X = torch.tensor(self._fit_inputs(train), dtype=torch.float32)
        y = torch.tensor(train["y_log"].to_numpy() - _offset(train, self.offset), dtype=torch.float32)
        self.nets_ = []
        for seed in range(self.n_seeds):
            torch.manual_seed(seed)
            gen = torch.Generator().manual_seed(seed)
            net = self._net(X.shape[1])
            opt = torch.optim.Adam(net.parameters(), lr=self.lr, weight_decay=self.weight_decay)
            loss_fn = torch.nn.L1Loss() if self.loss == "absolute_error" else torch.nn.MSELoss()
            net.train()
            for _ in range(self.epochs):
                order = torch.randperm(len(X), generator=gen)
                for i in range(0, len(X), self.batch_size):
                    idx = order[i:i + self.batch_size]
                    opt.zero_grad()
                    loss_fn(net(X[idx]).squeeze(1), y[idx]).backward()
                    opt.step()
            net.eval()
            self.nets_.append(net)
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        import torch
        X = torch.tensor(self._inputs(df), dtype=torch.float32)
        with torch.no_grad():
            log_pred = torch.stack([net(X).squeeze(1) for net in self.nets_]).mean(dim=0).numpy()
        return pd.DataFrame({"forecast": _to_vehicles(log_pred + _offset(df, self.offset))},
                            index=df.index)


def blocks(features: pd.DataFrame, eval_splits=("validation", "test"), refit_every: int = REFIT_EVERY):
    """[(first origin week of the block, index of the rows forecast in it)], in time order."""
    ev = features[features["split"].isin(eval_splits)]
    origins = sorted(ev["origin_week"].unique())
    out = []
    for i in range(0, len(origins), refit_every):
        chunk = origins[i:i + refit_every]
        out.append((pd.Timestamp(chunk[0]), ev.index[ev["origin_week"].isin(chunk)]))
    return out


def training_rows(features: pd.DataFrame, first_origin) -> pd.DataFrame:
    """Rows whose target week is known at the Sunday that ends `first_origin`."""
    return features[features["target_week"] <= pd.Timestamp(first_origin)]


def walk_forward(features: pd.DataFrame, make_model, eval_splits=("validation", "test"),
                 refit_every: int = REFIT_EVERY, keep_models: bool = False):
    """Forecasts for every row of `eval_splits`; `make_model()` returns a new unfitted model.
    Returns the forecast frame (KEYS, actual, forecast and the other columns of the model), and with
    keep_models also [(fitted model, index of its rows)]."""
    parts, fits = [], []
    for first_origin, idx in blocks(features, eval_splits, refit_every):
        model = make_model().fit(training_rows(features, first_origin))
        rows = features.loc[idx]
        parts.append(pd.concat([rows[KEYS], rows["y"].rename("actual").astype(float),
                                model.predict(rows)], axis=1))
        if keep_models:
            fits.append((model, idx))
    out = pd.concat(parts).sort_index()
    return (out, fits) if keep_models else out


def permutation_importance(features: pd.DataFrame, fits, inputs, n_repeats: int = 5, seed: int = 0,
                           split: str = "validation") -> pd.DataFrame:
    """Rise of the mean absolute error (vehicles) per group when one input is shuffled among the rows
    of `split`, mean over `n_repeats` shuffles. Shuffling is inside each refit block."""
    rng = np.random.default_rng(seed)
    rows_of = [(m, features.loc[idx][features.loc[idx, "split"] == split]) for m, idx in fits]
    rows_of = [(m, r) for m, r in rows_of if len(r)]
    truth = pd.concat([r for _, r in rows_of])
    base = pd.concat([m.predict(r)["forecast"] for m, r in rows_of])
    base_err = (base - truth["y"]).abs().groupby(truth["group"]).mean()
    out = []
    for name in inputs:
        rises = []
        for _ in range(n_repeats):
            pred = pd.concat([m.predict(r.assign(**{name: rng.permutation(r[name].to_numpy())}))["forecast"]
                              for m, r in rows_of])
            rises.append((pred - truth["y"]).abs().groupby(truth["group"]).mean() - base_err)
        mean = pd.concat(rises, axis=1).mean(axis=1)
        out.append(pd.DataFrame({"input": name, "group": mean.index, "mae_rise": mean.to_numpy(),
                                 "mae": base_err.reindex(mean.index).to_numpy()}))
    return pd.concat(out, ignore_index=True)


def pinball(actual, forecast, q: float) -> np.ndarray:
    """Pinball loss of a forecast of the quantile q: under-forecasts cost q, over-forecasts 1 - q per vehicle."""
    d = np.asarray(actual, dtype=float) - np.asarray(forecast, dtype=float)
    return np.maximum(q * d, (q - 1) * d)


def interval_scores(df: pd.DataFrame, by: list[str], lo="q10", mid="q50", hi="q90") -> pd.DataFrame:
    """Share of weeks inside [lo, hi], below lo and above hi, mean width, and mean pinball loss of the
    three quantiles (0.1, 0.5, 0.9)."""
    a = df["actual"]
    d = df[by].assign(
        inside=((a >= df[lo]) & (a <= df[hi])).astype(float), below=(a < df[lo]).astype(float),
        above=(a > df[hi]).astype(float), width=df[hi] - df[lo],
        pinball=(pinball(a, df[lo], 0.1) + pinball(a, df[mid], 0.5) + pinball(a, df[hi], 0.9)) / 3)
    g = d.groupby(by)
    return g[["inside", "below", "above", "width", "pinball"]].mean().assign(n=g.size()).reset_index()


def recent_quantiles(panel: pd.DataFrame, df: pd.DataFrame, window: int = 13,
                     quantiles=QUANTILES) -> pd.DataFrame:
    """Reference interval: quantiles of the series' last `window` weeks up to the origin week."""
    p = panel.sort_values(["series_id", "week_start"])
    g = p.groupby("series_id", sort=False)["vehicles"]
    q = p[["series_id", "week_start"]].rename(columns={"week_start": "origin_week"})
    for t in quantiles:
        q[f"q{round(100 * t):02d}"] = g.transform(
            lambda s, t=t: s.astype(float).rolling(window, min_periods=window).quantile(t))
    out = df.merge(q, how="left", on=["series_id", "origin_week"])
    out.index = df.index
    return out


def bootstrap_mae_diff(model: pd.DataFrame, reference: pd.DataFrame, by: str = "group",
                       n_boot: int = 2000, seed: int = 0) -> pd.DataFrame:
    """MAE of `model` minus MAE of `reference` per group, with a 90 % interval from resampling whole
    target weeks with replacement. Both frames hold the same rows (KEYS, actual, forecast)."""
    keys = ["series_id", "target_week", "h"]
    m = model[keys + [by, "actual", "forecast"]].merge(
        reference[keys + ["forecast"]], on=keys, suffixes=("", "_ref"), validate="one_to_one")
    m["d"] = (m["forecast"] - m["actual"]).abs() - (m["forecast_ref"] - m["actual"]).abs()
    rng = np.random.default_rng(seed)
    rows = []
    for g, part in m.groupby(by):
        per_week = part.groupby("target_week")["d"].agg(["sum", "count"])
        s, c = per_week["sum"].to_numpy(), per_week["count"].to_numpy()
        pick = rng.integers(0, len(s), size=(n_boot, len(s)))
        boot = s[pick].sum(axis=1) / c[pick].sum(axis=1)
        rows.append({by: g, "diff": s.sum() / c.sum(), "lo": np.quantile(boot, 0.05),
                     "hi": np.quantile(boot, 0.95), "weeks": len(s)})
    return pd.DataFrame(rows)
