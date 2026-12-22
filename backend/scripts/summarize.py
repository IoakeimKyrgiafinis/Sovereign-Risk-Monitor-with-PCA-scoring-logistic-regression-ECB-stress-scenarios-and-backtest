"""
Print a readable summary of an export (scores, backtest metrics, episode lead
times, stress results) as Markdown. Used by the pull-request check, which
writes it to the job summary.

Usage: python -m scripts.summarize ../frontend/public/data
"""
import json
import sys
from pathlib import Path


def pct(x, digits=0):
    return "–" if x is None else f"{x * 100:.{digits}f}%"


def num(x, digits=2):
    return "–" if x is None else f"{x:.{digits}f}"


def main(data_dir: str) -> None:
    d = Path(data_dir)
    scores = json.loads((d / "scores.json").read_text())["data"]
    metrics = json.loads((d / "metrics.json").read_text())["data"]
    meta = json.loads((d / "meta.json").read_text())
    adverse = json.loads((d / "stress" / "adverse.json").read_text())["data"]

    out = [f"## Data build summary\n", f"Latest month: **{meta['latest_observation']}**, "
           f"countries: {len(meta['countries'])} ({', '.join(meta['countries'])})\n"]

    s = meta["scoring"]
    out.append("Weights: " + ", ".join(f"{k} {v:.3f}" for k, v in s["weights"].items())
               + f", market share {s['market_weight_share']:.0%}, PC1 explains {s['pca_explained_variance']:.0%}\n")

    out.append("### Current scores\n\n| Country | Spread bp | Debt % GDP | Score | Tier | Crisis in 12m |\n|---|---|---|---|---|---|")
    for r in sorted(scores, key=lambda r: -r["risk_score"]):
        p = r["crisis_probability"]
        out.append(f"| {r['country']} | {round(r['spread_vs_germany'] * 100)} | {num(r['debt_gdp'], 1)} | "
                   f"{num(r['risk_score'], 1)} | {r['risk_label']} | {'–' if p is None else f'{p:.1f}%'} |")

    p, sc = metrics["probability"], metrics["score"]
    out.append(f"\n### Real-time backtest ({metrics['evaluated_from']} to {metrics['evaluated_to']}, "
               f"{metrics['observations']} country-months, {metrics['positives']} pre-crisis)\n")
    out.append(f"- Probability from {p.get('available_from')}: AUC {num(p.get('auc'))} "
               f"(in-sample {num(metrics.get('in_sample', {}).get('auc'))}), Brier {num(p.get('brier'), 4)} "
               f"vs base rate {num(p.get('brier_base_rate'), 4)}, skill {num(p.get('brier_skill'))}")
    out.append(f"- Composite score: AUC {num(sc['auc'])}, high tier in {pct(sc['high_tier_hit_rate'])} of pre-crisis "
               f"months and {pct(sc['high_tier_false_alarm_rate'])} of calm months, precision {pct(sc['high_tier_precision'])}")

    out.append("\n| Episode | Onset | First moderate | First high | Max prob. 12m before |\n|---|---|---|---|---|")
    for e in metrics["episodes"]:
        lead = lambda m: "–" if m is None else f"{m} months before"
        out.append(f"| {e['country']} | {e['onset'][:7]} | {lead(e['lead_months_moderate'])} | "
                   f"{lead(e['lead_months_high'])} | {pct(e['max_probability_12m'])} |")

    if p.get("calibration"):
        out.append("\n| Predicted | Months | Avg predicted | Observed |\n|---|---|---|---|")
        for b in p["calibration"]:
            out.append(f"| {b['from']:.0%}–{b['to']:.0%} | {b['count']} | {pct(b['mean_predicted'])} | {pct(b['observed'])} |")

    out.append("\n### ECB adverse scenario\n\n| Country | Beta | Shock bp | Score | Tier | Prob. |\n|---|---|---|---|---|---|")
    betas = {c: v["beta"] for c, v in meta["stress"]["countries"].items()}
    for r in sorted(adverse, key=lambda r: -r["risk_score"]):
        p2 = r["crisis_probability"]
        out.append(f"| {r['country']} | {betas.get(r['country'], 0):.2f} | +{r['spread_shock_bp']} | "
                   f"{num(r['baseline_score'], 1)} → {num(r['risk_score'], 1)} | {r['risk_label']} | "
                   f"{'–' if p2 is None else f'{p2:.0f}%'} |")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../frontend/public/data")
