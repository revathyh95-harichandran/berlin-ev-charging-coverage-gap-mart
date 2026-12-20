"""Evaluate the gap score against what was actually built after the cut-off.

Reads the backtest mart and features from the warehouse and reports:
  - Spearman rank correlation between the score (data up to 2022-12-31)
    and new charge points per 1,000 residents commissioned from 2023-01-01
  - precision@50: share of the top-50 areas that got at least one new station
  - the same for a residents-only baseline ranking, and the base rate
  - stretch: logistic regression on the same features, ROC AUC vs the rule

Writes bi/data/backtest_summary.csv and docs/evaluation_numbers.json.

Usage:
    python scripts/evaluate_backtest.py
"""

import json
from pathlib import Path

import duckdb
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

REPO_ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = REPO_ROOT / "data" / "warehouse.duckdb"
TOP_K = 50


def load_backtest():
    """Backtest rows for scored areas, joined to the score inputs at the cut-off."""
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    con.execute("load spatial")
    frame = con.execute("""
        select
            b.*,
            s.z_residents_density,
            s.z_traffic_density,
            s.z_stops_density,
            s.z_supply
        from main.mart_backtest as b
        inner join main.int_area_scores as s
            on b.area_id = s.area_id and s.snapshot = 'backtest'
        where b.is_scored
    """).df()
    con.close()
    return frame


def precision_at_k(frame, rank_column, k=TOP_K):
    """Share of the k best-ranked areas that got at least one new station."""
    top = frame.nsmallest(k, rank_column)
    return float(top["got_new_charge_point"].mean())


def evaluate(frame):
    target = frame["new_charge_points_per_1000"]
    results = {
        "n_areas_scored": int(len(frame)),
        "n_areas_with_new_station": int(frame["got_new_charge_point"].sum()),
        "base_rate": float(frame["got_new_charge_point"].mean()),
        "new_charge_points_total": int(frame["new_charge_points"].sum()),
    }

    # Rule: a higher gap score should mean more new charge points per 1,000 residents.
    rho, p_value = spearmanr(frame["gap_score_at_cutoff"], target)
    results["rule_spearman"] = float(rho)
    results["rule_spearman_p"] = float(p_value)
    results["rule_precision_at_50"] = precision_at_k(frame, "gap_rank_at_cutoff")

    # Baseline: more residents = more new charge points.
    rho_b, p_b = spearmanr(frame["residents_at_cutoff"], target)
    results["baseline_spearman"] = float(rho_b)
    results["baseline_spearman_p"] = float(p_b)
    results["baseline_precision_at_50"] = precision_at_k(frame, "baseline_rank_residents")

    # Also: how the score relates to the raw count of new charge points (not per resident).
    rho_c, _ = spearmanr(frame["gap_score_at_cutoff"], frame["new_charge_points"])
    results["rule_spearman_vs_new_count"] = float(rho_c)
    rho_d, _ = spearmanr(frame["z_supply"], target)
    results["supply_at_cutoff_spearman"] = float(rho_d)

    # ROC AUC of the rule itself for "got a new station".
    results["rule_roc_auc"] = float(roc_auc_score(frame["got_new_charge_point"], frame["gap_score_at_cutoff"]))
    results["baseline_roc_auc"] = float(roc_auc_score(frame["got_new_charge_point"], frame["residents_at_cutoff"]))

    # Stretch: logistic regression on the same four inputs, 5-fold cross-validated.
    features = frame[["z_residents_density", "z_traffic_density", "z_stops_density", "z_supply"]]
    labels = frame["got_new_charge_point"].astype(int)
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    probabilities = cross_val_predict(LogisticRegression(max_iter=1000), features, labels,
                                      cv=folds, method="predict_proba")[:, 1]
    results["logreg_roc_auc_cv"] = float(roc_auc_score(labels, probabilities))
    model = LogisticRegression(max_iter=1000).fit(features, labels)
    results["logreg_coefficients"] = dict(zip(features.columns, map(float, model.coef_[0])))
    return results


def main():
    frame = load_backtest()
    results = evaluate(frame)

    summary = pd.DataFrame([
        {"ranking": "Gap score (rule)", "precision_at_50": results["rule_precision_at_50"],
         "spearman": results["rule_spearman"], "roc_auc": results["rule_roc_auc"]},
        {"ranking": "Residents only (baseline)", "precision_at_50": results["baseline_precision_at_50"],
         "spearman": results["baseline_spearman"], "roc_auc": results["baseline_roc_auc"]},
        {"ranking": "Base rate (all areas)", "precision_at_50": results["base_rate"],
         "spearman": None, "roc_auc": 0.5},
    ])
    summary.to_csv(REPO_ROOT / "bi" / "data" / "backtest_summary.csv", index=False, encoding="utf-8", lineterminator="\n")
    (REPO_ROOT / "docs" / "evaluation_numbers.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
