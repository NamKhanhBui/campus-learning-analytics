# Đặc tả Bộ Kiểm thử Golden Dataset (Golden Test Specification — AC01–AC09)

**Dự án:** Campus Learning Analytics (Ngữ cảnh trường THPT)  
**Tài liệu tham chiếu:** `docs/SPEC_UNIFIED.md`, `docs/DATA_CONTRACTS.md`, `docs/METRICS_DICTIONARY.md`  
**Dữ liệu & Script kiểm chứng:** `tests/e2e/golden_dataset.json`, `tests/e2e/verify_golden_dataset.py`  
**Ngày chốt báo cáo chuẩn ($T$):** `2026-10-20` (tính đến `2026-10-20T23:59:59+07:00` = `2026-10-20T16:59:59Z`)  
**Độ chính xác số học:** Làm tròn **2 chữ số thập phân** (`0.00`); mẫu số bằng `0` trả về `NULL` (UI hiển thị `N/A` / `Không có dữ liệu`).

---

## 1. Dữ liệu Danh mục Nền (Golden Reference Dimensions)

### 1.1 Học sinh (`dim_students`)
| `student_id` | `class_code` | `major` | `cohort` | Ghi chú kiểm thử |
| :--- | :--- | :--- | :--- | :--- |
| `hs-01` | `12A1` | `Toan-Tin` | `K2026` | Học 2 môn (`TOAN12`, `TIN12`), tua lại video, làm quiz 2 lần |
| `hs-02` | `12A1` | `Toan-Tin` | `K2026` | Dừng học từ `2026-10-10` tại `toan12-l2` (Drop-off + At-risk) |
| `hs-03` | `12A1` | `Toan-Tin` | `K2026` | Mới học `2026-10-18` (2 ngày trước $T$ → chưa At-risk), xem video rời rạc |
| `hs-04` | `12A2` | `KhoaHocTuNhien` | `K2026` | Đăng ký `2026-10-16` (4 ngày $< 7$ ngày) → không vào At-risk |
| `hs-05` | `12A2` | `KhoaHocTuNhien` | `K2026` | Đăng ký `2026-10-02` (18 ngày $\ge 7$ ngày), 0 sự kiện → At-risk (không tính Drop-off M05) |
| `hs-06` | `12A2` | `KhoaHocTuNhien` | `K2026` | Hoàn thành `TIN12` qua 2 lượt làm quiz (`att-tin-02` trượt, `att-tin-03` đạt) |

### 1.2 Khóa học, Bài học & Câu hỏi (`dim_courses`, `dim_lessons`, `dim_questions`)
- **`TOAN12`** (`TOAN12-2026-V1`, `instructor_id="gv-toan-01"`):
  - `toan12-l1` (`order_index=1`, `video`, `is_mandatory=true`, `vid-toan12-01`, `duration_seconds=300`)
  - `toan12-l2` (`order_index=2`, `reading`, `is_mandatory=true`)
  - `toan12-l3` (`order_index=3`, `quiz`, `is_mandatory=true`, gồm câu hỏi `q-toan-01`, `q-toan-02`, `q-toan-03`)
  - `toan12-l4` (`order_index=4`, `reading`, **`is_mandatory=false`** — bài tự chọn không tính vào điều kiện tốt nghiệp M03)
- **`TIN12`** (`TIN12-2026-V1`, `instructor_id="gv-tin-01"`):
  - `tin12-l1` (`order_index=1`, `video`, `is_mandatory=true`, `vid-tin12-01`, `duration_seconds=200`)
  - `tin12-l2` (`order_index=2`, `quiz`, `is_mandatory=true`, gồm câu hỏi `q-tin-01`)
- **`LY12`** (`LY12-2026-V1`, `instructor_id="gv-ly-01"`):
  - `ly12-l1` (`order_index=1`, `video`, `is_mandatory=true`, `vid-ly12-01`, `duration_seconds=180`)
  - **0 enrollment** → Kiểm chứng trường hợp mẫu số bằng `0` (`CompletionRate = NULL`).

