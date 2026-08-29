"""Minimal smoke coverage for the Streamlit multipage skeleton."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STREAMLIT_SCRIPTS = (
    "app.py",
    "pages/1_Import.py",
    "pages/2_Invoices.py",
    "pages/3_Suppliers.py",
    "pages/4_Dashboard.py",
    "pages/5_Import_History.py",
    "pages/6_Settings.py",
)


@pytest.mark.parametrize("relative_script", STREAMLIT_SCRIPTS)
def test_streamlit_script_starts_without_exception(relative_script: str) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / relative_script), default_timeout=10).run()

    assert len(app.exception) == 0
