"""
Sovereign risk model.

Two outputs per country-month:

1. A composite risk score (0-100). Each indicator is clipped and scaled to
   0-100, then combined with weights: debt/GDP gets a fixed 25%, and the first
   principal component of the three market indicators splits the other 75%.
   Because volatility and momentum are both computed from the spread, the
   score is roughly three quarters market signal and one quarter fiscal.

2. A 12-month crisis probability: the chance that a sovereign crisis starts
   within the next 12 months, from a logistic regression trained on past
   crisis onsets. Months already inside a crisis are left out of training,
   because the question is whether a crisis is coming, not whether one is
   under way. The probability is the regression's own output, and it is not
   blended with the score.

Everything is fitted by `fit(features, as_of)` using only rows dated on or
before `as_of`, with crisis labels limited to what was known by then. The live
scores call it with the latest month, and the backtest calls it for every month in
turn, so each historical score uses only information available at the time.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from src.data import Panel

FEATURES = ["spread_vs_germany", "debt_gdp", "spread_volatility", "spread_momentum"]
MARKET_FEATURES = ["spread_vs_germany", "spread_volatility", "spread_momentum"]

# Scaling bounds. Spread and debt bounds are fixed conventions set in advance:
# 0-400bp covers calm to distressed spreads, and 40-180% of GDP spans the
# euro-area range around the 60% Maastricht reference. Volatility and momentum
# have no natural scale, so their upper bound is the 92.5th percentile of the
# history available at the time of fitting, never below a floor of 50bp.
FIXED_BOUNDS = {
    "spread_vs_germany": (0.0, 4.0),
    "debt_gdp": (40.0, 180.0),
}
DATA_BOUND_QUANTILE = 0.925
DATA_BOUND_FLOOR = 0.5

DEBT_WEIGHT = 0.25
TIERS = {"moderate": 30.0, "high": 60.0}

HORIZON_MONTHS = 12        # early-warning horizon
MIN_HISTORY_ROWS = 120     # pooled country-months before anything is fitted
MIN_POSITIVES = 6          # positive months before the crisis model is fitted
MIN_NEGATIVES = 24
LOGIT_C = 1.0              # L2 regularisation strength (sklearn default)

# Sovereign crisis episodes. Onset is the month of the official request for an
# EU/IMF programme or, for Italy, the month the ECB began buying its bonds;
# end is the month the programme or acute stress ended.
CRISIS_EPISODES = [
    {"country": "Greece",   "onset": "2010-04-01", "end": "2013-12-01", "event": "First EU/IMF bailout request"},
    {"country": "Ireland",  "onset": "2010-11-01", "end": "2013-12-01", "event": "EU/IMF programme request"},
    {"country": "Portugal", "onset": "2011-04-01", "end": "2014-05-01", "event": "EU/IMF programme request"},
    {"country": "Italy",    "onset": "2011-08-01", "end": "2012-12-01", "event": "ECB starts buying Italian bonds"},
    {"country": "Spain",    "onset": "2012-06-01", "end": "2014-01-01", "event": "Bank recapitalisation programme request"},
    {"country": "Greece",   "onset": "2015-01-01", "end": "2015-08-01", "event": "Snap election, then capital controls"},
]


def in_crisis_mask(index: pd.MultiIndex, episodes: list[dict] = CRISIS_EPISODES) -> np.ndarray:
    """True for (date, country) rows inside a crisis episode."""
    dates = index.get_level_values("date")
    countries = index.get_level_values("country")
    mask = np.zeros(len(index), dtype=bool)
    for ep in episodes:
        mask |= (countries == ep["country"]) & (dates >= pd.Timestamp(ep["onset"])) & (dates <= pd.Timestamp(ep["end"]))
    return mask


def _month(ts) -> int:
    ts = pd.Timestamp(ts)
    return ts.year * 12 + ts.month - 1


def tier(score: float) -> str:
    if score > TIERS["high"]:
        return "High"
    if score > TIERS["moderate"]:
        return "Moderate"
    return "Low"


# ── Features ─────────────────────────────────────────────────

def build_features(panel: Panel) -> pd.DataFrame:
    """Long table indexed by (date, country) with the four indicators."""
    parts = {
        "spread_vs_germany": panel.spread,
        "debt_gdp": panel.debt,
        "spread_volatility": panel.volatility,
        "spread_momentum": panel.momentum,
    }
    long = pd.concat({k: v.stack(future_stack=True) for k, v in parts.items()}, axis=1)
    long.index.names = ["date", "country"]
    return long[FEATURES].dropna().sort_index()


# ── Crisis labels ────────────────────────────────────────────

def early_warning_labels(index: pd.MultiIndex, as_of, horizon: int = HORIZON_MONTHS,
                         episodes: list[dict] = CRISIS_EPISODES) -> pd.Series:
    """
    Label each (date, country) row as it would have been known at `as_of`:
      1   a crisis onset falls within the next `horizon` months
      0   no onset within `horizon` months, and that whole window has passed
      NaN unknown yet, inside a crisis, or dated after `as_of`

    Only episodes that had started by `as_of` are known, and an episode still
    running at `as_of` is treated as continuing to `as_of`.
    """
    asof_m = _month(as_of)
    dates = index.get_level_values("date")
    countries = index.get_level_values("country")
    m = np.array([_month(d) for d in dates])
    labels = np.full(len(index), np.nan)

    future = m > asof_m
    known_window = (m + horizon <= asof_m) & ~future
    labels[known_window] = 0.0

    in_crisis = np.zeros(len(index), dtype=bool)
    for ep in episodes:
        onset, end = _month(ep["onset"]), _month(ep["end"])
        if onset > asof_m:
            continue
        end = min(end, asof_m)
        same = countries == ep["country"]
        labels[same & (m < onset) & (m >= onset - horizon) & ~future] = 1.0
        in_crisis |= same & (m >= onset) & (m <= end)

    labels[in_crisis | future] = np.nan
    return pd.Series(labels, index=index, name="label")


# ── Fitting ──────────────────────────────────────────────────

@dataclass
class FittedModel:
    as_of: pd.Timestamp
    bounds: dict                      # feature -> (low, high)
    weights: dict                     # feature -> weight, sums to 1
    pca_explained: float
    logit: LogisticRegression | None = None
    scaler: StandardScaler | None = None
    n_train: int = 0
    n_positive: int = 0
    coefficients: dict = field(default_factory=dict)

    @property
    def has_probability(self) -> bool:
        return self.logit is not None


def normalize(df: pd.DataFrame, bounds: dict) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for col in FEATURES:
        low, high = bounds[col]
        out[col] = (df[col].clip(lower=low, upper=high) - low) / (high - low) * 100
    return out


def fit_bounds(history: pd.DataFrame) -> dict:
    bounds = dict(FIXED_BOUNDS)
    for col in ("spread_volatility", "spread_momentum"):
        high = float(history[col].quantile(DATA_BOUND_QUANTILE))
        bounds[col] = (0.0, max(high, DATA_BOUND_FLOOR))
    return bounds


def fit_weights(history: pd.DataFrame, bounds: dict) -> tuple[dict, float]:
    """Debt fixed at 25%; |PC1 loadings| of the market indicators split 75%."""
    scaled = normalize(history, bounds)[MARKET_FEATURES].values
    scaled = StandardScaler().fit_transform(scaled)
    pca = PCA(n_components=1).fit(scaled)
    loadings = np.abs(pca.components_[0])
    if not np.isfinite(loadings).all() or loadings.sum() == 0:
        loadings = np.ones(len(MARKET_FEATURES))
    market = loadings / loadings.sum() * (1 - DEBT_WEIGHT)
    weights = dict(zip(MARKET_FEATURES, market))
    weights["debt_gdp"] = DEBT_WEIGHT
    weights = {f: float(weights[f]) for f in FEATURES}
    return weights, float(pca.explained_variance_ratio_[0])


def fit(features: pd.DataFrame, as_of) -> FittedModel | None:
    """Fit bounds, weights and the crisis model on rows dated <= as_of."""
    as_of = pd.Timestamp(as_of)
    history = features[features.index.get_level_values("date") <= as_of]
    if len(history) < MIN_HISTORY_ROWS:
        return None

    bounds = fit_bounds(history)
    weights, explained = fit_weights(history, bounds)
    model = FittedModel(as_of=as_of, bounds=bounds, weights=weights, pca_explained=explained)

    labels = early_warning_labels(history.index, as_of)
    train = labels.notna()
    y = labels[train].values.astype(int)
    n_pos = int(y.sum())
    n_neg = int(len(y) - n_pos)
    model.n_train, model.n_positive = int(len(y)), n_pos
    if n_pos >= MIN_POSITIVES and n_neg >= MIN_NEGATIVES:
        scaler = StandardScaler().fit(history.loc[train, FEATURES].values)
        logit = LogisticRegression(C=LOGIT_C, max_iter=2000)
        logit.fit(scaler.transform(history.loc[train, FEATURES].values), y)
        model.logit, model.scaler = logit, scaler
        model.coefficients = {f: float(c) for f, c in zip(FEATURES, logit.coef_[0])}
        model.coefficients["intercept"] = float(logit.intercept_[0])
    return model


def score(rows: pd.DataFrame, model: FittedModel) -> pd.DataFrame:
    """Risk score, tier and 12-month crisis probability (NaN if unavailable)."""
    out = rows[FEATURES].copy()
    norm = normalize(rows, model.bounds)
    out["risk_score"] = sum(norm[f] * model.weights[f] for f in FEATURES)
    out["risk_label"] = out["risk_score"].map(tier)
    if model.has_probability:
        x = model.scaler.transform(rows[FEATURES].values)
        out["crisis_probability"] = model.logit.predict_proba(x)[:, 1]
    else:
        out["crisis_probability"] = np.nan
    return out


def latest_rows(features: pd.DataFrame) -> pd.DataFrame:
    """Each country's most recent complete row, indexed by country."""
    rows = features.reset_index().sort_values("date").groupby("country").tail(1)
    return rows.set_index("country")