### 1.3 Đăng ký học (`dim_enrollments`)
| `enrollment_id` | `student_id` | `course_id` | `version_id` | `enrolled_at` (UTC) | Số ngày đến `2026-10-20` |
| :--- | :--- | :--- | :--- | :--- | ---: |
| `enr-01` | `hs-01` | `TOAN12` | `TOAN12-2026-V1` | `2026-10-01T01:00:00Z` | 19 |
| `enr-02` | `hs-02` | `TOAN12` | `TOAN12-2026-V1` | `2026-10-01T01:00:00Z` | 19 |
| `enr-03` | `hs-03` | `TOAN12` | `TOAN12-2026-V1` | `2026-10-05T01:00:00Z` | 15 |
| `enr-04` | `hs-04` | `TOAN12` | `TOAN12-2026-V1` | `2026-10-16T01:00:00Z` | 4 |
| `enr-05` | `hs-05` | `TOAN12` | `TOAN12-2026-V1` | `2026-10-02T01:00:00Z` | 18 |
| `enr-06` | `hs-01` | `TIN12` | `TIN12-2026-V1` | `2026-10-10T01:00:00Z` | 10 |
| `enr-07` | `hs-06` | `TIN12` | `TIN12-2026-V1` | `2026-10-10T01:00:00Z` | 10 |

---

## 2. AC01 — Bộ dữ liệu 43 sự kiện & Đáp án tính tay (M01–M07, Video)

### 2.1 Phân bổ 43 sự kiện theo `eventType` (lưu đầy đủ tại `tests/e2e/golden_dataset.json`)
- `lesson_opened`: **11** (`evt-001, 004, 005, 012, 016, 019, 021, 029, 033, 036, 038`)
- `video_progress`: **10** (`evt-002, 006, 007, 008, 009, 013, 014, 017, 034, 035`)
- `question_answered`: **8** (`evt-022, 023, 025, 026, 030, 037, 039, 041`)
- `assessment_submitted`: **5** (`evt-024, 027, 031, 040, 042`)
- `lesson_completed`: **9** (`evt-003, 010, 011, 015, 018, 020, 028, 032, 043`)
- **Tổng AC01:** `43` sự kiện sạch (`43 = 43 + 0 + 0 + 0`).

**Các mốc biên múi giờ UTC → `Asia/Ho_Chi_Minh` (UTC+7) được cài sẵn trong AC01:**
- `evt-005..evt-011`: `eventTime` trong khoảng `2026-10-14T18:00:00Z` – `18:10:00Z` = `2026-10-15 01:00 – 01:10 +07:00` → **`event_date = 2026-10-15`** (không phải `2026-10-14`).
- `evt-016..evt-018`: `2026-10-15T16:30:00Z` – `16:34:00Z` = `2026-10-15 23:30 – 23:34 +07:00` → **`event_date = 2026-10-15`**.
- `evt-019..evt-020`: `2026-10-15T17:30:00Z` – `17:40:00Z` = `2026-10-16 00:30 – 00:40 +07:00` → **`event_date = 2026-10-16`**.

### 2.2 Bảng đáp án tính tay kỳ vọng cho AC01

#### M01: Daily Active Users (DAU) & Tính không cộng dồn
| Ngày nghiệp vụ (`Asia/Ho_Chi_Minh`) | Học sinh duy nhất | `DAU` (Toàn trường) | `DAU` (`TOAN12`) | `DAU` (`TIN12`) |
| :--- | :--- | ---: | ---: | ---: |
| `2026-10-10` | `hs-02` | `1` | `1` | `0` |
| `2026-10-15` | `hs-01`, `hs-06` | `2` | `1` | `2` |
| `2026-10-16` | `hs-01` | `1` | `1` | `1` |
| `2026-10-18` | `hs-03`, `hs-06` | `2` | `1` | `1` |
| **Tổng cộng dồn ngây thơ (CẤM)** | — | `1 + 2 + 1 + 2 = 6` | — | — |
| **Distinct toàn cửa sổ `[10/10..20/10]` (ĐÚNG)** | `hs-01, hs-02, hs-03, hs-06` | **`4`** | **`3`** | **`2`** |

