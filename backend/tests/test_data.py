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
