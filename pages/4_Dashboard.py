"""Dashboard page."""

from __future__ import annotations

import calendar
import re
from datetime import date
from decimal import Decimal

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import select

from invoice_manager.db import get_database
from invoice_manager.db.models import Invoice
from invoice_manager.ui.components import configure_page
from invoice_manager.ui.formatting import format_money

LEGAL_NAME_PREFIXES = (
    r"CHI\s+NHÁNH\s+(?:CÔNG\s+TY|DOANH\s+NGHIỆP)\s+",
    r"CÔNG\s+TY\s+TNHH\s+MỘT\s+THÀNH\s+VIÊN\s+",
    r"CÔNG\s+TY\s+TNHH\s+HAI\s+THÀNH\s+VIÊN\s+",
    r"CÔNG\s+TY\s+TRÁCH\s+NHIỆM\s+HỮU\s+HẠN\s+",
    r"CÔNG\s+TY\s+TNHH\s+",
    r"CÔNG\s+TY\s+CỔ\s+PHẦN\s+",
    r"CÔNG\s+TY\s+CP\s+",
    r"DOANH\s+NGHIỆP\s+TƯ\s+NHÂN\s+",
    r"HỘ\s+KINH\s+DOANH\s+",
)
GENERIC_BUSINESS_PHRASES = (
    r"CỔ\s+PHẦN",
    r"TNHH\s+MỘT\s+THÀNH\s+VIÊN",
    r"TNHH",
    r"THƯƠNG\s+MẠI\s*[-\u2013]?\s*DỊCH\s+VỤ",
    r"DỊCH\s+VỤ\s*[-\u2013]?\s*THƯƠNG\s+MẠI",
    r"THƯƠNG\s+MẠI\s+VÀ\s+DỊCH\s+VỤ",
    r"SẢN\s+XUẤT\s+THƯƠNG\s+MẠI",
    r"THƯƠNG\s+MẠI",
    r"DỊCH\s+VỤ",
    r"PHÂN\s+PHỐI",
    r"THỰC\s+PHẨM",
    r"XUẤT\s+NHẬP\s+KHẨU",
    r"ĐẦU\s+TƯ",
    r"PHÁT\s+TRIỂN",
    r"SẢN\s+XUẤT",
)


def _date_value(value: object) -> date | None:
    if value is None:
        return None
    return value.date() if hasattr(value, "date") else value


def _display_supplier_name(name: object) -> str:
    original = str(name or "").strip()
    if not original:
        return "(Chưa có tên)"
    text = original
    for pattern in LEGAL_NAME_PREFIXES:
        text = re.sub(f"^{pattern}", "", text, flags=re.IGNORECASE).strip()
    changed = True
    while changed:
        before = text
        for pattern in GENERIC_BUSINESS_PHRASES:
            text = re.sub(f"^{pattern}\\s*", "", text, flags=re.IGNORECASE).strip()
        changed = text != before
    text = re.sub(r"^\s*[-\u2013,&]+\s*", "", text).strip()
    text = re.sub(r"\s{2,}", " ", text)
    return text or original


def _month_options(today: date) -> list[str]:
    return [f"{today.year}-{month:02d}" for month in range(1, 13)]


def _quarter_options(today: date) -> list[str]:
    return [f"{today.year}-Q{quarter}" for quarter in range(1, 5)]


def _month_range(month_value: str, today: date) -> tuple[date, date]:
    year, month = (int(part) for part in month_value.split("-", maxsplit=1))
    start_date = date(year, month, 1)
    end_date = date(year, month, calendar.monthrange(year, month)[1])
    return start_date, min(end_date, today)


def _quarter_range(quarter_value: str, today: date) -> tuple[date, date]:
    year_text, quarter_text = quarter_value.split("-Q", maxsplit=1)
    year = int(year_text)
    quarter = int(quarter_text)
    start_month = (quarter - 1) * 3 + 1
    end_month = start_month + 2
    start_date = date(year, start_month, 1)
    end_date = date(year, end_month, calendar.monthrange(year, end_month)[1])
    return start_date, min(end_date, today)


def _money_bar_chart(data: pd.DataFrame, *, x_field: str, y_field: str) -> alt.Chart:
    return (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X(f"{x_field}:N", title=x_field),
            y=alt.Y(f"{y_field}:Q", title=y_field),
            tooltip=[
                alt.Tooltip(f"{x_field}:N", title=x_field),
                alt.Tooltip(f"{y_field} hiển thị:N", title=y_field),
                alt.Tooltip("Số hóa đơn:Q", title="Số hóa đơn"),
            ],
        )
        .properties(height=280)
    )