#### M02: Lesson Completion Count (Khử lặp theo `enrollment_id`)
| `lesson_id` | Danh sách `enrollment_id` hoàn thành | `LessonCompleted` | Ghi chú |
| :--- | :--- | ---: | :--- |
| `toan12-l1` | `enr-01`, `enr-02` | **`2`** | `enr-01` gửi 2 event (`evt-010`, `evt-011`) chỉ đếm **1** |
| `toan12-l2` | `enr-01` | **`1`** | |
| `toan12-l3` | `enr-01` | **`1`** | |
| `toan12-l4` | — | **`0`** | Bài tự chọn |
| `tin12-l1` | `enr-01` (`enr-06`), `enr-06` (`enr-07`) → `enr-06`, `enr-07` | **`2`** | |
| `tin12-l2` | `enr-06`, `enr-07` | **`2`** | |

#### M03 & M04: Course Completion & Completion Rate @ `2026-10-20`
| `course_id` | Số enrollment hoàn thành | Tổng enrollment | `CompletionRate` (%) | Ghi chú |
| :--- | ---: | ---: | ---: | :--- |
| `TOAN12` | `1` (`enr-01`) | `5` (`enr-01..05`) | **`20.00%`** | `1 / 5 * 100 = 20.00`; `enr-01` không cần học `toan12-l4` |
| `TIN12` | `2` (`enr-06`, `enr-07`) | `2` (`enr-06..07`) | **`100.00%`** | `2 / 2 * 100 = 100.00` |
| `LY12` | `0` | `0` | **`NULL`** (`N/A`) | **Mẫu số bằng `0`** → trả `NULL`, không chia 0 |

#### M05: Observed Drop-off Point & M07: At-risk Enrollment List (tại `2026-10-20`)
| `enrollment_id` | `student_id` | `class_code` | `course_id` | `enrolled` (ngày) | `last_active_date` | `days_inactive` | `Drop-off` (M05) | `At-risk` (M07) |
| :--- | :--- | :--- | :--- | ---: | :--- | ---: | :--- | :--- |
| `enr-02` | `hs-02` | `12A1` | `TOAN12` | 19 | `2026-10-10` | `10` | **`toan12-l2`** | **Có** |
| `enr-03` | `hs-03` | `12A1` | `TOAN12` | 15 | `2026-10-18` | `2` | Không (`< 7` ngày) | Không (`< 7` ngày) |
| `enr-04` | `hs-04` | `12A2` | `TOAN12` | 4 | `NULL` | `4` | Không (chưa học) | Không (`enrolled < 7` ngày) |
| `enr-05` | `hs-05` | `12A2` | `TOAN12` | 18 | `NULL` | `18` | Không (0 event) | **Có** (`last_opened=NULL`) |

#### M06: Question Error Rate
| `question_id` | Lượt sai | `total_attempts` | `distinct_students` | `ErrorRate` (%) | Công thức tính tay |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `q-toan-01` | `2` (`att-t-01`, `att-t-03`) | `3` | `2` (`hs-01`, `hs-03`) | **`66.67%`** | `2 / 3 * 100 = 66.666...` → `66.67` |
| `q-toan-02` | `0` | `2` | `1` (`hs-01`) | **`0.00%`** | `0 / 2 * 100 = 0.00` |
| `q-toan-03` | `0` | `0` | `0` | **`NULL`** (`N/A`) | **Mẫu số bằng `0`** → trả `NULL` |
| `q-tin-01` | `1` (`att-tin-02`) | `3` | `2` (`hs-01`, `hs-06`) | **`33.33%`** | `1 / 3 * 100 = 33.333...` → `33.33` |

