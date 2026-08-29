"""Workbook import page."""

import streamlit as st

from invoice_manager.db import get_database
from invoice_manager.ui.components import configure_page
from invoice_manager.ui.formatting import format_money


def main() -> None:
    """Render workbook preview and import controls."""

    settings = configure_page("Nhập dữ liệu", page_icon="📥")
    database = get_database(settings)

    st.title("Nhập dữ liệu")
    uploaded_files = st.file_uploader(
        "Chọn file Excel gốc từ kênh thuế",
        type=["xlsx"],
        accept_multiple_files=True,
    )
    force = st.checkbox("Import lại file đã từng nhập đúng y nguyên")

    if not uploaded_files:
        st.info("Bạn có thể chọn một hoặc nhiều file `.xlsx` xuất trực tiếp từ kênh thuế.")
        return

    import pandas as pd

    from invoice_manager.importers import parse_workbook
    from invoice_manager.services.import_service import (
        DuplicateFileImportError,
        ImportOptions,
        import_workbook,
    )

    for uploaded_file in uploaded_files:
        payload = uploaded_file.getvalue()
        with st.expander(uploaded_file.name, expanded=True):
            try:
                preview = parse_workbook(payload, file_name=uploaded_file.name)
            except Exception as exc:
                st.error(f"Không đọc được file: {exc}")
                continue

            columns = st.columns(5)
            columns[0].metric("Loại", preview.invoice_type.value)
            columns[1].metric("Sheet", preview.sheet_name)
            columns[2].metric("Dòng header", preview.header_row)
            columns[3].metric("Hợp lệ", preview.valid_rows)
            columns[4].metric("Bị loại", preview.rejected_rows)

            if preview.warnings:
                st.warning("\n".join(preview.warnings))

            rows = [
                {
                    "Dòng": row.source_row_number,
                    "Hợp lệ": row.validation.is_valid,
                    "Số hóa đơn": row.normalized_data.get("invoice_number"),
                    "Ngày lập": row.normalized_data.get("issued_at"),
                    "MST người bán": row.normalized_data.get("seller_tax_id"),
                    "Tên người bán": row.normalized_data.get("seller_name"),
                    "Tổng thanh toán": format_money(
                        row.normalized_data.get("total_amount"),
                        currency=row.normalized_data.get("currency"),
                    ),
                    "Lỗi/Cảnh báo": "; ".join(
                        issue.message
                        for issue in (*row.validation.errors, *row.validation.warnings)
                    ),
                }
                for row in preview.rows[:200]
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            if st.button("Nhập file này", key=f"import-{uploaded_file.file_id}"):
                try:
                    result = import_workbook(
                        payload,
                        session_factory=database.session_factory,
                        file_name=uploaded_file.name,
                        options=ImportOptions(force_reimport_same_file=force),
                    )
                except DuplicateFileImportError as exc:
                    st.warning(str(exc))
                    continue
                st.success(
                    "Import xong: "
                    f"{result.inserted_rows} thêm mới, "
                    f"{result.updated_rows} cập nhật, "
                    f"{result.unchanged_rows} không đổi, "
                    f"{result.rejected_rows} bị loại."
                )


if __name__ == "__main__":
    main()
