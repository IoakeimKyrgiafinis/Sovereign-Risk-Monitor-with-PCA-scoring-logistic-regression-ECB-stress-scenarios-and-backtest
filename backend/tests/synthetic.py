"""
Synthetic data shaped like the FRED downloads, for tests and offline previews.

Spreads build up in the 18 months before each crisis onset in
src.model.CRISIS_EPISODES, peak inside the episode and decay afterwards, so the
early-warning model has something real to learn. Nothing here is market data.
"""
import numpy as np
import pandas as pd

from src.data import COUNTRIES, build_panel
from src.model import CRISIS_EPISODES

PEAK = {"Greece": 20.0, "Portugal": 10.0, "Ireland": 7.0, "Italy": 4.5, "Spain": 5.0}
CALM = {"Greece": 0.9, "Italy": 1.1, "Spain": 0.7, "Portugal": 0.6, "Ireland": 0.4,
        "France": 0.7, "Belgium": 0.6, "Austria": 0.5, "Netherlands": 0.3, "Finland": 0.35}
DEBT = {"Greece": 150, "Italy": 135, "Spain": 100, "Portugal": 110, "Ireland": 60,
        "France": 110, "Belgium": 105, "Austria": 80, "Netherlands": 50, "Finland": 70}


def synthetic_inputs(start="2005-01-01", end="2026-11-01", seed=7):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, end, freq="MS")
    t = np.arange(len(idx))
    germany = 3.5 - 3.0 * t / len(t) + rng.normal(0, 0.05, len(t))
    yields = {"Germany": germany}
    for c in COUNTRIES:
        spread = np.where(idx < "2008-01-01", 0.15, CALM[c]) + rng.normal(0, 0.04, len(t))
        for ep in CRISIS_EPISODES:
            if ep["country"] != c:
                continue
            onset, end_ = pd.Timestamp(ep["onset"]), pd.Timestamp(ep["end"])
            months_to = np.array([(d.year - onset.year) * 12 + d.month - onset.month for d in idx])
            dur = (end_.year - onset.year) * 12 + end_.month - onset.month
            peak = PEAK[c] * (0.5 if onset.year == 2015 else 1.0)
            build = np.clip((months_to + 18) / 18, 0, 1) ** 2 * peak * 0.5
            inside = np.where((months_to >= 0) & (months_to <= dur), peak * (0.5 + 0.5 * np.sin(np.pi * months_to / max(dur, 1))), 0)
            after = np.where(months_to > dur, peak * 0.5 * np.exp(-(months_to - dur) / 6), 0)
            spread = spread + np.where(months_to < 0, build, 0) + inside + after
        spread = spread + np.abs(spread) * rng.normal(0, 0.03, len(t))
        yields[c] = germany + spread
    yields = pd.DataFrame(yields, index=idx)

    years = pd.date_range("2003-01-01", "2025-01-01", freq="YS")
    debt = pd.DataFrame(
        {c: DEBT[c] + np.linspace(-15, 10, len(years)) + rng.normal(0, 2, len(years)) for c in COUNTRIES},
        index=years,
    )
    return yields, debt


def synthetic_panel(**kw):
    return build_panel(*synthetic_inputs(**kw))
