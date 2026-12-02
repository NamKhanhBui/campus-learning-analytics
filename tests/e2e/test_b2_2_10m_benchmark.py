"""B2.2 10,000,000-Event Gold Aggregation & API Serving Latency Benchmark (Target P95 < 300ms)."""

from __future__ import annotations

import json
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import jwt
import psutil
import pytest
from httpx import ASGITransport, AsyncClient

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from pipeline.aggregation.build_gold import build_gold_marts  # noqa: E402
from pipeline.generator.generate_events import ensure_thpt_reference_dimensions  # noqa: E402
from tests.service_loader import loaded_service_app  # noqa: E402


def _make_analyst_token(settings: object) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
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


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * pct
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


@pytest.mark.asyncio
async def test_b2_2_ten_million_events_gold_and_api_latency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data_10m"
    ref_dir = data_dir / "reference"
    clean_dir = data_dir / "clean" / "events"
    gold_dir = data_dir / "aggregated"
    manifests_dir = data_dir / "clean" / "_manifests"
    temp_dir = tmp_path / "duckdb_tmp"
    clean_dir.mkdir(parents=True, exist_ok=True)
    manifests_dir.mkdir(parents=True, exist_ok=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DUCKDB_TEMP_DIR", str(temp_dir.resolve()))

    ensure_thpt_reference_dimensions(ref_dir)
    proc = psutil.Process(os.getpid())

    # Synthesize 10,000,000 Silver ZSTD Parquet events directly via DuckDB vectorized COPY
    t0 = time.perf_counter()
    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    con.execute(f"SET temp_directory = '{temp_dir.resolve().as_posix()}';")

    enr_pq = (ref_dir / "dim_enrollments.parquet").as_posix()
    les_pq = (ref_dir / "dim_lessons.parquet").as_posix()
    q_pq = (ref_dir / "dim_questions.parquet").as_posix()
    clean_out = clean_dir.as_posix()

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
                       (TIMESTAMPTZ '2026-10-10 01:00:00+00' + ((i % 10) * INTERVAL 1 DAY) + ((i % 3600) * INTERVAL 1 SECOND)) AS ev_ts
                FROM generate_series(1, 10000000) tbl(i)
            )
            SELECT 'evt-10m-' || s.i AS event_id,
                   '1.0.0' AS schema_version,
                   e.enrollment_id,
                   e.student_id,
                   e.course_id,
                   e.version_id,
                   CASE
                       WHEN s.kind IN (1, 4) THEN v.lesson_id
                       ELSE qz.lesson_id
                   END AS lesson_id,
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
                   0::INTEGER AS lag_days,
                   FALSE AS requires_backfill,
                   CASE s.kind
                       WHEN 0 THEN '{{"device":"desktop","referrer":"course_outline"}}'
                       WHEN 1 THEN '{{"videoId":"' || v.video_id || '","sessionId":"s1","positionFromSeconds":0.0,"positionToSeconds":120.0,"playedSeconds":120.0}}'
                       WHEN 2 THEN '{{"attemptId":"att-10m-' || s.i || '","questionId":"' || q.question_id || '","selectedAnswer":"A","isCorrect":true}}'
                       WHEN 3 THEN '{{"attemptId":"att-10m-' || s.i || '","score":8.0,"maxScore":10.0,"timeSpentSeconds":300}}'
                       ELSE '{{"completionTrigger":"video_finished"}}'
                   END AS payload_json,
                   'sha-10m' AS payload_sha256,
                   'bench_10m' AS batch_id
            FROM seq s
            JOIN t_enr e ON e.idx = s.e_idx
            JOIN t_vid v ON v.course_id = e.course_id AND v.version_id = e.version_id
            JOIN t_qz qz ON qz.course_id = e.course_id AND qz.version_id = e.version_id
            JOIN t_q q ON q.course_id = e.course_id AND q.version_id = e.version_id
        ) TO '{clean_out}' (FORMAT PARQUET, PARTITION_BY (event_date), COMPRESSION ZSTD);
        """
    )
    con.close()
    t1 = time.perf_counter()

    # Write sample batch manifest for Screen 5
    (manifests_dir / "batch_bench_10m.json").write_text(
        json.dumps({
            "batch_id": "bench_10m",
            "status": "COMPLETED",
            "checksum": "a" * 64,
            "total_received": 10_000_000,
            "valid_clean": 10_000_000,
            "duplicate_ignored": 0,
            "conflict_quarantined": 0,
            "invalid_quarantined": 0,
        }),
        encoding="utf-8",
    )

    # Build Gold marts over full 10,000,000 Silver rows
    t2 = time.perf_counter()
    gold_meta = build_gold_marts(
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )
    t3 = time.perf_counter()
    assert sum(gold_meta["tables"].values()) > 0

    # Benchmark all 5-screen API endpoints across 35 requests
    endpoints = [
        "/api/v1/overview",
        "/api/v1/courses/TOAN12/overview",
        "/api/v1/courses/TOAN12/funnel",
        "/api/v1/courses/TOAN12/at-risk",
        "/api/v1/videos/engagement?course_id=TOAN12",
        "/api/v1/questions/statistics?course_id=TOAN12",
        "/api/v1/ops/batches",
    ]
    latencies_ms: list[float] = []
    with loaded_service_app("analytics-api") as (settings, app):
        monkeypatch.setattr(settings, "data_dir", str(data_dir.resolve()))
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(temp_dir.resolve()))
        headers = {"Authorization": f"Bearer {_make_analyst_token(settings)}"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Warmup call
            assert (await client.get("/api/v1/overview", headers=headers)).status_code == 200
            for _ in range(5):
                for ep in endpoints:
                    req_start = time.perf_counter()
                    res = await client.get(ep, headers=headers)
                    elapsed_ms = (time.perf_counter() - req_start) * 1000.0
                    assert res.status_code == 200
                    latencies_ms.append(elapsed_ms)

    sorted_lat = sorted(latencies_ms)
    p50 = _percentile(sorted_lat, 0.50)
    p95 = _percentile(sorted_lat, 0.95)
    p99 = _percentile(sorted_lat, 0.99)
    peak_rss_gb = proc.memory_info().peak_wset / (1024 ** 3)

    print(
        f"\n[10M BENCHMARK] synth={t1 - t0:.2f}s | build_gold={t3 - t2:.2f}s | "
        f"peak_rss={peak_rss_gb:.2f} GB | API p50={p50:.1f}ms p95={p95:.1f}ms p99={p99:.1f}ms"
    )
    assert peak_rss_gb <= 8.00
    assert p95 < 300.00
