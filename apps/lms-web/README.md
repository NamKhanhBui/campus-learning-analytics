# Cổng Học tập THPT GDPT 2018 (`apps/lms-web`)

Ứng dụng Next.js (App Router, TypeScript, Tailwind CSS) cho Cổng Học sinh (`/student/*`), Cổng Giáo viên (`/instructor/*`) và Telemetry SDK (`src/lib/telemetry-sdk/`).

## Chạy cục bộ

```bash
cp .env.example .env.local
npm install
npx tsc --noEmit
npm run build
npm run dev
```
