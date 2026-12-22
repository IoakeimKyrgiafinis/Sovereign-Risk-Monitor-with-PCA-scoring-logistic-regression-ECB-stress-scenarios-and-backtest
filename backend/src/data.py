"""
Data loading from FRED (bond yields) and Eurostat (government debt).

Everything the model needs is assembled into a monthly `Panel`:

- 10-year government bond spread over Germany, in percentage points
- general government gross debt as % of GDP (Eurostat), lagged to when it
  was published
- spread volatility and spread momentum, both derived from the spread

The yields are the OECD long-term interest rate series, which are monthly
averages published with a lag of a few weeks, so the panel moves once a month
even though the site is rebuilt every day.
"""
import os
import time
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

START = "2005-01-01"

# FRED allows ~120 requests a minute per key. Retry rate-limit and other
# transient errors with exponential backoff before giving up.
FETCH_RETRIES = 5
FETCH_BACKOFF_SECONDS = 5

# Monitored countries. The four core countries (Netherlands, Belgium, Austria,
# Finland) never had a sovereign crisis in the sample, and they give the crisis
# model negative examples beyond France.
COUNTRIES = [
    "Greece", "Italy", "Spain", "Portugal", "Ireland",
    "France", "Belgium", "Austria", "Netherlands", "Finland",
]
BENCHMARK = "Germany"

# OECD long-term (10Y) government bond yields, monthly, via FRED
YIELD_SERIES = {
    "Greece":      "IRLTLT01GRM156N",
    "Italy":       "IRLTLT01ITM156N",
    "Spain":       "IRLTLT01ESM156N",
    "Portugal":    "IRLTLT01PTM156N",
    "Ireland":     "IRLTLT01IEM156N",
    "France":      "IRLTLT01FRM156N",
    "Belgium":     "IRLTLT01BEM156N",
    "Austria":     "IRLTLT01ATM156N",
    "Netherlands": "IRLTLT01NLM156N",
    "Finland":     "IRLTLT01FIM156N",
    "Germany":     "IRLTLT01DEM156N",
}

# Fallback only: IMF World Economic Outlook general government gross debt
# (% of GDP), annual, via FRED. FRED carries it for these six countries.
DEBT_GDP_SERIES = {
    "Greece":   ["GGGDTAGRC188N"],
    "Italy":    ["GGGDTAITA188N"],
    "Spain":    ["GGGDTAESA188N"],
    "Portugal": ["GGGDTAPRT188N"],
    "Ireland":  ["GGGDTAIRL188N"],
    "France":   ["GGGDTAFRA188N"],
}

# Debt for year Y is first published in April of Y+1 (Eurostat's spring
# excessive deficit procedure notification, and the IMF April WEO follows it).
# FRED dates annual values at 1 January of Y, so shifting by 15 months makes
# each value visible only from April of the following year.
DEBT_PUBLICATION_LAG_MONTHS = 15

VOL_WINDOW = 12      # months of spread changes in the volatility window
MOMENTUM_MONTHS = 6  # months over which momentum is measured


@dataclass
class Panel:
    """Monthly data, one column per country, month-start index."""
    spread: pd.DataFrame        # pp over Germany
    debt: pd.DataFrame          # % of GDP, as published at each month
    volatility: pd.DataFrame    # annualised std of monthly spread changes, pp
    momentum: pd.DataFrame      # spread change over 6 months, pp

    @property
    def countries(self) -> list[str]:
        return list(self.spread.columns)


# ── FRED access ──────────────────────────────────────────────

def _fred():
    from fredapi import Fred  # imported lazily so tests never need a key
    return Fred(api_key=os.getenv("FRED_API_KEY"))


def _is_rate_limit(err: Exception) -> bool:
    msg = str(err).lower()
    return "too many requests" in msg or "rate limit" in msg or "429" in msg


@lru_cache(maxsize=None)
def _fetch_series_cached(series_id: str, start: str) -> pd.Series:
    """Download one FRED series once per process, retrying on failures."""
    fred = _fred()
    last_err = None
    for attempt in range(FETCH_RETRIES):
        try:
            return fred.get_series(series_id, observation_start=start)
        except Exception as e:  # fredapi raises plain ValueError/HTTPError
            last_err = e
            # A missing series won't appear on retry
            if "does not exist" in str(e).lower() or "bad request" in str(e).lower():
                break
            if attempt == FETCH_RETRIES - 1:
                break
            wait = FETCH_BACKOFF_SECONDS * (2 ** attempt)
            kind = "rate limited" if _is_rate_limit(e) else "error"
            print(f"FRED {kind} on {series_id} (attempt {attempt + 1}/{FETCH_RETRIES}), retrying in {wait}s: {e}")
            time.sleep(wait)
    raise last_err


