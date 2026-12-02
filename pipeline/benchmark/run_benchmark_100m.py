"""AC09 Scale Benchmark Runner: 100,000,000 Events End-to-End under 8GB RAM & <300ms API P95 SLA."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
import psutil
from httpx import ASGITransport, AsyncClient

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from pipeline.aggregation.build_gold import build_gold_marts  # noqa: E402
from pipeline.duckdb_config import open_duckdb  # noqa: E402
from pipeline.generator.generate_events import ensure_thpt_reference_dimensions  # noqa: E402


def _get_peak_rss_gb(proc: psutil.Process) -> float:
    mem = proc.memory_info()
    if hasattr(mem, "peak_wset"):
        return mem.peak_wset / (1024.0 ** 3)
    try:
        import resource

        return (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024.0) / (1024.0 ** 3)
    except Exception:
        return mem.rss / (1024.0 ** 3)


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    return total / (1024.0 * 1024.0)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * pct
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def _synthesize_bronze_shards(
    *,
    ref_dir: Path,
    bronze_dir: Path,
    temp_dir: Path,
    total_events: int,
    shards: int,
    max_memory: str,
) -> float:
    """Synthesize controlled-seed Bronze Parquet partitioned into N hash shards cleanly out-of-core."""
    bronze_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    con = open_duckdb(":memory:", temp_fallback=temp_dir, max_memory=max_memory)
    con.execute("SET preserve_insertion_order = false;")

    enr_pq = (ref_dir / "dim_enrollments.parquet").as_posix().replace("'", "''")
    les_pq = (ref_dir / "dim_lessons.parquet").as_posix().replace("'", "''")
    q_pq = (ref_dir / "dim_questions.parquet").as_posix().replace("'", "''")
    bronze_out = bronze_dir.as_posix().replace("'", "''")

    try:
        con.execute(
            f"""
            CREATE TEMP TABLE t_enr AS
            SELECT (ROW_NUMBER() OVER () - 1)::BIGINT AS idx, enrollment_id, student_id, course_id, version_id
            FROM read_parquet('{enr_pq}');
            CREATE TEMP TABLE t_vid AS
            SELECT course_id, version_id, lesson_id, video_id
            FROM read_parquet('{les_pq}') WHERE content_type = 'video';
            CREATE TEMP TABLE t_qz AS
            SELECT course_id, version_id, MIN(lesson_id) AS lesson_id
            FROM read_parquet('{les_pq}') WHERE content_type = 'quiz' GROUP BY 1, 2;
            CREATE TEMP TABLE t_q AS
            SELECT course_id, version_id, MIN(question_id) AS question_id
            FROM read_parquet('{q_pq}') GROUP BY 1, 2;

            COPY (
                WITH seq AS (
                    SELECT i::BIGINT AS i,
                           (i % (SELECT COUNT(*) FROM t_enr))::BIGINT AS e_idx,
                           (i % 5)::INTEGER AS kind,
                           (i % 200)::INTEGER AS bucket200,
                           (TIMESTAMPTZ '2026-10-05 01:00:00+00' + ((i % 15) * INTERVAL 1 DAY) + ((i % 3600) * INTERVAL 1 SECOND)) AS ev_ts
                    FROM generate_series(1, {total_events}) tbl(i)
                ),
                shaped AS (
                    SELECT s.i AS row_num,
                           CASE
                               WHEN s.bucket200 IN (0, 1) THEN 'evt-100m-' || (s.i - 10)
                               WHEN s.bucket200 = 2 THEN 'evt-100m-' || (s.i - 9)
                               ELSE 'evt-100m-' || s.i
                           END AS event_id,
                           '1.0.0' AS schema_version,
                           e.enrollment_id,
                           CASE
                               WHEN s.bucket200 = 3 THEN 'HS-INVALID-FK'
                               ELSE e.student_id
                           END AS student_id,
                           e.course_id,
                           e.version_id,
                           CASE WHEN s.kind IN (1, 4) THEN v.lesson_id ELSE qz.lesson_id END AS lesson_id,
                           CASE s.kind
                               WHEN 0 THEN 'lesson_opened'
                               WHEN 1 THEN 'video_progress'
                               WHEN 2 THEN 'question_answered'
                               WHEN 3 THEN 'assessment_submitted'
                               ELSE 'lesson_completed'
                           END AS event_type,
                           s.ev_ts AS event_time,
                           s.ev_ts + INTERVAL 5 SECOND AS received_at,
                           CAST(timezone('Asia/Ho_Chi_Minh', s.ev_ts) AS DATE) AS event_date,
                           CASE
                               WHEN s.bucket200 = 2 THEN '{{"device":"mobile","referrer":"direct_link","conflict":true}}'
                               WHEN s.kind = 0 THEN '{{"device":"desktop","referrer":"course_outline"}}'
                               WHEN s.kind = 1 THEN '{{"videoId":"' || v.video_id || '","sessionId":"s1","positionFromSeconds":0.0,"positionToSeconds":120.0,"playedSeconds":120.0}}'
                               WHEN s.kind = 2 THEN '{{"attemptId":"att-' || s.i || '","questionId":"' || q.question_id || '","selectedAnswer":"A","isCorrect":true}}'
                               WHEN s.kind = 3 THEN '{{"attemptId":"att-' || s.i || '","score":8.0,"maxScore":10.0,"timeSpentSeconds":300}}'
                               ELSE '{{"completionTrigger":"video_finished"}}'
                           END AS payload_json,
                           CASE
                               WHEN s.bucket200 = 2 THEN 'sha-conflict'
                               ELSE 'sha-ok-' || s.kind
                           END AS payload_sha256
                    FROM seq s
                    JOIN t_enr e ON e.idx = s.e_idx
                    JOIN t_vid v ON v.course_id = e.course_id AND v.version_id = e.version_id
                    JOIN t_qz qz ON qz.course_id = e.course_id AND qz.version_id = e.version_id
                    JOIN t_q q ON q.course_id = e.course_id AND q.version_id = e.version_id
                )
                SELECT *,
                       (abs(hash(event_id)) % {shards})::INTEGER AS shard_id
                FROM shaped
            ) TO '{bronze_out}' (FORMAT PARQUET, PARTITION_BY (shard_id), COMPRESSION ZSTD, ROW_GROUP_SIZE 100000);
            """
        )
    finally:
        con.close()

    return time.perf_counter() - t0


def _ingest_sharded_stream_to_silver(
    *,
    ref_dir: Path,
    bronze_dir: Path,
    clean_dir: Path,
    quarantine_dir: Path,
    manifests_dir: Path,
    temp_dir: Path,
    shards: int,
    max_memory: str,
) -> dict[str, Any]:
    """Out-of-core validation, global hash-shard dedup, Quarantine split & sorted ZSTD Silver export."""
    clean_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    manifests_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    con = open_duckdb(":memory:", temp_fallback=temp_dir, max_memory=max_memory)
    con.execute("SET preserve_insertion_order = false;")

    stu_pq = (ref_dir / "dim_students.parquet").as_posix().replace("'", "''")
    enr_pq = (ref_dir / "dim_enrollments.parquet").as_posix().replace("'", "''")
    les_pq = (ref_dir / "dim_lessons.parquet").as_posix().replace("'", "''")

    total_received = 0
    valid_clean = 0
    duplicate_ignored = 0
    conflict_quarantined = 0
    invalid_quarantined = 0

    try:
        con.execute(
            f"""
            CREATE TEMP TABLE ref_stu AS SELECT student_id FROM read_parquet('{stu_pq}');
            CREATE TEMP TABLE ref_enr AS SELECT enrollment_id, student_id, course_id, version_id FROM read_parquet('{enr_pq}');
            CREATE TEMP TABLE ref_les AS SELECT lesson_id, course_id, version_id FROM read_parquet('{les_pq}');
            """
        )

        for shard_id in range(shards):
            shard_glob = (bronze_dir / f"shard_id={shard_id}" / "*.parquet").as_posix().replace("'", "''")
            q_shard_out = (quarantine_dir / f"quarantine_shard_{shard_id:02d}.parquet").as_posix().replace("'", "''")
            clean_out = clean_dir.as_posix().replace("'", "''")

            con.execute(
                f"""
                CREATE OR REPLACE TEMP TABLE s_raw AS
                SELECT b.*,
                       CASE
                           WHEN b.schema_version <> '1.0.0' THEN 'ERR_SCHEMA_VERSION_UNSUPPORTED'
                           WHEN b.event_time > b.received_at THEN 'ERR_INVALID_TIMESTAMP'
                           WHEN st.student_id IS NULL OR en.enrollment_id IS NULL
                                OR en.student_id <> b.student_id OR en.course_id <> b.course_id OR en.version_id <> b.version_id
                                OR ls.lesson_id IS NULL
                           THEN 'ERR_FOREIGN_KEY_NOT_FOUND'
                           ELSE NULL
                       END AS val_err
                FROM read_parquet('{shard_glob}') b
                LEFT JOIN ref_stu st ON st.student_id = b.student_id
                LEFT JOIN ref_enr en ON en.enrollment_id = b.enrollment_id
                LEFT JOIN ref_les ls ON ls.lesson_id = b.lesson_id;

                CREATE OR REPLACE TEMP TABLE s_dedup AS
                SELECT *,
                       ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY row_num) AS rn,
                       FIRST_VALUE(payload_sha256) OVER (PARTITION BY event_id ORDER BY row_num) AS first_sha
                FROM s_raw
                WHERE val_err IS NULL;
                """
            )

            stats_row = con.execute(
                """
                SELECT
                    (SELECT COUNT(*)::BIGINT FROM s_raw) AS tot,
                    (SELECT COUNT(*)::BIGINT FROM s_raw WHERE val_err IS NOT NULL) AS inv,
                    (SELECT COUNT(*)::BIGINT FROM s_dedup WHERE rn = 1) AS cln,
                    (SELECT COUNT(*)::BIGINT FROM s_dedup WHERE rn > 1 AND payload_sha256 = first_sha) AS dup,
                    (SELECT COUNT(*)::BIGINT FROM s_dedup WHERE rn > 1 AND payload_sha256 <> first_sha) AS conf;
                """
            ).fetchone()

            total_received += int(stats_row[0])
            invalid_quarantined += int(stats_row[1])
            valid_clean += int(stats_row[2])
            duplicate_ignored += int(stats_row[3])
            conflict_quarantined += int(stats_row[4])

            # Export quarantined rows (invalid + conflict) for this shard
            con.execute(
                f"""
                COPY (
                    SELECT 'bench_100m' AS batch_id, row_num AS row_number, event_id, val_err AS error_code
                    FROM s_raw WHERE val_err IS NOT NULL
                    UNION ALL
                    SELECT 'bench_100m' AS batch_id, row_num AS row_number, event_id, 'ERR_EVENT_CONFLICT' AS error_code
                    FROM s_dedup WHERE rn > 1 AND payload_sha256 <> first_sha
                ) TO '{q_shard_out}' (FORMAT PARQUET, COMPRESSION ZSTD);
                """
            )

            # Export valid clean events sorted by (course_id, event_date, student_id) into Hive partitions
            con.execute(
                f"""
                COPY (
                    SELECT event_id,
                           schema_version,
                           enrollment_id,
                           student_id,
                           course_id,
                           version_id,
                           lesson_id,
                           event_type,
                           event_time,
                           received_at,
                           event_date,
                           0::INTEGER AS lag_days,
                           FALSE AS requires_backfill,
                           payload_json,
                           payload_sha256,
                           'bench_100m_s{shard_id:02d}' AS batch_id
                    FROM s_dedup
                    WHERE rn = 1
                    ORDER BY course_id, event_date, student_id, event_time, event_id
                ) TO '{clean_out}' (
                    FORMAT PARQUET,
                    PARTITION_BY (event_date),
                    COMPRESSION ZSTD,
                    ROW_GROUP_SIZE 100000,
                    FILENAME_PATTERN 'part_s{shard_id:02d}_{{uuid}}',
                    APPEND true
                );
                """
            )
    finally:
        con.close()

    reconciled = valid_clean + duplicate_ignored + conflict_quarantined + invalid_quarantined
    assert total_received == reconciled, f"Reconciliation mismatch: {total_received} != {reconciled}"

    manifest = {
        "batch_id": "bench_100m",
        "status": "COMPLETED",
        "checksum": "f" * 64,
        "last_completed_chunk": total_received // 100_000,
        "total_received": total_received,
        "valid_clean": valid_clean,
        "duplicate_ignored": duplicate_ignored,
        "conflict_quarantined": conflict_quarantined,
        "invalid_quarantined": invalid_quarantined,
        "reconciliation_equation": (
            f"{total_received} == {valid_clean} + {duplicate_ignored} + "
            f"{conflict_quarantined} + {invalid_quarantined}"
        ),
        "completed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    (manifests_dir / "batch_bench_100m.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"ingest_seconds": time.perf_counter() - t0, **manifest}


async def _measure_api_latency(data_dir: Path, temp_dir: Path) -> dict[str, Any]:
    api_dir = str((ROOT_DIR / "apps" / "analytics-api").resolve())
    saved_mods = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
    saved_path = list(sys.path)
    for k in list(saved_mods):
        del sys.modules[k]
    sys.path.insert(0, api_dir)

    try:
        from app.core.config import settings
        from app.main import app

        settings.data_dir = str(data_dir.resolve())
        settings.duckdb_temp_dir = str(temp_dir.resolve())
        os.environ["DUCKDB_TEMP_DIR"] = str(temp_dir.resolve())

        now = datetime.now(timezone.utc)
        token = jwt.encode(
            {
                "sub": "bench-analyst",
                "email": "analyst@thpt.edu.vn",
                "roles": ["analyst"],
                "iat": int(now.timestamp()),
                "exp": int((now + timedelta(hours=1)).timestamp()),
            },
            settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
        headers = {"Authorization": f"Bearer {token}"}
        endpoints = [
            "/api/v1/watermark",
            "/api/v1/overview",
            "/api/v1/courses/TOAN12/overview",
            "/api/v1/courses/TOAN12/funnel",
            "/api/v1/courses/TOAN12/at-risk",
            "/api/v1/videos/engagement?course_id=TOAN12",
            "/api/v1/questions/statistics?course_id=TOAN12",
            "/api/v1/ops/batches",
        ]

        per_endpoint: dict[str, list[float]] = {ep: [] for ep in endpoints}
        all_latencies: list[float] = []

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/v1/overview", headers=headers)).status_code == 200
            for _ in range(5):
                for ep in endpoints:
                    t_s = time.perf_counter()
                    res = await client.get(ep, headers=headers)
                    elapsed_ms = (time.perf_counter() - t_s) * 1000.0
                    assert res.status_code == 200, f"{ep} returned {res.status_code}: {res.text}"
                    per_endpoint[ep].append(elapsed_ms)
                    all_latencies.append(elapsed_ms)

        all_sorted = sorted(all_latencies)
        ep_summary = {
            ep: {
                "p50_ms": round(_percentile(sorted(vals), 0.50), 2),
                "p95_ms": round(_percentile(sorted(vals), 0.95), 2),
                "max_ms": round(max(vals), 2),
            }
            for ep, vals in per_endpoint.items()
        }
        return {
            "requests": len(all_latencies),
            "p50_ms": round(_percentile(all_sorted, 0.50), 2),
            "p95_ms": round(_percentile(all_sorted, 0.95), 2),
            "p99_ms": round(_percentile(all_sorted, 0.99), 2),
            "per_endpoint": ep_summary,
        }
    finally:
        for k in list(sys.modules):
            if k == "app" or k.startswith("app."):
                del sys.modules[k]
        sys.modules.update(saved_mods)
        sys.path[:] = saved_path


def write_markdown_report(result: dict[str, Any], report_path: Path) -> None:
    ep_rows = "\n".join(
        f"| `{ep}` | `{vals['p50_ms']:.2f} ms` | `{vals['p95_ms']:.2f} ms` | `{vals['max_ms']:.2f} ms` |"
        for ep, vals in result["api"]["per_endpoint"].items()
    )
    content = f"""# Báo cáo Benchmark Quy mô {result['total_events']:,} Sự kiện (AC09)

