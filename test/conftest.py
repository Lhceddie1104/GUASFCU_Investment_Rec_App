"""Shared test data. Every test uses the fictional sample month, so none needs a private file."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from app.gl_config import EXAMPLE_CONFIG, load_gl_config  # noqa: E402
from app.reportfolio import read_report  # noqa: E402
from app.wisdom import read_gl_export  # noqa: E402

SAMPLE_PDF = ROOT / "sample_data" / "sample_report.pdf"
SAMPLE_EXPORTS = sorted((ROOT / "sample_data" / "gl_exports").glob("*.xlsx"))


@pytest.fixture
def report():
    return read_report(SAMPLE_PDF)


@pytest.fixture
def config():
    return load_gl_config(EXAMPLE_CONFIG)


@pytest.fixture
def gl_accounts():
    return [read_gl_export(path) for path in SAMPLE_EXPORTS]


@pytest.fixture
def private_config(tmp_path, config):
    """A copy of the account map that can be changed, as the real one can."""
    del config["example"]
    path = tmp_path / "gl_accounts.json"
    path.write_text(json.dumps(config))
    return path
