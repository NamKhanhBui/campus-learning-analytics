# NK LEARNING — Hệ thống Học tập Trực tuyến THPT & Phân tích Dữ liệu Quy mô Lớn

Nền tảng kết hợp giữa **NK LEARNING LMS** (Hệ thống học tập & luyện thi THPT Khối 10, 11, 12 chuẩn **GDPT 2018** và cấu trúc thi **THPT Quốc gia 2025 — QĐ 764/QĐ-BGDĐT**, nền tảng OLTP PostgreSQL) và **Learning Analytics** (Kho dữ liệu OLAP Kiến trúc Medallion / DuckDB / Parquet).

- Đặc tả kỹ thuật hợp nhất: [SPEC_UNIFIED.md](docs/SPEC_UNIFIED.md)
- Bộ kiểm thử chuẩn & đáp án tính tay: [GOLDEN_TEST_SPEC.md](docs/GOLDEN_TEST_SPEC.md)
- Báo cáo Benchmark 100M sự kiện: [BENCHMARK_REPORT_100M.md](docs/BENCHMARK_REPORT_100M.md)

---

## 1. Tính năng nổi bật trên Cổng Học tập NK LEARNING (`localhost:3000`)

Giao diện tách biệt rõ ràng hai cổng **Học sinh** và **Giáo viên** (không có nút chuyển chéo cổng), hỗ trợ đầy đủ 3 khối lớp **10, 11, 12**:

### Tài khoản & Bảo mật
- **Đăng nhập & Ghi nhớ tài khoản:** Xác thực Argon2id + JWT; ô tick *Ghi nhớ tài khoản* tự điền lại email đã lưu và giữ phiên đăng nhập 7 ngày (`localStorage`), hoặc chỉ lưu trong phiên trình duyệt hiện tại (`sessionStorage`) khi bỏ chọn.
- **Tự đăng ký tài khoản:** Hỗ trợ đăng ký **Học sinh THPT** (chọn Khối 10/11/12, Lớp, Ban học — tự động ghi danh vào các môn cùng khối) hoặc **Giáo viên bộ môn** (từ chối các vai trò quản trị ở API công khai).
- **Quên & Đặt lại mật khẩu:** Quy trình 2 bước cấp mã khôi phục có hiệu lực 15 phút (dùng 1 lần).
- **Thông tin người dùng & Đổi mật khẩu:** Nhấn vào ô **bảng tên** trên thanh header để mở hộp thoại xem hồ sơ cá nhân (MSSV/Lớp/Ban học hoặc Tổ bộ môn, danh sách môn học) và đổi mật khẩu trực tiếp.

### Dành cho Học sinh (3 phân hệ độc lập trên thanh menu ngang)
1. **Học qua Video (`/student/courses`, `/student/learn/...`):** Video bài giảng theo bộ sách (*Kết nối tri thức*, *Chân trời sáng tạo*, *Cánh Diều*) tích hợp **bài tập tương tác trực tiếp theo giây trên video** (dạng Prep).
2. **Luyện tập (`/student/practice`):** Luyện tập theo Môn học, Chương, Bài học và **4 mức độ** (*Nhận biết · Thông hiểu · Vận dụng · Vận dụng cao*); làm câu nào chấm điểm và hiển thị ngay đáp án đúng kèm lời giải thích chi tiết.
3. **Luyện thi (`/student/mock-exams`):** Làm đề **Giữa kỳ**, **Cuối kỳ** (Khối 10, 11, 12) và đề **Thi thử THPT Quốc gia 2025** đủ 3 phần (Trắc nghiệm 4 lựa chọn, Đúng/Sai 4 ý chấm lũy tiến, Trả lời ngắn), đếm giờ phía server, chống gian lận (giám sát thoát tab/fullscreen) và hiển thị popup xác nhận nộp bài trước khi chuyển sang màn hình điểm.

