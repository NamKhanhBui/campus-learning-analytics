# Đặc tả Kỹ thuật Hợp nhất (Unified System Specification)

**Dự án:** Campus Learning Analytics  
**Phiên bản:** 2.1 (Unified)  
**Nguồn hợp nhất:** `ARCHITECTURE.md` (v2.0), `PLAN.md` (v2.0), `DATABASE_SCHEMA.md`, `DATA_CONTRACTS.md` (v1.0.0), `METRICS_DICTIONARY.md`

---

## 1. Kiến trúc Tổng thể & Ngăn xếp Công nghệ

Hệ thống gồm 2 phân hệ tách biệt nhưng liên thông thông qua Outbox Pattern và Data Contracts:

```text
[Bước 1: LMS - OLTP]                                 [Bước 2: Analytics - OLAP]
apps/lms-web (Next.js + Telemetry SDK)               data/raw/ (Bronze - Immutable JSONL/Parquet)
        │ REST API / JWT (Argon2id)                          │ Chunked Validation + Deduplication
        ▼                                                    ▼
apps/lms-api (FastAPI)                               data/clean/events/event_date=YYYY-MM-DD/ (Silver Parquet)
        │ ACID Transactions                                  │   └── data/quarantine/ (Dead-letter Store)
        ▼                                                    ▼
PostgreSQL 3NF (database/)                           data/aggregated/ (Gold Parquet / DuckDB Marts)
  └── telemetry_events (Outbox) ──(Export Worker)──▶         │ Vectorized SQL (max_memory = '8GB')
                                                             ▼
                                                     apps/analytics-api (FastAPI + DuckDB + Course RBAC)
                                                             │ JSON (< 300ms)
                                                             ▼
                                                     apps/analytics-web (Next.js + Tailwind + Shadcn/UI)
```

| Thành phần | Công nghệ chuẩn | Ghi chú |
| :--- | :--- | :--- |
| **LMS Web (`apps/lms-web`)** | Next.js (App Router), TypeScript, Tailwind | Cổng sinh viên/giảng viên + Telemetry SDK (có local buffer offline). |
| **LMS API (`apps/lms-api`)** | Python FastAPI, SQLAlchemy/Psycopg, JWT, Argon2id | Xử lý nghiệp vụ OLTP và ghi đồng thời `telemetry_events` trong cùng transaction. |
| **OLTP DB (`database/`)** | PostgreSQL 16 (chuẩn 3NF) | Single Source of Truth cho người dùng, khóa học, đăng ký và tiến trình. |
| **Pipeline (`pipeline/`)** | Python, DuckDB, PyArrow / Parquet | Stream chunking `50.000–100.000` dòng/chunk, không nạp toàn bộ dataset vào RAM. |
| **Analytics API (`apps/analytics-api`)** | Python FastAPI + DuckDB (embedded) | Thực thi `SET max_memory = '8GB'` và RBAC cấp khóa học (`403 Forbidden`). |
| **Analytics Web (`apps/analytics-web`)** | Next.js, Tailwind, Shadcn/UI, TanStack Query, Recharts, Lucide | 5 màn hình phân tích, hiển thị Watermark và cỡ mẫu đi kèm. |

---

## 2. Cấu trúc Thư mục Monorepo

```text
campus-learning-analytics/
├── .antigravity/
│   └── rules.md                     # Luật kỹ thuật & UI bắt buộc cho Antigravity IDE
├── apps/
│   ├── lms-api/                     # FastAPI OLTP backend + JWT auth + Outbox export worker
│   ├── lms-web/                     # Next.js Student & Instructor Portal + Telemetry SDK
│   ├── analytics-api/               # FastAPI OLAP serving API + DuckDB engine + RBAC middleware
│   └── analytics-web/               # Next.js 5-screen Analytics Dashboard
├── pipeline/                        # Ingestion, validation, quarantine, deduplication, Gold marts, checkpoint & partition lock
├── database/
│   ├── migrations/                  # DDL PostgreSQL 3NF (5 phân hệ) + migration scripts
│   └── seeds/                       # Seed data nền (1.000 SV, 20 khóa, 100 bài học, 50 đề thi)
├── data/                            # Lưu trữ cục bộ tầng Medallion (gitignored)
│   ├── raw/                         # Bronze: batch_{batch_id}/ + manifest.json
│   ├── clean/events/                # Silver: event_date=YYYY-MM-DD/*.parquet
│   ├── aggregated/                  # Gold: Parquet / DuckDB marts
│   └── quarantine/                  # Dead-letter store: batch_{batch_id}_errors.jsonl
├── tests/
│   ├── unit/                        # Unit tests cho LMS, pipeline, metrics
│   └── e2e/                         # Kịch bản nghiệm thu AC01–AC09 & run_all_tests.sh
├── docs/                            # SPEC_UNIFIED.md, GOLDEN_TEST_SPEC.md và các tài liệu thiết kế gốc
└── docker-compose.yml               # Khởi chạy toàn bộ hệ thống bằng 1 lệnh
```

