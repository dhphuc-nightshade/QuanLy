"""Invoice search page."""

import pandas as pd
import streamlit as st
from sqlalchemy import select

from invoice_manager.db import get_database
from invoice_manager.db.models import Invoice
from invoice_manager.ui.components import configure_page
from invoice_manager.ui.formatting import format_money


def _review_reason(invoice: Invoice) -> str:
    reasons: list[str] = []
    if not invoice.needs_review:
        return ""
    if not invoice.seller_tax_id:
        reasons.append("Thiếu MST người bán")
    if not invoice.form_symbol:
        reasons.append("Thiếu ký hiệu mẫu số")
    if not invoice.invoice_symbol:
        reasons.append("Thiếu ký hiệu hóa đơn")
    if not invoice.invoice_number:
        reasons.append("Thiếu số hóa đơn")
    if not any((invoice.buyer_tax_id, invoice.buyer_name, invoice.buyer_citizen_id)):
        reasons.append("Thiếu thông tin người mua")
    if invoice.total_amount == 0:
        reasons.append("Tổng thanh toán bằng 0")
    return "; ".join(reasons) or "Được đánh dấu từ lần import trước"


def main() -> None:
    """Render invoice filters and a compact result table."""

    settings = configure_page("Hóa đơn", page_icon="🧾")
    database = get_database(settings)
    st.title("Hóa đơn")

    keyword = st.text_input("Tìm theo số hóa đơn, MST hoặc tên người bán")
    needs_review = st.checkbox("Chỉ hiện hóa đơn cần kiểm tra")

    with database.session_factory() as session:
        statement = select(Invoice).order_by(
            Invoice.issued_at.desc().nullslast(),
            Invoice.id.desc(),
        )
        invoices = list(session.scalars(statement))

    if keyword:
        text = keyword.casefold()
        invoices = [
            invoice
            for invoice in invoices
            if text
            in " ".join(
                value or ""
                for value in (
                    invoice.invoice_number,
                    invoice.seller_tax_id,
                    invoice.seller_name,
                    invoice.invoice_symbol,
                )
            ).casefold()
        ]
    if needs_review:
        invoices = [invoice for invoice in invoices if invoice.needs_review]

    st.caption(f"{len(invoices)} hóa đơn")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Ngày lập": invoice.issued_at,
                    "Số hóa đơn": invoice.invoice_number,
                    "Ký hiệu": invoice.invoice_symbol,
                    "MST người bán": invoice.seller_tax_id,
                    "Tên người bán": invoice.seller_name,
                    "Tổng thanh toán": format_money(
                        invoice.total_amount, currency=invoice.currency
                    ),
                    "Tiền tệ": invoice.currency,
                    "Trạng thái": invoice.invoice_status,
                    "Cần kiểm tra": invoice.needs_review,
                    "Lý do cần kiểm tra": _review_reason(invoice),
                }
                for invoice in invoices
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )


if __name__ == "__main__":
    main()
