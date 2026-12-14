"""
Build the static data files for the GitHub Pages version of the site.

Fits the models once, then writes every API response the frontend uses as a
JSON file, so the site needs no running backend:

    scores.json, historical-spreads.json, backtest.json,
    scenarios.json, stress/<scenario>.json, meta.json

Usage (needs FRED_API_KEY in the environment or in backend/.env):
    python export_static.py ../frontend/public/data
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.data import get_historical_spreads, get_debt_gdp, get_spread_volatility, get_spread_momentum
from src.model import fit_pca_weights, fit_logistic_model
from src.stress import SCENARIOS
from state import model_state
from routers import scores, macro, stress


def write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, separators=(",", ":")))
    print(f"  wrote {path}")


def main(out_dir: str) -> None:
    out = Path(out_dir)

    print("Fitting models...")
    hist_spreads = get_historical_spreads()
    hist_debt = get_debt_gdp()
    hist_vol = get_spread_volatility()
    hist_mom = get_spread_momentum()
    model_state["pca_weights"] = fit_pca_weights(hist_spreads, hist_vol, hist_mom)
    model_state["logistic_model"] = fit_logistic_model(hist_spreads, hist_debt, hist_vol, hist_mom)
    model_state["ready"] = True

    print("Writing data files...")
    write(out / "scores.json", scores.get_scores())
    write(out / "historical-spreads.json", macro.get_historical())
    write(out / "backtest.json", macro.get_backtest())
    write(out / "scenarios.json", stress.get_scenarios())
    for name in SCENARIOS:
        write(out / "stress" / f"{name}.json", stress.get_stress(name))

    latest = hist_spreads.dropna(how="all").index.max()
    weights = model_state["pca_weights"]
    write(out / "meta.json", {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "latest_observation": str(latest.date()),
        "pca_weights": {
            "spread_vs_germany": round(float(weights[0]), 4),
            "debt_gdp": round(float(weights[1]), 4),
            "spread_volatility": round(float(weights[2]), 4),
            "spread_momentum": round(float(weights[3]), 4),
        },
    })


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../frontend/public/data")