---

## 3. Bảng Ánh xạ Toàn diện: OLTP (PostgreSQL) ↔ OLAP (Parquet / DuckDB)

### 3.1 Ánh xạ Định danh & Thuộc tính Cốt lõi (Canonical Mapping)

| Thực thể / Ngữ cảnh | Nguồn OLTP (PostgreSQL) | Kiểu OLTP | Đích OLAP (Event / Parquet / DuckDB) | Quy tắc chuyển đổi & Bất biến |
| :--- | :--- | :--- | :--- | :--- |
| **Định danh Sinh viên** | `users.user_id` / `student_profiles.student_code` | `UUID` / `VARCHAR(50)` | `studentId` (Event) / `student_id` (`dim_students`) | `users.user_id` là PK nội bộ OLTP. Khi ghi `telemetry_events` và đồng bộ `dim_students`, ánh xạ 1-1 qua `student_profiles.student_code` (ví dụ `student-00123`). Nếu bản ghi thiếu profile, fallback `users.user_id::text`. Tuyệt đối không đưa `email`, `full_name`, `password_hash` sang OLAP. |
| **Lớp sinh hoạt** | `student_profiles.class_name` | `VARCHAR(100)` | `class_code` (`dim_students`, `agg_*`) | Ánh xạ trực tiếp `student_profiles.class_name` → `class_code`. |
| **Ngành & Niên khóa** | `student_profiles.major`, `cohort` | `VARCHAR(100)`, `VARCHAR(20)` | `major`, `cohort` (`dim_students`) | Chuẩn hóa chuỗi cắt khoảng trắng đầu/cuối. |
| **Định danh Khóa học** | `courses.course_id` | `VARCHAR(50)` | `courseId` (Event) / `course_id` (`dim_courses`) | Giữ nguyên mã khóa học (ví dụ `CS101`, `TOAN12`). |
| **Phiên bản Đề cương** | `course_versions.course_version_id` | `VARCHAR(50)` | `versionId` (Event) / `version_id` (`dim_course_versions`, `dim_lessons`, `dim_enrollments`) | Ánh xạ 1-1 `course_version_id` → `version_id`. Không tự ý nâng cấp `enrollment` cũ sang `version_id` mới. |
| **Trạng thái phiên bản** | `course_versions` (bổ sung `is_active BOOLEAN DEFAULT TRUE`) | `BOOLEAN` | `is_active` (`dim_course_versions`) | Bổ sung cột `is_active` vào DDL hoặc suy xuất phiên bản có `effective_from <= CURRENT_DATE` mới nhất theo `course_id`. |
| **Bài học & Loại nội dung** | `lessons.lesson_id`, `lessons.lesson_type` | `VARCHAR(50)`, `VARCHAR(20)` | `lessonId` (Event) / `lesson_id`, `content_type` (`dim_lessons`) | `lessons.lesson_type` (`video`, `quiz`, `reading`) ánh xạ trực tiếp sang `dim_lessons.content_type`. |
| **Thứ tự bài học phẳng** | `modules.order_index` + `lessons.order_index` | `INT` | `order_index` (`dim_lessons`) | Tính thứ tự toàn khóa theo phiên bản: `ROW_NUMBER() OVER (PARTITION BY m.course_version_id ORDER BY m.order_index, l.order_index)`. |
| **Video tài nguyên** | `video_assets.video_id`, `duration_seconds` | `VARCHAR(50)`, `INT` | `video_id`, `duration_seconds` (`dim_lessons`) | `NULL` nếu `content_type != 'video'`. `duration_seconds > 0` bắt buộc khi là `video`. |
| **Đăng ký học** | `enrollments.enrollment_id`, `enrolled_at` | `VARCHAR(50)`, `TIMESTAMPTZ` | `enrollmentId` (Event) / `enrollment_id`, `enrolled_at` (`dim_enrollments`) | `enrolled_at` chuẩn hóa sang UTC ISO-8601. |
| **Thời điểm sự kiện** | `telemetry_events.event_timestamp` | `TIMESTAMPTZ` | `eventTime` (Event) + `event_date` (Partition Silver) | Xuất ra chuỗi UTC ISO-8601 (`Z`). `event_date` tính bằng `CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE)`. |
| **Thời điểm máy chủ nhận** | `telemetry_events.created_at` | `TIMESTAMPTZ` | `receivedAt` (Event) | Xuất ra chuỗi UTC ISO-8601 (`Z`). Dùng cho đối soát/watermark, **không** dùng làm ngày nghiệp vụ. |
| **Mã sự kiện duy nhất** | `telemetry_events.event_id` | `VARCHAR(64)` | `eventId` (Event) | Định dạng chuẩn `evt-<uuid_v4>`. Khóa chính khử trùng lặp toàn cục tại Silver. |

