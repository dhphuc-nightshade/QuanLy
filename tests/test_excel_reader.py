"""Synthetic end-to-end tests for workbook selection, mapping, and row extraction."""

from __future__ import annotations

import warnings
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl.utils.datetime import MAC_EPOCH

from invoice_manager.importers import (
    AmbiguousWorksheetError,
    DuplicateHeaderError,
    HeaderNotFoundError,
    InvoiceType,
    UnsupportedWorkbookError,
    parse_workbook,
)
from invoice_manager.importers.normalizer import CANONICAL_FIELDS
from tests.fixtures.workbook_factory import (
    NORMAL_HEADERS,
    POS_HEADERS,
    build_workbook,
    normal_row,
    pos_row,
    replace_declared_dimension,
)


def test_normal_and_pos_workbooks_share_one_canonical_schema() -> None:
    normal = parse_workbook(
        build_workbook(headers=NORMAL_HEADERS, rows=[normal_row()], header_row=6),
        file_name="normal.xlsx",
    )
    pos = parse_workbook(
        build_workbook(
            headers=POS_HEADERS,
            title="DANH SÁCH HÓA ĐƠN MÁY TÍNH TIỀN",
            rows=[pos_row()],
            header_row=5,
        ),
        file_name="pos.xlsx",
    )

    assert normal.invoice_type is InvoiceType.NORMAL
    assert normal.header_row == 6
    assert pos.invoice_type is InvoiceType.POS
    assert pos.header_row == 5
    assert tuple(normal.rows[0].normalized_data) == CANONICAL_FIELDS
    assert tuple(pos.rows[0].normalized_data) == CANONICAL_FIELDS
    assert normal.rows[0].normalized_data["seller_address"] is None
    assert pos.rows[0].normalized_data["buyer_address"] is None
    assert "seller_address" not in normal.rows[0].present_fields
    assert "seller_address" in pos.rows[0].present_fields
    assert normal.rows[0].normalized_data["invoice_number"] == "000123"
    assert normal.rows[0].normalized_data["buyer_tax_id"] == "0000123456"
    assert normal.rows[0].normalized_data["issued_at"] == datetime(2026, 8, 28)
    assert normal.rows[0].normalized_data["subtotal"] == Decimal("1234567.25")
    assert pos.rows[0].normalized_data["discount_amount"] == Decimal("12.5")


def test_pos_header_at_row_six_matches_authoritative_export_pattern() -> None:
    preview = parse_workbook(
        build_workbook(
            headers=POS_HEADERS,
            title="DANH SÁCH HÓA ĐƠN MÁY TÍNH TIỀN",
            rows=[pos_row()],
            header_row=6,
        )
    )

    assert preview.header_row == 6
    assert preview.rows[0].source_row_number == 7


def test_reader_accepts_path_bytes_and_file_like_without_closing_stream(tmp_path: Path) -> None:
    payload = build_workbook(headers=NORMAL_HEADERS, rows=[normal_row()])
    path = tmp_path / "synthetic.xlsx"
    path.write_bytes(payload)
    stream = BytesIO(payload)
    stream.seek(7)

    assert parse_workbook(path).total_rows == 1
    assert parse_workbook(payload, file_name="bytes.xlsx").total_rows == 1
    assert parse_workbook(stream, file_name="stream.xlsx").total_rows == 1
    assert not stream.closed
    assert stream.tell() == 7


def test_reader_selects_valid_sheet_after_cover_sheet() -> None:
    preview = parse_workbook(
        build_workbook(headers=NORMAL_HEADERS, rows=[normal_row()], cover_sheet=True)
    )

    assert preview.sheet_name == "Dữ liệu"
    assert preview.total_rows == 1


def test_reader_rejects_ambiguous_multiple_invoice_sheets() -> None:
    payload = build_workbook(
        headers=NORMAL_HEADERS,
        rows=[normal_row()],
        second_valid_sheet=True,
    )

    with pytest.raises(AmbiguousWorksheetError, match="nhiều sheet"):
        parse_workbook(payload)


def test_reader_recalculates_broken_a1_dimension_metadata() -> None:
    payload = replace_declared_dimension(
        build_workbook(headers=NORMAL_HEADERS, rows=[normal_row()])
    )

    preview = parse_workbook(payload)

    assert preview.header_row == 6
    assert preview.normalized_headers == NORMAL_HEADERS
    assert preview.total_rows == 1


def test_styled_and_whitespace_only_rows_are_removed() -> None:
    whitespace_row = {header: " \u00a0\n " for header in NORMAL_HEADERS}
    preview = parse_workbook(
        build_workbook(
            headers=NORMAL_HEADERS,
            rows=[normal_row(), whitespace_row],
            styled_blank_rows=5,
        )
    )

    assert preview.total_rows == 1
    assert preview.rows[0].source_row_number == 7


