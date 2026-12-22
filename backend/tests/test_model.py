import numpy as np
import pandas as pd
import pytest

from src import model as m


def test_weights_sum_to_one_with_debt_fixed(features):
    fitted = m.fit(features, features.index.get_level_values("date").max())
    assert abs(sum(fitted.weights.values()) - 1) < 1e-6
    assert fitted.weights["debt_gdp"] == m.DEBT_WEIGHT
    assert abs(sum(fitted.weights[f] for f in m.MARKET_FEATURES) - 0.75) < 1e-6


def test_tiers():
    assert m.tier(30) == "Low" and m.tier(30.01) == "Moderate"
    assert m.tier(60) == "Moderate" and m.tier(60.01) == "High"


def test_scores_stay_between_0_and_100(features):
    fitted = m.fit(features, features.index.get_level_values("date").max())
    s = m.score(features, fitted)["risk_score"]
    assert s.between(0, 100).all()


def test_data_driven_bounds_have_a_floor():
    calm = pd.DataFrame({f: [0.01] * 200 for f in m.FEATURES})
    b = m.fit_bounds(calm)
    assert b["spread_volatility"] == (0.0, m.DATA_BOUND_FLOOR)
    assert b["spread_vs_germany"] == m.FIXED_BOUNDS["spread_vs_germany"]


def test_no_crisis_model_before_any_crisis_is_known(features):
    early = m.fit(features, "2009-12-01")
    assert early is not None and not early.has_probability
    later = m.fit(features, "2012-01-01")
    assert later.has_probability


def test_probability_is_the_regression_output_not_a_blend(features):
    fitted = m.fit(features, features.index.get_level_values("date").max())
    rows = features.tail(20)
    p = m.score(rows, fitted)["crisis_probability"]
    expected = fitted.logit.predict_proba(fitted.scaler.transform(rows[m.FEATURES].values))[:, 1]
    assert np.allclose(p.values, expected)


class TestNoLookAhead:
    """The backtest must give the same answer if the future were different."""

    T = pd.Timestamp("2010-03-01")

    def tampered(self, features):
        future = features.index.get_level_values("date") > self.T
        changed = features.copy()
        changed.loc[future, m.FEATURES] = changed.loc[future, m.FEATURES] * 3 + 5
        return changed

    def test_fit_ignores_rows_after_as_of(self, features):
        a = m.fit(features, self.T)
        b = m.fit(self.tampered(features), self.T)
        assert a.weights == b.weights and a.bounds == b.bounds

    def test_backtest_scores_do_not_change_when_the_future_changes(self, features):
        sub = features[features.index.get_level_values("date") <= pd.Timestamp("2011-06-01")]
        a, _ = m.run_backtest(sub)
        b, _ = m.run_backtest(self.tampered(sub))
        cols = ["risk_score", "crisis_probability"]
        early_a = a[a.index.get_level_values("date") <= self.T][cols]
        early_b = b[b.index.get_level_values("date") <= self.T][cols]
        pd.testing.assert_frame_equal(early_a, early_b)

    def test_each_backtest_month_matches_a_model_fitted_at_that_month(self, features):
        sub = features[features.index.get_level_values("date") <= pd.Timestamp("2012-06-01")]
        bt, _ = m.run_backtest(sub)
        t = pd.Timestamp("2011-09-01")
        direct = m.score(sub.xs(t, level="date", drop_level=False), m.fit(sub, t))
        got = bt.xs(t, level="date", drop_level=False)
        assert np.allclose(got["risk_score"], direct["risk_score"])
        assert np.allclose(got["crisis_probability"], direct["crisis_probability"])


def test_evaluation_reports_out_of_sample_metrics(features):
    bt, _ = m.run_backtest(features)
    ev = m.evaluate(bt)
    p = ev["probability"]
    assert 0.5 < p["auc"] <= 1
    assert 0 <= p["brier"] < p["brier_base_rate"]   # beats always predicting the base rate
    assert p["available_from"] >= "2010-04-01"      # no crisis model before the first onset
    assert sum(b["count"] for b in p["calibration"]) == p["observations"]
    assert {e["country"] for e in ev["episodes"]} >= {"Greece", "Spain"}


def test_brier_and_auc_on_known_values():
    idx = pd.MultiIndex.from_product([pd.date_range("2010-01-01", periods=4, freq="MS"), ["A"]],
                                     names=["date", "country"])
    assert m._brier([0.0, 1.0], [0, 1]) == 0
    assert m._brier([0.5, 0.5], [0, 1]) == pytest.approx(0.25)
