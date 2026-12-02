# Task Breakdown: Luyện tập & Phòng Thi thử THPT 2025 (V1)

> Theo dõi quy trình triển khai từng lát cắt dọc (Vertical Slices) với TDD (`Red -> Green -> Refactor`). Chi tiết kiến trúc xem tại [tasks/plan.md](plan.md).

---

## Phase 1: Foundation (`question-bank-2025` & Scoring Engine)

### Task 1: Schema Migration `003`, ORM Models & Seed Đề/Ngân hàng 2025 & Video Checkpoints
**Description:** Bổ sung 9 bảng mới cho ngân hàng câu hỏi 3 dạng thức, phiên luyện tập, điểm dừng bài tập tương tác trong video (`video_checkpoints`, `video_checkpoint_attempts`), mẫu đề thi thử 2025, phiên thi thử và log chống gian lận vào PostgreSQL DDL + ORM SQLAlchemy 2.0, đồng thời tạo seed ngân hàng câu hỏi, đề thi thử mẫu đầy đủ số lượng câu theo Quyết định `764/QĐ-BGDĐT` (`TOAN12`, `LY12`, `HOA12`, `SINH12`, `SU12`, `TIN12`, `GDKTPL11`, `ANH12`) và các mốc bài tập tương tác mẫu cho video bài giảng.
- **Acceptance criteria:**
  - [x] Migration `003_practice_and_mock_exam_2025.sql` thực thi sạch trên SQLite (qua `Base.metadata.create_all`) và PostgreSQL DDL (idempotent `IF NOT EXISTS`).
  - [x] Đủ bảng câu hỏi mẫu 3 dạng thức cho các môn THPT 2025 (`TOAN12`: `12+4+6` = 22 câu / 90p; `LY12`, `HOA12`, `SINH12`: `18+4+6` = 28 câu / 50p; `SU12`, `GDKTPL11`: `24+4` = 28 câu / 50p; `TIN12`: `24+6` gồm 2 chung + 2 KHMT + 2 THUD / 50p; `ANH12`: `40` câu / 50p) và seed tối thiểu 3 checkpoint tương tác cho video bài giảng mẫu (`TOAN12`, `LY12`, `ANH12`).
  - [x] Không phá vỡ bất kỳ bảng/cột hiện có nào trong `001` & `002`.
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_lms_b1_1.py -v`
- **Dependencies:** None
- **Files likely touched:**
  - `database/ddl/003_practice_and_mock_exam_2025.sql`
  - `apps/lms-api/app/models/exam_2025.py`
  - `apps/lms-api/app/models/__init__.py`
  - `database/seeds/seed_exam_2025.py`
  - `database/seeds/seed_lms_data.py`
- **Estimated scope:** Medium (5 files)

### Task 2: Dịch vụ Chấm điểm Chuẩn QĐ 764/QĐ-BGDĐT & TDD Unit Tests
**Description:** Cài đặt logic xác thực định dạng câu hỏi 3 dạng và bộ chấm điểm chính xác theo Quyết định 764/QĐ-BGDĐT (Phần I `0.25đ`, Phần II thang lũy tiến `{0:0, 1:0.1, 2:0.25, 3:0.5, 4:1.0}`, Phần III `0.5đ` Toán vs `0.25đ` môn khác với chuẩn hóa dấu `,`/`.`, và chọn 1 trong 2 định hướng Tin học).
- **Acceptance criteria:**
  - [x] Chấm Phần II đạt chính xác `0.00 / 0.10 / 0.25 / 0.50 / 1.00` cho 0–4 ý đúng.
  - [x] Chấm Phần III hỗ trợ cả `"-2,5"` và `"-2.5"`, giới hạn độ dài hợp lệ và phân biệt hệ số Toán (`0.50`) vs Lý/Hóa/Sinh/Địa (`0.25`).
  - [x] Môn Tin học chỉ chấm `2` câu chung + `2` câu thuộc đúng định hướng thí sinh chọn (`cs_track` hoặc `applied_track`), đạt tối đa `10.00` điểm.
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_exam_2025_scoring.py -v`
- **Dependencies:** Task 1
- **Files likely touched:**
  - `apps/lms-api/app/services/exam_scoring_2025.py`
  - `tests/integration/test_exam_2025_scoring.py`
- **Estimated scope:** Small (2 files)

