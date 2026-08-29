# CODEX PROJECT SPEC — Quản lý hóa đơn & nguồn hàng đầu vào

> **Vai trò của tài liệu này:** Đây là **nguồn yêu cầu duy nhất (source of truth)** cho AI coding agent/Codex khi xây dựng dự án.  
> Codex phải đọc toàn bộ file này trước khi sửa code. Không được tự ý thay đổi mục tiêu nghiệp vụ cốt lõi.  
> Khi có chi tiết kỹ thuật chưa được quy định, ưu tiên giải pháp **đơn giản, dễ bảo trì, chạy local tốt, không over-engineer**.

---

# 0. MASTER INSTRUCTION CHO CODEX

Bạn là senior Python engineer chịu trách nhiệm xây dựng hoàn chỉnh ứng dụng **Quản lý hóa đơn & nguồn hàng đầu vào** từ đầu đến cuối.

## Quy tắc làm việc bắt buộc

1. Đọc toàn bộ `CODEX_PROJECT_SPEC.md` trước khi code.
2. Xây dựng theo đúng thứ tự các Phase trong tài liệu.
3. Trước mỗi Phase:
   - đọc lại mục tiêu và Acceptance Criteria của Phase;
   - kiểm tra code hiện tại;
   - lập kế hoạch ngắn trong terminal/output.
4. Sau mỗi Phase:
   - chạy formatter/linter;
   - chạy test;
   - tự kiểm tra Acceptance Criteria;
   - sửa lỗi trước khi chuyển Phase tiếp theo.
5. Không bỏ qua test chỉ để hoàn thành nhanh.
6. Không hard-code dữ liệu riêng của 2 file mẫu nếu có thể viết logic tổng quát.
7. Không yêu cầu người dùng chọn “loại file” nếu chương trình có thể tự nhận diện.
8. Dữ liệu định danh như MST, CCCD, số hóa đơn, ký hiệu hóa đơn luôn được xử lý như **string**, không phải numeric.
9. Không phá dữ liệu đã import khi import lại cùng file.
10. Mọi import phải có khả năng truy vết:
    - file nào;
    - thời điểm nào;
    - bao nhiêu dòng;
    - insert/update/unchanged/rejected bao nhiêu.
11. Nếu một quyết định kỹ thuật không ảnh hưởng nghiệp vụ, tự chọn phương án hợp lý và tiếp tục; không dừng chỉ để hỏi.
12. Không thêm microservices, Redis, message queue, Kubernetes hoặc infrastructure phức tạp.
13. App phải chạy được trên một máy Windows/Linux bằng SQLite.
14. Code phải chia lớp rõ ràng giữa:
    - UI;
    - importer/normalization;
    - business logic;
    - database;
    - export/report.
15. Ưu tiên code dễ đọc hơn code “thông minh”.
16. Không commit file dữ liệu thật của người dùng vào Git.
17. Sau khi hoàn thành toàn bộ dự án, cập nhật README với hướng dẫn cài đặt, chạy, backup và cách import file.

Nếu Git repository đã được khởi tạo, có thể commit sau từng Phase với commit message rõ ràng. Không rewrite lịch sử Git.

---

# 1. MỤC TIÊU DỰ ÁN

Xây dựng một ứng dụng local đơn giản để quản lý hóa đơn mua hàng/nguồn hàng đầu vào từ các file Excel được xuất định kỳ.

Luồng sử dụng chính:

```text
File Excel
   ↓
Tự nhận diện định dạng
   ↓
Đọc + chuẩn hóa dữ liệu
   ↓
Validate
   ↓
Phát hiện trùng
   ↓
Insert / Update / Unchanged / Reject
   ↓
SQLite
   ↓
Dashboard / Tra cứu / Nhà cung cấp / Lịch sử import
   ↓
Export Excel
```

Ứng dụng không phải ERP và chưa phải phần mềm quản lý kho đầy đủ.

Phiên bản đầu quản lý ở cấp:

```text
Nhà cung cấp
    ↓
Hóa đơn
    ↓
Tiền trước thuế / thuế / tổng thanh toán
    ↓
Lịch sử mua hàng
```

Trong tương lai có thể mở rộng sang XML hóa đơn và chi tiết hàng hóa.

---

# 2. ĐỐI TƯỢNG SỬ DỤNG

- Một người dùng chính hoặc nhóm nhỏ trong nội bộ.
- Chạy local.
- Không cần authentication ở MVP.
- Ưu tiên thao tác nhanh:
  - kéo/thả file;
  - import nhiều file một lúc;
  - tìm hóa đơn;
  - xem theo nhà cung cấp;
  - xuất báo cáo.

---

# 3. TECH STACK BẮT BUỘC

Sử dụng:

- Python 3.12+
- Streamlit
- SQLite
- SQLAlchemy 2.x
- pandas
- openpyxl cho đọc `.xlsx`
- XlsxWriter hoặc openpyxl cho export
- Pydantic nếu cần cấu hình/schema
- pytest
- Ruff
- type hints cho code nghiệp vụ chính

Dependency management:

- ưu tiên `pyproject.toml`;
- có thể dùng `uv`;
- không bắt buộc Poetry.

Không dùng:

- React/Vue/Angular;
- PostgreSQL cho MVP;
- Docker là yêu cầu bắt buộc;
- cloud database;
- microservice.

Docker có thể bổ sung tùy chọn sau khi app local đã hoàn thiện.

---

# 4. CẤU TRÚC SOURCE MONG MUỐN

Codex có thể tinh chỉnh nhẹ nhưng phải giữ separation of concerns.

