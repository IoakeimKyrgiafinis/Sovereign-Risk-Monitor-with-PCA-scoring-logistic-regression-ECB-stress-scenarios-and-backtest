import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression

# Crisis periods based on historical Eurozone events
CRISIS_PERIODS = {
    "Greece":   [("2010-01-01", "2013-12-31"), ("2015-01-01", "2015-12-31")],
    "Italy":    [("2011-06-01", "2012-12-31")],
    "Spain":    [("2011-06-01", "2012-12-31")],
    "Portugal": [("2010-01-01", "2014-12-31")],
    "France":   [],
    "Ireland":  [("2010-01-01", "2013-12-31")],
}

# Normalization bounds (values are clipped, then scaled to 0-100).
# Volatility and momentum bounds sit between the 90th and 95th percentile of
# their 2005-2026 history across the six countries (vol p90 1.75, p95 2.95;
# 6m momentum p90 0.72, p95 1.70). Negative momentum (tightening) scores 0.
THRESHOLDS = {
    "spread_vs_germany": {"low": 0.0,  "high": 4.0},
    "debt_gdp":          {"low": 40.0, "high": 180.0},
    "spread_volatility": {"low": 0.0,  "high": 2.0},
    "spread_momentum":   {"low": 0.0,  "high": 1.5},
}

# Order of the weights array returned by fit_pca_weights
FEATURES = ["spread_vs_germany", "debt_gdp", "spread_volatility", "spread_momentum"]
DEBT_WEIGHT = 0.25


def _normalize(series: pd.Series, low: float, high: float) -> pd.Series:
    clipped = series.clip(lower=low, upper=high)
    return ((clipped - low) / (high - low)) * 100


def _normalize_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    normalized = pd.DataFrame(index=df.index)
    for col, bounds in THRESHOLDS.items():
        if col in df.columns:
            normalized[col] = _normalize(df[col], bounds["low"], bounds["high"])
    return normalized


def build_crisis_labels(historical_spreads: pd.DataFrame) -> pd.DataFrame:
    labels = pd.DataFrame(0, index=historical_spreads.index,
                          columns=historical_spreads.columns)

    for country, periods in CRISIS_PERIODS.items():
        if country not in labels.columns:
            continue
        for start, end in periods:
            mask = (labels.index >= pd.Timestamp(start)) & \
                   (labels.index <= pd.Timestamp(end))
            labels.loc[mask, country] = 1

    return labels


def _monthly(df: pd.DataFrame) -> pd.DataFrame:
    return df.resample("MS").last()


def fit_pca_weights(
    historical_spreads: pd.DataFrame,
    historical_vol: pd.DataFrame,
    historical_mom: pd.DataFrame,
) -> np.ndarray:
    """
    Fit PCA on historical monthly spread, volatility and momentum across all
    countries. Debt is annual so it is excluded from PCA and gets a fixed
    25% weight; the first principal component's loadings split the other 75%.
    Returns weights in FEATURES order: [spread, debt, vol, momentum].
    """
    spreads_m = _monthly(historical_spreads)
    vol_m = _monthly(historical_vol)
    mom_m = _monthly(historical_mom)

    rows = []
    for country in spreads_m.columns:
        if country == "Germany" or country not in vol_m or country not in mom_m:
            continue
        combined = pd.concat(
            [spreads_m[country], vol_m[country], mom_m[country]], axis=1
        ).dropna()
        combined.columns = ["spread_vs_germany", "spread_volatility", "spread_momentum"]
        for col in combined.columns:
            b = THRESHOLDS[col]
            combined[col] = _normalize(combined[col], b["low"], b["high"])
        rows.append(combined)

    feature_matrix = pd.concat(rows).dropna().values

    scaled = StandardScaler().fit_transform(feature_matrix)
    pca = PCA(n_components=1).fit(scaled)

    loadings = np.abs(pca.components_[0])
    market_w = loadings / loadings.sum() * (1 - DEBT_WEIGHT)

    weights = np.array([market_w[0], DEBT_WEIGHT, market_w[1], market_w[2]])

    print(f"PCA (explains {pca.explained_variance_ratio_[0]:.1%}) weights → "
          f"spread: {weights[0]:.3f}, debt: {weights[1]:.3f}, "
          f"vol: {weights[2]:.3f}, momentum: {weights[3]:.3f}")

    return weights


def fit_logistic_model(
    historical_spreads: pd.DataFrame,
    historical_debt: pd.DataFrame,
    historical_vol: pd.DataFrame,
    historical_mom: pd.DataFrame,
) -> LogisticRegression:
    """
    Fit logistic regression to predict crisis probability.
    Uses monthly spread, volatility and momentum; forward-fills annual debt.
    """
    spreads_m = _monthly(historical_spreads)
    crisis_labels = build_crisis_labels(spreads_m)
    debt_monthly = historical_debt.resample("MS").ffill()
    vol_m = _monthly(historical_vol)
    mom_m = _monthly(historical_mom)

    frames = []
    for country in spreads_m.columns:
        if country == "Germany" or country not in debt_monthly:
            continue
        debt = debt_monthly[country].reindex(spreads_m.index, method="ffill")
        frame = pd.DataFrame({
            "spread": spreads_m[country],
            "debt":   debt,
            "vol":    vol_m[country] if country in vol_m else np.nan,
            "mom":    mom_m[country] if country in mom_m else np.nan,
            "label":  crisis_labels[country],
        })
        frame["country"] = country
        frames.append(frame)

    df = pd.concat(frames).dropna()

    print(f"Logistic training set: {len(df)} rows, "
          f"crisis rate: {df['label'].mean():.2%}")
    print("Crisis rows per country:")
    print(df.groupby("country")["label"].sum())

    X = df[["spread", "debt", "vol", "mom"]].values
    y = df["label"].values

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    model = LogisticRegression(class_weight="balanced", random_state=42,
                               max_iter=1000)
    model.fit(X_scaled, y)
    model.scaler_ = scaler

    c = model.coef_[0]
    print(f"Logistic coefficients → spread: {c[0]:.3f}, debt: {c[1]:.3f}, "
          f"vol: {c[2]:.3f}, momentum: {c[3]:.3f}")

    return model


def compute_risk_scores(
    snapshot: pd.DataFrame,
    pca_weights: np.ndarray = None,
    logistic_model: LogisticRegression = None,
) -> pd.DataFrame:
    """
    Compute sovereign risk scores (0-100) and crisis probability.
    Blends logistic regression output with normalized composite score
    to correct for model insensitivity at low spread levels.
    """
    df = snapshot.copy()
    normalized = _normalize_snapshot(df)

    cols = [c for c in FEATURES if c in normalized.columns]

    if pca_weights is not None and len(pca_weights) == len(cols):
        weights = pca_weights
    else:
        weights = np.ones(len(cols)) / len(cols)

    score_matrix = normalized[cols].values
    df["risk_score"] = (score_matrix * weights).sum(axis=1).round(2)

    df["risk_label"] = pd.cut(
        df["risk_score"],
        bins=[0, 30, 60, 100],
        labels=["Low", "Moderate", "High"],
        include_lowest=True,
    )

    if logistic_model is not None:
        features = df[FEATURES].values
        features_scaled = logistic_model.scaler_.transform(features)
        proba = logistic_model.predict_proba(features_scaled)[:, 1]

        # Blend logistic probability (40%) with composite score (60%)
        # corrects for model insensitivity at low spread levels
        blended = (proba * 0.4) + (df["risk_score"].values / 100 * 0.6)
        df["crisis_probability"] = (blended * 100).round(2)

    return df