### Task 3: REST API Quản trị Ngân hàng Câu hỏi 3 Dạng & RBAC Tests
**Description:** Tạo schema Pydantic v2 và router CRUD `question_bank.py` cho giảng viên/admin quản lý ngân hàng câu hỏi 3 dạng thức, đồng thời khóa chặt quyền RBAC phía máy chủ.
- **Acceptance criteria:**
  - [x] Học sinh (`student`) gọi API xem chi tiết `answer_key_json` nhận ngay `403 Forbidden`.
  - [x] Giảng viên (`instructor`) sửa/tạo câu hỏi ở môn không được phân công nhận `403 Forbidden`.
  - [x] Validation từ chối `true_false_4` thiếu đủ 4 ý `a,b,c,d` hoặc `multiple_choice` khác 4 lựa chọn (`422`).
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_question_bank_2025.py -v`
- **Dependencies:** Task 1, Task 2
- **Files likely touched:**
  - `apps/lms-api/app/schemas/exam_2025.py`
  - `apps/lms-api/app/routers/question_bank.py`
  - `apps/lms-api/app/main.py`
  - `tests/integration/test_question_bank_2025.py`
- **Estimated scope:** Medium (4 files)

### Checkpoint A: Foundation Complete
- [x] `.\.venv\Scripts\python.exe -m pytest tests\integration\test_lms_b1_1.py tests\integration\test_exam_2025_scoring.py tests\integration\test_question_bank_2025.py -v` passes 100%.

---

## Phase 2: Practice Hub & In-Video Interactive Exercises (`practice-arena` + `video-interactive`)

### Task 4: Backend API Khu Luyện tập Độc lập (`practice.py`)
**Description:** Xây dựng router `practice.py` hỗ trợ lọc ngân hàng theo môn/chương/dạng câu/độ khó, chế độ ôn tập câu đã làm sai gần đây (`wrong_retry`), kiểm tra tức thì 1 câu trả lời kèm lời giải, và tổng kết phiên luyện tập.
- **Acceptance criteria:**
  - [x] `POST /practice/sessions` ẩn hoàn toàn `answer_key_json` và `explanation`.
  - [x] `POST /practice/sessions/{id}/check` chấm đúng cho cả 3 dạng thức và chỉ trả lời giải của câu vừa nộp.
  - [x] `mode="wrong_retry"` chỉ lấy câu học sinh từng làm sai; truy cập `session_id` của học sinh khác trả `403 Forbidden`.
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_practice_arena.py -v`
- **Dependencies:** Task 3
- **Files likely touched:**
  - `apps/lms-api/app/routers/practice.py`
  - `apps/lms-api/app/main.py`
  - `tests/integration/test_practice_arena.py`
- **Estimated scope:** Medium (3 files)

### Task 5: Giao diện Luyện tập Học sinh (`/student/practice`) & Widget Câu hỏi 3 Dạng Dùng chung
**Description:** Xây dựng widget `QuestionRenderer2025` hỗ trợ đủ 3 dạng thức 2025 và trang luyện tập kiểu Hocmai/Prep với bộ lọc chuyên đề/dạng câu/lỗi sai, nút `"Kiểm tra đáp án"` hiện lời giải chi tiết ngay lập tức, cùng liên kết điều hướng trên `AppShell`.
- **Acceptance criteria:**
  - [x] Hỗ trợ đầy đủ 3 widget trả lời: Radio A/B/C/D, Bảng 4 ý Đúng/Sai (`a,b,c,d`), Ô nhập trả lời ngắn (tối đa 4 ký tự).
  - [x] Tuân thủ `.antigravity/rules.md` (Light Mode `#FAFAFA`/`#FFFFFF`, nhấn `#1E3A8A`, font `JetBrains Mono` cho số câu & điểm, 0 gradient, 0 emoji).
- **Verification:**
  - [x] Run UI rules audit check + verify routes/exports match `practice.py` API contracts.
- **Dependencies:** Task 4
- **Files likely touched:**
  - `apps/lms-web/src/types/lms.ts`
  - `apps/lms-web/src/components/layout/app-shell.tsx`
  - `apps/lms-web/src/components/exam/question-renderer-2025.tsx`
  - `apps/lms-web/src/app/student/practice/page.tsx`
- **Estimated scope:** Medium (4 files)