```text
invoice-source-manager/
├── app.py
├── pyproject.toml
├── README.md
├── .gitignore
├── .env.example
│
├── src/
│   └── invoice_manager/
│       ├── __init__.py
│       ├── config.py
│       │
│       ├── db/
│       │   ├── __init__.py
│       │   ├── engine.py
│       │   ├── models.py
│       │   ├── repositories.py
│       │   └── migrations.py
│       │
│       ├── importers/
│       │   ├── __init__.py
│       │   ├── excel_reader.py
│       │   ├── detector.py
│       │   ├── normalizer.py
│       │   ├── validator.py
│       │   └── service.py
│       │
│       ├── services/
│       │   ├── invoice_service.py
│       │   ├── supplier_service.py
│       │   ├── dashboard_service.py
│       │   ├── export_service.py
│       │   └── backup_service.py
│       │
│       ├── ui/
│       │   ├── components.py
│       │   └── formatting.py
│       │
│       └── utils/
│           ├── hashing.py
│           ├── text.py
│           └── dates.py
│
├── pages/
│   ├── 1_Import.py
│   ├── 2_Invoices.py
│   ├── 3_Suppliers.py
│   ├── 4_Dashboard.py
│   ├── 5_Import_History.py
│   └── 6_Settings.py
│
├── data/
│   ├── .gitkeep
│   └── backups/
│       └── .gitkeep
│
├── samples/
│   └── .gitkeep
│
└── tests/
    ├── fixtures/
    ├── test_detector.py
    ├── test_normalizer.py
    ├── test_validator.py
    ├── test_import_service.py
    ├── test_duplicate_import.py
    ├── test_supplier_service.py
    └── test_export_service.py
```

Nếu Alembic làm dự án nặng quá mức cần thiết, có thể dùng versioned migration đơn giản trong code.

---

# 5. HAI FORMAT EXCEL ĐẦU VÀO HIỆN TẠI

Ứng dụng phải hỗ trợ tối thiểu hai cấu trúc sau.

## 5.1. Format A — Hóa đơn thông thường

Tiêu đề file mẫu:

```text
DANH SÁCH HÓA ĐƠN
```

Dòng header trong file mẫu nằm ở dòng 6, nhưng **KHÔNG được hard-code dòng 6**.

Các cột:

```text
STT
Ký hiệu mẫu số
Ký hiệu hóa đơn
Số hóa đơn
Ngày lập
MST người bán/MST người xuất hàng
Tên người bán/Tên người xuất hàng
MST người mua/MST người nhận hàng
Tên người mua/Tên người nhận hàng
Địa chỉ người mua
Tổng tiền chưa thuế
Tổng tiền thuế
Tổng tiền chiết khấu thương mại
Tổng tiền phí
Tổng tiền thanh toán
Đơn vị tiền tệ
Tỷ giá
Trạng thái hóa đơn
Kết quả kiểm tra hóa đơn
```

## 5.2. Format B — Hóa đơn máy tính tiền

Tiêu đề file mẫu:

```text
DANH SÁCH HÓA ĐƠN MÁY TÍNH TIỀN
```

Dòng header trong file mẫu nằm ở dòng 5, nhưng **KHÔNG được hard-code dòng 5**.

Các cột:

```text
STT
Ký hiệu mẫu số
Ký hiệu hóa đơn
Số hóa đơn
Ngày lập
MST người bán/MST người xuất hàng
Tên người bán/Tên người xuất hàng
Địa chỉ người bán
MST người mua/MST người nhận hàng
Tên người mua/Tên người nhận hàng
Căn cước công dân
Tổng tiền chưa thuế
Tổng tiền thuế
Tổng tiền chiết khấu thương mại
Tổng tiền thanh toán
Trạng thái hóa đơn
Kết quả kiểm tra hóa đơn
```

## 5.3. Yêu cầu detect header

Không dựa vào row index cố định.

Thuật toán:

1. Đọc một số dòng đầu với `header=None`.
2. Chuẩn hóa text từng cell.
3. Tìm dòng chứa tối thiểu:
   - `STT`
   - `Số hóa đơn`
   - `Ngày lập`
   - `Tổng tiền thanh toán`
4. Dùng dòng đó làm header.
5. Bỏ các cột hoàn toàn rỗng.
6. Chuẩn hóa tên cột:
   - trim;
   - collapse whitespace;
   - normalize Unicode;
   - xử lý newline trong header.
7. Xác định loại hóa đơn:
   - nếu phần tiêu đề trước header chứa `MÁY TÍNH TIỀN` → `POS`;
   - nếu không → `NORMAL`.
8. Không crash khi có thêm 1–2 cột mới không biết.
9. Các cột chưa biết được lưu trong raw data/import audit để có thể kiểm tra sau.

---

# 6. CANONICAL DATA MODEL

Không dùng header tiếng Việt trực tiếp làm column name trong database.

Map sang schema chuẩn:

| Excel header | Field |
|---|---|
| Ký hiệu mẫu số | `form_symbol` |
| Ký hiệu hóa đơn | `invoice_symbol` |
| Số hóa đơn | `invoice_number` |
| Ngày lập | `issued_at` |
| MST người bán/MST người xuất hàng | `seller_tax_id` |
| Tên người bán/Tên người xuất hàng | `seller_name` |
| Địa chỉ người bán | `seller_address` |
| MST người mua/MST người nhận hàng | `buyer_tax_id` |
| Tên người mua/Tên người nhận hàng | `buyer_name` |
| Địa chỉ người mua | `buyer_address` |
| Căn cước công dân | `buyer_citizen_id` |
| Tổng tiền chưa thuế | `subtotal` |
| Tổng tiền thuế | `tax_amount` |
| Tổng tiền chiết khấu thương mại | `discount_amount` |
| Tổng tiền phí | `fee_amount` |
| Tổng tiền thanh toán | `total_amount` |
| Đơn vị tiền tệ | `currency` |
| Tỷ giá | `exchange_rate` |
| Trạng thái hóa đơn | `invoice_status` |
| Kết quả kiểm tra hóa đơn | `check_result` |