def _supplier_bar_chart(data: pd.DataFrame) -> alt.Chart:
    return (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X("Tổng thanh toán số:Q", title="Tổng thanh toán"),
            y=alt.Y(
                "Tên hiển thị:N",
                title="Nhà cung cấp",
                sort=alt.SortField(field="Xếp hạng", order="ascending"),
            ),
            tooltip=[
                alt.Tooltip("Tên hiển thị:N", title="Nhà cung cấp"),
                alt.Tooltip("Tên người bán:N", title="Tên đầy đủ"),
                alt.Tooltip("MST:N", title="MST"),
                alt.Tooltip("Tổng thanh toán hiển thị:N", title="Tổng thanh toán"),
                alt.Tooltip("Số hóa đơn:Q", title="Số hóa đơn"),
                alt.Tooltip("Tỷ trọng:N", title="Tỷ trọng"),
            ],
        )
        .properties(height=max(360, len(data) * 28))
    )


def _table_height(row_count: int) -> int:
    header_height = 38
    row_height = 39
    border_height = 4
    return header_height + row_count * row_height + border_height


@st.dialog("Nhập file hóa đơn")
def _render_import_dialog(session_factory) -> None:  # type: ignore[no-untyped-def]
    from invoice_manager.importers import parse_workbook
    from invoice_manager.services.import_service import (
        DuplicateFileImportError,
        ImportOptions,
        import_workbook,
    )

    uploaded_files = st.file_uploader(
        "Chọn file Excel gốc từ kênh thuế",
        type=["xlsx"],
        accept_multiple_files=True,
        key="dashboard_import_files",
    )
    force = st.checkbox("Import lại file đã từng nhập đúng y nguyên", key="dashboard_import_force")

    if not uploaded_files:
        st.info("Chọn file `.xlsx` để xem trước và nhập dữ liệu.")
        return

    for index, uploaded_file in enumerate(uploaded_files, start=1):
        payload = uploaded_file.getvalue()
        with st.expander(uploaded_file.name, expanded=index == 1):
            try:
                preview = parse_workbook(payload, file_name=uploaded_file.name)
            except Exception as exc:
                st.error(f"Không đọc được file: {exc}")
                continue

            columns = st.columns(4)
            columns[0].metric("Loại", preview.invoice_type.value)
            columns[1].metric("Sheet", preview.sheet_name)
            columns[2].metric("Hợp lệ", preview.valid_rows)
            columns[3].metric("Bị loại", preview.rejected_rows)

            if st.button("Nhập file", key=f"dashboard-import-{index}-{uploaded_file.name}"):
                try:
                    result = import_workbook(
                        payload,
                        session_factory=session_factory,
                        file_name=uploaded_file.name,
                        options=ImportOptions(force_reimport_same_file=force),
                    )
                except DuplicateFileImportError as exc:
                    st.warning(str(exc))
                    continue

                st.session_state["dashboard_import_message"] = (
                    "Import xong: "
                    f"{result.inserted_rows} thêm mới, "
                    f"{result.updated_rows} cập nhật, "
                    f"{result.unchanged_rows} không đổi, "
                    f"{result.rejected_rows} bị loại."
                )
                st.rerun()


