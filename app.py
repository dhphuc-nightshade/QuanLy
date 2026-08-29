"""Streamlit entry point; opens the dashboard by default."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

PROJECT_ROOT = Path(__file__).resolve().parent
DASHBOARD_PAGE = PROJECT_ROOT / "pages" / "4_Dashboard.py"


def _load_dashboard_page() -> ModuleType:
    spec = importlib.util.spec_from_file_location("invoice_manager_dashboard_page", DASHBOARD_PAGE)
    if spec is None or spec.loader is None:
        msg = f"Không thể mở trang dashboard tại {DASHBOARD_PAGE}."
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    """Render the dashboard as the default application screen."""

    _load_dashboard_page().main()


if __name__ == "__main__":
    main()