Metadata:

```text
id
invoice_uid
invoice_type
source_first_seen
source_last_seen
first_import_batch_id
last_import_batch_id
created_at
updated_at
needs_review
```

Không lưu `STT` như business identifier. Có thể lưu `source_row_number` trong bảng audit.

---

# 7. QUY TẮC NORMALIZATION

## 7.1. String identifiers

Các field sau luôn là string:

```text
form_symbol
invoice_symbol
invoice_number
seller_tax_id
buyer_tax_id
buyer_citizen_id
```

Không được tự động chuyển sang integer/float.

Normalization:

- Unicode NFKC;
- trim khoảng trắng đầu/cuối;
- collapse khoảng trắng nội bộ nếu phù hợp;
- chuyển giá trị kiểu Excel `123456.0` về `"123456"` nếu đó là artefact do parser;
- không làm mất leading zero;
- empty string → `None`.

## 7.2. Names/address

- trim;
- normalize Unicode;
- không tự chuyển uppercase/lowercase toàn bộ;
- giữ nội dung gốc đã được làm sạch.

## 7.3. Dates

`issued_at` phải được parse thành date/datetime chuẩn.

Chấp nhận:

- Excel date serial;
- datetime object;
- `dd/mm/yyyy`;
- `dd-mm-yyyy`;
- các biến thể phổ biến.

Nếu parse thất bại:

- không crash cả file;
- đánh dấu row rejected hoặc needs_review;
- hiển thị lý do cụ thể.

## 7.4. Amounts

Các field tiền:

```text
subtotal
tax_amount
discount_amount
fee_amount
total_amount
exchange_rate
```

Phải parse an toàn từ:

- numeric Excel;
- string có dấu phân cách hàng nghìn;
- khoảng trắng;
- empty.

Không im lặng biến dữ liệu không hợp lệ thành 0.

Nếu nguồn trống thì lưu `NULL`.

## 7.5. Currency

Không tự sửa dữ liệu nguồn.

Nếu currency trống:

- database để `NULL`;
- UI có thể hiển thị theo format tiền Việt khi phù hợp nhưng không được ghi ngược `VND` vào DB nếu nguồn không nói vậy.

---

# 8. INVOICE UID VÀ CHỐNG TRÙNG

Mục tiêu: import lại cùng file không tạo bản ghi duplicate.

## 8.1. Primary business key

Nếu đủ dữ liệu:

```text
seller_tax_id
form_symbol
invoice_symbol
invoice_number
```

Tạo canonical key:

```text
seller_tax_id|form_symbol|invoice_symbol|invoice_number
```

sau normalization.

`invoice_uid` = SHA-256 của canonical key.

## 8.2. Fallback

Nếu thiếu một số thành phần nhưng vẫn có thể nhận diện tương đối:

```text
seller_tax_id
seller_name
invoice_number
issued_at
total_amount
```

Tạo fallback UID và đặt:

```text
needs_review = true
```

Nếu thiếu cả `invoice_number` thì row mặc định bị reject, trừ trường hợp sau này có rule mới rõ ràng.

## 8.3. Re-import policy

Khi invoice_uid đã tồn tại:

- nếu normalized business data giống hoàn toàn → `UNCHANGED`;
- nếu một số field thay đổi → `UPDATED`;
- không tạo invoice mới;
- cập nhật `last_import_batch_id`;
- cập nhật `source_last_seen`;
- lưu chi tiết action vào import row audit.

Các field có thể thay đổi khi re-import gồm cả:

```text
invoice_status
check_result
seller_name
seller_address
buyer_name
buyer_address
amount fields
currency
exchange_rate
```

Phải có audit để biết dữ liệu đã thay đổi.

---

# 9. DATABASE SCHEMA

Tối thiểu có các bảng sau.

## 9.1. `invoices`

```text
id INTEGER PK

invoice_uid TEXT UNIQUE NOT NULL
invoice_type TEXT NOT NULL

form_symbol TEXT
invoice_symbol TEXT
invoice_number TEXT
issued_at DATETIME

seller_tax_id TEXT
seller_name TEXT
seller_address TEXT

buyer_tax_id TEXT
buyer_name TEXT
buyer_address TEXT
buyer_citizen_id TEXT

subtotal NUMERIC
tax_amount NUMERIC
discount_amount NUMERIC
fee_amount NUMERIC
total_amount NUMERIC

currency TEXT
exchange_rate NUMERIC

invoice_status TEXT
check_result TEXT

needs_review BOOLEAN NOT NULL DEFAULT FALSE

source_first_seen TEXT
source_last_seen TEXT

first_import_batch_id INTEGER
last_import_batch_id INTEGER

created_at DATETIME NOT NULL
updated_at DATETIME NOT NULL
```

Ưu tiên `Decimal`/NUMERIC cho tiền trong tầng domain/database thay vì binary float khi phù hợp.

## 9.2. `suppliers`

Nhà cung cấp được suy ra chủ yếu từ:

```text
seller_tax_id
seller_name
seller_address
```

Schema:

```text
id INTEGER PK
tax_id TEXT UNIQUE
name TEXT
address TEXT

status TEXT
priority TEXT
tags TEXT
notes TEXT

created_at DATETIME
updated_at DATETIME
```

`status` có thể:

```text
ACTIVE
INACTIVE
WATCH
```

Không bắt buộc dữ liệu nguồn phải có các field quản trị thủ công này.

## 9.3. `import_batches`

```text
id INTEGER PK
file_name TEXT
file_sha256 TEXT
file_size INTEGER

invoice_type_detected TEXT
started_at DATETIME
completed_at DATETIME

total_rows INTEGER
inserted_rows INTEGER
updated_rows INTEGER
unchanged_rows INTEGER
rejected_rows INTEGER

status TEXT
error_message TEXT
```

