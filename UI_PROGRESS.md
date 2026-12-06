# UI Standardization & Upgrade Progress (`UI_PROGRESS.md`)

Theo dõi lộ trình 6 Phase chuẩn hóa và nâng cấp toàn bộ giao diện trên cả 2 ứng dụng (`apps/lms-web` và `apps/analytics-web`) dựa trên hợp đồng nhận diện đã khóa tại [`design.md`](./design.md).

---

## Phase 1 — Design Tokens & Shared UI Primitives `[COMPLETED]`
- [x] Hoàn thiện đầy đủ `:root` tokens (Neutral, Academic Navy Accent, Emerald Success `#047857/#ECFDF5/#A7F3D0`, Amber Warning `#B45309/#FFFBEB/#FDE68A`, Crimson Danger `#B91C1C/#FEF2F2/#FECACA`, `--shadow-card`, spacing/radius/motion) trong `apps/lms-web/src/app/globals.css`.
- [x] Đồng bộ 1:1 khối `:root` tokens, `overflow-x: clip`, `:focus-visible`, `prefers-reduced-motion` trong `apps/analytics-web/src/app/globals.css`.
- [x] Đồng bộ 1:1 bảng màu `accent`/`status` (kèm border tokens) và `boxShadow.card` trong `apps/analytics-web/tailwind.config.ts` và `apps/lms-web/tailwind.config.ts`.
- [x] Chuẩn hóa `Card` (padding `px-4 py-3.5 sm:px-5`, `p-4 sm:p-5`, whisper-shadow) và tạo `PageHeader` dùng chung tại `apps/lms-web/src/components/ui/card.tsx` & `apps/lms-web/src/components/ui/page-header.tsx`.
- [x] Thêm `PageHeader` đồng bộ và chuẩn hóa `Card`/`Input`/`Select` tại `apps/analytics-web/src/components/ui/primitives.tsx`.
- [x] Khóa toàn bộ đặc tả token, đo tương phản WCAG 2.2 AA và contract UI primitives vào `design.md`.

## Phase 2 — Auth & Profile Color Tokens `[COMPLETED]`
- [x] Rà soát và nghiệm thu `apps/lms-web/src/components/auth/login-form.tsx` (đồng bộ `<h1>` + phụ đề, sửa input mã khôi phục giữ `16px` mobile chống auto-zoom iOS, căn giữa quang học icon/nút mắt, đồng bộ Emerald `#047857/#ECFDF5/#A7F3D0` & `#BFDBFE`, gỡ `select-none` và middle-dot footer).
- [x] Rà soát và nghiệm thu `apps/lms-web/src/components/layout/user-profile-modal.tsx` (đồng bộ bề mặt whisper-shadow, viền `#BFDBFE`, Emerald status `#047857/#ECFDF5/#A7F3D0`, căn giữa quang học icon mật khẩu & overscroll containment).
- [x] Rà soát và nghiệm thu `apps/analytics-web/src/app/login/page.tsx` (chuẩn hóa phân cấp tiêu đề `<h1>`, phụ đề `text-sm leading-relaxed text-[#475569]`, viền `#BFDBFE`, `autoComplete` và footer đồng bộ).

## Phase 3 — Student Portal Pages (`apps/lms-web/src/app/student/*`) `[COMPLETED]`
- [x] Nghiệm thu `apps/lms-web/src/app/student/courses/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, bỏ `transition-all`, thêm `role="progressbar"` và căn giữa quang học icon tìm kiếm).
- [x] Nghiệm thu `apps/lms-web/src/app/student/practice/page.tsx` (`PageHeader` bổ sung `<h1>`, `max-w-7xl space-y-6`, `aria-pressed`, gắn `htmlFor` cho bộ lọc).
- [x] Nghiệm thu `apps/lms-web/src/app/student/mock-exams/page.tsx` (`PageHeader` bổ sung `<h1>`, `max-w-7xl space-y-6`, `aria-pressed`, `role="alert"`).
- [x] Nghiệm thu `apps/lms-web/src/app/student/learn/[courseVersionId]/page.tsx`, `apps/lms-web/src/app/student/mock-exams/[sessionId]/page.tsx`, `apps/lms-web/src/app/student/quiz/[quizId]/page.tsx` (đồng bộ thang `<h1>`, `max-w-7xl`, whisper-shadow header, `role="alert"`).
- [x] Nghiệm thu `apps/lms-web/src/components/exam/question-renderer-2025.tsx` (chuẩn hóa toàn bộ màu đúng/sai `#047857` / `#B91C1C`, `aria-pressed`, `aria-label` từng mệnh đề Đúng/Sai, `<label htmlFor>` + `inputMode="decimal"`, `role="status"` và icon đi kèm màu theo WCAG 2.2 AA).

