# Quản lý hóa đơn & nguồn hàng đầu vào

Ứng dụng Streamlit chạy local để tập hợp hóa đơn mua hàng từ Excel, quản lý nhà cung
cấp và theo dõi lịch sử nhập dữ liệu. Dữ liệu nghiệp vụ sẽ được lưu trong SQLite và
không được gửi tới dịch vụ bên ngoài.

## Trạng thái hiện tại

Đã có luồng tối thiểu chạy được: đọc file Excel gốc xuất từ kênh thuế, tự phát hiện
loại hóa đơn, lưu SQLite, chống nhập trùng theo hash file và UID hóa đơn, quản lý nhà
cung cấp, xem lịch sử import, dashboard và backup database.

## Yêu cầu

- Python 3.12 trở lên
- `uv` (khuyến nghị), hoặc `pip`

## Cài đặt và chạy

Với `uv`:

```powershell
uv sync --extra dev
uv run streamlit run app.py
```

Hoặc tạo virtual environment, cài project ở chế độ editable rồi chạy:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
streamlit run app.py
```

Trên Linux/macOS, thay lệnh kích hoạt bằng `source .venv/bin/activate`.

## Cấu hình

Sao chép `.env.example` thành `.env` khi cần đổi cấu hình. Mặc định:

- SQLite: `data/invoices.db`
- Backup: `data/backups/`
- Log xoay vòng: `logs/app.log`

Thư mục runtime và file database được tạo tự động khi ứng dụng khởi động.

## Cấu trúc chính

```text
app.py                         Trang chủ Streamlit
pages/                         Sáu trang chức năng
src/invoice_manager/config.py  Cấu hình đường dẫn/runtime
src/invoice_manager/db/        Database và repository
src/invoice_manager/importers/ Đọc, nhận diện và chuẩn hóa Excel
src/invoice_manager/services/  Import transactional, dedup và nghiệp vụ ứng dụng
src/invoice_manager/ui/        Thành phần giao diện dùng chung
src/invoice_manager/utils/     Tiện ích thuần Python
tests/                         Kiểm thử tự động
```

## Kiểm tra chất lượng

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Quyền riêng tư

Không commit database, log hay file Excel thực tế. Hai file Excel mẫu do người dùng
cung cấp ở workspace chỉ được đọc tại chỗ và được `.gitignore` loại khỏi Git. Fixture
Excel trong test về sau phải là dữ liệu tổng hợp, không chứa dữ liệu thật.
