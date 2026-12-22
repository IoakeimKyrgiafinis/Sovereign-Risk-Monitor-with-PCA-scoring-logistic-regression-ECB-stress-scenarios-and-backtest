import json

from export_static import export


def test_every_file_is_written_as_valid_json(payloads, tmp_path):
    export(payloads, tmp_path)
    names = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.json")}
    assert {"scores.json", "historical-spreads.json", "backtest.json", "metrics.json",
            "scenarios.json", "meta.json", "stress/adverse.json"} <= names
    for p in tmp_path.rglob("*.json"):
        json.loads(p.read_text())  # NaN would raise during export


def test_meta_carries_the_scoring_rules_used_by_the_browser(payloads):
    s = payloads["meta"]["scoring"]
    assert set(s["bounds"]) == set(s["weights"]) == set(s["features"])
    assert abs(s["market_weight_share"] - 0.75) < 1e-6
    kit = payloads["meta"]["stress"]["countries"]["Greece"]
    assert kit["beta"] > 0 and len(kit["recent_changes"]) == 12


def test_scores_cover_the_core_countries(payloads):
    countries = {r["country"] for r in payloads["scores"]["data"]}
    assert {"Netherlands", "Belgium", "Austria", "Finland"} <= countries
    assert all(r["crisis_probability"] is None or 0 <= r["crisis_probability"] <= 100
               for r in payloads["scores"]["data"])


def test_backtest_has_no_probability_before_the_first_crisis(payloads):
    greece = payloads["backtest"]["data"]["Greece"]
    early = [r for r in greece if r["date"] < "2010-04-01"]
    assert early and all(r["crisis_probability"] is None for r in early)


def test_backtest_leaves_probability_blank_inside_a_crisis(payloads):
    greece = {r["date"]: r for r in payloads["backtest"]["data"]["Greece"]}
    assert greece["2011-06-01"]["crisis_probability"] is None
    assert greece["2014-06-01"]["crisis_probability"] is not None