# ── Backtest and evaluation ──────────────────────────────────

BACKTEST_START = "2007-01-01"
LEAD_WINDOW_MONTHS = 24  # how far before an onset the episode table looks


def run_backtest(features: pd.DataFrame, start=BACKTEST_START):
    """
    Refit at every month t from `start` and score month t with that model.
    Returns (scores indexed by (date, country), model summary per month).
    """
    dates = sorted(d for d in features.index.get_level_values("date").unique() if d >= pd.Timestamp(start))
    scored, history = [], []
    for t in dates:
        model = fit(features, t)
        if model is None:
            continue
        rows = features.xs(t, level="date", drop_level=False)
        scored.append(score(rows, model))
        history.append({
            "date": t,
            **{f"w_{k}": v for k, v in model.weights.items()},
            "vol_high": model.bounds["spread_volatility"][1],
            "mom_high": model.bounds["spread_momentum"][1],
            "has_probability": model.has_probability,
            "n_positive": model.n_positive,
        })
    if not scored:
        raise ValueError("Not enough history to run the backtest")
    return pd.concat(scored).sort_index(), pd.DataFrame(history).set_index("date")


CALIBRATION_BINS = [0.0, 0.05, 0.15, 0.30, 0.50, 1.0]


def _brier(p, y) -> float:
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def evaluate(backtest: pd.DataFrame, episodes: list[dict] = CRISIS_EPISODES) -> dict:
    """
    Out-of-sample performance of the real-time backtest, judged against the
    labels as known at the end of the sample.
    """
    as_of = backtest.index.get_level_values("date").max()
    labels = early_warning_labels(backtest.index, as_of, episodes=episodes)
    df = backtest.assign(label=labels).dropna(subset=["label"])
    y = df["label"].astype(int)

    result = {
        "horizon_months": HORIZON_MONTHS,
        "lead_window_months": LEAD_WINDOW_MONTHS,
        "evaluated_from": str(df.index.get_level_values("date").min().date()) if len(df) else None,
        "evaluated_to": str(df.index.get_level_values("date").max().date()) if len(df) else None,
        "observations": int(len(df)),
        "positives": int(y.sum()),
    }

    # Composite score as a warning signal
    def auc(scores, target):
        return float(roc_auc_score(target, scores)) if target.nunique() == 2 else None

    flagged = df["risk_score"] > TIERS["high"]
    tp = int((flagged & (y == 1)).sum())
    fp = int((flagged & (y == 0)).sum())
    pos, neg = int((y == 1).sum()), int((y == 0).sum())
    result["score"] = {
        "auc": auc(df["risk_score"], y),
        "high_tier_hit_rate": tp / pos if pos else None,
        "high_tier_false_alarm_rate": fp / neg if neg else None,
        "high_tier_precision": tp / (tp + fp) if tp + fp else None,
    }

    # Crisis probability, where the model existed in real time
    p = df.dropna(subset=["crisis_probability"])
    yp = p["label"].astype(int)
    prob = {"available_from": None, "observations": int(len(p)), "positives": int(yp.sum())}
    if len(p):
        all_prob = backtest.dropna(subset=["crisis_probability"])
        prob["available_from"] = str(all_prob.index.get_level_values("date").min().date())
        base_rate = float(yp.mean())
        brier = _brier(p["crisis_probability"], yp)
        brier_base = _brier(np.full(len(yp), base_rate), yp)
        prob.update({
            "auc": auc(p["crisis_probability"], yp),
            "brier": brier,
            "brier_base_rate": brier_base,
            "brier_skill": 1 - brier / brier_base if brier_base > 0 else None,
            "base_rate": base_rate,
        })
        bins = pd.cut(p["crisis_probability"], CALIBRATION_BINS, include_lowest=True)
        prob["calibration"] = [
            {
                "from": float(interval.left if interval.left > 0 else 0.0),
                "to": float(interval.right),
                "mean_predicted": float(g["crisis_probability"].mean()),
                "observed": float(g["label"].mean()),
                "count": int(len(g)),
            }
            for interval, g in p.groupby(bins, observed=True)
        ]
    result["probability"] = prob

    # How early each episode was flagged
    eps = []
    for ep in episodes:
        onset = pd.Timestamp(ep["onset"])
        c = ep["country"]
        if c not in backtest.index.get_level_values("country"):
            continue
        series = backtest.xs(c, level="country")
        before = series[(series.index < onset) & (series.index >= onset - pd.DateOffset(months=LEAD_WINDOW_MONTHS))]
        if before.empty:
            continue

        def first_above(threshold):
            hit = before[before["risk_score"] > threshold]
            return hit.index.min() if len(hit) else None

        first_high, first_mod = first_above(TIERS["high"]), first_above(TIERS["moderate"])
        window = before[before.index >= onset - pd.DateOffset(months=HORIZON_MONTHS)]
        probs = window["crisis_probability"].dropna()
        eps.append({
            **ep,
            "first_high": str(first_high.date()) if first_high is not None else None,
            "lead_months_high": _month(onset) - _month(first_high) if first_high is not None else None,
            "first_moderate": str(first_mod.date()) if first_mod is not None else None,
            "lead_months_moderate": _month(onset) - _month(first_mod) if first_mod is not None else None,
            "max_probability_12m": float(probs.max()) if len(probs) else None,
        })
    result["episodes"] = eps
    return result


def in_sample_fit(features: pd.DataFrame, model: FittedModel) -> dict:
    """AUC and Brier of the live model on its own training rows, for contrast."""
    if not model.has_probability:
        return {}
    labels = early_warning_labels(features.index, model.as_of)
    train = features[labels.notna()]
    y = labels.dropna().astype(int)
    p = score(train, model)["crisis_probability"]
    return {"auc": float(roc_auc_score(y, p)), "brier": _brier(p, y), "observations": int(len(y))}