### 3.2 Ánh xạ Tên Bảng Tầng Gold & Vai trò RBAC (Hợp nhất Tên gọi)

| Khái niệm | Tên cũ (`ARCHITECTURE.md`) | Tên chuẩn chính thức (`SPEC_UNIFIED.md` / `METRICS_DICTIONARY.md`) | Grain lưu trữ |
| :--- | :--- | :--- | :--- |
| DAU & hoạt động ngày | `agg_daily_active_students` | **`agg_daily_course_activity`** | `event_date + course_id` |
| Phễu hoàn thành & điểm rơi | `agg_course_progress`, `drop_off_funnel` | **`agg_lesson_completion_funnel`** | `course_id + version_id + lesson_id` |
| Hiệu quả xem video | `agg_video_performance` | **`agg_video_engagement`** | `lesson_id + student_id` |
| Tỷ lệ sai câu hỏi | `agg_question_error_rates` | **`agg_question_statistics`** | `question_id` |
| Sinh viên cần hỗ trợ | `mart_student_intervention_list` | **`mart_need_support_students`** | `enrollment_id` |

**Vai trò RBAC chuẩn (`roles.role_id`):**
- `student`: Chỉ truy cập LMS Portal; không có quyền gọi Analytics API.
- `instructor`: Truy cập LMS Instructor Portal + Analytics API **chỉ trong phạm vi `course_id` được phân công** (`courses.instructor_id = current_user.user_id`).
- `analyst` (hiển thị: *Learning Analyst*): Quyền đọc toàn bộ báo cáo phân tích toàn trường trên Analytics API.
- `data_ops` (hiển thị: *Data Ops*): Chỉ truy cập Màn hình 5 (Vận hành dữ liệu, `batch_manifest`, `quarantine`), không đọc dữ liệu chi tiết sinh viên.
- `admin`: Quản trị hệ thống LMS và phân quyền.

---

## 4. Hợp đồng JSON Xuất từ Outbox `telemetry_events` sang Bronze Layer

### 4.1 Bổ sung bắt buộc tại DDL `database/`
Để bảng `telemetry_events` xuất thẳng ra Bronze Layer mà không phải join ngược phức tạp hay thiếu `lessonId`, bảng `telemetry_events` bổ sung cột `lesson_id`:

```sql
ALTER TABLE telemetry_events
    ADD COLUMN IF NOT EXISTS lesson_id VARCHAR(50) REFERENCES lessons(lesson_id);
```

### 4.2 Cấu trúc JSON Envelope chuẩn xuất sang Bronze (`data/raw/batch_{batch_id}/events.jsonl`)
Mỗi dòng trong tệp JSONL (hoặc bản ghi Parquet) xuất từ `telemetry_events` **bắt buộc** tuân thủ schema `1.0.0` sau:

