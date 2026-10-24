import os
from pathlib import Path

import pytest

# Testlerde pencere ekranda açılmasın
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_path() -> Path:
    return FIXTURES / "humaneval_sample.py"