#### Video Engagement: `Watch Time` vs `Content Coverage`
| `(lesson_id, student_id)` | Các khoảng `[from, to]` & `playedSeconds` | `duration` (s) | `WatchTime` (s) | Hợp khoảng phủ (s) | `ContentCoverage` (%) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `toan12-l1 \| hs-01` | `[0,120](120) + [120,210](90) + [60,180](120) + [210,270](60)` | `300.00` | **`390.00`** | `[0, 270] = 270.00` | **`90.00%`** |
| `toan12-l1 \| hs-02` | `[0,90](90)` | `300.00` | **`90.00`** | `[0, 90] = 90.00` | **`30.00%`** |
| `toan12-l1 \| hs-03` | `[0,100](100) + [200,250](50)` (rời rạc) | `300.00` | **`150.00`** | `100 + 50 = 150.00` | **`50.00%`** |
| `tin12-l1 \| hs-01` | `[0,200](200) + [0,100](100)` (tua lại full) | `200.00` | **`300.00`** | `[0, 200] = 200.00` | **`100.00%`** (chặn trần) |
| `tin12-l1 \| hs-06` | `[0,150](150)` | `200.00` | **`150.00`** | `[0, 150] = 150.00` | **`75.00%`** |

---

## 3. AC02 — Kịch bản Idempotency & Phương trình Đối soát

- **Thao tác:** Nạp lại nguyên vẹn batch 43 sự kiện của AC01 (`batch-ac02-replay`) vào tầng Silver đã có sẵn 43 bản ghi.
- **Kết quả kỳ vọng:**
  - `total_received = 43`
  - `valid_clean = 0`
  - `duplicate_ignored = 43`
  - `conflict_quarantined = 0`
  - `invalid_quarantined = 0`
  - Phương trình đối soát: `43 = 0 + 43 + 0 + 0` (Đạt).
  - Số bản ghi tầng Silver giữ nguyên **`43`**, toàn bộ chỉ số M01–M07 không thay đổi.

---

## 4. AC03 — Xung đột `eventId` & Toàn bộ 7 Mã lỗi Quarantine

Nạp `ac03_batch_lines` (**9 dòng**) vào Silver sau AC02:

| Dòng | `eventId` | Mô tả lỗi / tình huống | Phân loại kết quả | Mã Quarantine |
| ---: | :--- | :--- | :--- | :--- |
| `0` | `evt-001` | Y hệt bản ghi `evt-001` trong Silver | `duplicate_ignored` | — |
| `1` | `evt-001` | Cùng `eventId` nhưng đổi `payload.device="mobile"` | `conflict_quarantined` | **`ERR_EVENT_CONFLICT`** |
| `2` | *(hỏng)* | JSON cắt cụt không parse được | `invalid_quarantined` | **`ERR_JSON_INVALID`** |
| `3` | `evt-q-missing` | Thiếu trường bắt buộc `studentId` | `invalid_quarantined` | **`ERR_MISSING_REQUIRED_FIELD`** |
| `4` | `evt-q-schema` | `schemaVersion = "2.0.0"` | `invalid_quarantined` | **`ERR_SCHEMA_VERSION_UNSUPPORTED`** |
| `5` | `evt-q-time` | `eventTime` (`12:00Z`) $>$ `receivedAt` (`09:00Z`) | `invalid_quarantined` | **`ERR_INVALID_TIMESTAMP`** |
| `6` | `evt-q-fk` | `studentId="hs-999"`, `enrollmentId="enr-999"` không tồn tại | `invalid_quarantined` | **`ERR_FOREIGN_KEY_NOT_FOUND`** |
| `7` | `evt-q-oob` | `positionToSeconds = 350.0` $>$ `duration_seconds = 300` | `invalid_quarantined` | **`ERR_NUMERICAL_OUT_OF_BOUNDS`** |
| `8` | `evt-ac03-new-1` | Sự kiện hợp lệ mới (`hs-03` mở `toan12-l4` ngày `2026-10-19`) | `valid_clean` | — |