```json
{
  "eventId": "evt-8f4b23d1-6c12-4e90-9512-32b0a1a09d31",
  "schemaVersion": "1.0.0",
  "enrollmentId": "ENR-2026-0001",
  "studentId": "student-01234",
  "courseId": "course-cs101",
  "versionId": "CS101-2026-V1",
  "lessonId": "lesson-05",
  "eventType": "lesson_completed",
  "eventTime": "2026-10-17T13:30:00Z",
  "receivedAt": "2026-10-18T01:00:00Z",
  "payload": {
    "completionTrigger": "video_finished"
  }
}
```

### 4.3 Hợp đồng `payload` chi tiết cho 5 loại sự kiện (Strict Schema)

| `eventType` | Cấu trúc `payload` bắt buộc | Ràng buộc dữ liệu (Validation Rules) |
| :--- | :--- | :--- |
| **`lesson_opened`** | `{"device": "desktop\|mobile\|tablet", "referrer": "course_outline\|next_button\|direct_link"}` | `lessonId` phải thuộc `versionId` của `enrollmentId`. |
| **`lesson_completed`** | `{"completionTrigger": "scroll_bottom\|video_finished\|quiz_passed"}` | 1 `enrollmentId` + `lessonId` chỉ tính hoàn thành tối đa 1 lần trong metrics. |
| **`video_progress`** | `{"videoId": "vid-cs101-05", "sessionId": "sess-a9b8c7", "positionFromSeconds": 12.0, "positionToSeconds": 24.5, "playedSeconds": 12.5}` | `playedSeconds >= 0`; `0 <= positionFromSeconds <= positionToSeconds <= duration_seconds`. |
| **`question_answered`** | `{"attemptId": "att-20261017-001", "questionId": "q-101-01", "selectedAnswer": "A", "isCorrect": false}` | Cặp `attemptId + questionId` chỉ lấy 1 kết quả cuối; xung đột `isCorrect` đưa bản sau vào Quarantine. |
| **`assessment_submitted`** | `{"attemptId": "att-20261017-001", "score": 8.5, "maxScore": 10.0, "timeSpentSeconds": 1240}` | `maxScore > 0`; `0 <= score <= maxScore`; `timeSpentSeconds >= 0`. |

### 4.4 Mã lỗi Cách ly (`data/quarantine/`)
- `ERR_JSON_INVALID`: Không parse được JSON.
- `ERR_MISSING_REQUIRED_FIELD`: Thiếu trường bắt buộc trong Envelope hoặc Payload.
- `ERR_SCHEMA_VERSION_UNSUPPORTED`: `schemaVersion` khác `"1.0.0"`.
- `ERR_INVALID_TIMESTAMP`: Sai định dạng ISO-8601 UTC hoặc `eventTime > receivedAt`.
- `ERR_FOREIGN_KEY_NOT_FOUND`: `studentId`, `courseId`, `versionId`, `lessonId` hoặc `enrollmentId` không tồn tại trong bảng `dim_*`.
- `ERR_EVENT_CONFLICT`: Cùng `eventId` đã tồn tại ở Silver nhưng payload khác bản ghi trước (giữ bản đầu, cách ly bản sau).
- `ERR_NUMERICAL_OUT_OF_BOUNDS`: `score > maxScore`, `maxScore <= 0`, `playedSeconds < 0`, hoặc `[positionFromSeconds, positionToSeconds]` vượt ngoài `[0, duration_seconds]`.

---

## 5. Quy tắc Xử lý Dữ liệu Lớn (OLAP), Chỉ số & Toàn vẹn

1. **Phương trình Đối soát Cân bằng Dữ liệu (Reconciliation Equation):**
   `Tổng sự kiện nhận = Hợp lệ mới (Silver) + Trùng lặp (Duplicate) + Xung đột (Conflict) + Không hợp lệ (Quarantined)`
2. **Ngày nghiệp vụ & Watermark (Late-Arriving Events):**
   - Quy đổi `event_date` từ `eventTime` (UTC) sang múi giờ `Asia/Ho_Chi_Minh` (UTC+7).
   - **Cửa sổ trễ 7 ngày:** Sự kiện ngày `D` đến vào `D+k` (`1 <= k <= 7`) ghi vào partition `event_date=D` và tự động tính lại bảng Gold ngày `D`. Sự kiện với `k > 7` vẫn lưu vào Silver nhưng gắn cờ `requires_backfill = TRUE`, không tự động sửa Dashboard cho tới khi có job backfill được duyệt.