## Phase 4 — Instructor Portal Pages (`apps/lms-web/src/app/instructor/*`) `[COMPLETED]`
- [x] Nghiệm thu `apps/lms-web/src/app/instructor/curriculum/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, padding `CardContent` chuẩn, `aria-pressed` và press scale `0.96`).
- [x] Nghiệm thu `apps/lms-web/src/app/instructor/students/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, bảng bọc `overflow-x-auto overscroll-x-contain` kèm `whitespace-nowrap`).
- [x] Nghiệm thu `apps/lms-web/src/app/instructor/grades/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, thay toàn bộ `#15803D` sang Emerald `#047857`, chip icon KPI đồng bộ token `design.md`, bảng `overscroll-x-contain`, `role="alert"`).
- [x] Nghiệm thu `apps/lms-web/src/app/instructor/exams/page.tsx` (bổ sung `<h1>` qua `PageHeader`, `max-w-7xl space-y-6`, `aria-pressed` + `flex-wrap` trên tab/chế độ nhập, bảng giám sát mobile-safe với `overscroll-x-contain`, `whitespace-nowrap`, `hover:bg-[#F8FAFC]`, `scope="col"`).

## Phase 5 — Analytics Web 5 Dashboard Screens (`apps/analytics-web/src/app/*`) `[COMPLETED]`
- [x] Nghiệm thu `apps/analytics-web/src/app/overview/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, chuẩn hóa padding KPI `CardContent`, gỡ `uppercase tracking-wide` trên `<thead>`, thêm `scope="col"` + `whitespace-nowrap` trên `<th>` và `overscroll-x-contain`).
- [x] Nghiệm thu `apps/analytics-web/src/app/courses/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, gỡ `uppercase tracking-wide`, thêm `scope="col"` + `whitespace-nowrap` và `overscroll-x-contain`).
- [x] Nghiệm thu `apps/analytics-web/src/app/videos/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, gỡ `uppercase tracking-wide`, thêm `scope="col"` + `whitespace-nowrap` và `overscroll-x-contain`).
- [x] Nghiệm thu `apps/analytics-web/src/app/questions/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, gỡ `uppercase tracking-wide`, thêm `scope="col"` + `whitespace-nowrap` và `overscroll-x-contain`).
- [x] Nghiệm thu `apps/analytics-web/src/app/ops/page.tsx` (`PageHeader`, `max-w-7xl space-y-6`, gỡ `uppercase tracking-wide` trên cả 3 bảng, thêm `scope="col"` + `whitespace-nowrap` trên toàn bộ 18 `<th>` và `overscroll-x-contain`).

## Phase 6 — Cross-App Audit, Regression Tests & E2E Sign-Off `[COMPLETED]`
- [x] Quét kiểm toán tĩnh `/hallmark` & `/better-interface` trên toàn bộ 56 tệp `./src` (`CROSS_APP_AUDIT: scanned=56 root_tokens=42 issues=[]`: 0 emoji, 0 token cấm, 0 màu xanh lệch chuẩn, 0 `uppercase tracking-wide`, 0 `transition-all`, 42/42 `:root` tokens khớp 1:1, 100% `PageHeader` & `max-w-7xl`).
- [x] Cập nhật & chạy kiểm thử hồi quy UI (`tests/e2e/test_b2_2_ui_rules.py`, `tests/e2e/test_exam_2025_e2e.py`) khóa kiểm tra 1:1 `:root` tokens, `PageHeader`, `max-w-7xl space-y-6`, cấm mã xanh lệch chuẩn & `uppercase tracking-wide`.
- [x] Chạy toàn bộ bộ kiểm thử `tests/e2e/run_all_tests.ps1` đạt **16/16 tiêu chí `DAT`** (exit code `0`, `SCALE-1M` peak RSS `613.2 MB`, `SCALE-10M` API `p95=79.6ms < 300ms`).