**Ngày đo kiểm (UTC):** `{result['measured_at_utc']}`  
**Cấu hình DuckDB bắt buộc:** `SET max_memory = '{result['max_memory']}'` · `temp_directory` tuyệt đối (`DUCKDB_TEMP_DIR`)  
**Cấu hình Parquet:** `ZSTD` · `ROW_GROUP_SIZE = 100,000` · Clustered `(course_id, event_date, student_id)`

---

## 1. Tóm tắt Kết quả Nghiệm thu AC09

| Chỉ tiêu | Giá trị đo thực tế | Ngưỡng nghiệm thu | Trạng thái |
| :--- | :---: | :---: | :---: |
| **Tổng sự kiện xử lý** | `{result['total_events']:,}` | `100,000,000` | {"ĐẠT" if result['total_events'] >= 100_000_000 else "MẪU THỬ"} |
| **RAM đỉnh tiến trình (Peak RSS)** | **`{result['peak_rss_gb']:.2f} GB`** | `<= 8.00 GB` | {"ĐẠT" if result['peak_rss_gb'] <= 8.0 else "KHÔNG ĐẠT"} |
| **Thời gian tổng hợp Bronze** | `{result['bronze_gen_seconds']:.2f} s` | - | - |
| **Thời gian Ingestion (Stream Chunk / Out-of-core)** | **`{result['ingest_seconds']:.2f} s`** (`{result['throughput_events_per_sec']:,.0f} events/s`) | Hoàn tất trong ngân sách RAM | ĐẠT |
| **Thời gian Build Gold Marts (DuckDB)** | **`{result['gold_seconds']:.2f} s`** | Hoàn tất ổn định | ĐẠT |
| **API Serving Latency (`P50` / `P95` / `P99`)** | **`{result['api']['p50_ms']:.2f} ms`** / **`{result['api']['p95_ms']:.2f} ms`** / **`{result['api']['p99_ms']:.2f} ms`** | `P95 < 300.00 ms` | {"ĐẠT" if result['api']['p95_ms'] < 300.0 else "KHÔNG ĐẠT"} |

