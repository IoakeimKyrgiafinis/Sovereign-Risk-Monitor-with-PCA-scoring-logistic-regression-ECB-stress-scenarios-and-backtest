"""
Build every response the site serves, from one monthly panel.

Used by export_static.py (the GitHub Pages build) and by the FastAPI app, so
both always produce the same numbers.
"""
import math
from datetime import datetime, timezone

import pandas as pd

from src.data import Panel, DEBT_PUBLICATION_LAG_MONTHS, VOL_WINDOW, MOMENTUM_MONTHS
from src import model as m
from src.stress import (
    SCENARIOS, SHOCK_MONTHS, estimate_betas, recent_changes, run_scenario,
)


def _num(x, digits=4):
    """JSON-safe float: NaN and None become None."""
    if x is None:
        return None
    x = float(x)
    return None if math.isnan(x) or math.isinf(x) else round(x, digits)


def _pct(p):
    return None if p is None or (isinstance(p, float) and math.isnan(p)) else round(float(p) * 100, 2)


def _clean(obj):
    """Recursively replace NaN with None so the JSON is valid."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    if isinstance(obj, float):
        return _num(obj, 6)
    return obj


def build_all(panel: Panel) -> dict:
    features = m.build_features(panel)
    latest_date = features.index.get_level_values("date").max()

    live = m.fit(features, latest_date)
    if live is None:
        raise ValueError("Not enough history to fit the model")
    current = m.latest_rows(features)
    as_of = current["date"]
    scored = m.score(current, live)

    scores = [
        {
            "country": c,
            "as_of": str(as_of[c].date()),
            "spread_vs_germany": _num(r["spread_vs_germany"]),
            "debt_gdp": _num(r["debt_gdp"], 2),
            "spread_volatility": _num(r["spread_volatility"]),
            "spread_momentum": _num(r["spread_momentum"]),
            "risk_score": _num(r["risk_score"], 2),
            "risk_label": r["risk_label"],
            "crisis_probability": _pct(r["crisis_probability"]),
        }
        for c, r in scored.iterrows()
    ]

    historical = {
        c: [{"date": str(d.date()), "spread": round(float(v), 4)} for d, v in panel.spread[c].dropna().items()]
        for c in panel.countries
    }

    backtest, history = m.run_backtest(features)
    # Whether a crisis will *start* is moot while one is under way (and known to
    # be, at the time), so the chart leaves those months blank
    shown = backtest.copy()
    shown.loc[m.in_crisis_mask(shown.index), "crisis_probability"] = float("nan")
    backtest_payload = {}
    for c in panel.countries:
        if c not in backtest.index.get_level_values("country"):
            continue
        s = shown.xs(c, level="country")
        backtest_payload[c] = [
            {
                "date": str(d.date()),
                "risk_score": _num(r["risk_score"], 2),
                "risk_label": r["risk_label"],
                "crisis_probability": _pct(r["crisis_probability"]),
            }
            for d, r in s.iterrows()
        ]

    metrics = m.evaluate(backtest)
    metrics["in_sample"] = m.in_sample_fit(features, live)
    metrics["weights_over_time"] = [
        {"date": str(d.date()), **{k[2:]: round(float(v), 4) for k, v in row.items() if k.startswith("w_")}}
        for d, row in history.iloc[::6].iterrows()
    ]

    betas = estimate_betas(panel.spread)
    changes = recent_changes(panel.spread)
    current_ind = current[m.FEATURES]
    stress = {}
    for name, spec in SCENARIOS.items():
        res = run_scenario(current_ind, live, betas, changes, name)
        stress[name] = {
            "status": "ok",
            "scenario": name,
            "label": spec["label"],
            "description": spec["description"],
            "common_shock_bp": round(spec["common_shock"] * 100),
            "debt_gdp_shock": spec["debt_gdp_shock"],
            "data": [
                {
                    "country": c,
                    "spread_shock_bp": round(float(r["spread_shock"]) * 100),
                    "baseline_score": _num(r["baseline_score"], 2),
                    "risk_score": _num(r["risk_score"], 2),
                    "risk_score_delta": _num(r["risk_score_delta"], 2),
                    "baseline_label": r["baseline_label"],
                    "risk_label": r["risk_label"],
                    "label_changed": bool(r["label_changed"]),
                    "baseline_probability": _pct(r["baseline_probability"]),
                    "crisis_probability": _pct(r["crisis_probability"]),
                    "scenario": name,
                }
                for c, r in res.iterrows()
            ],
        }

    market_share = sum(live.weights[f] for f in m.MARKET_FEATURES)
    meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "latest_observation": str(latest_date.date()),
        "countries": panel.countries,
        # Single source of truth for the in-browser shock explorer
        "scoring": {
            "features": m.FEATURES,
            "bounds": {k: list(v) for k, v in live.bounds.items()},
            "weights": live.weights,
            "tiers": m.TIERS,
            "market_weight_share": round(market_share, 4),
            "pca_explained_variance": round(live.pca_explained, 4),
        },
        "pca_weights": live.weights,  # kept for older frontends
        "crisis_model": {
            "horizon_months": m.HORIZON_MONTHS,
            "available": live.has_probability,
            "training_rows": live.n_train,
            "positive_rows": live.n_positive,
            "coefficients": live.coefficients,
        },
        "crisis_episodes": m.CRISIS_EPISODES,
        "data": {
            "frequency": "monthly",
            "debt_publication_lag_months": DEBT_PUBLICATION_LAG_MONTHS,
            "volatility_window_months": VOL_WINDOW,
            "momentum_months": MOMENTUM_MONTHS,
        },
        "stress": {
            "shock_months": SHOCK_MONTHS,
            "volatility_window_months": VOL_WINDOW,
            "countries": {
                c: {"beta": round(float(betas[c]), 4), "recent_changes": [round(x, 5) for x in changes[c]]}
                for c in panel.countries
            },
        },
    }

    scenarios = [
        {"name": n, "label": s["label"], "description": s["description"],
         "common_shock_bp": round(s["common_shock"] * 100), "debt_gdp_shock": s["debt_gdp_shock"]}
        for n, s in SCENARIOS.items()
    ]

    return _clean({
        "scores": {"status": "ok", "data": scores},
        "historical-spreads": {"status": "ok", "data": historical},
        "backtest": {"status": "ok", "data": backtest_payload},
        "metrics": {"status": "ok", "data": metrics},
        "scenarios": {"status": "ok", "data": scenarios},
        "stress": stress,
        "meta": meta,
    })