def test_unknown_columns_are_audited_and_unknown_only_rows_are_validated() -> None:
    headers = (*NORMAL_HEADERS, "Ghi chú nguồn mới")
    valid = normal_row(**{"Ghi chú nguồn mới": "Giá trị giả"})
    unknown_only = {"Ghi chú nguồn mới": "Chỉ có cột mới"}
    preview = parse_workbook(build_workbook(headers=headers, rows=[valid, unknown_only]))

    assert preview.unknown_headers == ("Ghi chú nguồn mới",)
    assert preview.total_rows == 2
    assert preview.rows[0].unknown_data == {"Ghi chú nguồn mới": "Giá trị giả"}
    assert not preview.rows[1].validation.is_valid
    assert preview.rows[1].source_row_number == 8
    assert "missing_invoice_number" in {issue.code for issue in preview.rows[1].validation.errors}


def test_duplicate_headers_that_map_to_same_field_are_rejected() -> None:
    headers = (*NORMAL_HEADERS, "  Số   hóa đơn ")
    row = [*normal_row().values(), "000999"]

    with pytest.raises(DuplicateHeaderError, match="cùng ánh xạ"):
        parse_workbook(build_workbook(headers=headers, rows=[row]))


def test_numeric_identifier_mask_restores_leading_zeroes() -> None:
    row = normal_row(**{"Số hóa đơn": 123.0, "MST người mua/MST người nhận hàng": 456.0})
    preview = parse_workbook(
        build_workbook(
            headers=NORMAL_HEADERS,
            rows=[row],
            number_formats={
                "Số hóa đơn": "000000",
                "MST người mua/MST người nhận hàng": "0000000000",
            },
        )
    )

    assert preview.rows[0].normalized_data["invoice_number"] == "000123"
    assert preview.rows[0].normalized_data["buyer_tax_id"] == "0000000456"


def test_invalid_date_and_amount_reject_only_the_bad_row() -> None:
    valid = normal_row()
    invalid = normal_row(
        **{
            "STT": 2,
            "Số hóa đơn": "000124",
            "Ngày lập": "31/02/2026",
            "Tổng tiền thanh toán": "sai định dạng",
        }
    )
    preview = parse_workbook(build_workbook(headers=NORMAL_HEADERS, rows=[valid, invalid]))

    assert preview.total_rows == 2
    assert preview.valid_rows == 1
    assert preview.rejected_rows == 1
    assert {issue.code for issue in preview.rows[1].validation.errors} == {
        "invalid_date",
        "invalid_amount",
    }


def test_missing_invoice_number_row_and_total_only_footer_are_retained_as_rejected() -> None:
    missing_number = normal_row(**{"STT": 2, "Số hóa đơn": None})
    total_only_footer = {"Tổng tiền thanh toán": 9_999_999}
    preview = parse_workbook(
        build_workbook(
            headers=NORMAL_HEADERS,
            rows=[normal_row(), missing_number, total_only_footer],
        )
    )

    assert preview.total_rows == 3
    assert preview.valid_rows == 1
    assert preview.rejected_rows == 2
    assert [row.source_row_number for row in preview.rows] == [7, 8, 9]
    assert all(
        "missing_invoice_number" in {issue.code for issue in row.validation.errors}
        for row in preview.rows[1:]
    )


def test_reader_uses_workbook_1904_epoch_for_numeric_date_serial() -> None:
    row = normal_row(**{"Ngày lập": 1})
    preview = parse_workbook(build_workbook(headers=NORMAL_HEADERS, rows=[row], epoch=MAC_EPOCH))

    assert preview.workbook_epoch == MAC_EPOCH
    assert preview.rows[0].normalized_data["issued_at"] == datetime(1904, 1, 2)


def test_empty_supported_template_is_a_successful_zero_row_preview() -> None:
    preview = parse_workbook(
        build_workbook(headers=POS_HEADERS, title="DANH SÁCH HÓA ĐƠN MÁY TÍNH TIỀN")
    )

    assert preview.invoice_type is InvoiceType.POS
    assert preview.total_rows == 0
    assert "Workbook không có dòng dữ liệu hóa đơn." in preview.warnings


def test_missing_header_and_invalid_xlsx_have_domain_errors() -> None:
    payload = build_workbook(headers=("A", "B"), rows=[[1, 2]])

    with pytest.raises(HeaderNotFoundError):
        parse_workbook(payload)
    with pytest.raises(UnsupportedWorkbookError, match="không phải workbook"):
        parse_workbook(b"not an xlsx archive")


@pytest.mark.parametrize(
    ("file_name", "invoice_type", "expected_rows"),
    [
        ("DANH SÁCH HÓA ĐƠN_01.xlsx", InvoiceType.NORMAL, 41),
        ("DANH SÁCH HÓA ĐƠN_02.xlsx", InvoiceType.POS, 20),
    ],
)
def test_authoritative_original_samples_parse_read_only_when_present(
    file_name: str,
    invoice_type: InvoiceType,
    expected_rows: int,
) -> None:
    path = Path(__file__).resolve().parents[1] / file_name
    if not path.exists():
        pytest.skip("Authoritative private workbook is not present")

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        preview = parse_workbook(path)

    assert preview.invoice_type is invoice_type
    assert preview.header_row == 6
    assert preview.total_rows == expected_rows
    assert preview.valid_rows == expected_rows
