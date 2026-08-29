"""In-memory synthetic workbooks matching the two supported tax-channel layouts."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from openpyxl.utils.datetime import WINDOWS_EPOCH

NORMAL_HEADERS = (
    "STT",
    "Ký hiệu mẫu số",
    "Ký hiệu hóa đơn",
    "Số hóa đơn",
    "Ngày lập",
    "MST người bán/MST người xuất hàng",
    "Tên người bán/Tên người xuất hàng",
    "MST người mua/MST người nhận hàng",
    "Tên người mua/Tên người nhận hàng",
    "Địa chỉ người mua",
    "Tổng tiền chưa thuế",
    "Tổng tiền thuế",
    "Tổng tiền chiết khấu thương mại",
    "Tổng tiền phí",
    "Tổng tiền thanh toán",
    "Đơn vị tiền tệ",
    "Tỷ giá",
    "Trạng thái hóa đơn",
    "Kết quả kiểm tra hóa đơn",
)

POS_HEADERS = (
    "STT",
    "Ký hiệu mẫu số",
    "Ký hiệu hóa đơn",
    "Số hóa đơn",
    "Ngày lập",
    "MST người bán/MST người xuất hàng",
    "Tên người bán/Tên người xuất hàng",
    "Địa chỉ người bán",
    "MST người mua/MST người nhận hàng",
    "Tên người mua/Tên người nhận hàng",
    "Căn cước công dân",
    "Tổng tiền chưa thuế",
    "Tổng tiền thuế",
    "Tổng tiền chiết khấu thương mại",
    "Tổng tiền thanh toán",
    "Trạng thái hóa đơn",
    "Kết quả kiểm tra hóa đơn",
)


def normal_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "STT": 1.0,
        "Ký hiệu mẫu số": "1",
        "Ký hiệu hóa đơn": "C26TAA",
        "Số hóa đơn": "000123",
        "Ngày lập": "28/08/2026",
        "MST người bán/MST người xuất hàng": "0012345678-001",
        "Tên người bán/Tên người xuất hàng": "Công ty Dữ liệu Giả",
        "MST người mua/MST người nhận hàng": "0000123456",
        "Tên người mua/Tên người nhận hàng": "Người mua Giả",
        "Địa chỉ người mua": "Địa chỉ giả",
        "Tổng tiền chưa thuế": 1_234_567.25,
        "Tổng tiền thuế": 123_456.75,
        "Tổng tiền chiết khấu thương mại": None,
        "Tổng tiền phí": None,
        "Tổng tiền thanh toán": 1_358_024.0,
        "Đơn vị tiền tệ": "VND",
        "Tỷ giá": "1.0",
        "Trạng thái hóa đơn": "Hợp lệ",
        "Kết quả kiểm tra hóa đơn": "Đã kiểm tra",
    }
    row.update(overrides)
    return row


def pos_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "STT": 1.0,
        "Ký hiệu mẫu số": "2",
        "Ký hiệu hóa đơn": "M26TAA",
        "Số hóa đơn": "000456",
        "Ngày lập": "28-08-2026",
        "MST người bán/MST người xuất hàng": "0012345678",
        "Tên người bán/Tên người xuất hàng": "Cửa hàng Dữ liệu Giả",
        "Địa chỉ người bán": "Địa chỉ người bán giả",
        "MST người mua/MST người nhận hàng": "0000987654",
        "Tên người mua/Tên người nhận hàng": "Người mua POS giả",
        "Căn cước công dân": "000123456789",
        "Tổng tiền chưa thuế": 100_000.0,
        "Tổng tiền thuế": 8_000.0,
        "Tổng tiền chiết khấu thương mại": 12.5,
        "Tổng tiền thanh toán": 107_987.5,
        "Trạng thái hóa đơn": "Hợp lệ",
        "Kết quả kiểm tra hóa đơn": "Đã kiểm tra",
    }
    row.update(overrides)
    return row


def _populate_sheet(
    worksheet,
    *,
    headers: Sequence[object],
    title: str,
    header_row: int,
    rows: Sequence[Mapping[str, object] | Sequence[object]],
    number_formats: Mapping[str, str] | None,
    styled_blank_rows: int,
) -> None:
    title_row = max(1, header_row - 3)
    worksheet.cell(title_row, 1, title)
    if title_row + 1 < header_row:
        worksheet.cell(title_row + 1, 1, "Khoảng thời gian dữ liệu giả")
    for column, header in enumerate(headers, start=1):
        worksheet.cell(header_row, column, header)

    for offset, source_row in enumerate(rows, start=1):
        row_number = header_row + offset
        values = (
            [source_row.get(str(header)) for header in headers]
            if isinstance(source_row, Mapping)
            else list(source_row)
        )
        for column, value in enumerate(values, start=1):
            cell = worksheet.cell(row_number, column, value)
            header = str(headers[column - 1])
            if number_formats and header in number_formats:
                cell.number_format = number_formats[header]

    first_blank = header_row + len(rows) + 1
    for row_number in range(first_blank, first_blank + styled_blank_rows):
        for column in range(1, len(headers) + 1):
            worksheet.cell(row_number, column).number_format = "@"


def build_workbook(
    *,
    headers: Sequence[object] = NORMAL_HEADERS,
    title: str = "DANH SÁCH HÓA ĐƠN",
    header_row: int = 6,
    rows: Sequence[Mapping[str, object] | Sequence[object]] = (),
    number_formats: Mapping[str, str] | None = None,
    styled_blank_rows: int = 0,
    cover_sheet: bool = False,
    second_valid_sheet: bool = False,
    epoch=WINDOWS_EPOCH,
) -> bytes:
    """Create a workbook entirely from clearly synthetic values."""

    workbook = Workbook()
    workbook.epoch = epoch
    if cover_sheet:
        cover = workbook.active
        cover.title = "Bìa"
        cover["A1"] = "Tệp dữ liệu giả phục vụ kiểm thử"
        worksheet = workbook.create_sheet("Dữ liệu")
    else:
        worksheet = workbook.active
        worksheet.title = "Dữ liệu"
    _populate_sheet(
        worksheet,
        headers=headers,
        title=title,
        header_row=header_row,
        rows=rows,
        number_formats=number_formats,
        styled_blank_rows=styled_blank_rows,
    )
    if second_valid_sheet:
        duplicate = workbook.create_sheet("Dữ liệu khác")
        _populate_sheet(
            duplicate,
            headers=headers,
            title=title,
            header_row=header_row + 1,
            rows=rows,
            number_formats=number_formats,
            styled_blank_rows=0,
        )

    output = BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue()


def replace_declared_dimension(payload: bytes, dimension: str = "A1:A1") -> bytes:
    """Reproduce tax-channel files whose worksheet dimension metadata is incorrect."""

    source = BytesIO(payload)
    target = BytesIO()
    with ZipFile(source) as input_zip, ZipFile(target, "w", ZIP_DEFLATED) as output_zip:
        for info in input_zip.infolist():
            content = input_zip.read(info.filename)
            if info.filename == "xl/worksheets/sheet1.xml":
                xml = content.decode("utf-8")
                xml = re.sub(r'<dimension ref="[^"]+"\s*/>', f'<dimension ref="{dimension}"/>', xml)
                content = xml.encode("utf-8")
            output_zip.writestr(info, content)
    return target.getvalue()
