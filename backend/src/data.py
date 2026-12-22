"""
Data loading from FRED.

Everything the model needs is assembled into a monthly `Panel`:

- 10-year government bond spread over Germany, in percentage points
- general government gross debt as % of GDP, lagged to when it was published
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
# Finland) never had a sovereign crisis in the sample; they give the crisis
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

# IMF World Economic Outlook general government gross debt (% of GDP), annual,
# via FRED. FRED's IDs for this release use a mix of two- and three-letter
# country codes, so the newer countries list both spellings and the first one
# that downloads is used (the build log says which).
DEBT_GDP_SERIES = {
    "Greece":      ["GGGDTAGRC188N"],
    "Italy":       ["GGGDTAITA188N"],
    "Spain":       ["GGGDTAESA188N"],
    "Portugal":    ["GGGDTAPRT188N"],
    "Ireland":     ["GGGDTAIRL188N"],
    "France":      ["GGGDTAFRA188N"],
    "Belgium":     ["GGGDTABEA188N", "GGGDTABEL188N"],
    "Austria":     ["GGGDTAATA188N", "GGGDTAAUT188N"],
    "Netherlands": ["GGGDTANLA188N", "GGGDTANLD188N"],
    "Finland":     ["GGGDTAFIA188N", "GGGDTAFIN188N"],
}

# The WEO figure for year Y is first published in the April WEO of year Y+1.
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
    """Cached FRED fetch; returns a copy so callers can't mutate the cache."""
    return _fetch_series_cached(series_id, start).copy()


def _fetch_first(series_ids: list[str], start: str) -> tuple[str, pd.Series]:
    errors = []
    for sid in series_ids:
        try:
            return sid, fetch_series(sid, start)
        except Exception as e:
            errors.append(f"{sid}: {e}")
    raise RuntimeError("; ".join(errors))


def find_debt_series(country: str) -> list[str]:
    """
    Search FRED for an annual general government gross debt series in % of GDP
    for `country`. Used only when the listed IDs fail; the build log prints
    what it found so the ID can be added to DEBT_GDP_SERIES.
    """
    try:
        hits = _fred().search(f"{country} government debt percent of GDP", limit=40)
        # Discovery: Eurostat-style consolidated debt series and date ranges
        for q in (f"general government consolidated gross debt {country}", f"Maastricht debt {country}"):
            try:
                extra = _fred().search(q, limit=15)
            except Exception:
                extra = None
            if extra is not None and len(extra):
                for sid, row in extra.head(6).iterrows():
                    print(f"  FRED search extra, {country}: {sid} | {row['title']} | {row['units']} | "
                          f"{row['frequency_short']} | {str(row['observation_start'])[:7]}-{str(row['observation_end'])[:7]}")
        if hits is not None and len(hits):
            for sid, row in hits.head(2).iterrows():
                print(f"  range {sid}: {str(row['observation_start'])[:7]}-{str(row['observation_end'])[:7]}")
    except Exception as e:
        print(f"FRED search for {country} debt/GDP failed: {e}")
        return []
    if hits is None or len(hits) == 0:
        print(f"  FRED search, {country}: no results")
        return []
    for sid, row in hits.head(8).iterrows():
        print(f"  FRED search hit, {country}: {sid} | {row['title']} | {row['units']} | {row['frequency_short']}")
    title = hits["title"].str.lower()
    units = hits["units"].str.lower()
    ok = (
        title.str.contains("gross debt")
        & title.str.contains(country.lower())
        & units.str.contains("percent of gdp")
        & hits["frequency_short"].eq("A")
    )
    found = hits[ok].copy()
    # Prefer the IMF WEO family the other countries use, then the longest history
    found["imf"] = found.index.str.startswith("GGGDT")
    found = found.sort_values(["imf", "observation_start"], ascending=[False, True])
    for sid, row in found.head(5).iterrows():
        print(f"  FRED search, {country}: {sid} | {row['title']} | {row['units']} | "
              f"{str(row['observation_start'])[:4]}-{str(row['observation_end'])[:4]}")
    return list(found.index)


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


def get_debt_gdp(start: str = START) -> pd.DataFrame:
    """Annual debt/GDP per country, dated 1 January of the reference year."""
    # Start earlier so the value published in early `start` is available
    early = str(pd.Timestamp(start).year - 2) + "-01-01"
    data = {}
    for country, ids in DEBT_GDP_SERIES.items():
        try:
            sid, series = _fetch_first(ids, early)
        except Exception as e:
            print(f"{country} debt/GDP: listed IDs failed ({e}); searching FRED")
            found = [f for f in find_debt_series(country) if f not in ids]
            try:
                sid, series = _fetch_first(found, early) if found else (None, None)
            except Exception as e2:
                sid, series = None, None
                print(f"  search results failed too: {e2}")
            if series is None:
                print(f"Warning: dropping {country}, no debt/GDP series found")
                continue
            print(f"{country} debt/GDP: using FRED series {sid} found by search; add it to DEBT_GDP_SERIES")
        data[country] = series
    df = pd.DataFrame(data)
    df.index.name = "date"
    return df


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
    """Download everything from FRED and assemble the monthly panel."""
    return build_panel(get_bond_yields(start), get_debt_gdp(start))
