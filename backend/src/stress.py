"""
Stress scenarios with country-specific sensitivities.

A scenario is defined as a widening of the euro-area common spread factor,
the equal-weighted average spread across monitored countries. Each country's
shock is that common shock times its beta: the slope from regressing its
monthly spread changes on the common factor's changes. Because the factor is
the average of the same countries, the betas average to one (before
clipping), so the scenario size is also the average shock.

The widening is assumed to arrive in equal steps over SHOCK_MONTHS months. It
therefore also raises six-month momentum by the full shock, and enters the
12-month volatility window as SHOCK_MONTHS large monthly changes.
"""
import numpy as np
import pandas as pd

from src.data import VOL_WINDOW
from src.model import FittedModel, score

SHOCK_MONTHS = 3
BETA_CLIP = (0.1, 5.0)
BETA_MIN_OBS = 36

SCENARIOS = {
    "baseline": {
        "label": "Baseline",
        "description": "No stress: current market conditions persist",
        "common_shock": 0.0,
        "debt_gdp_shock": 0.0,
    },
    "mild_stress": {
        "label": "Mild stress",
        "description": "Risk-off episode like the 2018 Italian budget selloff: the average spread widens 100bp and debt rises 5 points of GDP",
        "common_shock": 1.0,
        "debt_gdp_shock": 5.0,
    },
    "adverse": {
        "label": "ECB adverse",
        "description": "Severe but plausible shock in the spirit of the ECB's 2024 adverse scenario: the average spread widens 250bp and debt rises 15 points",
        "common_shock": 2.5,
        "debt_gdp_shock": 15.0,
    },
    "crisis_2012": {
        "label": "2012 crisis replay",
        "description": "Stress on the scale of the 2012 peak: the average spread widens 500bp and debt rises 25 points",
        "common_shock": 5.0,
        "debt_gdp_shock": 25.0,
    },
}


def estimate_betas(spread: pd.DataFrame) -> pd.Series:
    """Slope of each country's monthly spread change on the common factor's."""
    changes = spread.diff()
    common = changes.mean(axis=1, skipna=True)
    betas = {}
    for c in spread.columns:
        pair = pd.concat([changes[c], common], axis=1, keys=["x", "f"]).dropna()
        if len(pair) < BETA_MIN_OBS or pair["f"].var() == 0:
            betas[c] = 1.0
            continue
        slope = np.cov(pair["x"], pair["f"], ddof=1)[0, 1] / pair["f"].var(ddof=1)
        betas[c] = float(np.clip(slope, *BETA_CLIP))
    return pd.Series(betas, name="beta")


def recent_changes(spread: pd.DataFrame, n: int = VOL_WINDOW) -> dict:
    """The last n monthly spread changes per country (oldest first)."""
    changes = spread.diff()
    return {c: [float(v) for v in changes[c].dropna().iloc[-n:]] for c in spread.columns}


def stressed_volatility(changes: list[float], shock: float, months: int = SHOCK_MONTHS) -> float:
    """Volatility after the shock arrives as `months` equal monthly changes."""
    window = (list(changes) + [shock / months] * months)[-VOL_WINDOW:]
    return float(np.std(window, ddof=1) * np.sqrt(12)) if len(window) > 1 else 0.0


def apply_shock(current: pd.DataFrame, betas: pd.Series, changes: dict,
                common_shock: float, debt_shock: float) -> pd.DataFrame:
    """Shocked indicators for each country (current indexed by country)."""
    out = current.copy()
    shock = betas.reindex(out.index).fillna(1.0) * common_shock
    out["spread_shock"] = shock
    if common_shock == 0 and debt_shock == 0:
        return out
    out["spread_vs_germany"] = (current["spread_vs_germany"] + shock).clip(lower=0)
    out["debt_gdp"] = current["debt_gdp"] + debt_shock
    out["spread_momentum"] = current["spread_momentum"] + shock
    # A country with no spread shock keeps its measured volatility
    out["spread_volatility"] = [
        stressed_volatility(changes.get(c, []), shock[c]) if shock[c] != 0
        else current.loc[c, "spread_volatility"]
        for c in out.index
    ]
    return out


def run_scenario(current: pd.DataFrame, model: FittedModel, betas: pd.Series,
                 changes: dict, name: str) -> pd.DataFrame:
    if name not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {name}. Choose from {list(SCENARIOS)}")
    s = SCENARIOS[name]
    base = score(current, model)
    shocked = apply_shock(current, betas, changes, s["common_shock"], s["debt_gdp_shock"])
    stressed = score(shocked, model)
    stressed["spread_shock"] = shocked["spread_shock"]
    stressed["baseline_score"] = base["risk_score"]
    stressed["baseline_label"] = base["risk_label"]
    stressed["baseline_probability"] = base["crisis_probability"]
    stressed["risk_score_delta"] = stressed["risk_score"] - base["risk_score"]
    stressed["label_changed"] = stressed["risk_label"] != base["risk_label"]
    return stressed
