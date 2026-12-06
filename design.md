# NK LEARNING & Campus Learning Analytics — Design System Contract (`design.md`)

> Tài liệu chuẩn hóa và khóa hệ thống nhận diện giao diện cho cả 2 ứng dụng Frontend (`apps/lms-web` và `apps/analytics-web`).
> Được xây dựng theo các skill `/better-colors`, `/better-ui`, `/hallmark` và tuân thủ tuyệt đối `.antigravity/rules.md`.

---

## 1. Nguyên tắc nền tảng (Non-Negotiable Rules)

1. **Light Mode Học thuật duy nhất:** Nền giấy `#FAFAFA` (`--color-paper`), bề mặt thẻ `#FFFFFF` (`--color-surface`), đường viền `1px solid #E2E8F0` (`--color-rule`). Không dùng `dark:`.
2. **Một màu nhấn duy nhất:** Academic Navy `#1E3A8A` (`--color-accent`), giữ tỷ trọng nhỏ làm tín hiệu tương tác chính (tối đa 1 CTA điền nền chính trên mỗi khung nhìn).
3. **Bề mặt phẳng tinh gọn (Whisper Elevation):** Dùng viền `1px solid #E2E8F0` để phân tách cấu trúc kết hợp bóng siêu mảnh `--shadow-card: 0 1px 2px rgba(15, 23, 42, 0.04)`.
4. **Bo góc thống nhất:** `rounded-md` (`6px`) cho Card, Input, Select, Button, Badge.
5. **Chống AI-Slop tuyệt đối:** Cấm hoàn toàn `bg-gradient-*`, `shadow-lg`, `shadow-xl`, `shadow-2xl`, `rounded-2xl`, `rounded-3xl`, `dark:`, và mọi ký tự emoji trong UI/code.
6. **Biểu tượng chuẩn:** Chỉ sử dụng `lucide-react` với nét `strokeWidth={1.5}` và kế thừa màu qua `currentColor`.
7. **Bảo toàn 100% nghiệp vụ:** Không thay đổi endpoint API, contract dữ liệu, telemetry SDK hay routing hiện có.

---

## 2. Hệ thống CSS `:root` Design Tokens (Đồng bộ 1:1 giữa 2 ứng dụng)

Áp dụng đồng nhất trong:
- `apps/lms-web/src/app/globals.css`
- `apps/analytics-web/src/app/globals.css`

```css
:root {
  /* Neutral Surfaces & Ink */
  --color-paper: #fafafa;
  --color-paper-2: #f1f5f9;
  --color-surface: #ffffff;
  --color-rule: #e2e8f0;
  --color-rule-strong: #cbd5e1;
  --color-ink: #0f172a;
  --color-ink-2: #475569;
  --color-muted: #64748b;

  /* Single Brand Accent (Academic Navy) */
  --color-accent: #1e3a8a;
  --color-accent-hover: #1e40af;
  --color-accent-soft: #eff6ff;
  --color-accent-border: #bfdbfe;
  --color-accent-ink: #ffffff;
  --color-focus: #1e3a8a;

  /* Semantic Status Ramps */
  --color-success: #047857;
  --color-success-bg: #ecfdf5;
  --color-success-border: #a7f3d0;
  --color-warning: #b45309;
  --color-warning-bg: #fffbeb;
  --color-warning-border: #fde68a;
  --color-danger: #b91c1c;
  --color-danger-bg: #fef2f2;
  --color-danger-border: #fecaca;

  /* Elevation */
  --shadow-card: 0 1px 2px rgba(15, 23, 42, 0.04);

  /* Typography */
  --font-display: var(--font-sans), "Be Vietnam Pro", system-ui, sans-serif;
  --font-body: var(--font-sans), "Be Vietnam Pro", system-ui, sans-serif;
  --font-num: var(--font-mono), "JetBrains Mono", ui-monospace, monospace;

  /* Spacing & Layout */
  --space-2xs: 0.25rem;
  --space-xs: 0.5rem;
  --space-sm: 0.75rem;
  --space-md: 1rem;
  --space-lg: 1.5rem;
  --space-xl: 2.5rem;
  --space-2xl: 4rem;
  --space-3xl: 6rem;
  --radius-card: 6px;
  --radius-control: 6px;
  --container-max: 82.5rem;
  --gutter: clamp(1rem, 3vw, 2.5rem);

  /* Motion */
  --dur-micro: 120ms;
  --dur-short: 180ms;
  --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
}
```

