"""
Build the static data files for the GitHub Pages version of the site.

Downloads the FRED data once, fits the model, runs the real-time backtest and
the stress scenarios, and writes every response the frontend uses as JSON:

    scores.json, historical-spreads.json, backtest.json, metrics.json,
    scenarios.json, stress/<scenario>.json, meta.json

Usage (needs FRED_API_KEY in the environment or in backend/.env):
    python export_static.py ../frontend/public/data
"""
import json
import sys
from pathlib import Path

from src.data import load_panel
from src.pipeline import build_all


def write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # allow_nan=False makes a stray NaN fail the build instead of breaking the site
    path.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False))
    print(f"  wrote {path}")


def export(payloads: dict, out_dir: str) -> None:
    out = Path(out_dir)
    for name in ("scores", "historical-spreads", "backtest", "metrics", "scenarios", "meta"):
        write(out / f"{name}.json", payloads[name])
    for scenario, payload in payloads["stress"].items():
        write(out / "stress" / f"{scenario}.json", payload)


def main(out_dir: str) -> None:
    print("Downloading data from FRED...")
    panel = load_panel()
    print(f"Countries: {', '.join(panel.countries)}")
    print("Fitting the model and running the real-time backtest...")
    payloads = build_all(panel)
    print("Writing data files...")
    export(payloads, out_dir)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../frontend/public/data")
