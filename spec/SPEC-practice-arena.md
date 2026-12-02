# Spec: `practice-arena` — V1

**Trạng thái:** `proposed`  
**Phạm vi:** Khu Luyện tập độc lập theo chuyên đề, dạng câu và ôn tập lỗi sai (kiểu Hocmai/Prep)

---

## Objective
Cho phép học sinh THPT luyện tập linh hoạt ngoài luồng học video tuần tự: tự chọn môn học, chuyên đề, độ khó, dạng câu (`Phần I/II/III`) hoặc ôn lại các câu đã trả lời sai trước đó; nhận chấm tức thì kèm giải thích chi tiết từng bước ngay sau mỗi câu trả lời.

## Tech Stack
- **Backend:** FastAPI router `apps/lms-api/app/routers/practice.py`, PostgreSQL/SQLAlchemy (`practice_sessions`, `practice_answers`).
- **Frontend:** Next.js App Router (`apps/lms-web/src/app/student/practice/page.tsx` + thêm mục `"Luyện tập 2025"` trên `AppShell`).

## Commands
```bash
pytest tests/integration/test_practice_arena.py -v
```

## Project Structure & Contracts
- **Schema (`003_practice_and_mock_exam_2025.sql`):**
  - `practice_sessions` (`session_id`, `student_id`, `course_id`, `filter_json`, `total_questions`, `correct_count`, `started_at`, `completed_at`)
  - `practice_answers` (`id`, `session_id`, `question_id`, `submitted_answer_json`, `is_correct`, `partial_score`, `answered_at`)
- **REST Endpoints:**
  - `GET /api/v1/practice/filters`: Trả về danh sách môn học theo khối (`grade_level`: `10`, `11`, `12`), chủ đề (`topic`), thống kê nhanh số câu trong ngân hàng và số câu học sinh làm sai gần đây (`wrong_count`).
  - `POST /api/v1/practice/sessions`: Khởi tạo phiên luyện tập (input: `grade_level?`, `course_id?`, `topic?`, `difficulty?`, `question_format?`, `mode: "standard" | "wrong_retry"`, `limit: 5..30`); trả danh sách câu hỏi **không kèm đáp án**.
  - `POST /api/v1/practice/sessions/{session_id}/check`: Nộp câu trả lời cho 1 câu (`question_id`, `answer`) -> Server chấm ngay (áp dụng đúng logic chấm Phần I / Phần II / Phần III), lưu `practice_answers`, và trả về `is_correct`, `partial_score`, `correct_answer`, `explanation` để hiển thị ngay dưới câu hỏi.
  - `POST /api/v1/practice/sessions/{session_id}/finish`: Tổng kết phiên luyện tập (độ chính xác, tổng thời gian, phân tích theo dạng câu & chủ đề yếu).
- **UI Experience (`/student/practice`):**
  - Bộ lọc gọn: chọn Môn -> Chuyên đề -> Dạng thức (`Tất cả` / `Phần I` / `Phần II Đúng-Sai` / `Phần III Trả lời ngắn`) -> Độ khó -> Chế độ `"Ôn câu từng làm sai"`.
  - Làm từng câu hoặc danh sách cuộn mượt; nhấn `"Kiểm tra đáp án"` bật khối giải thích màu chuẩn (`#ECFDF5` đúng / `#FEF2F2` sai) + nút `"Câu tiếp theo"`.
  - **Không** kích hoạt Fullscreen hay phạt chuyển tab ở chế độ Luyện tập.

## Boundaries
- **Always:** Chỉ cho phép học sinh kiểm tra đáp án qua endpoint server; giải phóng `answer_key_json` + `explanation` chỉ cho chính `question_id` vừa được nộp trong `session_id` của đúng học sinh đó.
- **Never:** Cho phép học sinh khác truy cập `session_id` không phải của mình (`403 Forbidden`); không bắn sự kiện giả mạo vi phạm thi cử ở chế độ luyện tập.

## Success Criteria
1. Học sinh tạo được phiên luyện tập theo bộ lọc môn + dạng câu hoặc chế độ ôn lại câu sai.
2. Nộp 1 câu qua `/check` trả về kết quả chấm đúng với cả 3 dạng thức (bao gồm điểm thành phần Phần II `0.1/0.25/0.5/1.0`) và lời giải chi tiết.
3. Thống kê `"wrong_retry"` cập nhật chính xác khi học sinh trả lời đúng lại câu đã sai.

## Out of Scope (V2 Backlog)
- Gợi ý lộ trình bài tập cá nhân hóa bằng mô hình ML/LLM (spaced repetition SM-2).
