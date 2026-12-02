# Spec: `question-bank-2025` — V1

**Trạng thái:** `proposed`  
**Phạm vi:** Ngân hàng câu hỏi đa dạng thức THPT 2025 (Quyết định 764/QĐ-BGDĐT)

---

## Objective
Xây dựng ngân hàng câu hỏi độc lập theo chương trình GDPT 2018 hỗ trợ đầy đủ **3 dạng thức trắc nghiệm 2025**, cho phép giảng viên biên soạn/nhập hàng loạt và phục vụ đồng thời khu Luyện tập (`practice-arena`), Bài tập tương tác trong Video (`video-interactive`) lẫn Phòng Thi thử (`mock-exam-2025`).

## Tech Stack
- **Backend:** FastAPI, SQLAlchemy 2.0 (`JSON().with_variant(JSONB, "postgresql")`), asyncpg / aiosqlite (test), Pydantic v2.
- **Database:** PostgreSQL 16 (migration additive `database/ddl/003_practice_and_mock_exam_2025.sql`).
- **Frontend:** Next.js 15 App Router, TypeScript, Tailwind CSS (`Be Vietnam Pro` + `JetBrains Mono`).

## Commands
```bash
python -m database.migrations.run_migrations
pytest tests/integration/test_lms_b1_1.py tests/integration/test_exam_2025_api.py -v
```

## Project Structure & Schema Design
- `database/ddl/003_practice_and_mock_exam_2025.sql` — Bảng `bank_questions`:
  - `question_id VARCHAR(64) PRIMARY KEY`
  - `course_id VARCHAR(50) NOT NULL REFERENCES courses(course_id)`
  - `grade_level VARCHAR(8) NOT NULL DEFAULT '12' CHECK (grade_level IN ('10','11','12'))`
  - `module_id VARCHAR(50) NULL REFERENCES modules(module_id)`
  - `topic VARCHAR(120) NOT NULL`
  - `difficulty VARCHAR(24) CHECK (difficulty IN ('recognition','comprehension','application','high_application'))`
  - `question_format VARCHAR(24) CHECK (question_format IN ('multiple_choice','true_false_4','short_answer'))`
  - `track_tag VARCHAR(24) DEFAULT 'common' CHECK (track_tag IN ('common','cs_track','applied_track'))` *(dùng cho Tin học Phần II)*
  - `stem TEXT NOT NULL`
  - `metadata_json JSONB NOT NULL`
  - `answer_key_json JSONB NOT NULL` *(bảo mật server, ẩn khỏi API học sinh trước khi chấm)*
  - `explanation TEXT NOT NULL`
  - `created_by UUID REFERENCES users(user_id)`, `is_active BOOLEAN DEFAULT TRUE`, `created_at TIMESTAMPTZ`
- **Hợp đồng 3 định dạng (`metadata_json` / `answer_key_json`):**
  1. `multiple_choice` (Phần I):
     - `metadata_json`: `{"options": [{"key": "A", "text": "..."}, {"key": "B", ...}, {"key": "C", ...}, {"key": "D", ...}]}`
     - `answer_key_json`: `{"correct_key": "A"}`
  2. `true_false_4` (Phần II — 4 ý a, b, c, d):
     - `metadata_json`: `{"statements": [{"key": "a", "text": "..."}, {"key": "b", ...}, {"key": "c", ...}, {"key": "d", ...}]}`
     - `answer_key_json`: `{"statements": {"a": true, "b": false, "c": true, "d": false}}`
  3. `short_answer` (Phần III — trả lời ngắn tối đa 4 ký tự trên phiếu tô 2025):
     - `metadata_json`: `{"unit": "cm", "placeholder": "VD: 12,5"}`
     - `answer_key_json`: `{"accepted_values": ["-2.5", "-2,5"], "numeric_tolerance": 0.0}`
- **Endpoints (`apps/lms-api/app/routers/question_bank.py`):**
  - `GET /api/v1/question-bank` (Lọc `course_id`, `topic`, `difficulty`, `question_format`; chỉ vai trò `instructor`/`admin` nhận kèm `answer_key_json`, `student` bị từ chối truy cập trực tiếp `answer_key_json`).
  - `POST /api/v1/question-bank`, `PATCH /api/v1/question-bank/{question_id}`, `DELETE /api/v1/question-bank/{question_id}` (chỉ `instructor`/`admin`, kiểm tra giảng viên phụ trách môn tương ứng `403 Forbidden`).
- **UI Giảng viên:** Mở rộng trang `/instructor/curriculum` hoặc `/instructor/exams` với form soạn câu hỏi cho cả 3 dạng thức (gắn đáp án đúng 4 ý Đúng/Sai hoặc đáp án số ngắn + lời giải).

## Code Style & Validation Snippet
```python
def validate_bank_payload(question_format: str, metadata: dict, answer_key: dict) -> None:
    if question_format == "true_false_4":
        keys = {s["key"] for s in metadata.get("statements", [])}
        if keys != {"a", "b", "c", "d"} or set(answer_key.get("statements", {})) != {"a", "b", "c", "d"}:
            raise HTTPException(status_code=422, detail="Câu Đúng/Sai phải có đủ 4 ý a, b, c, d")
```

## Boundaries
- **Always:** Validate đủ 4 phương án (`multiple_choice`), đủ 4 ý `a,b,c,d` (`true_false_4`), tối đa 4 ký tự hợp lệ (`-`, `,`, `.`, `0-9`) cho đáp án mẫu `short_answer`; cấm trả `answer_key_json` về client học sinh ở chế độ chưa nộp.
- **Ask first:** Mở rộng sang dạng tự luận nhập văn bản (Ngữ văn) hoặc upload ảnh/LaTeX phức tạp.
- **Never:** Sửa hoặc xóa dữ liệu bảng `questions` cũ đang dùng cho bài kiểm tra trong từng bài học.

## Success Criteria
1. Migration `003_practice_and_mock_exam_2025.sql` chạy sạch trên PostgreSQL và SQLite test.
2. Seed dữ liệu mẫu câu hỏi THPT GDPT 2018 đủ cả 3 dạng thức cho các môn Trắc nghiệm cả **Khối 10, 11 và 12** (`TOAN10/11/12`, `ANH10/11/12`, `SU10/11/12`, `LY11/12`, `HOA11/12`, `SINH12`, `TIN11/12`, `GDKTPL11`) đáp ứng tối thiểu số lượng tạo đề Giữa kỳ, Học kỳ (10/11/12) và Thi thử THPT Quốc gia 2025 (12).
3. API RBAC chặn học sinh đọc `answer_key_json` qua endpoint quản trị ngân hàng câu hỏi (`403 Forbidden`) và chặn giảng viên sửa câu hỏi ngoài môn phụ trách (`403 Forbidden`).

## Out of Scope (V2 Backlog)
- Nhập đề hàng loạt từ file Word/PDF OCR hoặc trình soạn công thức Mathpix nâng cao.
- Ngân hàng câu hỏi tự luận cho môn Ngữ văn.
