# Spec: `video-interactive` — V1

**Trạng thái:** `proposed`  
**Phạm vi:** Bài tập tương tác ngay trong lúc xem video bài giảng (kiểu Prep)

---

## Objective
Nâng cao mức độ chủ động khi học qua video trong không gian `/student/learn/[courseVersionId]`: tại các mốc thời gian do giảng viên cài đặt (`trigger_seconds`), trình phát video tự động tạm dừng, bật câu hỏi tương tác ngay trong khung học (hỗ trợ cả 3 dạng thức GDPT 2018), chấm và hiển thị giải thích tức thì rồi cho phép học sinh tiếp tục xem video — đồng thời giữ nguyên 100% luồng telemetry `video_progress` (`5s` heartbeat) và không gây lỗi khóa ngoại trên pipeline `AC01`–`AC09`.

## Tech Stack
- **Backend:** FastAPI router `apps/lms-api/app/routers/video_checkpoints.py` + mở rộng nhẹ payload `lesson.video` trong `apps/lms-api/app/routers/portal.py`, tái sử dụng `score_question_2025` từ `apps/lms-api/app/services/exam_scoring_2025.py`.
- **Database:** Bảng mở rộng `video_checkpoints` và `video_checkpoint_attempts` trong `database/ddl/003_practice_and_mock_exam_2025.sql`.
- **Frontend:** Mở rộng `VideoLessonPlayer` (`apps/lms-web/src/components/student/video-lesson-player.tsx`), tái sử dụng `QuestionRenderer2025`, và thêm `VideoCheckpointPanel` tại `/instructor/curriculum`.

## Commands
```bash
pytest tests/integration/test_video_interactive.py tests/integration/test_lms_b1_1.py -v
```

## Project Structure & Contracts
- **Schema (`003_practice_and_mock_exam_2025.sql`):**
  - `video_checkpoints`:
    - `checkpoint_id VARCHAR(64) PRIMARY KEY`
    - `video_id VARCHAR(50) NOT NULL REFERENCES video_assets(video_id) ON DELETE CASCADE`
    - `question_id VARCHAR(64) NOT NULL REFERENCES bank_questions(question_id) ON DELETE CASCADE`
    - `trigger_seconds INT NOT NULL CHECK (trigger_seconds > 0)`
    - `is_required BOOLEAN NOT NULL DEFAULT TRUE`
    - `retry_allowed BOOLEAN NOT NULL DEFAULT TRUE`
    - `order_index INT NOT NULL DEFAULT 1`
    - `is_active BOOLEAN NOT NULL DEFAULT TRUE`
    - `created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP`
    - `UNIQUE (video_id, trigger_seconds)`
  - `video_checkpoint_attempts`:
    - `attempt_id VARCHAR(64) PRIMARY KEY`
    - `checkpoint_id VARCHAR(64) NOT NULL REFERENCES video_checkpoints(checkpoint_id) ON DELETE CASCADE`
    - `student_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE`
    - `last_answer_json JSONB NOT NULL`
    - `is_correct BOOLEAN NOT NULL`
    - `score_awarded NUMERIC(5,2) NOT NULL DEFAULT 0.00`
    - `attempts_count INT NOT NULL DEFAULT 1`
    - `completed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP`
    - `UNIQUE (checkpoint_id, student_id)`
