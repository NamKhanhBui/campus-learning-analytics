# Implementation Plan: Luyện tập, Video Tương tác & Phòng Thi thử THPT Quốc gia 2025 (V1)

**Source specs:**
- [spec/capability-map.md](../spec/capability-map.md)
- [spec/SPEC-question-bank-2025.md](../spec/SPEC-question-bank-2025.md)
- [spec/SPEC-practice-arena.md](../spec/SPEC-practice-arena.md)
- [spec/SPEC-video-interactive.md](../spec/SPEC-video-interactive.md)
- [spec/SPEC-mock-exam-2025.md](../spec/SPEC-mock-exam-2025.md)
- [spec/SPEC-exam-proctoring.md](../spec/SPEC-exam-proctoring.md)

---

## Overview

Mở rộng nền tảng LMS THPT hiện tại (`apps/lms-api`, `apps/lms-web`, `database/`) để cung cấp trải nghiệm tương đương Hocmai/Prep cho kỳ thi Tốt nghiệp THPT từ năm 2025 theo **Quyết định 764/QĐ-BGDĐT**:
1. Ngân hàng câu hỏi độc lập hỗ trợ đủ 3 dạng thức 2025 (`multiple_choice`, `true_false_4`, `short_answer`) kèm lời giải, chủ đề và mức độ nhận thức.
2. Khu **Luyện tập độc lập** (lọc chuyên đề/dạng câu/lỗi sai, kiểm tra tức thì từng câu, không áp lực đồng hồ hay khóa màn hình).
3. **Bài tập tương tác ngay trong lúc xem video (kiểu Prep)**: đánh dấu các điểm dừng `trigger_seconds` trên thanh tua video, tự động tạm dừng phát, hiển thị bài tập 3 dạng thức & chấm tức thì trước khi tiếp tục xem bài giảng.
4. **Phòng Thi thử chuẩn 2025** đúng ma trận từng môn (`Toán 90p 12+4+6`, `KHTN 50p 18+4+6`, `Sử/GDKTPL 50p 24+4`, `Tin 50p 24+6` 2 phân ban KHMT/THUD, `Anh 50p 40`), chấm lũy tiến chính xác, đồng hồ máy chủ, tự động lưu nháp và Phiếu OMR.
5. **Giám sát chống gian lận Browser + Server**: ép toàn màn hình, phát hiện chuyển tab/mất tiêu điểm/chặn copy/DevTools, ghi audit log `exam_violations` với `SELECT ... FOR UPDATE`, và tự thu bài + chấm điểm ở lần vi phạm thứ 3.

---

## Architecture Decisions

1. **Additive Schema Separation (`003_practice_and_mock_exam_2025.sql`):** Tạo mới 9 bảng: `bank_questions`, `practice_sessions`, `practice_answers`, `video_checkpoints`, `video_checkpoint_attempts`, `mock_exam_templates`, `mock_exam_questions`, `mock_exam_sessions`, `exam_violations`. Không thay đổi cấu trúc các bảng `quizzes`, `questions`, `quiz_attempts`, `video_assets` hiện có để bảo toàn 100% tương thích ngược cho bài kiểm tra trong bài học và bộ test `B1.1`–`B2.5`.
2. **Cross-Dialect SQLAlchemy Types:** Sử dụng `JSON().with_variant(JSONB, "postgresql")` và `BigInteger().with_variant(Integer, "sqlite")` giống [lms.py](../apps/lms-api/app/models/lms.py) để mọi integration test chạy được nhanh trên SQLite (`aiosqlite`) lẫn PostgreSQL 16 thật.
3. **Outbox Compatibility (`docs/SPEC_UNIFIED.md`):** Khi phiên thi thử gắn với `enrollment_id` + `lesson_id` đại diện khóa học, ghi sự kiện `assessment_submitted` (`schemaVersion = "1.0.0"`, `maxScore = 10.00`) vào `telemetry_events` để Analytics Pipeline (`AC01`–`AC09`) tiếp tục hợp lệ. Các điểm dừng video & bài luyện tập dùng câu hỏi `bank_questions` lưu kết quả tại `video_checkpoint_attempts` / `practice_answers` và tiếp tục dùng nhịp `video_progress` (`5s`) chuẩn `1.0.0`, tránh phát `question_answered` chứa `questionId` chưa có trong `dim_questions.parquet` gây lỗi `ERR_FOREIGN_KEY_NOT_FOUND`.
4. **Server-Authoritative Anti-Cheat & Timer:** Client không bao giờ nhận `answer_key_json` hay `explanation` trong lúc `status == 'in_progress'`, cũng như không nhận `answer_key` của video checkpoint trước khi nộp bài. Đồng hồ lấy `expires_at` từ server; vi phạm gửi lên khóa hàng `MockExamSession` (`with_for_update()`), đến ngưỡng `>= max_violations` (mặc định `3`) server lập tức chấm từ `draft_answers_json` và khóa phiên làm bài (`auto_submitted_violation`).
5. **Strict UI Rules (`.antigravity/rules.md`):** Light Mode duy nhất (`#FAFAFA`/`#FFFFFF`, viền `#E2E8F0`, `rounded-md`, màu nhấn `#1E3A8A`, font `Be Vietnam Pro` + `JetBrains Mono` `tabular-nums`, icon `lucide-react` `1.5px`, không gradient, không emoji).