def fetch_series(series_id: str, start: str = START) -> pd.Series:
    """Cached FRED fetch, returning a copy so callers can't mutate the cache."""
    return _fetch_series_cached(series_id, start).copy()


def _fetch_first(series_ids: list[str], start: str) -> tuple[str, pd.Series]:
    errors = []
    for sid in series_ids:
        try:
            return sid, fetch_series(sid, start)
        except Exception as e:
            errors.append(f"{sid}: {e}")
    raise RuntimeError("; ".join(errors))



# ── Raw downloads ────────────────────────────────────────────

def get_bond_yields(start: str = START) -> pd.DataFrame:
    """10Y yields for every monitored country plus Germany, monthly."""
    data = {}
    for country, series_id in YIELD_SERIES.items():
        try:
            data[country] = fetch_series(series_id, start)
        except Exception as e:
            if country == BENCHMARK:
                raise RuntimeError(
                    f"Could not fetch the German 10Y yield ({series_id}) from FRED: {e}"
                ) from e
            print(f"Warning: dropping {country}, yield series {series_id} failed: {e}")
    df = pd.DataFrame(data)
    df.index.name = "date"
    return df.resample("MS").last()


EUROSTAT_URL = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/gov_10dd_edpt1"
)
# Eurostat uses EL for Greece
EUROSTAT_GEO = {
    "Greece": "EL", "Italy": "IT", "Spain": "ES", "Portugal": "PT", "Ireland": "IE",
    "France": "FR", "Belgium": "BE", "Austria": "AT", "Netherlands": "NL", "Finland": "FI",
}


def parse_jsonstat(doc: dict, dim: str = "geo") -> pd.DataFrame:
    """
    Turn a Eurostat JSON-stat 2.0 response into a DataFrame with one column per
    `dim` category and one row per year (dated 1 January). Other dimensions
    must have a single category, which the query's filters ensure.
    """
    ids, sizes = doc["id"], doc["size"]
    cats = {d: doc["dimension"][d]["category"]["index"] for d in ids}
    # category index can be a dict {code: position} or a list of codes
    cats = {d: (c if isinstance(c, dict) else {code: i for i, code in enumerate(c)}) for d, c in cats.items()}
    for d, size in zip(ids, sizes):
        if d not in (dim, "time") and size != 1:
            raise ValueError(f"Eurostat response has {size} categories for {d}, expected 1")
    strides = [1] * len(ids)
    for k in range(len(ids) - 2, -1, -1):
        strides[k] = strides[k + 1] * sizes[k + 1]
    values = doc["value"]
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    pos = {d: k for k, d in enumerate(ids)}
    out = {}
    for code, ci in cats[dim].items():
        series = {}
        for year, ti in cats["time"].items():
            flat = ci * strides[pos[dim]] + ti * strides[pos["time"]]
            v = values.get(str(flat))
            if v is not None:
                series[pd.Timestamp(f"{year[:4]}-01-01")] = float(v)
        out[code] = pd.Series(series, dtype=float)
    return pd.DataFrame(out).sort_index()


def get_debt_gdp_eurostat(countries: list[str] = COUNTRIES, timeout: int = 60) -> pd.DataFrame:
    """General government consolidated gross debt, % of GDP (Maastricht), annual."""
    import json
    import urllib.parse
    import urllib.request

    params = [("format", "JSON"), ("lang", "EN"), ("freq", "A"), ("unit", "PC_GDP"),
              ("sector", "S13"), ("na_item", "GD")]
    params += [("geo", EUROSTAT_GEO[c]) for c in countries if c in EUROSTAT_GEO]
    url = EUROSTAT_URL + "?" + urllib.parse.urlencode(params)
    last_err = None
    for attempt in range(FETCH_RETRIES):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                doc = json.load(resp)
            break
        except Exception as e:
            last_err = e
            if attempt == FETCH_RETRIES - 1:
                raise RuntimeError(f"Eurostat debt download failed: {e}") from e
            wait = FETCH_BACKOFF_SECONDS * (2 ** attempt)
            print(f"Eurostat error (attempt {attempt + 1}/{FETCH_RETRIES}), retrying in {wait}s: {e}")
            time.sleep(wait)
    by_code = parse_jsonstat(doc)
    names = {v: k for k, v in EUROSTAT_GEO.items()}
    df = by_code.rename(columns=names)
    df.index.name = "date"
    return df[[c for c in countries if c in df.columns]]


