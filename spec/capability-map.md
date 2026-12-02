# Capability Map: Luyện tập & Phòng Thi thử THPT Quốc gia 2025 (V1)

Khởi tạo theo quy trình `spec-driven-development` để mở rộng `apps/lms-api`, `apps/lms-web` và `database/` theo mô hình Hocmai/Prep + Quyết định `764/QĐ-BGDĐT` (từ năm 2025), đồng thời giữ nguyên toàn vẹn luồng OLTP Outbox và Pipeline OLAP `AC01`–`AC09`.

| Module ID | Phạm vi trách nhiệm (Responsibility) | Phụ thuộc (Depends on) | Spec tài liệu |
| :--- | :--- | :--- | :--- |
| `question-bank-2025` | Mô hình dữ liệu ngân hàng câu hỏi 3 dạng thức 2025 (`multiple_choice`, `true_false_4`, `short_answer`), chủ đề, mức độ nhận thức, lời giải chi tiết và CRUD cho giảng viên | — | [SPEC-question-bank-2025.md](SPEC-question-bank-2025.md) |
| `practice-arena` | Khu Luyện tập độc lập: lọc theo môn/chương/dạng câu/lỗi hay sai, làm tự do không khóa trình duyệt, xem đáp án & lời giải ngay từng câu, luyện lại câu sai | `question-bank-2025` | [SPEC-practice-arena.md](SPEC-practice-arena.md) |
| `video-interactive` | Bài tập tương tác ngay trong lúc xem video (kiểu Prep): đánh dấu mốc trên thanh tua, tự động dừng tại `trigger_seconds`, trả lời nhanh 3 dạng thức, xem giải thích & tiếp tục phát | `question-bank-2025` | [SPEC-video-interactive.md](SPEC-video-interactive.md) |
| `mock-exam-2025` | Động cơ Thi thử chuẩn THPT 2025 theo từng môn (Toán 90p `12+4+6`, KHTN/Địa `50p 18+4+6`, Sử/GDKTPL `50p 24+4`, Tin `50p 24+6` 2 phân ban, Anh `50p 40`), chấm lũy tiến BGDĐT, đồng hồ Server & Phiếu OMR | `question-bank-2025` | [SPEC-mock-exam-2025.md](SPEC-mock-exam-2025.md) |
| `exam-proctoring` | Giám sát chống gian lận Web + Server: Fullscreen bắt buộc, bắt chuyển tab/blur, chặn copy/DevTools, auto-save nháp, log `exam_violations`, tự thu bài tại ngưỡng `>= 3` | `mock-exam-2025` | [SPEC-exam-proctoring.md](SPEC-exam-proctoring.md) |

**Thứ tự triển khai bắt buộc (Topological Build Order):**
`question-bank-2025` → (`practice-arena` + `video-interactive`) → `mock-exam-2025` → `exam-proctoring` → **Integration/E2E + Outbox Compatibility Verification**.

---

## Ràng buộc Giao diện Liên mô-đun & Tính tương thích Ngược

1. **OLTP Schema (`database/ddl/003_practice_and_mock_exam_2025.sql`):** Hoàn toàn mang tính mở rộng (chỉ tạo 9 bảng mới gồm cả `video_checkpoints` và `video_checkpoint_attempts`), **không** sửa đổi phá vỡ cấu trúc bảng cũ `quizzes`, `questions`, `quiz_attempts`, `telemetry_events`.
2. **OLAP / Medallion Contract (`docs/SPEC_UNIFIED.md`):** Khi bài thi gắn với `course_id` + `enrollment_id` + bài học đại diện, Outbox chỉ phát `assessment_submitted` với `schemaVersion = "1.0.0"` khớp chặt các trường bắt buộc để `pipeline/` (`AC01`–`AC09`) tiếp tục chạy không lỗi. Các câu hỏi `bank_questions` của `practice-arena` và `video-interactive` lưu đáp án ở OLTP (`practice_answers`, `video_checkpoint_attempts`) và giữ nguyên nhịp `video_progress` (`5s`) chuẩn `1.0.0`.
3. **UI System (`.antigravity/rules.md`):** Toàn bộ UI mới bắt buộc dùng Light Mode (`#FAFAFA`/`#FFFFFF`), viền `#E2E8F0`, `rounded-md`, màu nhấn `#1E3A8A`, font `Be Vietnam Pro` + `JetBrains Mono` (`tabular-nums`), icon `lucide-react` `1.5px`, không gradient tím-xanh, không emoji.
