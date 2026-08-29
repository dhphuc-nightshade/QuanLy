"""Header-row and invoice-layout detection without fixed row assumptions."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from invoice_manager.importers.exceptions import HeaderNotFoundError
from invoice_manager.importers.models import InvoiceType
from invoice_manager.importers.normalizer import header_lookup_key, normalize_header

REQUIRED_HEADERS = frozenset(
    header_lookup_key(header)
    for header in ("STT", "Số hóa đơn", "Ngày lập", "Tổng tiền thanh toán")
)
POS_TITLE_MARKER = "máy tính tiền"


def is_header_row(row: Sequence[object]) -> bool:
    """Return whether a row contains every required normalized header."""

    cells = {header_lookup_key(value) for value in row if normalize_header(value)}
    return REQUIRED_HEADERS.issubset(cells)


def detect_header_row(
    rows: Iterable[Sequence[object]],
    *,
    first_row_number: int = 1,
    max_rows: int | None = None,
) -> int:
    """Return the one-based physical row number of the first valid header."""

    if first_row_number < 1:
        raise ValueError("first_row_number must be at least 1")
    if max_rows is not None and max_rows < 1:
        raise ValueError("max_rows must be at least 1")

    for offset, row in enumerate(rows):
        if max_rows is not None and offset >= max_rows:
            break
        if is_header_row(row):
            return first_row_number + offset
    raise HeaderNotFoundError()


def detect_invoice_type(rows_before_header: Iterable[Sequence[object]]) -> InvoiceType:
    """Detect POS from title content; all other recognized invoice tables are NORMAL."""

    for row in rows_before_header:
        for value in row:
            if POS_TITLE_MARKER in normalize_header(value).casefold():
                return InvoiceType.POS
    return InvoiceType.NORMAL
