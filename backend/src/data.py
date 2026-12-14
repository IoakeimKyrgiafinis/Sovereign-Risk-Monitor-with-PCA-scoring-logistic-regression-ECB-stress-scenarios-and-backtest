import os
import pandas as pd
from fredapi import Fred
from dotenv import load_dotenv
import numpy as np
import time
from functools import lru_cache
load_dotenv()

fred = Fred(api_key=os.getenv("FRED_API_KEY"))

# FRED allows ~120 requests a minute per key. Retry rate-limit and other
# transient errors with exponential backoff before giving up.
FETCH_RETRIES = 5
FETCH_BACKOFF_SECONDS = 5


def _is_rate_limit(err: Exception) -> bool:
    msg = str(err).lower()
    return "too many requests" in msg or "rate limit" in msg or "429" in msg


@lru_cache(maxsize=None)
def _fetch_series_cached(series_id: str, start: str) -> pd.Series:
    """Download one FRED series once per process, retrying on failures."""
    last_err = None
    for attempt in range(FETCH_RETRIES):
        try:
            return fred.get_series(series_id, observation_start=start)
        except Exception as e:  # fredapi raises plain ValueError/HTTPError
            last_err = e
            if attempt == FETCH_RETRIES - 1:
                break
            wait = FETCH_BACKOFF_SECONDS * (2 ** attempt)
            kind = "rate limited" if _is_rate_limit(e) else "error"
            print(f"FRED {kind} on {series_id} (attempt {attempt + 1}/{FETCH_RETRIES}), retrying in {wait}s: {e}")
            time.sleep(wait)
    raise last_err


def fetch_series(series_id: str, start: str) -> pd.Series:
    """Cached FRED fetch; returns a copy so callers can't mutate the cache."""
    return _fetch_series_cached(series_id, start).copy()

# Countries we cover
COUNTRIES = {
    "Greece": "GR",
    "Italy": "IT",
    "Spain": "ES",
    "Portugal": "PT",
    "France": "FR",
    "Germany": "DE",
    "Ireland": "IE",
}

# FRED series IDs for 10Y government bond spreads vs Germany
# These are real FRED series
SPREAD_SERIES = {
    "Greece":   "IRLTLT01GRM156N",
    "Italy":    "IRLTLT01ITM156N",
    "Spain":    "IRLTLT01ESM156N",
    "Portugal": "IRLTLT01PTM156N",
    "France":   "IRLTLT01FRM156N",
    "Germany":  "IRLTLT01DEM156N",
    "Ireland":  "IRLTLT01IEM156N",
}

# FRED series for debt/GDP ratio
DEBT_GDP_SERIES = {
    "Greece":   "GGGDTAGRC188N",
    "Italy":    "GGGDTAITA188N",
    "Spain":    "GGGDTAESA188N",
    "Portugal": "GGGDTAPRT188N",
    "France":   "GGGDTAFRA188N",
    "Germany":  "GGGDTADEA188N",
    "Ireland":  "GGGDTAIRL188N",
}


def get_bond_yields(start="2005-01-01") -> pd.DataFrame:
    """Fetch 10Y government bond yields for all countries from FRED."""
    data = {}
    for country, series_id in SPREAD_SERIES.items():
        try:
            data[country] = fetch_series(series_id, start)
        except Exception as e:
            if country == "Germany":
                # Germany is the benchmark: without it no spread can be computed.
                raise RuntimeError(
                    f"Could not fetch German 10Y yield ({series_id}) from FRED: {e}"
                ) from e
            print(f"Warning: could not fetch {country} yield data: {e}")
    
    df = pd.DataFrame(data)
    df.index.name = "date"
    return df


def get_spreads(start="2005-01-01") -> pd.DataFrame:
    """Compute spreads vs Germany (the risk-free benchmark)."""
    yields = get_bond_yields(start=start)
    if "Germany" not in yields.columns:
        raise ValueError("German yield data missing — cannot compute spreads")
    
    spreads = yields.subtract(yields["Germany"], axis=0)
    spreads = spreads.drop(columns=["Germany"])
    return spreads


