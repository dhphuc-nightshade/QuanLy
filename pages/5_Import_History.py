"""Import history page."""

import json

import pandas as pd
import streamlit as st
from sqlalchemy import select

from invoice_manager.db import get_database
from invoice_manager.db.models import ImportBatch, ImportRow, ImportRowAction
from invoice_manager.db.repositories import ImportBatchRepository, ImportRowRepository
from invoice_manager.ui.components import configure_page
from invoice_manager.ui.formatting import format_money


def _safe_normalized_value(row: ImportRow, field: str) -> object:
    if not row.normalized_data_json:
        return None
    try:
        data = json.loads(row.normalized_data_json)
    except json.JSONDecodeError:
        return None
    return data.get(field) if isinstance(data, dict) else None


def main() -> None:
    """Render recent import batches and row-level audit details."""

    settings = configure_page("Lịch sử import", page_icon="🕘")
    database = get_database(settings)
    st.title("Lịch sử import")

    with database.session_factory() as session:
        batches = ImportBatchRepository(session).list_recent(limit=100)
        rejected_rows = list(
            session.execute(
                select(ImportRow, ImportBatch)
                .join(ImportBatch, ImportRow.batch_id == ImportBatch.id)
                .where(ImportRow.action == ImportRowAction.REJECTED)
                .order_by(ImportBatch.started_at.desc(), ImportRow.source_row_number)
                .limit(500)
            )
        )

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "ID": batch.id,
                    "File": batch.file_name,
                    "Loại": batch.invoice_type_detected.value
                    if batch.invoice_type_detected
                    else None,
                    "Trạng thái": batch.status.value,
                    "Tổng dòng": batch.total_rows,
                    "Thêm": batch.inserted_rows,
                    "Cập nhật": batch.updated_rows,
                    "Không đổi": batch.unchanged_rows,
                    "Bị loại": batch.rejected_rows,
                    "Bắt đầu": batch.started_at,
                    "Hoàn tất": batch.completed_at,
                    "Lỗi": batch.error_message,
                }
                for batch in batches
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Dòng bị loại")
    if not rejected_rows:
        st.success("Chưa có dòng bị loại.")
    else:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Batch": batch.id,
                        "File": batch.file_name,
                        "Dòng Excel": row.source_row_number,
                        "Số hóa đơn": _safe_normalized_value(row, "invoice_number"),
                        "MST người bán": _safe_normalized_value(row, "seller_tax_id"),
                        "Tên người bán": _safe_normalized_value(row, "seller_name"),
                        "Tổng thanh toán": format_money(
                            _safe_normalized_value(row, "total_amount"),
                            currency=_safe_normalized_value(row, "currency"),
                        ),
                        "Lý do": row.error_message,
                    }
                    for row, batch in rejected_rows
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    selected_id = st.number_input("Xem audit rows của batch ID", min_value=1, step=1)
    with database.session_factory() as session:
        rows = ImportRowRepository(session).list_for_batch(int(selected_id))
    if rows:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Dòng": row.source_row_number,
                        "Action": row.action.value,
                        "UID": row.invoice_uid,
                        "Lỗi/Cảnh báo": row.error_message,
                        "Thay đổi": row.changed_fields_json,
                    }
                    for row in rows
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    main()
