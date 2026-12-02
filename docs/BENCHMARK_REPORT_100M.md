# Báo cáo Benchmark Quy mô 100,000,000 Sự kiện (AC09)

**Ngày đo kiểm (UTC):** `2026-12-02T10:34:44Z`  
**Cấu hình DuckDB bắt buộc:** `SET max_memory = '8GB'` · `temp_directory` tuyệt đối (`DUCKDB_TEMP_DIR`)  
**Cấu hình Parquet:** `ZSTD` · `ROW_GROUP_SIZE = 100,000` · Clustered `(course_id, event_date, student_id)`

---

## 1. Tóm tắt Kết quả Nghiệm thu AC09

| Chỉ tiêu | Giá trị đo thực tế | Ngưỡng nghiệm thu | Trạng thái |
| :--- | :---: | :---: | :---: |
| **Tổng sự kiện xử lý** | `100,000,000` | `100,000,000` | ĐẠT |
| **RAM đỉnh tiến trình (Peak RSS)** | **`7.99 GB`** | `<= 8.00 GB` | ĐẠT |
| **Thời gian tổng hợp Bronze** | `206.77 s` | - | - |
| **Thời gian Ingestion (Stream Chunk / Out-of-core)** | **`96.50 s`** (`1,036,247 events/s`) | Hoàn tất trong ngân sách RAM | ĐẠT |
| **Thời gian Build Gold Marts (DuckDB)** | **`27.03 s`** | Hoàn tất ổn định | ĐẠT |
| **API Serving Latency (`P50` / `P95` / `P99`)** | **`43.69 ms`** / **`60.48 ms`** / **`78.21 ms`** | `P95 < 300.00 ms` | ĐẠT |

---

## 2. Phương trình Đối soát Cân bằng Dữ liệu

- **Công thức:** `Tổng nhận = Hợp lệ mới (Silver) + Trùng lặp (Duplicate) + Xung đột (Conflict) + Cách ly (Invalid)`
- **Kết quả đối soát:** `100000000 == 98000002 + 999999 + 499999 + 500000`

---

## 3. Dung lượng Lưu trữ Trên Đĩa (ZSTD Parquet)

| Tầng dữ liệu | Dung lượng trên đĩa |
| :--- | :---: |
| **Bronze Layer (ZSTD Parquet, 16 shards)** | `1829.95 MB` (`1.787 GB`) |
| **Silver Layer (Hive-partitioned `event_date`, sorted)** | `678.54 MB` (`0.663 GB`) |
| **Gold Layer (9 bảng Parquet Data Marts)** | `0.05 MB` |

---

## 4. Độ trễ Chi tiết Cả 5 Màn hình Dashboard (`40` lượt gọi tuần tự sau warmup)

| Endpoint | P50 | P95 | Max |
| :--- | :---: | :---: | :---: |
| `/api/v1/watermark` | `2.04 ms` | `4.22 ms` | `4.69 ms` |
| `/api/v1/overview` | `59.39 ms` | `63.60 ms` | `64.43 ms` |
| `/api/v1/courses/TOAN12/overview` | `44.22 ms` | `47.91 ms` | `48.67 ms` |
| `/api/v1/courses/TOAN12/funnel` | `38.41 ms` | `42.85 ms` | `43.80 ms` |
| `/api/v1/courses/TOAN12/at-risk` | `43.58 ms` | `49.89 ms` | `50.45 ms` |
| `/api/v1/videos/engagement?course_id=TOAN12` | `56.20 ms` | `81.05 ms` | `87.02 ms` |
| `/api/v1/questions/statistics?course_id=TOAN12` | `47.88 ms` | `51.14 ms` | `51.80 ms` |
| `/api/v1/ops/batches` | `2.36 ms` | `18.48 ms` | `22.42 ms` |