### Task 6: Backend API Bài tập Tương tác trong Video (`video_checkpoints.py` + `portal.py`)
**Description:** Xây dựng router `video_checkpoints.py` và mở rộng nhẹ `lesson.video` trong `portal.py /course-versions/{id}/tree` để trả về các mốc bài tập tương tác theo thứ tự `trigger_seconds` (ẩn hoàn toàn `answer_key` trước khi học sinh nộp), chấm tức thì câu trả lời bằng `score_question_2025`, lưu `video_checkpoint_attempts` và hỗ trợ giảng viên CRUD điểm dừng theo môn phụ trách.
- **Acceptance criteria:**
  - [x] `GET /portal/course-versions/{id}/tree` trả mảng `video.checkpoints` đã sắp xếp, ẩn `answer_key` và `explanation` với học sinh trước khi nộp.
  - [x] `POST /video-checkpoints/by-video/{video_id}` chặn `trigger_seconds >= duration_seconds` (`422`), chặn câu hỏi khác môn (`422`), và chặn giảng viên ngoài môn phụ trách (`403`).
  - [x] `POST /video-checkpoints/{checkpoint_id}/attempt` chấm đúng 3 dạng thức, cập nhật `attempts_count` trong `video_checkpoint_attempts` và trả `can_resume = true` + giải thích.
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_video_interactive.py tests\integration\test_lms_b1_1.py -v`
- **Dependencies:** Task 3
- **Files likely touched:**
  - `apps/lms-api/app/routers/video_checkpoints.py`
  - `apps/lms-api/app/routers/portal.py`
  - `apps/lms-api/app/main.py`
  - `tests/integration/test_video_interactive.py`
- **Estimated scope:** Medium (4 files)

### Task 7: Giao diện Bài tập Tương tác trong Video Học sinh & Giảng viên
**Description:** Nâng cấp `VideoLessonPlayer` tại `/student/learn/[courseVersionId]` với các điểm mốc trên thanh tua thời gian, tự động tạm dừng khi phát chạm `trigger_seconds` (hoặc tua vượt qua mốc `is_required` chưa làm), hiển thị khung bài tập tương tác dùng chung `QuestionRenderer2025` + giải thích + `"Tiếp tục xem video"`, và tạo `VideoCheckpointPanel` trong `/instructor/curriculum` cho giảng viên cấu hình mốc bài tập.
- **Acceptance criteria:**
  - [x] Đúng mốc `trigger_seconds` chưa hoàn thành -> video tự dừng (`setPlaying(false)`), hiện câu hỏi tương tác ngay trong khung học; sau khi bấm `"Kiểm tra đáp án"`, hiện phản hồi `#ECFDF5`/`#FEF2F2` + giải thích + `"Tiếp tục xem video"`.
  - [x] Giảng viên chọn bài học `video` trong `/instructor/curriculum` gắn được câu hỏi từ ngân hàng môn học vào mốc giây mong muốn.
- **Verification:**
  - [x] Run E2E/static TypeScript contract & UI Anti-AI-Slop rules check (`video-lesson-player.tsx`, `video-checkpoint-panel.tsx`).
- **Dependencies:** Task 5, Task 6
- **Files likely touched:**
  - `apps/lms-web/src/types/lms.ts`
  - `apps/lms-web/src/components/student/video-lesson-player.tsx`
  - `apps/lms-web/src/app/student/learn/[courseVersionId]/page.tsx`
  - `apps/lms-web/src/components/instructor/video-checkpoint-panel.tsx`
  - `apps/lms-web/src/app/instructor/curriculum/page.tsx`
- **Estimated scope:** Medium (5 files)

### Checkpoint B: Practice & Interactive Video Vertical Slices Complete
- [x] `.\.venv\Scripts\python.exe -m pytest tests\integration\test_practice_arena.py tests\integration\test_video_interactive.py -v` passes 100%; UI adheres 100% to Anti-AI-Slop rules.

---

## Phase 3: Mock Exam 2025 & Anti-Cheating (`mock-exam-2025` + `exam-proctoring`)

