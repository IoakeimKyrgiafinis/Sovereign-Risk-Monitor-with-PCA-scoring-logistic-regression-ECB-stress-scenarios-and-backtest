import numpy as np
import pandas as pd

from src import model as m
from src.stress import (
    SCENARIOS, apply_shock, estimate_betas, recent_changes, run_scenario, stressed_volatility,
)


def test_betas_average_about_one_and_rank_periphery_above_core(panel):
    betas = estimate_betas(panel.spread)
    assert betas["Greece"] > betas["Italy"] > betas["Netherlands"]
    unclipped = betas[(betas > 0.1) & (betas < 5.0)]
    assert len(unclipped) >= 3


def test_betas_of_the_common_factor_average_exactly_one():
    rng = np.random.default_rng(0)
    f = rng.normal(0, 1, 200).cumsum()
    idx = pd.date_range("2000-01-01", periods=200, freq="MS")
    spreads = pd.DataFrame({"A": 2 * f, "B": 0.5 * f, "C": 0.5 * f + rng.normal(0, 0.1, 200)}, index=idx)
    assert abs(estimate_betas(spreads).mean() - 1) < 1e-9


def test_shock_scales_with_beta_and_moves_momentum_and_volatility(panel, features):
    live = m.fit(features, features.index.get_level_values("date").max())
    current = m.latest_rows(features)[m.FEATURES]
    betas = estimate_betas(panel.spread)
    changes = recent_changes(panel.spread)
    shocked = apply_shock(current, betas, changes, common_shock=2.5, debt_shock=0)
    g, n = shocked.loc["Greece"], shocked.loc["Netherlands"]
    assert g["spread_shock"] > n["spread_shock"]
    assert g["spread_momentum"] == current.loc["Greece", "spread_momentum"] + g["spread_shock"]
    assert g["spread_volatility"] > current.loc["Greece", "spread_volatility"]
    res = run_scenario(current, live, betas, changes, "adverse")
    assert res["risk_score_delta"].nunique() > 1     # no longer the same rise for everyone
    assert res.loc["Greece", "risk_score_delta"] > res.loc["Netherlands", "risk_score_delta"]


def test_baseline_scenario_changes_nothing(panel, features):
    live = m.fit(features, features.index.get_level_values("date").max())
    current = m.latest_rows(features)[m.FEATURES]
    res = run_scenario(current, live, estimate_betas(panel.spread), recent_changes(panel.spread), "baseline")
    assert np.allclose(res["risk_score_delta"], 0)
    assert SCENARIOS["baseline"]["common_shock"] == 0


def test_stressed_volatility_window():
    calm = [0.0] * 12
    assert stressed_volatility(calm, 0.0) == 0
    v = stressed_volatility(calm, 3.0, months=3)  # three +1pp months in a flat window
    assert abs(v - np.std([0.0] * 9 + [1.0] * 3, ddof=1) * np.sqrt(12)) < 1e-12
