import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.synthetic import synthetic_panel  # noqa: E402
from src.model import build_features  # noqa: E402


@pytest.fixture(scope="session")
def panel():
    return synthetic_panel()


@pytest.fixture(scope="session")
def features(panel):
    return build_features(panel)


@pytest.fixture(scope="session")
def payloads(panel):
    from src.pipeline import build_all
    return build_all(panel)