### Dành cho Giáo viên (4 phân hệ trên thanh menu ngang)
1. **Chương trình (`/instructor/curriculum`):** Quản lý bộ sách, chương, bài học và gắn câu hỏi mốc tương tác vào bài giảng video.
2. **Ngân hàng & Kỳ thi (`/instructor/exams`):** Tạo câu hỏi luyện tập theo từng Chương/Bài học và phát hành đề thi bằng **2 cách: gõ tay trực tiếp hoặc nhập từ file Word (`.docx`) / PDF (`.pdf`)**; giám sát phòng thi và nhật ký vi phạm quy chế.
3. **Bảng điểm (`/instructor/grades`):** Theo dõi trực tiếp kết quả tổng hợp từ **Luyện tập**, **Luyện thi** và **Kiểm tra bài học** quy đổi thang điểm `10.00` (tự động đồng bộ mỗi 15 giây ngay khi học sinh hoàn thành).
4. **Học sinh (`/instructor/students`):** Tra cứu danh sách học sinh và tỷ lệ hoàn thành bài học bắt buộc theo từng lớp.

---

## 2. Kiến trúc & Cổng Dịch vụ (Docker Compose)

| Dịch vụ | Công nghệ | Cổng | Chức năng chính |
| :--- | :--- | :---: | :--- |
| **`postgres`** | PostgreSQL 16 | `5432` | CSDL giao dịch 3NF (OLTP LMS, 1.000 HS THPT, ngân hàng đề 2025 & Outbox `telemetry_events`) |
| **`lms-api`** | FastAPI + SQLAlchemy 2 + asyncpg | `8000` | Auth JWT/Argon2id, RBAC, LMS API, Luyện tập, Thi thử 2025, Import `.docx`/`.pdf` & Outbox (`/health`) |
| **`lms-web`** | Next.js 15 (App Router) | `3000` | Giao diện NK LEARNING cho Học sinh & Giáo viên (`/login`, Video, Luyện tập, Luyện thi, Bảng điểm) |
| **`pipeline-worker`** | Python + DuckDB (`8GB`) + PyArrow + `filelock` | — | Xuất Outbox -> Bronze JSONL -> Validate/Dedup Silver Parquet -> Gold Marts |
| **`analytics-api`** | FastAPI + DuckDB (`8GB`) | `8001` | Serving API (`<300ms` P95), Server-side RBAC 5 vai trò (`/health`) |
| **`analytics-web`** | Next.js 15 + Recharts | `3001` | Dashboard Phân tích 5 màn hình + thanh Watermark & duyệt Backfill |

---

## 3. Khởi chạy & Kiểm thử Tự động

### Khởi chạy toàn hệ thống bằng 1 lệnh
```bash
docker compose up --build
```

Sau khi các container ở trạng thái healthy (~30–60s lần đầu build & seed dữ liệu):
- **Cổng Học tập NK LEARNING (LMS):** http://localhost:3000
- **Analytics Dashboard:** http://localhost:3001
- **Swagger LMS API:** http://localhost:8000/docs
- **Swagger Analytics API:** http://localhost:8001/docs

### Chạy Bộ Kiểm thử Tự động 1 Nút bấm (`B1.1`, `B1.2`, `EXAM-2025`, `AC01–AC09`)

```powershell
# Windows PowerShell (chạy trọn bộ B1.1, Auth/Profile, B1.2, EXAM-2025, Gradebook, AC01-AC08, 1M/10M và đối chiếu báo cáo AC09):
.\tests\e2e\run_all_tests.ps1

# Hoặc chạy kèm tái đo trực tiếp benchmark 100 triệu sự kiện:
.\tests\e2e\run_all_tests.ps1 -Full100M
```

```bash
# Linux / macOS / CI:
bash tests/e2e/run_all_tests.sh
# Kèm chạy trực tiếp 100M benchmark:
bash tests/e2e/run_all_tests.sh --full-100m
```

---

## 4. Tài khoản Demo THPT (Seed từ `database/seeds/seed_lms_data.py`)