- **REST Endpoints:**
  - `GET /api/v1/portal/course-versions/{course_version_id}/tree`: Mỗi object `lesson.video` trả thêm mảng `checkpoints` (sắp xếp theo `trigger_seconds ASC`) gồm `checkpoint_id`, `video_id`, `trigger_seconds`, `is_required`, `retry_allowed`, `completed`, `last_is_correct`, `attempts_count`, và `question` (`question_id`, `question_format`, `stem`, `metadata` — **không** gửi `answer_key` hay `explanation` trước khi học sinh nộp).
  - `GET /api/v1/video-checkpoints/by-video/{video_id}`: Lấy danh sách mốc tương tác của video (giảng viên phụ trách môn/admin nhận kèm `question.answer_key` và `explanation`; giảng viên môn khác nhận `403 Forbidden`).
  - `POST /api/v1/video-checkpoints/by-video/{video_id}` (`instructor`/`admin`): Gắn `question_id` thuộc cùng `course_id` vào mốc `trigger_seconds` (`1 <= trigger_seconds < video.duration_seconds`, sai phạm hoặc khác môn trả `422`/`403`; trùng `trigger_seconds` trả `409 Conflict`).
  - `PATCH /api/v1/video-checkpoints/{checkpoint_id}` & `DELETE /api/v1/video-checkpoints/{checkpoint_id}` (`instructor`/`admin`): Cập nhật thông số mốc hoặc xóa mốc tương tác (kiểm tra quyền môn phụ trách `403`).
  - `POST /api/v1/video-checkpoints/{checkpoint_id}/attempt`: Chấm câu trả lời của học sinh bằng `score_question_2025`, upsert `video_checkpoint_attempts` (cộng dồn `attempts_count`), trả `{ checkpoint_id, is_correct, score_awarded, max_score, correct_answer, explanation, retry_allowed, attempts_count, can_resume }`.
- **UI Experience (Chuẩn Light Mode `.antigravity/rules.md`):**
  - Trên thanh tua video của `VideoLessonPlayer`, hiển thị điểm đánh dấu tại từng `trigger_seconds` (`#1E3A8A` chờ làm, `#047857` đã hoàn thành) và nhãn đếm `Điểm dừng tương tác: k/N`.
  - Khi video chạy tới `trigger_seconds` của checkpoint chưa hoàn thành (hoặc học sinh tua vượt qua một checkpoint `is_required = true` chưa hoàn thành -> dừng tại `trigger_seconds`), video tự động **tạm dừng** (`setPlaying(false)`) và mở khung **"Bài tập tương tác tại MM:SS"** dùng `QuestionRenderer2025`.
  - Sau khi học sinh bấm **"Kiểm tra đáp án"**: hiển thị kết quả tức thì + lời giải chi tiết (`#ECFDF5` / `#FEF2F2`), cho phép **"Thử lại"** (nếu chưa đúng & `retry_allowed`) hoặc **"Tiếp tục xem video"** (tự động phát tiếp). Nếu `!is_required`, cho phép **"Bỏ qua mốc này"`.
  - Tại `/instructor/curriculum`: khi chọn một bài học `video`, hiển thị `VideoCheckpointPanel` để giảng viên gắn câu hỏi từ ngân hàng môn học vào mốc giây mong muốn.

## Boundaries
- **Always:** Ẩn hoàn toàn `answer_key` và `explanation` trong cây bài học (`/tree`) trước khi học sinh nộp bài; kiểm tra `question.course_id == lesson_course_id` và `1 <= trigger_seconds < duration_seconds`; giữ nguyên toàn bộ prop tương thích ngược của `VideoLessonPlayer`.
- **Never:** Phát `question_answered` dùng `bank_questions.question_id` thẳng vào `telemetry_events` (vì `dim_questions.parquet` chỉ đồng bộ từ bảng `questions` cũ — làm vậy sẽ gây lỗi `ERR_FOREIGN_KEY_NOT_FOUND` ở `AC01`/`AC03`); giữ nguyên `video_progress` và `lesson_completed`.

## Success Criteria
1. Học sinh cả **Khối 10, 11 và 12** xem video trong `/student/learn/[courseVersionId]`, khi chạm mốc `trigger_seconds` chưa làm thì video tự dừng, làm đúng/sai đều nhận giải thích ngay và nhấn `"Tiếp tục xem video"` để học tiếp.
2. Tua vượt qua mốc `is_required = true` chưa hoàn thành bị giữ tại `trigger_seconds` để trả lời trước khi xem tiếp đoạn sau.
3. API `video_checkpoints.py` khóa chặt RBAC giảng viên khác môn (`403`), chặn `trigger_seconds >= duration_seconds` (`422`), và cập nhật đúng `attempts_count` / `completed` khi học sinh nộp lại nhiều lần.
4. Tất cả test `test_lms_b1_1.py` và pipeline `AC01`–`AC09` vẫn đạt 100%.

## Out of Scope (V2 Backlog)
- Tạo timestamp gợi ý tự động từ phụ đề video bằng AI.
- Nhánh video rẽ theo câu trả lời (interactive branching video graph).