### Quy tắc `@layer base` & Accessibility bắt buộc
- `overflow-x: clip;` trên `html, body` (tránh tràn ngang trên viewport 320px–375px nhưng vẫn giữ `position: sticky`).
- `scroll-padding-top: 5.5rem;` (`lms-web`) / `4.5rem;` (`analytics-web`) để anchor không bị che bởi sticky header.
- `:focus-visible { outline: 2px solid var(--color-focus); outline-offset: 2px; }`
- `button, a { -webkit-tap-highlight-color: transparent; }`
- `@media (prefers-reduced-motion: reduce)` tắt animation/transition và đặt `scroll-behavior: auto;`.

---

## 3. Bảng màu chuẩn & Đo kiểm tương phản WCAG 2.2 AA

Mọi cặp màu chữ/nền dưới đây đã được tính toán trực tiếp theo công thức Relative Luminance WCAG 2.2:

| Vai trò (Role) | Token CSS | Tailwind Key | Mã Hex | Cặp nền kiểm chứng | Tương phản đo được | Chuẩn WCAG |
| --- | --- | --- | --- | --- | --- | --- |
| Primary Ink | `--color-ink` | `ink` | `#0F172A` | `#FFFFFF` / `#FAFAFA` | `17.85:1` / `17.10:1` | AAA |
| Secondary Ink | `--color-ink-2` | `ink.muted` | `#475569` | `#FFFFFF` / `#FAFAFA` | `7.58:1` / `7.26:1` | AAA |
| Muted Meta | `--color-muted` | `ink.subtle` | `#64748B` | `#FFFFFF` / `#FAFAFA` | `4.76:1` / `4.56:1` | AA |
| Accent Solid | `--color-accent` | `accent` | `#1E3A8A` | `#FFFFFF` (`--color-accent-ink`) | `10.36:1` | AAA |
| Accent Soft | `--color-accent-soft` | `accent.soft` | `#EFF6FF` | Chữ `#1E3A8A` + viền `#BFDBFE` | `9.52:1` | AAA |
| **Success (Emerald)** | `--color-success` | `status.success` | **`#047857`** | Nền **`#ECFDF5`** + viền **`#A7F3D0`** | **`5.21:1`** (trên `#FFFFFF`: `5.48:1`) | **AA** |
| **Warning (Amber)** | `--color-warning` | `status.warning` | **`#B45309`** | Nền **`#FFFBEB`** + viền **`#FDE68A`** | **`4.84:1`** (trên `#FFFFFF`: `5.02:1`) | **AA** |
| **Danger (Crimson)** | `--color-danger` | `status.danger` | **`#B91C1C`** | Nền **`#FEF2F2`** + viền **`#FECACA`** | **`5.91:1`** (trên `#FFFFFF`: `6.47:1`) | **AA** |

### Mã màu lệch chuẩn bị cấm (Off-Token Ban List)
Tuyệt đối không sử dụng các mã màu xanh/đỏ lệch hệ token trong bất kỳ file `.tsx`/`.css` nào:
- Cấm xanh lệch: `#15803D`, `#F0FDF4`, `#BBF7D0`, `#065F46` (phải đổi sang Emerald chuẩn `#047857` / `#ECFDF5` / `#A7F3D0`).
- Cấm đỏ lệch: `#991B1B` (phải dùng Danger chuẩn `#B91C1C`).

---

## 4. Typography & Quy chuẩn Bảng dữ liệu