### Task 8: Backend API Phòng Thi thử 2025 (`mock_exams.py`)
**Description:** Xây dựng lifecycle phòng thi thử: liệt kê đề thi theo ma trận 2025, khởi tạo/khôi phục phiên thi với đảo câu & hoán vị đáp án, đồng hồ server (`expires_at`), lưu nháp định kỳ `PUT /draft`, chấm bài khi nộp hoặc hết giờ, và đồng bộ `assessment_submitted` (`schemaVersion="1.0.0"`) ra Outbox nếu gắn khóa học.
- **Acceptance criteria:**
  - [x] F5 / gọi lại `POST /start` khi đang `in_progress` khôi phục nguyên trạng thứ tự câu, nháp và thời gian còn lại.
  - [x] Nộp sau `expires_at` chỉ chấm dựa trên `draft_answers_json` lưu trước hạn (`status = 'auto_submitted_timeout'`).
  - [x] Tổng điểm môn Toán / KHTN / Sử / Tin (có chọn phân ban) / Anh khớp chuẩn 2025 (`0.00`–`10.00`).
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_mock_exam_2025.py -v`
- **Dependencies:** Task 3
- **Files likely touched:**
  - `apps/lms-api/app/routers/mock_exams.py`
  - `apps/lms-api/app/main.py`
  - `tests/integration/test_mock_exam_2025.py`
- **Estimated scope:** Medium (3 files)

### Task 9: Engine Chống gian lận Server (`exam-proctoring`) & API Giám sát Giảng viên
**Description:** Bổ sung `POST /mock-exams/sessions/{id}/violations` dùng `SELECT ... FOR UPDATE` tăng `violation_count` an toàn, lưu audit log `exam_violations`, tự động khóa & chấm điểm khi `violation_count >= max_violations` (`3`), cùng API cho giảng viên xem chi tiết vi phạm và phổ điểm môn được phân công (`403` với môn lạ).
- **Acceptance criteria:**
  - [x] Vi phạm 1 và 2 giữ `in_progress`; vi phạm lần 3 tự thu bài (`auto_submitted_violation`), chấm từ bản nháp và trả `409 Conflict` nếu gửi tiếp `/draft`.
  - [x] Giảng viên ngoài phân công môn nhận `403 Forbidden` khi gọi API giám sát thi thử.
- **Verification:**
  - [x] Run: `.\.venv\Scripts\python.exe -m pytest tests\integration\test_exam_proctoring.py -v`
- **Dependencies:** Task 8
- **Files likely touched:**
  - `apps/lms-api/app/routers/mock_exams.py`
  - `apps/lms-api/app/routers/portal.py`
  - `tests/integration/test_exam_proctoring.py`
- **Estimated scope:** Medium (3 files)

### Task 10: Giao diện Phòng Thi thử 2 Cột, Phiếu OMR & Hook `useExamProctoring`
**Description:** Xây dựng sảnh chọn đề thi thử (`/student/mock-exams`), hook chống gian lận (`useExamProctoring` — ép Fullscreen, `visibilitychange`, `blur` với debounce `1500ms`, chặn copy/paste/chuột phải/DevTools), và phòng thi 2 cột (`Trái 70%` câu hỏi 3 phần + `Phải 30%` đồng hồ server `JetBrains Mono`, lưới Phiếu OMR nhảy nhanh, chọn phân ban Tin học, thanh cảnh báo `Vi phạm: k/3`).
- **Acceptance criteria:**
  - [x] Không cho vào bài thi khi chưa xác nhận quy chế & kích hoạt Fullscreen (với fallback cảnh báo vi phạm nếu trình duyệt chặn).
  - [x] Phiếu OMR hiển thị trạng thái Đã làm / Chưa làm theo từng Phần I, II, III và cuộn mượt tới câu tương ứng.
  - [x] Tự động chuyển sang màn hình Kết quả & Giải thích chi tiết khi server trả `auto_submitted_violation` hoặc `submitted`.
- **Verification:**
  - [x] Run E2E & UI Anti-AI-Slop rules audit (`tests/e2e/test_exam_2025_e2e.py`).
- **Dependencies:** Task 5, Task 9
- **Files likely touched:**
  - `apps/lms-web/src/lib/use-exam-proctoring.ts`
  - `apps/lms-web/src/app/student/mock-exams/page.tsx`
  - `apps/lms-web/src/app/student/mock-exams/[sessionId]/page.tsx`
  - `apps/lms-web/src/components/layout/app-shell.tsx`
- **Estimated scope:** Medium (4 files)

### Task 11: Giao diện Giảng viên Quản lý Ngân hàng 2025 & Giám sát Thi thử (`/instructor/exams`)
**Description:** Xây dựng màn hình giảng viên tạo câu hỏi 3 dạng 2025, tạo nhanh đề thi thử từ ngân hàng câu hỏi, cấu hình `max_violations` (`1–5`), và xem bảng giám sát điểm số + lịch sử vi phạm chống gian lận của học sinh theo môn phụ trách.
- **Acceptance criteria:**
  - [x] Giảng viên tạo được câu hỏi cả 3 dạng thức và phát hành đề thi thử mới trong môn mình phụ trách.
  - [x] Bảng giám sát hiển thị rõ trạng thái nộp (`Nộp chủ động` / `Hết giờ` / `Thu bài do vi phạm`), `violation_count` và log `exam_violations`.
- **Verification:**
  - [x] Run full E2E API + UI compliance suite + full existing `run_all_tests.ps1`.
- **Dependencies:** Task 3, Task 9
- **Files likely touched:**
  - `apps/lms-web/src/app/instructor/exams/page.tsx`
  - `apps/lms-web/src/components/layout/app-shell.tsx`
  - `tests/e2e/test_exam_2025_e2e.py`
- **Estimated scope:** Medium (3 files)

### Checkpoint C: Complete V1 & Full Regression
- [x] `.\.venv\Scripts\python.exe -m pytest tests\integration tests\e2e -v` passes 100% (`AC01`–`AC09` + toàn bộ test 2025, video tương tác & chống gian lận).
- [x] `powershell -ExecutionPolicy Bypass -File .\tests\e2e\run_all_tests.ps1` exits `0`.
