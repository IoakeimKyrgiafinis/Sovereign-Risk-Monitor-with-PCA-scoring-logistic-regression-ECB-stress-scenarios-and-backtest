import numpy as np
import pandas as pd

from src.data import debt_as_published, spread_momentum, spread_volatility, spreads_from_yields


def test_spreads_are_measured_against_germany():
    idx = pd.date_range("2020-01-01", periods=3, freq="MS")
    yields = pd.DataFrame({"Germany": [1.0, 1.0, 1.0], "Italy": [2.5, 3.0, 2.0]}, index=idx)
    spreads = spreads_from_yields(yields)
    assert list(spreads.columns) == ["Italy"]
    assert spreads["Italy"].tolist() == [1.5, 2.0, 1.0]


def test_debt_for_a_year_is_only_visible_from_april_of_the_next_year():
    annual = pd.DataFrame({"Greece": [110.0, 127.0]}, index=pd.to_datetime(["2008-01-01", "2009-01-01"]))
    idx = pd.date_range("2009-01-01", "2010-06-01", freq="MS")
    seen = debt_as_published(annual, idx)["Greece"]
    # The 2008 figure appears in April 2009, the 2009 figure in April 2010
    assert np.isnan(seen["2009-03-01"])
    assert seen["2009-04-01"] == 110.0
    assert seen["2010-03-01"] == 110.0
    assert seen["2010-04-01"] == 127.0


def test_volatility_and_momentum_use_spread_changes():
    idx = pd.date_range("2020-01-01", periods=14, freq="MS")
    steady = pd.DataFrame({"X": np.linspace(1, 2.3, 14)}, index=idx)  # constant 0.1 rise a month
    assert spread_volatility(steady)["X"].iloc[-1] < 1e-9   # a smooth trend is not turbulence
    assert abs(spread_momentum(steady)["X"].iloc[-1] - 0.6) < 1e-9


def test_eurostat_jsonstat_is_parsed_by_country_and_year():
    from src.data import parse_jsonstat
    # Shape of a gov_10dd_edpt1 response filtered to one unit/sector/item
    doc = {
        "id": ["freq", "unit", "sector", "na_item", "geo", "time"],
        "size": [1, 1, 1, 1, 2, 3],
        "dimension": {
            "freq": {"category": {"index": {"A": 0}}},
            "unit": {"category": {"index": {"PC_GDP": 0}}},
            "sector": {"category": {"index": {"S13": 0}}},
            "na_item": {"category": {"index": {"GD": 0}}},
            "geo": {"category": {"index": {"BE": 0, "EL": 1}}},
            "time": {"category": {"index": {"2021": 0, "2022": 1, "2023": 2}}},
        },
        # flat index = geo * 3 + time; EL 2021 missing
        "value": {"0": 108.4, "1": 104.3, "2": 105.2, "4": 177.0, "5": 163.9},
    }
    df = parse_jsonstat(doc)
    assert list(df.columns) == ["BE", "EL"]
    assert df.loc["2022-01-01", "BE"] == 104.3
    assert df.loc["2023-01-01", "EL"] == 163.9
    assert np.isnan(df.loc["2021-01-01", "EL"])


def test_eurostat_parser_rejects_unfiltered_dimensions():
    import pytest
    from src.data import parse_jsonstat
    doc = {
        "id": ["unit", "geo", "time"], "size": [2, 1, 1],
        "dimension": {d: {"category": {"index": {"x": 0, "y": 1} if d == "unit" else {"a": 0}}}
                      for d in ["unit", "geo", "time"]},
        "value": {"0": 1.0},
    }
    with pytest.raises(ValueError):
        parse_jsonstat(doc)
