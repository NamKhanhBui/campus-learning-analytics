# Spec: `exam-proctoring` — V1

**Trạng thái:** `proposed`  
**Phạm vi:** Chống gian lận phía Trình duyệt & Máy chủ cho Phòng Thi thử (`mock-exam-2025`)

---

## Objective
Tái hiện môi trường thi thử nghiêm túc như thi thật: khóa thao tác gian lận phổ biến trên trình duyệt (thoát toàn màn hình, chuyển tab, mất focus cửa sổ, copy/paste/Inspect), ghi log kiểm toán không thể chối bỏ về PostgreSQL, và **tự động thu bài khi thí sinh vi phạm vượt ngưỡng (`>= 3` lần)**.

## Tech Stack
- **Backend:** Endpoint `POST /api/v1/mock-exams/sessions/{session_id}/violations` và endpoint giảng viên `GET /api/v1/instructor/mock-exams/{exam_id}/proctoring`, bảng `exam_violations`.
- **Frontend:** Hook `useExamProctoring` (`apps/lms-web/src/lib/use-exam-proctoring.ts`) dùng Browser Fullscreen API, `document.visibilitychange`, `window.blur`, clipboard & keydown guards.

## Commands
```bash
pytest tests/integration/test_exam_proctoring.py -v
```

## Cơ chế Kiểm soát & Giới hạn Trung thực trên Web
- **Khả năng thực tế:** Giám sát trình duyệt ngăn chuyển tab tra Google/AI, copy đề, mở DevTools và ép thi ở chế độ toàn màn hình kèm audit trail phía server. *(Không ngăn được thiết bị vật lý bên ngoài như điện thoại thứ hai hoặc camera ngoài OS).*
- **Các loại vi phạm theo dõi (`violation_type`):**
  1. `fullscreen_exit`: Thoát khỏi chế độ toàn màn hình (`fullscreenchange` khi `document.fullscreenElement === null`).
  2. `tab_switch`: Chuyển sang tab/ứng dụng khác (`document.visibilityState === "hidden"`).
  3. `window_blur`: Mất focus cửa sổ trình duyệt (`window.blur` với debounce `1500ms` tránh đếm trùng với `visibilitychange`).
  4. `clipboard_blocked`: Thao tác `copy`, `cut`, `paste`, hoặc mở `contextmenu` trong vùng đề thi *(chặn ngay trên UI; chỉ ghi log khi có ý đồ sao chép lặp lại hoặc cố bấm Ctrl+C/DevTools)*.
  5. `devtools_attempt`: Bấm `F12`, `Ctrl+Shift+I/J/C`, `Ctrl+U`.
- **Chu trình xử lý vi phạm (Server-side Enforcement):**
  - Trước khi bắt đầu làm bài: Màn hình xác nhận quy chế hiển thị rõ giới hạn `max_violations = 3` và nút `"Vào chế độ Toàn màn hình & Bắt đầu thi"`.
  - Khi vi phạm lần `1` hoặc `2`: Server tăng `violation_count`, ghi bản ghi bất biến vào `exam_violations (session_id, violation_type, occurred_at, detail_json)`, client hiển thị banner cảnh báo đỏ (`#FEF2F2` / `#B91C1C`) kèm nút quay lại Fullscreen (`1/3`, `2/3`).
  - Khi chạm ngưỡng `violation_count >= session.max_violations` (mặc định `3`):
    - Server **ngay lập tức** chấm điểm từ `draft_answers_json` mới nhất, cập nhật `status = 'auto_submitted_violation'`, `submitted_at = NOW()`.
    - Trả về HTTP `200` kèm `auto_submitted: true` và bảng kết quả để client khóa giao diện làm bài và chuyển thẳng sang màn hình kết quả (kèm thông báo lý do thu bài tự động).
- **Dashboard Giám sát Giảng viên (`/instructor/exams`):**
  - Giảng viên phụ trách môn xem được bảng danh sách thí sinh thi thử: điểm số, thời gian làm bài, `violation_count`, trạng thái (`Nộp chủ động` / `Hết giờ` / `Thu bài do vi phạm`), và chi tiết từng mốc vi phạm `exam_violations`.

## Code Style & Anti-Race Guard
```python
# Lock session row with SELECT ... FOR UPDATE (PostgreSQL) before incrementing violation_count
stmt = select(MockExamSession).where(MockExamSession.session_id == session_id).with_for_update()
```

## Boundaries
- **Always:** Dùng `SELECT ... FOR UPDATE` khi tăng `violation_count` trên PostgreSQL (hoặc transaction an toàn trên SQLite test) để chống gửi song song nhiều request vi phạm; chống học sinh F5 để reset số vi phạm bằng cách nạp `violation_count` từ server ngay khi mở lại `/student/mock-exams/[sessionId]`.
- **Never:** Kích hoạt proctoring lock ở khu Luyện tập (`/student/practice`) hay ở luồng xem Video; không cho học sinh xóa/sửa bản ghi `exam_violations`.

## Success Criteria
1. Gửi liên tiếp vi phạm lần 1, 2 -> tăng `violation_count` (`1`, `2`), session giữ `'in_progress'`; lần thứ 3 -> server tự thu bài, chuyển `status = 'auto_submitted_violation'`, chấm điểm chính xác trên `draft_answers_json` và từ chối mọi cập nhật `draft` sau đó (`409 Conflict`).
2. Refresh trang sau 2 lần vi phạm vẫn hiển thị đúng `2/3` vi phạm và đồng hồ đếm ngược đồng bộ từ server `expires_at`.
3. Giảng viên ngoài phân công môn truy cập log giám sát thi thử bị chặn `403 Forbidden`.

## Out of Scope (V2 Backlog)
- Chụp ảnh Webcam định kỳ / nhận diện khuôn mặt AI.
- Ứng dụng Desktop khóa OS cấp hệ điều hành (Safe Exam Browser).
