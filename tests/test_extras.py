import numpy as np
import pandas as pd

from dm import extras


def test_score_metrics_by_hand():
    preds = pd.DataFrame({"g": ["a"] * 4, "actual": [0.0, 10, 20, 30], "forecast": [0.0, 10, 20, 50]})
    row = extras.score_metrics(preds, ["g"]).iloc[0]
    assert row["mae"] == 5 and row["rmse"] == 10 and row["bias"] == 5
    assert np.isclose(row["wape"], 20 / 60)


def test_clusters_find_two_clear_kinds_of_series():
    rng = np.random.default_rng(0)
    big = pd.DataFrame({"log_mean": rng.normal(5, 0.1, 6), "empty_share": 0.0,
                        "variation": rng.normal(0.3, 0.02, 6), "autocorrelation": 0.7, "group": "hub"})
    small = pd.DataFrame({"log_mean": rng.normal(0.5, 0.1, 6), "empty_share": 0.9,
                          "variation": rng.normal(4, 0.1, 6), "autocorrelation": 0.0, "group": "campaign site"})
    profile = pd.concat([big, small], ignore_index=True)
    profile["empty_share"] += rng.normal(0, 0.01, 12)
    profile["autocorrelation"] += rng.normal(0, 0.01, 12)
    res = extras.cluster_series(profile, k=2)
    assert res["rand"] == 1.0
    assert res["members"].loc[0, "cluster"] == "cluster 1"  # clusters are numbered from the largest series