- **Font chính:** `Be Vietnam Pro` (`var(--font-sans)`), hỗ trợ đầy đủ dấu tiếng Việt với `font-feature-settings: "cv02", "cv03", "cv04", "cv11"`.
- **Font số liệu & mã định danh:** `JetBrains Mono` (`var(--font-mono)`) qua class `.font-mono-num` (`font-variant-numeric: tabular-nums`) cho điểm số, đếm ngược, phần trăm, MSSV, ID bài học, ngày giờ.
- **Thang tiêu đề thống nhất:**
  - `PageHeader h1`: `text-xl font-bold tracking-[-0.02em] text-[#0F172A]`
  - `PageHeader subtitle`: `mt-1 text-sm leading-relaxed text-[#475569]`
  - `CardTitle h2`: `text-sm font-semibold tracking-[-0.01em] text-[#0F172A]`
  - Auth / Exam / Video focused view `h1`: `text-lg font-bold tracking-[-0.015em] text-[#0F172A]`
- **Tiêu đề bảng (`<thead>`):** Dùng kiểu câu tự nhiên (`text-xs font-semibold text-[#475569]`, `whitespace-nowrap`), **cấm `uppercase tracking-wide`**. Mọi bảng dữ liệu phải bọc trong `overflow-x-auto overscroll-x-contain`.

---

## 5. Hợp đồng Shared UI Primitives

### 5.1. `PageHeader` (dùng chung cho mọi trang cổng & dashboard)
- Vị trí:
  - `apps/lms-web/src/components/ui/page-header.tsx`
  - `apps/analytics-web/src/components/ui/primitives.tsx` (`export function PageHeader`)
- Props contract:
```tsx
interface PageHeaderProps {
  title: string;
  description?: string;
  actions?: React.ReactNode;
  className?: string;
}
```
- Cấu trúc chuẩn:
```tsx
<div className={cn("flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between", className)}>
  <div className="min-w-0">
    <h1 className="text-xl font-bold tracking-[-0.02em] text-[#0F172A]">{title}</h1>
    {description ? (
      <p className="mt-1 text-sm leading-relaxed text-[#475569]">{description}</p>
    ) : null}
  </div>
  {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2.5">{actions}</div> : null}
</div>
```
- Khung trang bao ngoài chuẩn: `<div className="mx-auto max-w-7xl space-y-6">`.

### 5.2. `Card`, `CardHeader`, `CardTitle`, `CardContent`
- Vị trí:
  - `apps/lms-web/src/components/ui/card.tsx`
  - `apps/analytics-web/src/components/ui/primitives.tsx`
- Chuẩn hóa đồng nhất:
  - `Card`: `rounded-md border border-[#E2E8F0] bg-[#FFFFFF] shadow-[0_1px_2px_rgba(15,23,42,0.04)]`
  - `CardHeader`: `border-b border-[#E2E8F0] px-4 py-3.5 sm:px-5`
  - `CardTitle`: `text-sm font-semibold tracking-[-0.01em] text-[#0F172A]`
  - `CardContent`: `p-4 sm:p-5`

### 5.3. `Input` & `Select` (chống auto-zoom iOS & đồng nhất trạng thái)
- Vị trí:
  - `apps/lms-web/src/components/ui/input.tsx`
  - `apps/analytics-web/src/components/ui/primitives.tsx`
- Chuẩn hóa đồng nhất:
  - Kích thước mobile-first: `h-10 w-full ... text-base ... sm:h-9 sm:text-sm` (`16px` trên mobile tránh Safari tự phóng to màn hình khi focus).
  - Trạng thái focus: `focus-visible:border-[#1E3A8A] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[#1E3A8A]`
  - Trạng thái disabled: `disabled:cursor-not-allowed disabled:bg-[#F8FAFC] disabled:opacity-60`

### 5.4. `Tailwind Config` đồng bộ 1:1
- `apps/lms-web/tailwind.config.ts` và `apps/analytics-web/tailwind.config.ts` cùng khai báo:
  - `colors.canvas`, `colors.surface`, `colors.border`, `colors.ink.{DEFAULT, muted, subtle}`
  - `colors.accent.{DEFAULT, hover, soft, border}`
  - `colors.status.{success, successBg, successBorder, warning, warningBg, warningBorder, danger, dangerBg, dangerBorder}`
  - `boxShadow.card: "0 1px 2px rgba(15, 23, 42, 0.04)"`
  - `borderRadius.md: "6px"`