| Vai trò | Định danh & Phân công | Email đăng nhập | Mật khẩu |
| :--- | :--- | :--- | :--- |
| **Học sinh lớp 10A1** (`student`) | Khối 10 — Tổ Tự nhiên (`K2026`) | `hs26-10a1-001@hs.thpt.edu.vn` | `HocSinh@2026` |
| **Học sinh lớp 12A1** (`student`) | Khối 12 — Tổ Tự nhiên (`K2024`) | `hs26-12a1-001@hs.thpt.edu.vn` | `HocSinh@2026` |
| **Giáo viên Toán 10–11** (`instructor`) | Phụ trách `TOAN10`, `TOAN11` | `gv.toan01@thpt.edu.vn` | `GiaoVien@2026` |
| **Giáo viên Toán 12** (`instructor`) | Phụ trách `TOAN12`, `TIN11`, `TIN12` | `gv.toantin02@thpt.edu.vn` | `GiaoVien@2026` |
| **Ban Giám hiệu / Chuyên viên** (`analyst`) | Xem báo cáo toàn trường (ẩn danh `student_id`) | `analyst@thpt.edu.vn` | `GiaoVien@2026` |
| **Kỹ sư Data Ops** (`data_ops`) | Chỉ truy cập Màn hình 5 (`/ops`, `batch_manifest`, `backfill`, `quarantine`) | `dataops@thpt.edu.vn` | `GiaoVien@2026` |
| **Quản trị viên** (`admin`) | Quản trị toàn hệ thống LMS & cấp tài khoản | `admin@thpt.edu.vn` | `QuanTri@2026` |

---

## 5. Kịch bản Demo Sản phẩm trong 5 Phút

1. **Phút 1 — Học qua Video, Luyện tập & Luyện thi chuẩn 2025 (`localhost:3000`):**
   - Đăng nhập bằng **Học sinh 12A1** (`hs26-12a1-001@hs.thpt.edu.vn`), có thể thử nhấn vào **bảng tên trên header** để xem hồ sơ / đổi mật khẩu hoặc thử đăng ký tài khoản mới.
   - Mở **Học qua Video** (`TOAN12`) xem bài giảng kèm bài tập tương tác theo giây; chuyển sang **Luyện tập** chọn Chương/Bài học & mức độ để xem chấm đáp án tức thì; vào **Luyện thi** mở đề THPT QG 2025 và nộp bài qua popup xác nhận.
2. **Phút 2 — Cổng Giáo viên: Nhập đề Word/PDF & Xem Bảng điểm trực tiếp (`localhost:3000`):**
   - Đăng nhập **Giáo viên Toán 12** (`gv.toantin02@thpt.edu.vn`).
   - Vào **Ngân hàng & Kỳ thi** để tải thử file `.docx`/`.pdf` thêm câu hỏi theo Chương/Bài học hoặc tạo đề thi mới; mở **Bảng điểm** để xem ngay điểm Luyện tập, Luyện thi và Kiểm tra bài học vừa nộp của học sinh.
3. **Phút 3 — Giám sát Medallion Pipeline & Quarantine (`localhost:3001/ops`):**
   - Đăng nhập **Kỹ sư Data Ops** (`dataops@thpt.edu.vn`), mở Màn hình 5 (`/ops`).
   - Quan sát **Phương trình Cân bằng Dữ liệu**, cột **Checkpoint (`Chunk N`)**, trình lọc **7 mã lỗi Quarantine** và thanh **Data Watermark** (`Chốt an toàn` + `Cửa sổ đối soát 7 ngày`).
4. **Phút 4 — Báo cáo Chuyên môn & Toàn trường (`localhost:3001`):**
   - Kiểm chứng phân quyền RBAC giữa **Giáo viên Toán 12** (`gv.toantin02@thpt.edu.vn` — chỉ xem được môn phụ trách, `403` với môn khác) và **Ban Giám hiệu / Chuyên viên** (`analyst@thpt.edu.vn` — xem `/overview`, `/videos`, `/questions` ẩn danh học sinh).
5. **Phút 5 — Kiểm chứng Toàn bộ Hệ thống (`run_all_tests`):**
   - Chạy `.\tests\e2e\run_all_tests.ps1` (hoặc `bash tests/e2e/run_all_tests.sh`) để xác nhận toàn bộ tiêu chí `B1.1`, `B1.2`, `EXAM-2025` và `AC01–AC09` (tới Benchmark 100 triệu sự kiện) đều đạt.
