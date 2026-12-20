"""Tests for the backtest metrics in scripts/evaluate_backtest.py (synthetic data)."""

import numpy as np
import pandas as pd
import pytest

import evaluate_backtest as ev


def make_frame(n=100, seed=1):
    """Fake areas where the score works perfectly: higher score -> more new charge points."""
    rng = np.random.default_rng(seed)
    score = np.linspace(2, -2, n)
    new_per_1000 = np.clip(score + 2, 0, None)
    frame = pd.DataFrame({
        "gap_score_at_cutoff": score,
        "gap_rank_at_cutoff": np.arange(1, n + 1),
        "residents_at_cutoff": rng.integers(1000, 10000, n),
        "new_charge_points_per_1000": new_per_1000,
        "new_charge_points": (new_per_1000 * 5).round().astype(int),
        "got_new_charge_point": new_per_1000 > 1,
        "z_residents_density": rng.normal(size=n),
        "z_traffic_density": rng.normal(size=n),
        "z_stops_density": rng.normal(size=n),
        "z_supply": -score,
    })
    frame["baseline_rank_residents"] = frame["residents_at_cutoff"].rank(ascending=False, method="first")
    return frame


def test_precision_at_k_counts_top_rows_only():
    frame = pd.DataFrame({"rank": [1, 2, 3, 4], "got_new_charge_point": [True, False, True, True]})
    assert ev.precision_at_k(frame, "rank", k=2) == 0.5


def test_perfect_score_gets_perfect_metrics():
    results = ev.evaluate(make_frame())
    assert results["rule_spearman"] == pytest.approx(1.0)
    assert results["rule_precision_at_50"] == 1.0
    assert results["rule_roc_auc"] == pytest.approx(1.0)
    assert 0 < results["base_rate"] < 1


def test_base_rate_is_share_of_areas_with_new_station():
    frame = make_frame()
    results = ev.evaluate(frame)
    assert results["base_rate"] == pytest.approx(frame["got_new_charge_point"].mean())
