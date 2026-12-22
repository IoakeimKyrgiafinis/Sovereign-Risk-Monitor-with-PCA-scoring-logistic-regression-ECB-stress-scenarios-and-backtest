import numpy as np
import pandas as pd

from src.model import early_warning_labels

EPISODES = [{"country": "A", "onset": "2010-07-01", "end": "2011-06-01", "event": "test"}]


def labels(as_of):
    idx = pd.MultiIndex.from_product(
        [pd.date_range("2008-01-01", "2012-12-01", freq="MS"), ["A", "B"]], names=["date", "country"]
    )
    return early_warning_labels(idx, as_of, horizon=12, episodes=EPISODES)


def test_the_twelve_months_before_an_onset_are_positive():
    y = labels("2012-12-01")
    a = y.xs("A", level="country")
    assert a["2009-06-01"] == 0
    assert (a["2009-07-01":"2010-06-01"] == 1).all()


def test_months_inside_a_crisis_are_left_out():
    a = labels("2012-12-01").xs("A", level="country")
    assert a["2010-07-01":"2011-06-01"].isna().all()
    assert a["2011-07-01"] == 0


def test_country_without_a_crisis_is_negative_once_its_window_has_passed():
    b = labels("2012-12-01").xs("B", level="country")
    assert (b[:"2011-12-01"] == 0).all()
    assert b["2012-01-01":].isna().all()   # next 12 months not yet observed


def test_an_onset_is_unknown_before_it_happens():
    # In April 2010 nobody knew a crisis would start in July 2010
    a = labels("2010-04-01").xs("A", level="country")
    assert a["2009-07-01":"2010-04-01"].isna().all()
    assert a["2009-04-01"] == 0
    assert a["2010-05-01":].isna().all()


def test_a_running_crisis_counts_as_ongoing():
    a = labels("2010-12-01").xs("A", level="country")
    assert a["2010-07-01":"2010-12-01"].isna().all()
    assert (a["2009-07-01":"2010-06-01"] == 1).all()