- **Phương trình đối soát AC03:** `9 = 1 + 1 + 1 + 6` (Đạt). Silver giữ nguyên `evt-001` bản đầu (`device="desktop"`), tổng Silver tăng lên `44`.

---

## 5. AC04 — Dữ liệu Đến muộn (D+2 trong cửa sổ 7 ngày vs. D+9 quá hạn)

Chạy khi Watermark / ngày xử lý là `2026-10-20` với 2 sự kiện tại `ac04_late_events`:
1. **`evt-late-d2`** (`enr-02`, `hs-02`, `toan12-l2`, `lesson_completed`):
   - `eventTime = 2026-10-18T09:00:00Z` (`2026-10-18 +07`), `receivedAt = 2026-10-20T03:00:00Z` (`2026-10-20 +07`).
   - Độ trễ: `k = 2 <= 7` ngày → Ghi vào partition `event_date=2026-10-18`, **`requires_backfill = false`**.
   - **Tác động Gold kỳ vọng:**
     - `DAU(2026-10-18)` tăng từ `2` lên **`3`** (`hs-03`, `hs-06`, `hs-02`).
     - `LessonCompleted(toan12-l2)` tăng từ `1` lên **`2`**.
     - `enr-02` có `last_active_date = 2026-10-18` (`days_inactive = 2 < 7`) → **thoát khỏi `at_risk` và `drop_off`**.
2. **`evt-late-d9`** (`enr-05`, `hs-05`, `toan12-l1`, `lesson_opened`):
   - `eventTime = 2026-10-11T03:00:00Z` (`2026-10-11 +07`), `receivedAt = 2026-10-20T03:00:00Z`.
   - Độ trễ: `k = 9 > 7` ngày → Ghi vào Silver `event_date=2026-10-11` với **`requires_backfill = true`**.
   - **Tác động Gold kỳ vọng:** **Không** tạo dòng `2026-10-11` trên bảng Gold `agg_daily_course_activity`; `enr-05` vẫn nằm trong `at_risk` cho tới khi job backfill được phê duyệt.

---

## 6. AC05 — Ngắt Tiến trình Giữa chừng & Phục hồi Checkpoint

- **Thiết lập:** Batch `10` sự kiện (`evt-001..evt-010`), `chunk_size = 4` (3 chunk: `[4, 4, 2]`).
- **Kịch bản lỗi:**
  1. Chunk 1 (`4` dòng) ghi Silver thành công → `checkpoint.last_committed_chunk = 1`.
  2. Chunk 2 đang ghi file `.tmp` thì tiến trình bị `SIGKILL` / ngắt đột ngột → `batch_manifest.status = FAILED`.
  3. Khởi động lại pipeline với cùng `batch_id`:
     - Dọn file `.tmp` chưa commit của Chunk 2.
     - Đọc checkpoint, bỏ qua Chunk 1, xử lý lại từ Chunk 2 và Chunk 3.
- **Kết quả kỳ vọng:** `batch_manifest.status = COMPLETED`; tổng số bản ghi Silver đúng bằng **`10`** (`0` trùng lặp, `0` mất dòng).

---

## 7. AC06 — Kiểm chứng `Watch Time` vs `Content Coverage`

- `toan12-l1 | hs-01` (`duration = 300.00s`): `WatchTime = 390.00s` (`130.00%` duration), `ContentCoverage = 90.00%` (do đoạn `[60, 180]` chồng lấn phần đã xem).
- `tin12-l1 | hs-01` (`duration = 200.00s`): `WatchTime = 300.00s` (`150.00%` duration), `ContentCoverage = 100.00%` (**không** thành `150.00%`).
- Bản ghi vi phạm `positionToSeconds = 350.0 > 300.0` (`evt-q-oob`) bị chặn và đưa vào Quarantine với mã `ERR_NUMERICAL_OUT_OF_BOUNDS`.