def get_debt_gdp(start="2005-01-01") -> pd.DataFrame:
    """Fetch government debt as % of GDP from FRED."""
    data = {}
    for country, series_id in DEBT_GDP_SERIES.items():
        try:
            data[country] = fetch_series(series_id, start)
        except Exception as e:
            print(f"Warning: could not fetch {country} debt/GDP data: {e}")
    
    df = pd.DataFrame(data)
    df.index.name = "date"
    return df


def get_latest_snapshot() -> pd.DataFrame:
    """
    Get the most recent values for all indicators per country.
    Uses last valid value instead of strict latest to handle frequency mismatches.
    """
    spreads = get_spreads()
    debt_gdp = get_debt_gdp()

    # Use last valid observation for each country (handles frequency mismatch)
    latest_spread = spreads.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None).rename("spread_vs_germany")
    latest_debt = debt_gdp.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None).rename("debt_gdp")

    snapshot = pd.concat([latest_spread, latest_debt], axis=1)
    snapshot.index.name = "country"
    
    # Drop Germany from spreads result (it's 0 by definition, not a target country)
    snapshot = snapshot.drop(index="Germany", errors="ignore")
    
    print("Debug - spreads available:", spreads.columns.tolist())
    print("Debug - latest spreads:\n", latest_spread)
    print("Debug - latest debt:\n", latest_debt)
    
    return snapshot.dropna()

def get_historical_spreads(start="2005-01-01") -> pd.DataFrame:
    """
    Return full historical spread time series for all countries.
    Used for the crisis backtest visualization.
    """
    return get_spreads(start=start)

def _monthly_spreads(start="2005-01-01") -> pd.DataFrame:
    """Spreads on a regular month-start grid (FRED yields are monthly)."""
    return get_spreads(start=start).resample("MS").last()


def get_spread_volatility(window: int = 12) -> pd.DataFrame:
    """
    Rolling volatility of spread *changes* for each country.

    The FRED yields are monthly, so volatility is the standard deviation of
    month-on-month spread changes (in pp) over a 12-month window, annualized
    with sqrt(12). Changes rather than levels are used so that a smooth
    trend is not mistaken for turbulence; trend is captured separately by
    get_spread_momentum(). Requires at least 10 of the 12 changes.
    """
    changes = _monthly_spreads().diff()
    return changes.rolling(window=window, min_periods=window - 2).std() * np.sqrt(12)


def get_spread_momentum(months: int = 6) -> pd.DataFrame:
    """
    Change in the spread over the last `months` months, in pp.
    Positive values mean the spread has been widening (a warning sign).
    """
    return _monthly_spreads().diff(periods=months)


def _latest_valid(df: pd.DataFrame, name: str) -> pd.Series:
    latest = df.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None)
    latest.name = name
    return latest


def get_latest_volatility() -> pd.Series:
    """Most recent volatility reading per country."""
    return _latest_valid(get_spread_volatility(), "spread_volatility")


def get_latest_momentum() -> pd.Series:
    """Most recent 6-month spread change per country."""
    return _latest_valid(get_spread_momentum(), "spread_momentum")


def get_latest_snapshot() -> pd.DataFrame:
    """
    Get the most recent values for all indicators per country:
    spread, debt/GDP, spread volatility and spread momentum.
    """
    spreads = get_spreads()
    debt_gdp = get_debt_gdp()
    
    latest_spread = spreads.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None).rename("spread_vs_germany")
    latest_debt = debt_gdp.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None).rename("debt_gdp")
    latest_vol = get_latest_volatility()
    latest_mom = get_latest_momentum()

    snapshot = pd.concat([latest_spread, latest_debt, latest_vol, latest_mom], axis=1)
    snapshot.index.name = "country"
    snapshot = snapshot.drop(index="Germany", errors="ignore")

    return snapshot.dropna()