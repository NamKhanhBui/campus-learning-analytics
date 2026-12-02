# Campus Learning Analytics — Antigravity Mandatory Rules

Mọi mã nguồn, truy vấn SQL, pipeline dữ liệu và giao diện UI sinh ra trong dự án này **bắt buộc** tuân thủ tuyệt đối các quy tắc dưới đây và khớp với `docs/SPEC_UNIFIED.md`.

---

## 1. Cấu trúc Monorepo & Ranh giới Thư mục

- `apps/lms-api/` — FastAPI OLTP backend & Outbox Export Worker.
- `apps/lms-web/` — Next.js LMS Portal & Telemetry SDK.
- `apps/analytics-api/` — FastAPI OLAP serving API + DuckDB + RBAC middleware.
- `apps/analytics-web/` — Next.js Analytics Dashboard (5 màn hình).
- `pipeline/` — Ingestion, validation, quarantine, deduplication, Gold aggregation, checkpoint & partition lock.
- `database/` — PostgreSQL 3NF DDL migrations & seed scripts.
- `tests/e2e/` — Bộ kiểm thử nghiệm thu `AC01`–`AC09` (`run_all_tests.sh`).
- **Không** trộn logic truy vấn OLAP/DuckDB vào `apps/lms-api` và **không** để `apps/analytics-api` đọc trực tiếp database OLTP PostgreSQL để phục vụ dashboard.

---

## 2. Quy tắc Kỹ thuật & Data Engineering (Bắt buộc)

### 2.1 Thời gian & Ngày Nghiệp vụ (Timezone Invariant)
- Mọi ngày nghiệp vụ (`event_date`) **bắt buộc** quy đổi từ `eventTime` (UTC) sang múi giờ **`Asia/Ho_Chi_Minh` (UTC+7)**:
  - DuckDB SQL: `CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE)`
- **Cấm tuyệt đối** dùng `receivedAt` (`created_at`) để tính `event_date` hoặc các chỉ số theo ngày.
- Mọi timestamp lưu trong Outbox JSON (`eventTime`, `receivedAt`) phải là chuỗi **ISO-8601 UTC có hậu tố `Z`**, thỏa `eventTime <= receivedAt`.

### 2.2 Toàn vẹn Số học & Chỉ số (Metrics Invariants)
- **Mẫu số bằng 0:** Mọi phép chia tính tỷ lệ (Completion Rate, Error Rate, Content Coverage) khi mẫu số `= 0` **bắt buộc** trả về `NULL` (dùng `NULLIF(denominator, 0)` trong SQL; UI hiển thị `"N/A"` hoặc `"Không có dữ liệu"`). Cấm để phát sinh lỗi `DivisionByZero`.
- **Cấm cộng dồn DAU:** Chỉ số sinh viên hoạt động (`COUNT(DISTINCT student_id)`) **không** có tính cộng dồn. Cấm lấy `SUM(dau_count)` theo ngày để tính WAU/MAU hoặc khoảng thời gian tùy chọn; bắt buộc tính lại `COUNT(DISTINCT student_id)` từ dữ liệu sự kiện/Silver trên toàn khoảng lọc.
- **Video Content Coverage:** Tính bằng độ dài hợp các khoảng `[positionFromSeconds, positionToSeconds]` giao với `[0, duration_seconds]`, **chặn trần tuyệt đối ở `100%`** (không bao giờ vượt quá `duration_seconds`).
- **Cỡ mẫu câu hỏi (M06):** Mọi endpoint và bảng hiển thị `error_rate` bắt buộc đi kèm `total_attempts` và `distinct_students`.

### 2.3 Ngân sách Bộ nhớ & Xử lý Dữ liệu Lớn (100M Events)
- **Cấm tuyệt đối** nạp toàn bộ dataset sự kiện vào RAM. Mọi luồng ingestion/aggregation phải đọc theo chunk **`50.000–100.000` dòng/chunk**.
- Mọi kết nối **DuckDB** trong `pipeline/` và `apps/analytics-api/` **bắt buộc** khởi tạo với cấu hình:
  ```sql
  SET max_memory = '8GB';
  ```
- Bắt buộc duy trì phương trình đối soát cho mỗi batch:
  `total_received == valid_clean + duplicate_ignored + conflict_quarantined + invalid_quarantined`.
- Sự kiện trễ `<= 7` ngày cập nhật partition `event_date=D` dưới bảo vệ của **Partition Lock**; sự kiện trễ `> 7` ngày đánh dấu `requires_backfill = TRUE` và không tự làm biến động số liệu dashboard.

### 2.4 Bảo mật & Phân quyền RBAC (Server-side Enforcement)
- Middleware tại `apps/analytics-api` phải giải mã JWT và xác định vai trò (`instructor`, `analyst`, `data_ops`, `admin`).
- Khi `role == 'instructor'`:
  - Tự động áp dụng bộ lọc `course_id IN (assigned_courses)`.
  - Nếu request yêu cầu cụ thể một `course_id` không nằm trong danh sách giảng viên phụ trách, API **bắt buộc trả ngay mã lỗi HTTP `403 Forbidden`**.
- Mật khẩu OLTP băm bằng **Argon2id**. Dữ liệu OLAP chỉ dùng định danh giả lập/mã nghiệp vụ (`studentId`, `courseId`), cấm đưa PII (`email`, `full_name`) vào Parquet/Dashboard.

---

## 3. Quy tắc Thiết kế Giao diện UI ("Anti-AI Slop")

Áp dụng cho toàn bộ giao diện thuộc `apps/lms-web` và `apps/analytics-web`.

### 3.1 Danh sách CẤM TUYỆT ĐỐI (Zero Tolerance)
- **CẤM** dùng gradient màu tím–xanh (`bg-gradient-to-r from-purple-... to-blue-...`) ở hero, header, card, badge hay nút bấm.
- **CẤM** dùng emoji trong văn bản UI, tiêu đề, nhãn trạng thái, bảng dữ liệu hoặc nút bấm.
- **CẤM** viết tiêu đề marketing sáo rỗng kiểu AI. Dùng ngôn ngữ nghiệp vụ trực diện, chính xác.
- **CẤM** dùng card bo góc quá đà (`rounded-2xl`, `rounded-3xl`) kèm đổ bóng nặng (`shadow-lg`, `shadow-xl`, `shadow-2xl`).

### 3.2 Hệ thống Thiết kế Bắt buộc (Linear / Stripe Aesthetic)
- **Typography:** **`Be Vietnam Pro`** (UI/body/headings) + **`JetBrains Mono`** kèm **`tabular-nums`** (`font-variant-numeric: tabular-nums`) cho mọi con số, phần trăm, thời lượng, ngày giờ, ID.
- **Bảng màu trung tính tối giản:**
  - Nền trang chính: `#FAFAFA`
  - Bề mặt: `#FFFFFF`
  - Đường viền mảnh: `1px solid #E2E8F0`
  - Văn bản chính: `#0F172A`
  - **Màu nhấn duy nhất:** `#1E3A8A` hoặc `#0F766E`
- **Iconography:** Chỉ dùng **`lucide-react`** với **`strokeWidth={1.5}`**.

---

## 4. Quy tắc Kiểm chứng trước khi Kết thúc Task

- Không báo hoàn thành nếu chưa chạy test/build thực tế cho phần vừa sửa (`pytest`, `tsc --noEmit`, `npm run build`, hoặc `tests/e2e/run_all_tests.sh`).
- Mọi thay đổi liên quan đến schema, payload sự kiện hoặc công thức chỉ số phải đối chiếu khớp 100% với `docs/SPEC_UNIFIED.md`.
