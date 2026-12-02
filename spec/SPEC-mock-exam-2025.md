# Spec: `mock-exam-2025` — V1

**Trạng thái:** `proposed`  
**Phạm vi:** Phòng Thi thử Tốt nghiệp THPT từ năm 2025 theo Quyết định `764/QĐ-BGDĐT`

---

## Objective
Cung cấp phòng thi trực tuyến đa cấp độ cho cả **Khối 10, 11 và 12** theo định dạng trắc nghiệm 3 phần của GDPT 2018: **Thi Giữa kỳ (`midterm`)** và **Thi Học kỳ (`semester`)** cho cả 3 khối 10/11/12, cùng **Thi thử Tốt nghiệp THPT Quốc gia 2025 (`thpt_qg_2025`)** cho khối 12 theo Quyết định `764/QĐ-BGDĐT`, kèm thang điểm lũy tiến Phần II, phiếu tô OMR, đảo đề/đáp án và đồng hồ máy chủ.

## Tech Stack
- **Backend:** FastAPI router `apps/lms-api/app/routers/mock_exams.py`, dịch vụ chấm điểm `apps/lms-api/app/services/exam_scoring_2025.py`.
- **Frontend:** `/student/mock-exams` (Sảnh chọn đề), `/student/mock-exams/[sessionId]` (Phòng thi + Phiếu OMR + Kết quả chi tiết), `/instructor/exams` (Quản lý đề thi thử & xem phổ điểm).

## Commands
```bash
pytest tests/integration/test_mock_exam_2025.py tests/e2e/test_mock_exam_flow.py -v
```

## Ma trận Đề thi Chuẩn 2025 (Quyết định 764/QĐ-BGDĐT)

| Môn học | Thời gian | Phần I (4 chọn 1 — 0,25đ) | Phần II (Đúng/Sai 4 ý — 1,0đ) | Phần III (Trả lời ngắn) | Tổng điểm |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Toán học (`TOAN*`)** | `90 phút` | `12 câu` (`3,0đ`) | `4 câu` (`4,0đ`) | `6 câu` (**`0,5đ/câu`** = `3,0đ`) | `10,00` |
| **Lý / Hóa / Sinh / Địa (`LY*, HOA*, SINH*, DIA*`)** | `50 phút` | `18 câu` (`4,5đ`) | `4 câu` (`4,0đ`) | `6 câu` (**`0,25đ/câu`** = `1,5đ`) | `10,00` |
| **Lịch sử (`SU*`) / GDKT&PL (`GDKTPL*`)** | `50 phút` | `24 câu` (`6,0đ`) | `4 câu` (`4,0đ`) | `0 câu` | `10,00` |
| **Tin học (`TIN*`)** | `50 phút` | `24 câu` (`6,0đ`) | `6 câu` trong đề (`2 chung` + chọn `2` câu `KHMT` hoặc `THUD`) (`4,0đ`) | `0 câu` | `10,00` |
| **Tiếng Anh (`ANH*`)** | `50 phút` | `40 câu` (`10,0đ`) | `0 câu` | `0 câu` | `10,00` |

### Quy tắc chấm Phần II (Đúng/Sai 4 ý) & Phần III (Trả lời ngắn)
- **Phần II:** Trong mỗi câu gồm 4 ý `a, b, c, d`, đếm số ý khớp chính xác `correct_sub_count` (`0..4`):
  `{0: 0.00, 1: 0.10, 2: 0.25, 3: 0.50, 4: 1.00}`.
- **Phần III:** Chuẩn hóa chuỗi đầu vào (`strip()`, bỏ khoảng trắng, đổi `,` thành `.`, đối chiếu trong danh sách `accepted_values` hoặc so khớp số học trong sai số cho phép `numeric_tolerance`). Tối đa 4 ký tự theo quy chuẩn phiếu tô THPT 2025.
- **Môn Tin học:** Thí sinh chọn phân ban `cs_track` hoặc `applied_track` trên giao diện làm bài; chỉ 4 câu Phần II hợp lệ (`2 chung + 2 phân ban đã chọn`) được tính vào tổng điểm `10,00`.