def main() -> None:
    """Render operational and statistical dashboard."""

    settings = configure_page("Tổng quan", page_icon="📊")
    database = get_database(settings)

    title_column, import_column = st.columns([3, 1])
    with title_column:
        st.title("Tổng quan")
    with import_column:
        st.write("")
        st.write("")
        if st.button("Nhập file", type="primary", use_container_width=True):
            _render_import_dialog(database.session_factory)

    if import_message := st.session_state.pop("dashboard_import_message", None):
        st.success(import_message)

    with database.session_factory() as session:
        invoices = list(session.scalars(select(Invoice)))

    today = date.today()
    default_year_start = date(today.year, 1, 1)
    mode_column, picker_column = st.columns([1.05, 1.15])
    with mode_column:
        filter_mode = st.segmented_control(
            "Kiểu lọc ngày lập hóa đơn",
            options=["Theo tháng", "Theo quý", "Tùy chọn"],
            default="Theo tháng",
        )
    with picker_column:
        if filter_mode == "Theo quý":
            current_quarter = (today.month - 1) // 3 + 1
            quarter_value = st.selectbox(
                "Chọn quý",
                options=_quarter_options(today),
                index=current_quarter - 1,
            )
            start_date, end_date = _quarter_range(quarter_value, today)
        elif filter_mode == "Tùy chọn":
            period = st.date_input(
                "Khoảng ngày lập hóa đơn",
                value=(default_year_start, today),
                max_value=today,
            )
            if isinstance(period, tuple) and len(period) == 2:
                start_date, end_date = period
            else:
                start_date, end_date = default_year_start, today
        else:
            month_value = st.selectbox(
                "Chọn tháng",
                options=_month_options(today),
                index=today.month - 1,
            )
            start_date, end_date = _month_range(month_value, today)
        st.caption(f"Đang xem từ {start_date:%d/%m/%Y} đến {end_date:%d/%m/%Y}")

    filtered = [
        invoice
        for invoice in invoices
        if invoice.issued_at is not None
        and start_date <= _date_value(invoice.issued_at) <= end_date
    ]
    missing_date_count = sum(invoice.issued_at is None for invoice in invoices)
    total_amount = sum((invoice.total_amount or Decimal(0)) for invoice in filtered)
    tax_amount = sum((invoice.tax_amount or Decimal(0)) for invoice in filtered)
    active_suppliers_count = len(
        {
            invoice.seller_tax_id or invoice.seller_name
            for invoice in filtered
            if invoice.seller_tax_id or invoice.seller_name
        }
    )

    columns = st.columns(4)
    columns[0].metric("Hóa đơn trong kỳ", len(filtered))
    columns[1].metric("Tổng thanh toán", format_money(total_amount))
    columns[2].metric("Tiền thuế", format_money(tax_amount))
    columns[3].metric("Nhà cung cấp có mua", active_suppliers_count)

    if missing_date_count:
        st.warning(
            f"Có {missing_date_count} hóa đơn chưa có ngày lập nên không nằm trong bộ lọc kỳ."
        )

    if filter_mode != "Theo tháng":
        st.subheader("Xu hướng theo tháng")
        month_rows = [
            {
                "Tháng": invoice.issued_at.strftime("%Y-%m"),
                "Tổng thanh toán": float(invoice.total_amount or 0),
                "Số hóa đơn": 1,
            }
            for invoice in filtered
            if invoice.issued_at is not None
        ]
        monthly = pd.DataFrame(month_rows)
        if monthly.empty:
            st.info("Chưa có dữ liệu trong kỳ đã chọn.")
        else:
            monthly = (
                monthly.groupby("Tháng", as_index=False)
                .agg({"Tổng thanh toán": "sum", "Số hóa đơn": "sum"})
                .sort_values("Tháng")
            )
            monthly["Tổng thanh toán hiển thị"] = monthly["Tổng thanh toán"].map(format_money)
            monthly_table = monthly.copy()
            monthly_table["Tổng thanh toán"] = monthly_table["Tổng thanh toán hiển thị"]
            monthly_table = monthly_table.drop(columns=["Tổng thanh toán hiển thị"])
            chart_column, table_column = st.columns(2)
            with chart_column:
                st.altair_chart(
                    _money_bar_chart(monthly, x_field="Tháng", y_field="Tổng thanh toán"),
                    use_container_width=True,
                )
            with table_column:
                st.dataframe(monthly_table, use_container_width=True, hide_index=True)

    st.subheader("Nhà cung cấp và số tiền đã mua")
    supplier_rows = [
        {
            "MST": invoice.seller_tax_id,
            "Tên người bán": invoice.seller_name or "(Chưa có tên)",
            "Tổng thanh toán": invoice.total_amount or Decimal(0),
            "Số hóa đơn": 1,
        }
        for invoice in filtered
    ]
    suppliers_df = pd.DataFrame(supplier_rows)
    if suppliers_df.empty:
        st.info("Chưa có dữ liệu nhà cung cấp trong kỳ đã chọn.")
    else:
        suppliers_summary = (
            suppliers_df.groupby(["MST", "Tên người bán"], dropna=False, as_index=False)
            .agg({"Tổng thanh toán": "sum", "Số hóa đơn": "sum"})
            .sort_values("Tổng thanh toán", ascending=False)
            .reset_index(drop=True)
        )
        suppliers_summary["Xếp hạng"] = suppliers_summary.index + 1
        total_for_share = Decimal(total_amount or 0)
        suppliers_summary["Tổng thanh toán hiển thị"] = suppliers_summary["Tổng thanh toán"].map(
            format_money
        )
        suppliers_summary["Tổng thanh toán số"] = suppliers_summary["Tổng thanh toán"].map(float)
        suppliers_summary["Tỷ trọng"] = suppliers_summary["Tổng thanh toán"].map(
            lambda value: f"{Decimal(value) / total_for_share:.1%}" if total_for_share else "0.0%"
        )
        suppliers_summary["Tên hiển thị"] = suppliers_summary["Tên người bán"].map(
            _display_supplier_name
        )
        chart_column, table_column = st.columns([1.15, 1])
        with chart_column:
            st.altair_chart(
                _supplier_bar_chart(suppliers_summary),
                use_container_width=True,
            )
        with table_column:
            suppliers_table = suppliers_summary.copy()
            suppliers_table["Tổng thanh toán"] = suppliers_table["Tổng thanh toán hiển thị"]
            suppliers_table = suppliers_table.drop(
                columns=["MST", "Xếp hạng", "Tổng thanh toán hiển thị", "Tổng thanh toán số"]
            )
            st.data_editor(
                suppliers_table,
                use_container_width=True,
                hide_index=True,
                height=_table_height(len(suppliers_table)),
                disabled=True,
                column_config={
                    "Tên người bán": st.column_config.TextColumn(width="large"),
                    "Tổng thanh toán": st.column_config.TextColumn(width="medium"),
                    "Số hóa đơn": st.column_config.NumberColumn(width="small"),
                    "Tỷ trọng": st.column_config.TextColumn(width="small"),
                    "Tên hiển thị": None,
                },
            )

    st.caption(f"Database local: {settings.database_path}")


if __name__ == "__main__":
    main()