def get_debt_gdp_imf(countries: list[str], start: str = START) -> pd.DataFrame:
    """Fallback: IMF WEO debt/GDP via FRED, for the countries FRED carries."""
    early = str(pd.Timestamp(start).year - 2) + "-01-01"
    data = {}
    for country in countries:
        ids = DEBT_GDP_SERIES.get(country)
        if not ids:
            continue
        try:
            sid, data[country] = _fetch_first(ids, early)
        except Exception as e:
            print(f"IMF debt/GDP for {country} failed too: {e}")
    df = pd.DataFrame(data)
    df.index.name = "date"
    return df


def get_debt_gdp(start: str = START) -> pd.DataFrame:
    """
    Annual debt/GDP per country, dated 1 January of the reference year.
    Eurostat for every country, and countries it is missing fall back to the IMF
    series on FRED. Countries with neither are dropped with a warning.
    """
    try:
        debt = get_debt_gdp_eurostat()
        debt = debt.loc[:, debt.notna().sum() >= 5]
        print(f"Debt/GDP from Eurostat for: {', '.join(debt.columns)}")
    except Exception as e:
        print(f"Warning: {e}, falling back to IMF data on FRED")
        debt = pd.DataFrame()
    missing = [c for c in COUNTRIES if c not in debt.columns]
    if missing:
        imf = get_debt_gdp_imf(missing, start)
        if not imf.empty:
            print(f"Debt/GDP from the IMF (FRED) for: {', '.join(imf.columns)}")
            debt = pd.concat([debt, imf], axis=1)
    for c in COUNTRIES:
        if c not in debt.columns:
            print(f"Warning: dropping {c}, no debt/GDP data from Eurostat or FRED")
    return debt


# ── Transformations (pure functions, tested without FRED) ────

def spreads_from_yields(yields: pd.DataFrame) -> pd.DataFrame:
    if BENCHMARK not in yields.columns:
        raise ValueError("German yield data missing, so no spread can be computed")
    spreads = yields.subtract(yields[BENCHMARK], axis=0).drop(columns=[BENCHMARK])
    return spreads[[c for c in COUNTRIES if c in spreads.columns]]


def debt_as_published(annual_debt: pd.DataFrame, index: pd.DatetimeIndex) -> pd.DataFrame:
    """
    Monthly debt/GDP as a reader would have seen it: each annual value becomes
    visible DEBT_PUBLICATION_LAG_MONTHS after the start of its reference year
    and is carried forward until the next one appears.

    This uses the latest vintage of each figure. Revisions (Greece's 2009
    deficit and debt were revised sharply in 2010) are not reproduced.
    """
    shifted = annual_debt.copy()
    shifted.index = shifted.index + pd.DateOffset(months=DEBT_PUBLICATION_LAG_MONTHS)
    combined = shifted.reindex(shifted.index.union(index)).sort_index().ffill()
    return combined.reindex(index)


def spread_volatility(spread: pd.DataFrame, window: int = VOL_WINDOW) -> pd.DataFrame:
    """
    Annualised standard deviation of month-on-month spread changes over the
    last `window` months, in pp. Needs at least window-2 changes.
    """
    changes = spread.diff()
    return changes.rolling(window=window, min_periods=window - 2).std() * np.sqrt(12)


def spread_momentum(spread: pd.DataFrame, months: int = MOMENTUM_MONTHS) -> pd.DataFrame:
    """Spread change over the last `months` months, in pp. Positive = widening."""
    return spread.diff(periods=months)


def build_panel(yields: pd.DataFrame, annual_debt: pd.DataFrame) -> Panel:
    spread = spreads_from_yields(yields)
    debt = debt_as_published(annual_debt, spread.index)
    countries = [c for c in spread.columns if c in debt.columns]
    spread = spread[countries]
    return Panel(
        spread=spread,
        debt=debt[countries],
        volatility=spread_volatility(spread),
        momentum=spread_momentum(spread),
    )


def load_panel(start: str = START) -> Panel:
    """Download yields (FRED) and debt (Eurostat) and assemble the monthly panel."""
    return build_panel(get_bond_yields(start), get_debt_gdp(start))