---

## Dependency Graph & Build Order

```
DDL 003 (9 bảng) + ORM + Seed 2025 & Video Checkpoints (Task 1)
   │
   ├── 2025 Progressive Scoring Service (Task 2)
   │       │
   │       └── Question Bank CRUD API (Task 3) ──► Checkpoint A
   │               │
   │               ├── Practice API (Task 4) ──► Practice UI + QuestionRenderer2025 (Task 5)
   │               │                                      │
   │               │                                      ├── Video Checkpoints API (Task 6) ──► Video Interactive Player & Panel (Task 7) ──► Checkpoint B
   │               │
   │               └── Mock Exam Session & Timer API (Task 8)
   │                       │
   │                       └── Proctoring Violations & Auto-Submit API (Task 9)
   │                               │
   │                               ├── Student Mock Exam & OMR Room UI (Task 10)  [Parallel w/ Task 11]
   │                               └── Instructor Exam & Proctoring UI (Task 11)    [Parallel w/ Task 10]
   │                                       │
   │                                       └── Checkpoint C (Full Regression AC01-AC09 + Exam 2025 + Video Tests)
```

- **Tuần tự bắt buộc:** Task 1 → Task 2 → Task 3 → (Task 4 → Task 5 → Task 6 → Task 7) và (Task 8 → Task 9 → Task 10/11).
- **Có thể song song:** Nhóm `video-interactive` (Task 6) có thể viết backend song song với Practice API (Task 4), UI Task 7 tái sử dụng `QuestionRenderer2025` từ Task 5; Task 10 (UI Phòng Thi thử HS) và Task 11 (UI Giảng viên & Giám sát) làm song song sau Task 9.

---

## Task List

### Phase 1: Foundation (`question-bank-2025` & Scoring Engine)
- [x] Task 1: Schema Migration `003_practice_and_mock_exam_2025.sql` (9 bảng), ORM Models & Seed 2025 + Video Checkpoints mẫu
- [x] Task 2: Dịch vụ Chấm điểm Chuẩn QĐ 764/QĐ-BGDĐT (`exam_scoring_2025.py`) & Unit Tests
- [x] Task 3: REST API Quản trị Ngân hàng Câu hỏi 3 Dạng (`question_bank.py`) & RBAC Tests
- **Checkpoint A:** `test_exam_2025_scoring.py`, `test_question_bank_2025.py`, `test_lms_b1_1.py` pass 100%.

### Phase 2: Practice Hub & In-Video Interactive Exercises (`practice-arena` + `video-interactive`)
- [x] Task 4: Backend API Khu Luyện tập (`practice.py`: lọc, kiểm tra từng câu, ôn câu sai)
- [x] Task 5: Giao diện Học sinh Luyện tập (`/student/practice`), widget `QuestionRenderer2025` & điều hướng `AppShell`
- [x] Task 6: Backend API Bài tập Tương tác trong Video (`video_checkpoints.py` + `checkpoints` trong `portal.py /tree`)
- [x] Task 7: Giao diện Bài tập Tương tác trên `VideoLessonPlayer` (mốc timeline, tự dừng/tiếp tục) & `VideoCheckpointPanel` cho Giảng viên
- **Checkpoint B:** `test_practice_arena.py`, `test_video_interactive.py` & kiểm tra quy tắc Anti-AI-Slop UI pass.

