"""Settings and maintenance page."""

from shutil import copy2

import streamlit as st

from invoice_manager.db import get_database
from invoice_manager.db.models import utc_now
from invoice_manager.ui.components import configure_page


def main() -> None:
    """Render local paths and database backup controls."""

    settings = configure_page("Cài đặt", page_icon="⚙️")
    get_database(settings)
    st.title("Cài đặt")

    st.text_input("Database", value=str(settings.database_path), disabled=True)
    st.text_input("Thư mục backup", value=str(settings.backup_dir), disabled=True)
    st.text_input("Log", value=str(settings.log_file), disabled=True)

    if st.button("Tạo backup database"):
        if not settings.database_path.exists():
            st.warning("Chưa có file database để backup.")
            return
        timestamp = utc_now().strftime("%Y%m%d_%H%M%S")
        backup_path = settings.backup_dir / f"invoices_{timestamp}.db"
        settings.backup_dir.mkdir(parents=True, exist_ok=True)
        copy2(settings.database_path, backup_path)
        st.success(f"Đã tạo backup: {backup_path}")


if __name__ == "__main__":
    main()
