"""Domain exceptions raised while inspecting and normalizing invoice workbooks."""


class InvoiceImportError(Exception):
    """Base class for errors that can be presented safely at an import boundary."""


class UnsupportedWorkbookError(InvoiceImportError):
    """Raised when an uploaded workbook cannot be interpreted safely."""


class HeaderNotFoundError(UnsupportedWorkbookError):
    """Raised when no worksheet contains the required invoice headers."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(
            message or "Không thể đọc file: không tìm thấy dòng tiêu đề hóa đơn phù hợp."
        )


class AmbiguousWorksheetError(UnsupportedWorkbookError):
    """Raised when more than one worksheet could be the invoice source."""


class DuplicateHeaderError(UnsupportedWorkbookError):
    """Raised when two source columns map to the same canonical field."""


class ValueNormalizationError(InvoiceImportError):
    """Raised when one source value cannot be normalized without guessing."""


class ValidationError(InvoiceImportError):
    """Raised when callers explicitly require a valid normalized row."""