3. **Idempotency, Checkpoint & Partition Lock:** `batch_manifest` (`PENDING` → `PROCESSING` → `COMPLETED` / `FAILED`) kèm SHA-256 `checksum`, `Partition Lock` chống ghi đè đồng thời.
4. **Ngân sách Bộ nhớ (100M Events):** Stream chunk `50.000–100.000` dòng; DuckDB `SET max_memory = '8GB';`.
5. **Chỉ số Nghiệp vụ (`M01`–`M07`) & Video:**
   - **M01 (DAU):** `COUNT(DISTINCT student_id)` trong `event_date`. Cấm cộng dồn DAU.
   - **M02 (Lesson Completion):** `COUNT(DISTINCT enrollment_id)` có `lesson_completed` hợp lệ.
   - **M03 (Course Completion):** Hoàn thành tất cả bài `is_mandatory = TRUE` của `version_id` thuộc enrollment.
   - **M04 (Completion Rate @ T):** `(Số enrollment hoàn thành đến T / Tổng enrollment tạo đến T) * 100%`. Mẫu số `= 0` → `NULL`.
   - **M05 (Observed Drop-off Point):** Bài học `order_index` cao nhất đã `lesson_opened` của enrollment chưa hoàn thành, có phát sinh hoạt động trước đó nhưng im lặng `>= 7` ngày tính đến `T`.
   - **M06 (Question Error Rate):** `(Tổng isCorrect = false / Tổng câu trả lời hợp lệ) * 100%`, mẫu số `= 0` → `NULL`, hiển thị kèm `total_attempts` và `distinct_students`.
   - **M07 (At-risk Enrollment List):** Chưa hoàn thành khóa, `enrolled_at` cách ngày báo cáo `>= 7` ngày, và 0 sự kiện hợp lệ trong 7 ngày gần nhất.
   - **Video Watch Time vs. Content Coverage:** `WatchTime = SUM(playedSeconds)`; `ContentCoverage = Length(Union([positionFrom, positionTo]) ∩ [0, durationSeconds]) / durationSeconds * 100%` (tối đa `100%`).

---

## 6. Bảo mật & Phân quyền Server-side (RBAC)

- Mật khẩu băm bằng **Argon2id**; xác thực **JWT**.
- `instructor` chỉ xem khóa học được phân công; gọi `course_id` lạ trả về ngay **`403 Forbidden`**.
- `data_ops` chỉ truy cập nhóm endpoint vận hành pipeline (`/api/v1/ops/*`), bị chặn `403 Forbidden` với chi tiết sinh viên.

---

## 7. Lộ trình Triển khai & Tiêu chí Nghiệm thu (`AC01`–`AC09`)

| Giai đoạn | Phạm vi chính | Tiêu chí nghiệm thu bắt buộc |
| :--- | :--- | :--- |
| **B1.1 (Tuần 1)** | DDL PostgreSQL 5 phân hệ, Seed data, FastAPI LMS + Outbox Pattern | Schema 3NF, xuất batch Outbox khớp `DATA_CONTRACTS.md` |
| **B1.2 (Tuần 2)** | Next.js Student/Instructor Portal, Video Player, Quiz, Telemetry SDK | Phát đủ 5 loại sự kiện chuẩn xác, có offline buffer |
| **B2.1 (Tuần 3)** | Ingestion Pipeline, Validation, Quarantine, Deduplication (1M events) | **AC01**, **AC02**, **AC03** |
| **B2.2 (Tuần 4)** | Gold Data Marts, Serving API (`< 300ms`), Dashboard 5 màn hình (10M events) | **AC06**, **AC08** |
| **B2.3 (Tuần 5)** | Cửa sổ trễ 7 ngày, Watermark, Checkpoint/Resume, Partition Lock | **AC04**, **AC05**, **AC07** |
| **B2.4–B2.5 (Tuần 6)** | Stream chunking, tuning Parquet & RAM (`8GB`), Docker Compose, `tests/e2e/run_all_tests.sh` | **AC09** & đạt 100% AC01–AC09 |