---

## 8. AC07 — Chạy Song song 2 Job & Partition Lock

- **Thiết lập:** `Job-A` (100 sự kiện) và `Job-B` (100 sự kiện) cùng chạy đồng thời vào partition `event_date=2026-10-15`.
- **Kịch bản kiểm chứng:**
  - `Job-A` giữ lock `locks/event_date=2026-10-15.lock`; `Job-B` chờ giải phóng lock (hoặc retry với backoff) rồi mới ghi.
  - Không xảy ra race condition ghi đè file Parquet hay mất dữ liệu.
- **Kết quả kỳ vọng:** Tổng số sự kiện trong `event_date=2026-10-15` bằng **`200`** (khi `eventId` rời nhau), đối soát cả 2 batch khớp `100%`.

---

## 9. AC08 — Kiểm thử Phân quyền Server-side RBAC

| Vai trò (JWT) | Người dùng | Endpoint gọi | HTTP Status kỳ vọng | Hành vi bắt buộc |
| :--- | :--- | :--- | :---: | :--- |
| `instructor` | `gv-toan-01` (phụ trách `TOAN12`) | `GET /api/v1/courses/TOAN12/overview` | **`200 OK`** | Trả dữ liệu `TOAN12` |
| `instructor` | `gv-toan-01` (phụ trách `TOAN12`) | `GET /api/v1/courses/TIN12/overview` | **`403 Forbidden`** | Chặn ngay tại server; cấm trả `200` rỗng |
| `instructor` | `gv-toan-01` | `GET /api/v1/courses/TOAN12/at-risk` | **`200 OK`** | Chỉ trả SV thuộc `TOAN12` |
| `analyst` | `chuyen-vien-01` | `GET /api/v1/overview` | **`200 OK`** | Toàn trường, chỉ có `student_id` ẩn danh (không PII) |
| `data_ops` | `van-hanh-01` | `GET /api/v1/ops/batches` | **`200 OK`** | Xem `batch_manifest` & `quarantine` |
| `data_ops` | `van-hanh-01` | `GET /api/v1/courses/TOAN12/at-risk` | **`403 Forbidden`** | Không được đọc dữ liệu chi tiết học sinh |
| `student` | `hs-01` | `GET /api/v1/courses/TOAN12/overview` | **`403 Forbidden`** | Học sinh không có quyền truy cập Analytics API |

---

## 10. AC09 — Benchmark Quy mô Đích 100M Sự kiện & Độ trễ API

| Chỉ tiêu Benchmark | Ngưỡng nghiệm thu bắt buộc | Cách đo kiểm |
| :--- | :--- | :--- |
| **Tổng khối lượng dữ liệu** | `100,000,000` sự kiện (`100M`) | Sinh bằng Data Generator có seed cố định |
| **Giới hạn bộ nhớ DuckDB** | `SET max_memory = '8GB'` | Cấu hình cứng tại kết nối DuckDB |
| **RAM đỉnh quá trình Ingestion/Agg** | `<= 8.00 GB` (chunk `50,000–100,000` dòng) | Đo Peak RSS (`psutil` / `/usr/bin/time -v` / `docker stats`) |
| **Độ trễ Serving API (Gold Marts)** | **`p95 < 300.00 ms`** trên cả 5 màn hình | Đo tải thực tế với `locust` / `k6` / `pytest-benchmark` |
| **Báo cáo đầu ra** | File `docs/BENCHMARK_100M.md` | Ghi nhận: Ingestion time, throughput (`events/s`), Peak RAM (`GB`), dung lượng Bronze/Silver/Gold (`GB`), `p50/p95/p99` API |

---

## 11. Cách chạy Script Kiểm chứng

```bash
python tests/e2e/verify_golden_dataset.py
```
Kỳ vọng stdout kết thúc bằng: `ALL GOLDEN DATASET ASSERTIONS PASSED (AC01-AC07).`