## API & Workflow Contracts
- `GET /api/v1/mock-exams`: Liệt kê các đề thi đang mở, hỗ trợ lọc theo khối lớp (`grade_level=10|11|12`), loại kỳ thi (`exam_type=midterm|semester|thpt_qg_2025`) và môn học (`course_id`), kèm thông số ma trận (thời gian, số câu Phần I/II/III, số lượt đã thi).
- `POST /api/v1/mock-exams/{exam_id}/start`: Khởi tạo (hoặc khôi phục nếu đang `in_progress` chưa hết hạn) `mock_exam_sessions`. Sinh thứ tự câu ngẫu nhiên (`question_order_json`) và hoán vị đáp án Phần I (`option_shuffle_json`); khóa `expires_at = started_at + duration_minutes`.
- `PUT /api/v1/mock-exams/sessions/{session_id}/draft`: Tự động lưu `draft_answers_json` mỗi khi chọn đáp án hoặc mỗi 15 giây (kiểm tra `status == 'in_progress'` và `NOW() <= expires_at`).
- `POST /api/v1/mock-exams/sessions/{session_id}/submit`: Khóa phiên, chấm điểm từ server (nếu đã quá `expires_at` hoặc chạm ngưỡng vi phạm, dùng `draft_answers_json` đã lưu trước đó), trả điểm thành phần Phần I/II/III + giải thích từng câu.
- **Tích hợp Outbox:** Nếu phiên thi gắn `enrollment_id` + `lesson_id` đại diện khóa học, ghi `assessment_submitted` (tổng điểm `maxScore = 10.0`) theo chuẩn `DATA_CONTRACTS.md` (`schemaVersion = "1.0.0"`).

## Code Style & Scoring Helper
```python
PART2_PROGRESSIVE_POINTS = {0: Decimal("0.00"), 1: Decimal("0.10"), 2: Decimal("0.25"), 3: Decimal("0.50"), 4: Decimal("1.00")}

def score_true_false_4(student_map: dict[str, bool], key_map: dict[str, bool]) -> Decimal:
    hits = sum(1 for k in ("a", "b", "c", "d") if k in student_map and student_map[k] is key_map[k])
    return PART2_PROGRESSIVE_POINTS[hits]
```

## Boundaries
- **Always:** Tính giờ theo `expires_at` phía server; không tin thời gian client gửi lên; tải lại trang (F5) trong lúc `in_progress` phải khôi phục nguyên trạng thứ tự câu + đáp án nháp + thời gian còn lại từ server.
- **Never:** Trả lời giải/đáp án đúng khi `status == 'in_progress'`; không phá vỡ bảng `quiz_attempts` cũ hoặc thay đổi hợp đồng `DATA_CONTRACTS.md`.

## Success Criteria
1. Bộ test đơn vị xác nhận công thức chấm Phần I, Phần II (`0.1 / 0.25 / 0.5 / 1.0`), Phần III (`0.5` Toán vs `0.25` KHTN, chuẩn hóa `,`/`.`) và lọc phân ban Tin học khớp 100% Quyết định `764/QĐ-BGDĐT`.
2. Phòng thi thử chia 2 cột (`Câu hỏi 3 phần` + `Đồng hồ Server & Phiếu tô OMR`) hiển thị mạch lạc trên desktop & tablet, lưu nháp an toàn khi F5, tự chấm khi hết giờ `expires_at`.
3. Toàn bộ pipeline `AC01`–`AC09` không bị ảnh hưởng (tất cả test cũ vẫn pass).

## Out of Scope (V2 Backlog)
- Đề thi Ngữ văn Tự luận (chấm rubric bởi giáo viên hoặc AI).
- Bảng xếp hạng liên trường theo thời gian thực.