`status`:

```text
RUNNING
SUCCESS
PARTIAL
FAILED
```

## 9.4. `import_rows`

Dùng cho audit/debug.

```text
id INTEGER PK
batch_id INTEGER NOT NULL
source_row_number INTEGER
invoice_id INTEGER NULL
invoice_uid TEXT NULL

action TEXT NOT NULL
error_message TEXT NULL

raw_data_json TEXT
normalized_data_json TEXT
changed_fields_json TEXT

created_at DATETIME
```

`action`:

```text
INSERTED
UPDATED
UNCHANGED
REJECTED
```

## 9.5. Index cần có

Tối thiểu:

```text
invoices.invoice_uid UNIQUE
invoices.issued_at
invoices.seller_tax_id
invoices.invoice_number
invoices.invoice_status
import_batches.started_at
```

---

# 10. IMPORT PIPELINE

Pipeline bắt buộc:

```text
Uploaded file
  ↓
Calculate file hash
  ↓
Read workbook
  ↓
Detect sheet
  ↓
Detect header row
  ↓
Detect invoice type
  ↓
Extract table
  ↓
Normalize header
  ↓
Map canonical fields
  ↓
Normalize values
  ↓
Validate rows
  ↓
Compute invoice UID
  ↓
Compare existing invoice
  ↓
Insert / Update / Unchanged / Reject
  ↓
Commit transaction
  ↓
Write import summary
```

## Transaction behavior

- Một lỗi parser nghiêm trọng có thể fail cả batch.
- Một vài row lỗi dữ liệu không được làm fail toàn file:
  - row đó `REJECTED`;
  - batch = `PARTIAL`.
- Database không được ở trạng thái import nửa chừng không kiểm soát.
- Nếu transaction-level exception xảy ra, rollback phần cần thiết.

## Multi-file import

UI phải cho phép upload nhiều `.xlsx` cùng lúc.

Mỗi file là một `import_batch` riêng.

---

# 11. FILE-LEVEL DUPLICATE

Ngoài invoice duplicate, kiểm tra `file_sha256`.

Nếu cùng file hash đã import thành công trước đó:

UI phải cảnh báo:

```text
File này đã được import vào <datetime>.
```

Cho phép người dùng:

- `Bỏ qua`;
- hoặc `Import lại để kiểm tra thay đổi`.

Mặc định ưu tiên `Bỏ qua`.

---

# 12. VALIDATION RULES

Một row invoice hợp lệ cơ bản:

- có `invoice_number`;
- có ít nhất một thông tin seller hợp lý:
  - `seller_tax_id`, hoặc
  - `seller_name`;
- `issued_at` parse được nếu nguồn có dữ liệu;
- amount parse được nếu nguồn có dữ liệu.

Warnings không nhất thiết reject:

- thiếu seller_tax_id;
- thiếu currency;
- thiếu buyer;
- tổng tiền = 0;
- dùng fallback UID.

Errors:

- invoice_number rỗng;
- amount chứa dữ liệu không parse được ở field bắt buộc;
- header không xác định được;
- workbook không chứa bảng phù hợp.

Validation result cần có message tiếng Việt dễ hiểu.

---

# 13. UI/UX

App dùng Streamlit wide layout.

Sidebar navigation bằng Streamlit multipage.

## 13.1. Trang Dashboard

KPI:

- Tổng số hóa đơn;
- Tổng tiền chưa thuế;
- Tổng tiền thuế;
- Tổng tiền thanh toán;
- Số nhà cung cấp;
- Hóa đơn cần kiểm tra;
- Hóa đơn theo kỳ lọc.

Filters:

- từ ngày;
- đến ngày;
- invoice type;
- supplier;
- invoice status.

Charts:

1. Tổng tiền mua theo tháng.
2. Top 10 nhà cung cấp theo tổng thanh toán.
3. Số hóa đơn theo trạng thái nếu dữ liệu có ý nghĩa.

Không lạm dụng chart.

## 13.2. Trang Import

Có:

- upload nhiều `.xlsx`;
- danh sách file;
- nút `Phân tích`;
- preview:
  - format phát hiện;
  - header row;
  - số row đọc được;
  - số row hợp lệ;
  - warnings;
- nút `Import`.

Sau import hiển thị summary:

```text
Tổng dòng:        100
Thêm mới:          80
Cập nhật:           5
Không đổi:         14
Lỗi:                1
```

Cho phép xem danh sách row lỗi.

Không import ngay lập tức chỉ vì người dùng vừa upload; phải có hành động rõ ràng.

## 13.3. Trang Invoices

Data table với các cột ưu tiên:

```text
Ngày
MST NCC
Nhà cung cấp
Số hóa đơn
Ký hiệu
Loại
Tiền chưa thuế
Thuế
Tổng thanh toán
Trạng thái
Kết quả kiểm tra
Nguồn file
```

Filters:

- date range;
- text search:
  - MST;
  - supplier name;
  - invoice number;
- invoice type;
- invoice status;
- check result;
- amount range;
- needs_review.

Có sort.

Có pagination hoặc giới hạn hợp lý để không load toàn bộ dữ liệu lớn một lần.

Cho phép click/chọn một hóa đơn để xem detail đầy đủ.

## 13.4. Invoice detail

Hiển thị:

- thông tin hóa đơn;
- seller;
- buyer;
- amounts;
- status;
- source;
- first seen;
- last seen;
- lịch sử import liên quan;
- changed fields nếu từng update.

## 13.5. Trang Suppliers

Danh sách:

```text
MST
Tên NCC
Địa chỉ
Số hóa đơn
Tổng mua
Tổng thuế
Lần mua đầu
Lần mua gần nhất
Trạng thái nội bộ
Priority
Tags
```

Supplier detail:

- thông tin supplier;
- notes;
- tags;
- toàn bộ invoices;
- tổng mua theo tháng;
- last purchase date.

Cho phép chỉnh:

- `status`;
- `priority`;
- `tags`;
- `notes`.

Không sửa các field invoice nguồn từ trang này.

## 13.6. Trang Import History

Danh sách batch:

```text
Thời gian
Tên file
Loại
Rows
Inserted
Updated
Unchanged
Rejected
Status
```

Detail batch:

- hash;
- thời gian;
- row results;
- lỗi;
- raw data của row lỗi;
- link/filter tới invoice liên quan.

## 13.7. Trang Settings

MVP:

- hiển thị database path;
- nút backup database;
- danh sách backup gần đây;
- nút export toàn bộ dữ liệu;
- thông tin version app.

Không xây settings phức tạp.

---

# 14. SEARCH & FILTER

Search phải case-insensitive cho supplier name.

Tìm invoice number phải hỗ trợ exact/contains.

Date filter phải thực hiện ở DB query khi có thể.

Không load toàn bộ bảng invoices rồi mới filter bằng Python nếu database đã lớn.

Repository/service layer nên hỗ trợ query có điều kiện.

---

# 15. FORMAT TIỀN & NGÀY TRÊN UI

Ngày:

```text
dd/mm/yyyy
```

Tiền:

```text
1.234.567
```

hoặc:

```text
1.234.567 ₫
```

khi currency là VND/được xác định hợp lệ.

Database vẫn giữ dữ liệu numeric, không lưu formatted string.

MST/số hóa đơn không được format như number.

---

# 16. EXPORT

## 16.1. Export invoices

Cho phép export:

- toàn bộ;
- hoặc kết quả đang filter.

Format `.xlsx`.

Các cột export nên có tiếng Việt thân thiện.

Yêu cầu Excel output:

- header rõ;
- autofilter;
- freeze header;
- date format đúng;
- amount number format;
- IDs giữ kiểu text;
- không mất leading zero.

## 16.2. Export supplier summary

Bao gồm:

```text
MST
Tên nhà cung cấp
Địa chỉ
Số hóa đơn
Tổng tiền chưa thuế
Tổng thuế
Tổng thanh toán
Ngày mua đầu tiên
Ngày mua gần nhất
Status
Priority
Tags
Notes
```

---

# 17. BACKUP

Database mặc định:

```text
data/invoices.db
```

Backup:

```text
data/backups/invoices_YYYYMMDD_HHMMSS.db
```

Backup phải:

- đảm bảo SQLite file được copy an toàn;
- không overwrite backup cũ;
- hiển thị kết quả thành công/thất bại.

Có thể tự backup trước thao tác migration schema.

---

# 18. ERROR HANDLING

Không hiển thị stack trace trực tiếp cho end-user trừ debug mode.

UI error:

```text
Không thể đọc file: không tìm thấy dòng tiêu đề hóa đơn.
```

Log kỹ thuật phải chứa context đủ debug.

Tạo logging tối thiểu:

```text
logs/app.log
```

Hoặc console + rotating file nếu triển khai đơn giản.

Không log dữ liệu CCCD đầy đủ nếu không cần.

---

# 19. SECURITY / PRIVACY

Dù chạy local, phải tuân thủ:

- không gửi dữ liệu ra external API;
- không telemetry;
- không upload cloud;
- không commit database;
- không commit file Excel thực tế;
- `.gitignore` phải chứa:

```text
data/*.db
data/backups/*
samples/private/*
*.xlsx
*.xls
.env
logs/
```

Có thể giữ fixture `.xlsx` synthetic trong tests bằng ngoại lệ phù hợp.

CCCD là dữ liệu nhạy cảm:
- chỉ hiển thị khi người dùng xem detail;
- trong table overview nên mask nếu xuất hiện;
- không ghi vào log.

---

# 20. PERFORMANCE TARGET

Mục tiêu MVP:

- import file 10.000 dòng không gây crash;
- không dùng `.apply(axis=1)` cho logic nặng nếu có thể vectorize;
- batch DB operations;
- query invoices có index;
- UI không render 10.000 rows mặc định.

Không tối ưu cực đoan trước khi có benchmark.

---

# 21. TESTING REQUIREMENTS

## 21.1. Unit tests

Bắt buộc test:

### Header detection

- header ở dòng 5;
- header ở dòng 6;
- header dịch thêm vài dòng;
- có newline/space trong cell;
- file không có header → expected error.

### Format detection

- NORMAL;
- POS.

### Normalization

- MST dạng string;
- MST bị đọc `1234567890.0`;
- leading zero;
- invoice number leading zero;
- empty;
- Unicode/whitespace;
- dates;
- numbers.

### UID

- cùng invoice → cùng UID;
- khác seller → UID khác;
- fallback → `needs_review=True`.

### Duplicate

- import file lần đầu → INSERTED;
- import lại y hệt → UNCHANGED;
- sửa status → UPDATED;
- không tạo row invoice duplicate.

### Invalid rows

- thiếu invoice_number;
- amount không hợp lệ;
- date không hợp lệ.

## 21.2. Integration tests

Tạo fixture workbook synthetic mô phỏng đúng:

- Format A;
- Format B.

Không dùng dữ liệu thật của user trong Git.

Test toàn pipeline:

```text
xlsx → parser → normalized → sqlite → query
```

## 21.3. Export tests

Verify:

- file tạo được;
- số row đúng;
- headers đúng;
- MST và invoice number không bị numeric corruption.

## 21.4. UI smoke test

Nếu khả thi dùng:

```python
streamlit.testing.v1.AppTest
```

Ít nhất smoke test app start/import page.

---

# 22. CODE QUALITY

Bắt buộc:

```bash
ruff check .
ruff format --check .
pytest
```

Nếu cấu hình type checking:

```bash
mypy src
```

Không cần ép mypy nếu làm tăng complexity quá nhiều, nhưng business layer phải có type hints.

Code style:

- functions nhỏ;
- tên rõ;
- tránh global mutable state;
- database session lifecycle rõ;
- không SQL string rải rác trong UI page;
- UI không chứa logic parsing Excel.

---

# 23. PHASE 0 — BOOTSTRAP & PROJECT SKELETON

## Mục tiêu

Tạo repo chạy được với app Streamlit tối thiểu.

## Tasks

- tạo project structure;
- `pyproject.toml`;
- dependencies;
- config;
- SQLite path;
- basic app;
- page navigation;
- `.gitignore`;
- README skeleton;
- Ruff/pytest config.

## Acceptance Criteria

Chạy được:

```bash
streamlit run app.py
```

Và:

```bash
ruff check .
pytest
```

không lỗi.

---

# 24. PHASE 1 — DATABASE FOUNDATION

## Mục tiêu

Có database schema và repository layer ổn định.

## Tasks

- SQLAlchemy engine/session;
- models:
  - Invoice;
  - Supplier;
  - ImportBatch;
  - ImportRow;
- create/migrate DB;
- indexes;
- timestamps;
- repositories;
- basic CRUD/query tests.

## Acceptance Criteria

- DB tự tạo khi app chạy lần đầu;
- schema đúng;
- unique invoice_uid hoạt động;
- repository tests pass;
- không có SQL logic trong Streamlit UI.

---

# 25. PHASE 2 — EXCEL DETECTION & NORMALIZATION

## Mục tiêu

Đọc chính xác cả hai format hiện tại.

## Tasks

- workbook reader;
- sheet selection;
- header detector;
- NORMAL/POS detector;
- canonical column mapping;
- text normalization;
- date parser;
- amount parser;
- unknown column handling;
- row validator;
- synthetic fixtures.

## Acceptance Criteria

Với cả fixture Format A và B:

- detect đúng header;
- detect đúng invoice type;
- canonical DataFrame/model có cùng schema;
- field không tồn tại ở một format → `None`;
- MST/invoice_number vẫn là text;
- test pass.

---

# 26. PHASE 3 — IMPORT ENGINE & DEDUPLICATION

## Mục tiêu

Import idempotent và có audit.

## Tasks

- file SHA-256;
- import batch lifecycle;
- UID calculation;
- insert/update/unchanged/rejected;
- supplier upsert;
- changed field detection;
- import row audit;
- transaction handling;
- duplicate file handling;
- integration tests.

## Acceptance Criteria

Scenario:

### First import

```text
10 invoices
→ 10 inserted
```

### Import lại cùng dữ liệu

```text
10 invoices
→ 0 inserted
→ 0 updated
→ 10 unchanged
```

### Một invoice đổi status

```text
→ 1 updated
→ 9 unchanged
```

Database vẫn chỉ có 10 invoices.

---

# 27. PHASE 4 — IMPORT UI

## Mục tiêu

Người dùng import được nhiều file bằng UI an toàn.

## Tasks

- multi-file uploader;
- preview;
- detected format;
- detected header row;
- row count;
- warnings;
- duplicate file warning;
- explicit import button;
- progress/result;
- rejected rows viewer.

## Acceptance Criteria

Người dùng có thể:

1. chọn 2 file khác format;
2. preview cả hai;
3. import;
4. xem summary từng file;
5. import lại và thấy duplicate/unchanged đúng.

---

# 28. PHASE 5 — INVOICE MANAGEMENT UI

## Mục tiêu

Tra cứu hóa đơn nhanh.

## Tasks

- invoice query service;
- pagination;
- filters;
- search;
- table;
- invoice detail;
- review flag;
- source/audit history.

## Acceptance Criteria

Có thể tìm invoice theo:

- số hóa đơn;
- MST seller;
- supplier name;
- date range;
- type;
- status.

Không cần đọc raw database bằng tool khác.

---

# 29. PHASE 6 — SUPPLIER MANAGEMENT

## Mục tiêu

Biến dữ liệu hóa đơn thành danh sách nguồn hàng/nhà cung cấp có ích.

## Tasks

- supplier aggregation;
- auto-upsert supplier từ invoice;
- supplier list;
- supplier detail;
- invoice history;
- total purchase;
- total tax;
- first/last purchase;
- notes/tags/status/priority;
- monthly trend.

## Acceptance Criteria

Người dùng xem được:

```text
NCC nào mua nhiều nhất?
NCC nào có nhiều hóa đơn nhất?
Lần mua gần nhất từ NCC X?
Tổng mua từ NCC X trong khoảng thời gian?
```

---

# 30. PHASE 7 — DASHBOARD

## Mục tiêu

Có màn hình tổng quan phục vụ quản lý.

## Tasks

- KPI;
- date filter;
- type/status filters;
- monthly spend chart;
- top suppliers;
- status chart;
- review warnings.

## Acceptance Criteria

KPI thay đổi đúng theo filter.

Không tính toán khác logic với Invoice page.

Dashboard service có test cho aggregation chính.

---

# 31. PHASE 8 — EXPORT, BACKUP & SETTINGS

## Mục tiêu

Người dùng có thể mang dữ liệu ra Excel và backup an toàn.

## Tasks

- export invoice filtered data;
- export supplier summary;
- xlsx formatting;
- backup SQLite;
- settings page;
- app version.

## Acceptance Criteria

Export mở được bằng Excel/LibreOffice.

MST và số hóa đơn không bị chuyển thành scientific notation hoặc mất leading zero.

Backup tạo file timestamp riêng.

---

# 32. PHASE 9 — HARDENING

## Mục tiêu

App đủ ổn định để dùng hàng ngày.

## Tasks