### Phase 3: Mock Exam Engine 2025 & Anti-Cheating (`mock-exam-2025` + `exam-proctoring`)
- [x] Task 8: Backend API Phòng Thi thử 2025 (`mock_exams.py`: start, shuffle, draft auto-save, `expires_at`, submit, Outbox)
- [x] Task 9: Engine Chống gian lận Server (`violations` log, `FOR UPDATE`, tự thu bài ở lần `>= 3`, API giám sát GV)
- [x] Task 10: Giao diện Sảnh & Phòng Thi thử 2 cột với Phiếu OMR + Fullscreen Guard (`useExamProctoring`)
- [x] Task 11: Giao diện Giảng viên Soạn đề 2025 & Bảng Giám sát Vi phạm (`/instructor/exams`)
- **Checkpoint C (Complete):** Toàn bộ test 2025 + video tương tác + UI audit + trọn bộ `run_all_tests.ps1` (`AC01`–`AC09`) đều pass, 0 regression.

---

## Risks and Mitigations

| Risk | Impact | Mitigation |
| :--- | :---: | :--- |
| Học sinh gửi đồng thời nhiều request vi phạm làm race `violation_count` | High | Dùng `SELECT ... FOR UPDATE` trên `mock_exam_sessions` trong PostgreSQL transaction (trên SQLite serialize transaction) trước khi tăng biến đếm và kiểm tra `>= max_violations`. |
| Trình duyệt bắn cả `visibilitychange` lẫn `window.blur` cho cùng 1 lần Alt+Tab khiến 1 hành vi bị phạt 2 lần | Med | Debounce `1500ms` trong `useExamProctoring` giữa các sự kiện mất focus liên tiếp. |
| Mất nút hoặc mất đáp án nháp khi thí sinh bấm F5 giữa giờ thi | High | `PUT /draft` tự lưu ngay mỗi lần chọn đáp án + mỗi `15s`; `POST /start` trả lại nguyên trạng `question_order`, `draft_answers`, `violation_count` và thời gian còn lại tính từ `expires_at - NOW()`. |
| Học sinh tua thanh trượt nhảy cóc qua bài tập bắt buộc giữa video | Med | Bắt `handleSeek` trong `VideoLessonPlayer`: nếu có checkpoint `is_required && !completed` nằm trước `targetPos`, ghim vị trí tại `trigger_seconds` của checkpoint sớm nhất và bật ngay khung câu hỏi. |
| Phát `question_answered` chứa `question_id` từ `bank_questions` làm `pipeline/` báo `ERR_FOREIGN_KEY_NOT_FOUND` | High | Không phát `question_answered` cho `practice-arena`/`video-interactive` vì `dim_questions.parquet` chỉ đồng bộ từ bảng `questions` cũ; chỉ phát `assessment_submitted` chuẩn `1.0.0` cho đề thi gắn `lesson_id` + giữ nguyên `video_progress` (`5s`). |
| Máy host chưa cài Node.js nên không chạy trực tiếp `next build` cục bộ | Med | Kiểm tra chặt bằng static TypeScript/UI contract test (`test_b1_2_lms_web_e2e.py`, `test_exam_2025_ui_rules.py`) và giữ nguyên Docker `node:22-alpine` build sạch. |

---

## Verification Checkpoints

- **Checkpoint A:** `.\.venv\Scripts\python.exe -m pytest tests\integration\test_lms_b1_1.py tests\integration\test_exam_2025_scoring.py tests\integration\test_question_bank_2025.py -v`
- **Checkpoint B:** `.\.venv\Scripts\python.exe -m pytest tests\integration\test_practice_arena.py tests\integration\test_video_interactive.py -v`
- **Checkpoint C:** `powershell -ExecutionPolicy Bypass -File .\tests\e2e\run_all_tests.ps1` + toàn bộ bộ test mới `tests/integration/test_*2025*.py`, `tests/integration/test_video_interactive.py`, `tests/integration/test_exam_proctoring.py` và `tests/e2e/test_exam_2025_e2e.py`.

## Open Questions
- Hiện không còn vướng mắc mở (phạm vi môn trắc nghiệm 3 phần 2025, chống gian lận trình duyệt + server ngưỡng 3 lần, khu luyện tập độc lập và bài tập tương tác giữa video kiểu Prep đã thống nhất đầy đủ).
