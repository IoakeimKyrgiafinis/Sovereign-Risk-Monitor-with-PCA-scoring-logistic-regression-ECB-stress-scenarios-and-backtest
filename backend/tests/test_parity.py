"""The committed fixture must match what the Python code produces today.
frontend/src/scoring.test.js checks the browser copy against the same file."""
import json
from pathlib import Path

import pytest

from scripts.make_scoring_fixture import OUT, build


def test_fixture_matches_python_scoring():
    committed = json.loads(Path(OUT).read_text())
    fresh = build()
    for c_old, c_new in zip(committed["cases"], fresh["cases"]):
        assert c_old["expected"]["risk_label"] == c_new["expected"]["risk_label"]
        assert c_old["expected"]["risk_score"] == pytest.approx(c_new["expected"]["risk_score"], abs=1e-9)
        for f, v in c_new["expected"]["shocked"].items():
            assert c_old["expected"]["shocked"][f] == pytest.approx(v, abs=1e-9)
