"""Shared components used by the Streamlit page skeleton."""

from __future__ import annotations

import streamlit as st

from invoice_manager import APP_NAME, __version__
from invoice_manager.config import Settings, load_settings
from invoice_manager.db import get_database
from invoice_manager.logging_config import configure_logging


def configure_page(page_title: str, *, page_icon: str = "🧾") -> Settings:
    """Apply shared page settings and initialize local runtime services."""
    browser_title = APP_NAME if page_title == APP_NAME else f"{page_title} · {APP_NAME}"
    st.set_page_config(
        page_title=browser_title,
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    settings = load_settings()
    logger = configure_logging(settings)
    get_database(settings)
    logger.debug("Rendering Streamlit page: %s", page_title)

    st.sidebar.markdown(f"### {APP_NAME}")
    st.sidebar.caption(f"Phiên bản {__version__}")
    return settings


def render_placeholder(title: str, description: str, *, phase: str) -> None:
    """Render a consistent placeholder for a feature planned in a later phase."""
    st.title(title)
    st.write(description)
    st.info(f"Trang đã sẵn sàng trong bộ khung. Chức năng nghiệp vụ sẽ có ở {phase}.")
