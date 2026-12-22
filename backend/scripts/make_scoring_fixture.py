"""
Write shared/scoring_cases.json: inputs and expected outputs that both the
Python scoring (tests/test_parity.py) and the browser copy in
frontend/src/scoring.js (scoring.test.js) must reproduce.

Run from backend/:  python -m scripts.make_scoring_fixture
"""
import json
from pathlib import Path

import pandas as pd

from src import model as m
from src.stress import SHOCK_MONTHS, apply_shock
from src.data import VOL_WINDOW

OUT = Path(__file__).resolve().parents[2] / "shared" / "scoring_cases.json"

SCORING = {
    "features": m.FEATURES,
    "bounds": {"spread_vs_germany": [0.0, 4.0], "debt_gdp": [40.0, 180.0],
               "spread_volatility": [0.0, 1.8], "spread_momentum": [0.0, 1.2]},
    "weights": {"spread_vs_germany": 0.28, "debt_gdp": 0.25, "spread_volatility": 0.26, "spread_momentum": 0.21},
    "tiers": m.TIERS,
}
STRESS = {"shock_months": SHOCK_MONTHS, "volatility_window_months": VOL_WINDOW}

INPUTS = [
    {"name": "calm core", "beta": 0.15, "common_shock": 0.0, "debt_shock": 0.0,
     "indicators": {"spread_vs_germany": 0.3, "debt_gdp": 50.0, "spread_volatility": 0.1, "spread_momentum": -0.05}},
    {"name": "periphery, adverse", "beta": 2.4, "common_shock": 2.5, "debt_shock": 15.0,
     "indicators": {"spread_vs_germany": 1.1, "debt_gdp": 140.0, "spread_volatility": 0.35, "spread_momentum": 0.12}},
    {"name": "clipped at the top", "beta": 5.0, "common_shock": 5.0, "debt_shock": 25.0,
     "indicators": {"spread_vs_germany": 3.0, "debt_gdp": 170.0, "spread_volatility": 1.5, "spread_momentum": 1.0}},
    {"name": "spread shock only", "beta": 0.8, "common_shock": 1.0, "debt_shock": 0.0,
     "indicators": {"spread_vs_germany": 0.9, "debt_gdp": 100.0, "spread_volatility": 0.2, "spread_momentum": 0.0}},
]
CHANGES = [0.02, -0.03, 0.05, 0.01, -0.02, 0.04, -0.01, 0.0, 0.03, -0.04, 0.02, 0.01]


def expected(case: dict) -> dict:
    bounds = {k: tuple(v) for k, v in SCORING["bounds"].items()}
    current = pd.DataFrame([case["indicators"]], index=["X"])
    shocked = apply_shock(current, pd.Series({"X": case["beta"]}), {"X": CHANGES},
                          case["common_shock"], case["debt_shock"])
    model = m.FittedModel(as_of=pd.Timestamp("2026-01-01"), bounds=bounds,
                          weights=SCORING["weights"], pca_explained=0.0)
    s = m.score(shocked, model).iloc[0]
    row = shocked.iloc[0]
    return {
        "shocked": {f: float(row[f]) for f in m.FEATURES},
        "risk_score": float(s["risk_score"]),
        "risk_label": s["risk_label"],
    }


def build() -> dict:
    return {
        "scoring": SCORING,
        "stress": STRESS,
        "recent_changes": CHANGES,
        "cases": [{**c, "expected": expected(c)} for c in INPUTS],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2) + "\n")
    print(f"wrote {OUT}")
