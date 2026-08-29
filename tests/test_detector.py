"""Header and invoice-format detection tests required by Phase 2."""

import unicodedata

import pytest

from invoice_manager.importers.detector import detect_header_row, detect_invoice_type
from invoice_manager.importers.exceptions import HeaderNotFoundError
from invoice_manager.importers.models import InvoiceType


@pytest.mark.parametrize("header_row", [5, 6, 9])
def test_header_detection_is_not_tied_to_a_fixed_row(header_row: int) -> None:
    rows = [[None] * 5 for _ in range(header_row - 1)]
    rows.append(["STT", "Số hóa đơn", "Ngày lập", "Tổng tiền thanh toán", "Cột mới"])

    assert detect_header_row(rows) == header_row


def test_header_detection_normalizes_newlines_spaces_and_unicode() -> None:
    rows = [
        ["tiêu đề"],
        ["  STT\n", "Số   hóa\nđơn", "Ngày\u00a0lập", "Tổng tiền   thanh toán"],
    ]

    assert detect_header_row(rows) == 2


def test_header_detection_requires_all_four_markers() -> None:
    with pytest.raises(HeaderNotFoundError, match="không tìm thấy dòng tiêu đề"):
        detect_header_row([["STT", "Số hóa đơn", "Ngày lập"]])


def test_format_detection_supports_normal_and_pos_titles() -> None:
    assert detect_invoice_type([["DANH SÁCH HÓA ĐƠN"]]) is InvoiceType.NORMAL
    assert detect_invoice_type([["danh sách hóa đơn máy tính tiền"]]) is InvoiceType.POS


def test_format_detection_handles_decomposed_unicode() -> None:
    title = unicodedata.normalize("NFD", "DANH SÁCH HÓA ĐƠN MÁY TÍNH TIỀN")

    assert detect_invoice_type([[title]]) is InvoiceType.POS