- error messages;
- logging;
- large-file behavior;
- query indexes;
- performance smoke test;
- security/privacy pass;
- empty database states;
- malformed workbook states;
- database backup before migration;
- full test suite;
- code cleanup.

## Acceptance Criteria

```bash
ruff check .
ruff format --check .
pytest
```

pass.

Import fixture lớn synthetic hoạt động.

App không crash khi:

- DB trống;
- upload file sai;
- thiếu header;
- row lỗi;
- file đã import;
- field mới xuất hiện.

---

# 33. PHASE 10 — PACKAGING & DOCUMENTATION

## Mục tiêu

Người khác có thể clone repo và chạy app.

## README phải có

### Cài Python

### Cài dependencies

Ví dụ:

```bash
uv sync
```

hoặc command phù hợp với project thực tế.

### Chạy app

```bash
streamlit run app.py
```

### Database location

```text
data/invoices.db
```

### Backup

### Import workflow

### Supported Excel formats

### Troubleshooting

### Cách cập nhật app

### Privacy

## Optional

Tạo script:

```text
run.bat
run.sh
```

để mở app nhanh.

Không bắt buộc tạo executable ở Phase đầu.

---

# 34. PHASE 11 — OPTIONAL: XML & CHI TIẾT HÀNG HÓA

**Không thực hiện Phase này trước khi Phase 0–10 hoàn tất.**

Mục tiêu tương lai:

```text
Supplier
  ↓
Invoice
  ↓
InvoiceItem
  ↓
Product
```

Chỉ triển khai khi có mẫu XML thực tế.

Schema tương lai:

```text
products
invoice_items
```

Có thể phân tích:

- sản phẩm mua từ NCC nào;
- đơn giá gần nhất;
- giá theo thời gian;
- NCC rẻ nhất theo sản phẩm;
- số lượng nhập;
- xu hướng giá.

Không giả lập parser XML nếu chưa có mẫu file.

---

# 35. BUSINESS RULES CẦN GIỮ ỔN ĐỊNH

1. Excel là nguồn nhập, SQLite là nguồn dữ liệu quản lý sau import.
2. Không merge file bằng vị trí cột.
3. Merge bằng canonical column mapping.
4. Header row phải tự detect.
5. Hai format khác nhau vẫn ra một invoice schema chung.
6. IDs luôn là string.
7. Import phải idempotent.
8. Có audit import.
9. Supplier được suy ra từ seller.
10. `STT` không phải invoice identity.
11. Không tự sửa dữ liệu nguồn nếu không có rule rõ ràng.
12. Không biến null money thành 0.
13. Không gửi dữ liệu ra internet.
14. Không lưu file thực tế vào Git.

---

# 36. SAMPLE COLUMN MAP

Có thể bắt đầu bằng:

```python
COLUMN_MAP = {
    "Ký hiệu mẫu số": "form_symbol",
    "Ký hiệu hóa đơn": "invoice_symbol",
    "Số hóa đơn": "invoice_number",
    "Ngày lập": "issued_at",

    "MST người bán/MST người xuất hàng": "seller_tax_id",
    "Tên người bán/Tên người xuất hàng": "seller_name",
    "Địa chỉ người bán": "seller_address",

    "MST người mua/MST người nhận hàng": "buyer_tax_id",
    "Tên người mua/Tên người nhận hàng": "buyer_name",
    "Địa chỉ người mua": "buyer_address",
    "Căn cước công dân": "buyer_citizen_id",

    "Tổng tiền chưa thuế": "subtotal",
    "Tổng tiền thuế": "tax_amount",
    "Tổng tiền chiết khấu thương mại": "discount_amount",
    "Tổng tiền phí": "fee_amount",
    "Tổng tiền thanh toán": "total_amount",

    "Đơn vị tiền tệ": "currency",
    "Tỷ giá": "exchange_rate",

    "Trạng thái hóa đơn": "invoice_status",
    "Kết quả kiểm tra hóa đơn": "check_result",
}
```

Trước khi lookup nên normalize header.

---

# 37. HEADER DETECTION — EXPECTED DESIGN

Pseudo-code:

```python
def detect_header_row(raw_rows) -> int:
    required = {
        "STT",
        "Số hóa đơn",
        "Ngày lập",
        "Tổng tiền thanh toán",
    }

    for index, row in enumerate(raw_rows):
        cells = {
            normalize_header(value)
            for value in row
            if value is not None
        }

        if required.issubset(cells):
            return index

    raise HeaderNotFoundError(...)
```

Không phụ thuộc:

```python
skiprows=4
```

hoặc:

```python
skiprows=5
```

---

# 38. IMPORT RESULT MODEL

Service nên trả object tương tự:

```python
@dataclass
class ImportResult:
    batch_id: int
    file_name: str
    invoice_type: str | None

    total_rows: int
    inserted: int
    updated: int
    unchanged: int
    rejected: int

    warnings: list[str]
    errors: list[str]
```

UI không tự tính lại các số này.

---

# 39. DOMAIN EXCEPTIONS

Tạo exception rõ ràng, ví dụ:

```text
InvoiceImportError
UnsupportedWorkbookError
HeaderNotFoundError
ValidationError
DatabaseError
```

Không catch `Exception` rồi bỏ qua silent.

Boundary UI có thể catch generic exception để show friendly message + log stack trace.

---

# 40. DEFINITION OF DONE TOÀN DỰ ÁN

Dự án chỉ được coi là hoàn thành khi:

- [ ] app chạy local;
- [ ] database tự khởi tạo;
- [ ] import được Format A;
- [ ] import được Format B;
- [ ] detect header không hard-code row;
- [ ] multi-file import hoạt động;
- [ ] IDs không mất leading zero;
- [ ] duplicate invoice không được tạo;
- [ ] duplicate file được cảnh báo;
- [ ] re-import cập nhật status khi thay đổi;
- [ ] import audit đầy đủ;
- [ ] invoice search/filter hoạt động;
- [ ] supplier summary hoạt động;
- [ ] dashboard hoạt động;
- [ ] export Excel hoạt động;
- [ ] backup SQLite hoạt động;
- [ ] row lỗi không crash cả batch;
- [ ] test fixture cho cả hai format;
- [ ] test duplicate/reimport;
- [ ] Ruff pass;
- [ ] pytest pass;
- [ ] README hoàn chỉnh;
- [ ] dữ liệu thật không nằm trong Git;
- [ ] không cần internet để chạy app;
- [ ] không có TODO quan trọng bị bỏ lại mà không ghi rõ lý do.

---

# 41. CÁCH CODEX XỬ LÝ KHI GẶP MƠ HỒ

Thứ tự ưu tiên:

1. Business rules trong file này.
2. Dữ liệu thật trong các sample Excel hiện có trong workspace.
3. Test hiện tại.
4. Giải pháp đơn giản nhất vẫn đảm bảo dữ liệu an toàn.
5. Nếu vẫn không thể quyết định mà có nguy cơ làm mất/sai dữ liệu, dừng và hỏi.

Không hỏi chỉ vì:

- tên function;
- tên module;
- UI spacing;
- library phụ trợ nhỏ;
- cấu trúc test;
- implementation detail có thể tự quyết định.

Phải hỏi nếu:

- có hai cách hiểu nghiệp vụ cho cùng một field;
- dedup có nguy cơ gộp hai hóa đơn khác nhau;
- cần thay đổi/migrate dữ liệu user theo hướng destructive;
- sample thực tế mâu thuẫn với schema được mô tả.

---

# 42. WORKFLOW KHI CÓ FILE EXCEL MẪU TRONG WORKSPACE

Nếu workspace có hai file mẫu thật:

1. Không sửa file gốc.
2. Đọc structure:
   - sheets;
   - merged cells;
   - header rows;
   - actual column names;
   - data types.
3. So sánh với spec này.
4. Nếu chỉ có khác biệt format nhỏ:
   - làm importer tolerant;
   - bổ sung test.
5. Nếu khác biệt ảnh hưởng business mapping:
   - ghi rõ phát hiện;
   - hỏi user trước khi đổi rule.
6. Không copy dữ liệu nhạy cảm vào test fixture.
7. Tạo fixture synthetic có cùng schema nhưng dữ liệu giả.

---

# 43. FINAL HANDOFF CỦA CODEX

Khi hoàn thành, trả về summary gồm:

## Implemented

Liệt kê ngắn các tính năng đã hoàn thành.

## Run

Command chính xác để cài và chạy.

## Test

Kết quả:

```text
ruff
pytest
```

## Database

Vị trí database và backup.

## Import

Cách import hai format Excel.

## Known limitations

Chỉ liệt kê limitation thực sự còn tồn tại.

## Next recommended step

Ưu tiên:

```text
XML invoice item import
```

nếu người dùng muốn quản lý nguồn hàng tới cấp mặt hàng.

Không tuyên bố hoàn thành nếu Acceptance Criteria còn fail.

---

# 44. PROMPT KHỞI ĐỘNG NGẮN CHO CODEX

Sau khi đặt file này ở root repository, prompt ban đầu cho Codex chỉ cần:

```text
Read CODEX_PROJECT_SPEC.md completely and treat it as the source of truth.

Build the project phase-by-phase from Phase 0 through Phase 10.
Before each phase, inspect the existing repository and state a short implementation plan.
After each phase, run the relevant tests/lint checks and fix failures before continuing.

If the two real Excel sample files are present in the workspace, inspect them read-only and use them to validate the importer, but never commit real user data. Create synthetic test fixtures matching their structure.

Do not skip phases, do not hard-code header row numbers, and do not create duplicate invoices on re-import.

Proceed autonomously unless a decision could cause incorrect invoice deduplication, destructive data migration, or contradict the business rules in the spec.
```

---

# 45. PROMPT TIẾP TỤC NẾU CODEX DỪNG GIỮA CHỪNG

```text
Re-read CODEX_PROJECT_SPEC.md.

Inspect the current repository and test status.
Determine the first incomplete Phase based on its Acceptance Criteria.
Continue from that Phase only; do not redo completed work unnecessarily.

Run tests and lint after implementation.
Continue sequentially until Phase 10 is complete or until you encounter a blocker that requires a business decision.
```

---

# 46. PROMPT REVIEW CUỐI DỰ ÁN

Khi Codex báo đã xong, chạy một lượt review độc lập bằng prompt:

```text
Perform a final production-readiness review against CODEX_PROJECT_SPEC.md.

Do not add new features.

Check every item in "Definition of Done" and every Acceptance Criteria from Phase 0 through Phase 10.
Look specifically for:
- duplicate invoice bugs;
- leading-zero corruption in tax IDs or invoice numbers;
- incorrect header-row assumptions;
- data-loss risks during re-import;
- missing transaction handling;
- missing import audit;
- Excel export type/format issues;
- unhandled malformed workbooks;
- privacy leaks of citizen IDs;
- slow full-table loading;
- missing database indexes;
- tests that pass without testing the real behavior.

Fix all issues you find.
Then run the full lint/test suite and report exactly what remains incomplete, if anything.
```

---

# 47. NGUYÊN TẮC PHẠM VI

Đây là bản hoàn thiện cho **invoice-level source management**.

Không tự mở rộng sang:

- tồn kho;
- nhập/xuất kho;
- công nợ;
- thanh toán ngân hàng;
- kế toán;
- OCR;
- gọi API cơ quan thuế;
- cloud sync;
- multi-user authentication;
- XML item import;

trước khi core Phase 0–10 ổn định.

Những chức năng đó là roadmap sau.

---

**END OF SPEC**