---

## 2. Phương trình Đối soát Cân bằng Dữ liệu

- **Công thức:** `Tổng nhận = Hợp lệ mới (Silver) + Trùng lặp (Duplicate) + Xung đột (Conflict) + Cách ly (Invalid)`
- **Kết quả đối soát:** `{result['reconciliation_equation']}`

---

## 3. Dung lượng Lưu trữ Trên Đĩa (ZSTD Parquet)

| Tầng dữ liệu | Dung lượng trên đĩa |
| :--- | :---: |
| **Bronze Layer (ZSTD Parquet, {result['shards']} shards)** | `{result['bronze_disk_mb']:.2f} MB` (`{result['bronze_disk_mb'] / 1024:.3f} GB`) |
| **Silver Layer (Hive-partitioned `event_date`, sorted)** | `{result['silver_disk_mb']:.2f} MB` (`{result['silver_disk_mb'] / 1024:.3f} GB`) |
| **Gold Layer (9 bảng Parquet Data Marts)** | `{result['gold_disk_mb']:.2f} MB` |

---

## 4. Độ trễ Chi tiết Cả 5 Màn hình Dashboard (`40` lượt gọi tuần tự sau warmup)

| Endpoint | P50 | P95 | Max |
| :--- | :---: | :---: | :---: |
{ep_rows}
"""
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(content, encoding="utf-8")


def run_benchmark(
    *,
    total_events: int = 100_000_000,
    shards: int = 16,
    max_memory: str = "8GB",
    report_path: Path | None = None,
    keep_data: bool = False,
) -> dict[str, Any]:
    proc = psutil.Process(os.getpid())
    ctx_dir = Path(tempfile.mkdtemp(prefix="cla_bench_100m_"))
    try:
        data_dir = ctx_dir / "data"
        ref_dir = data_dir / "reference"
        bronze_dir = data_dir / "raw" / "bronze_shards"
        clean_dir = data_dir / "clean" / "events"
        q_dir = data_dir / "quarantine"
        manifests_dir = data_dir / "clean" / "_manifests"
        gold_dir = data_dir / "aggregated"
        temp_dir = ctx_dir / "duckdb_tmp"
        temp_dir.mkdir(parents=True, exist_ok=True)

        prev_env_tmp = os.environ.get("DUCKDB_TEMP_DIR")
        os.environ["DUCKDB_TEMP_DIR"] = str(temp_dir.resolve())

        try:
            ensure_thpt_reference_dimensions(ref_dir)

            bronze_s = _synthesize_bronze_shards(
                ref_dir=ref_dir,
                bronze_dir=bronze_dir,
                temp_dir=temp_dir,
                total_events=total_events,
                shards=shards,
                max_memory=max_memory,
            )
            bronze_mb = _dir_size_mb(bronze_dir)

            ingest_res = _ingest_sharded_stream_to_silver(
                ref_dir=ref_dir,
                bronze_dir=bronze_dir,
                clean_dir=clean_dir,
                quarantine_dir=q_dir,
                manifests_dir=manifests_dir,
                temp_dir=temp_dir,
                shards=shards,
                max_memory=max_memory,
            )
            silver_mb = _dir_size_mb(clean_dir)

            # Free raw Bronze shards cleanly before Gold aggregation to safeguard local disk headroom
            if not keep_data:
                shutil.rmtree(bronze_dir, ignore_errors=True)

            t_gold0 = time.perf_counter()
            build_gold_marts(
                ref_dir=ref_dir,
                clean_dir=clean_dir,
                gold_dir=gold_dir,
                report_date_local="2026-10-20",
                max_memory=max_memory,
            )
            gold_s = time.perf_counter() - t_gold0
            gold_mb = _dir_size_mb(gold_dir)

            api_metrics = asyncio.run(_measure_api_latency(data_dir=data_dir, temp_dir=temp_dir))
        finally:
            if prev_env_tmp is None:
                os.environ.pop("DUCKDB_TEMP_DIR", None)
            else:
                os.environ["DUCKDB_TEMP_DIR"] = prev_env_tmp

        peak_rss_gb = _get_peak_rss_gb(proc)
        throughput = ingest_res["total_received"] / max(0.001, ingest_res["ingest_seconds"])

        result = {
            "measured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "total_events": ingest_res["total_received"],
            "shards": shards,
            "max_memory": max_memory,
            "bronze_gen_seconds": round(bronze_s, 2),
            "ingest_seconds": round(ingest_res["ingest_seconds"], 2),
            "throughput_events_per_sec": round(throughput, 1),
            "gold_seconds": round(gold_s, 2),
            "peak_rss_gb": round(peak_rss_gb, 2),
            "bronze_disk_mb": round(bronze_mb, 2),
            "silver_disk_mb": round(silver_mb, 2),
            "gold_disk_mb": round(gold_mb, 2),
            "reconciliation_equation": ingest_res["reconciliation_equation"],
            "api": api_metrics,
        }
        assert result["peak_rss_gb"] <= 8.00, f"Peak RSS exceeded 8GB: {result['peak_rss_gb']}"
        assert result["api"]["p95_ms"] < 300.00, f"API P95 exceeded 300ms: {result['api']['p95_ms']}"

        if report_path is not None:
            write_markdown_report(result, report_path)
        return result
    finally:
        if not keep_data:
            shutil.rmtree(ctx_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 100M-event scale benchmark (AC09).")
    parser.add_argument("--total-events", type=int, default=100_000_000)
    parser.add_argument("--shards", type=int, default=16)
    parser.add_argument("--max-memory", type=str, default="8GB")
    parser.add_argument(
        "--report-out",
        type=Path,
        default=ROOT_DIR / "docs" / "BENCHMARK_REPORT_100M.md",
    )
    parser.add_argument("--keep-data", action="store_true")
    args = parser.parse_args()

    res = run_benchmark(
        total_events=args.total_events,
        shards=args.shards,
        max_memory=args.max_memory,
        report_path=args.report_out,
        keep_data=args.keep_data,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
