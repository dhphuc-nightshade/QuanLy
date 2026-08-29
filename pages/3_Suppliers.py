"""Supplier management page."""

from decimal import Decimal

import pandas as pd
import streamlit as st
from sqlalchemy import select

from invoice_manager.db import get_database
from invoice_manager.db.models import Invoice, Supplier
from invoice_manager.ui.components import configure_page
from invoice_manager.ui.formatting import format_money


def main() -> None:
    """Render supplier list with purchase/import totals."""

    settings = configure_page("Nhà cung cấp", page_icon="🏢")
    database = get_database(settings)
    st.title("Nhà cung cấp")

    keyword = st.text_input("Tìm theo MST, tên hoặc tag")
    with database.session_factory() as session:
        suppliers = list(session.scalars(select(Supplier).order_by(Supplier.name, Supplier.id)))
        invoices = list(session.scalars(select(Invoice)))

    invoice_stats: dict[str, dict[str, object]] = {}
    for invoice in invoices:
        if not invoice.seller_tax_id:
            continue
        stats = invoice_stats.setdefault(
            invoice.seller_tax_id,
            {
                "invoice_count": 0,
                "total_amount": Decimal(0),
                "latest_invoice_date": None,
                "first_source": None,
                "last_source": None,
            },
        )
        stats["invoice_count"] = int(stats["invoice_count"]) + 1
        stats["total_amount"] = stats["total_amount"] + (invoice.total_amount or Decimal(0))
        latest_invoice_date = stats["latest_invoice_date"]
        if invoice.issued_at is not None and (
            latest_invoice_date is None or invoice.issued_at > latest_invoice_date
        ):
            stats["latest_invoice_date"] = invoice.issued_at
        if stats["first_source"] is None and invoice.source_first_seen:
            stats["first_source"] = invoice.source_first_seen
        if invoice.source_last_seen:
            stats["last_source"] = invoice.source_last_seen

    if keyword:
        text = keyword.casefold()
        suppliers = [
            supplier
            for supplier in suppliers
            if text
            in " ".join(
                value or ""
                for value in (supplier.tax_id, supplier.name, supplier.address, supplier.tags)
            ).casefold()
        ]

    st.caption(f"{len(suppliers)} nhà cung cấp")
    total_invoices = sum(
        int(invoice_stats.get(supplier.tax_id or "", {}).get("invoice_count", 0))
        for supplier in suppliers
    )
    total_amount = sum(
        invoice_stats.get(supplier.tax_id or "", {}).get("total_amount", Decimal(0))
        for supplier in suppliers
    )
    columns = st.columns(3)
    columns[0].metric("Nhà cung cấp", len(suppliers))
    columns[1].metric("Hóa đơn đã nhập", total_invoices)
    columns[2].metric("Tổng thanh toán", format_money(total_amount))

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "MST": supplier.tax_id,
                    "Tên": supplier.name,
                    "Hóa đơn đã nhập": invoice_stats.get(supplier.tax_id or "", {}).get(
                        "invoice_count",
                        0,
                    ),
                    "Tổng thanh toán": format_money(
                        invoice_stats.get(supplier.tax_id or "", {}).get(
                            "total_amount",
                            Decimal(0),
                        )
                    ),
                    "Ngày hóa đơn gần nhất": invoice_stats.get(supplier.tax_id or "", {}).get(
                        "latest_invoice_date"
                    ),
                    "Nguồn đầu": invoice_stats.get(supplier.tax_id or "", {}).get("first_source"),
                    "Nguồn cuối": invoice_stats.get(supplier.tax_id or "", {}).get("last_source"),
                    "Địa chỉ": supplier.address,
                    "Trạng thái": supplier.status.value,
                    "Ưu tiên": supplier.priority,
                    "Tags": supplier.tags,
                    "Ghi chú": supplier.notes,
                }
                for supplier in suppliers
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )


if __name__ == "__main__":
    main()
