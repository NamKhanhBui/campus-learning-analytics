"""AC06 E2E Acceptance Test: Watch Time vs Content Coverage (<= 100%) & M04 Completion Rate @ T."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pyarrow.parquet as pq
import pytest
from httpx import ASGITransport, AsyncClient

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from pipeline.aggregation.build_gold import build_gold_marts  # noqa: E402
from pipeline.aggregation.video_coverage import compute_watch_time_and_coverage  # noqa: E402
from pipeline.generator.golden_dataset import materialize_golden_dataset  # noqa: E402
from pipeline.ingestion.ingest import ingest_batch  # noqa: E402
from tests.service_loader import loaded_service_app  # noqa: E402


def _make_token(settings: object, sub: str, roles: list[str], assigned_courses: list[str] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "email": f"{sub}@thpt.edu.vn",
        "roles": roles,
        "assigned_courses": assigned_courses or [],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def test_ac06_video_coverage_unit_invariants() -> None:
    # Rewind overlapping intervals: WatchTime > duration, Coverage = 90.00%
    wt, cov, pct = compute_watch_time_and_coverage(
        [(0, 120), (120, 210), (60, 180), (210, 270)],
        [120, 90, 120, 60],
        300,
    )
    assert wt == 390.00
    assert cov == 270.00
    assert pct == 90.00

    # Full replay exceeding duration: Coverage strictly capped at 100.00%
    wt2, cov2, pct2 = compute_watch_time_and_coverage(
        [(0, 200), (0, 100), (-10, 250)],
        [200, 100],
        200,
    )
    assert wt2 == 300.00
    assert cov2 == 200.00
    assert pct2 == 100.00

    # Zero duration -> None (N/A)
    _, _, pct3 = compute_watch_time_and_coverage([(0, 10)], [10], 0)
    assert pct3 is None


@pytest.mark.asyncio
async def test_ac06_gold_marts_and_video_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    ref_dir = data_dir / "reference"
    raw_dir = data_dir / "raw"
    clean_dir = data_dir / "clean" / "events"
    q_dir = data_dir / "quarantine"
    gold_dir = data_dir / "aggregated"
    dedup_db = data_dir / "clean" / "dedup_index.duckdb"
    temp_dir = tmp_path / "duckdb_tmp"

    monkeypatch.setenv("DUCKDB_TEMP_DIR", str(temp_dir.resolve()))

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)
    ingest_batch(
        batch_dir=golden["batches"]["ac01"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
    )

    meta = build_gold_marts(
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )
    assert meta["report_date_local"] == "2026-10-20"
    assert meta["watermark_safe_date"] == "2026-10-13"
    assert (gold_dir / "fact_enrollment_completion.parquet").exists()

    # Check exact video engagement Gold values
    vid_rows = pq.read_table(gold_dir / "agg_video_engagement.parquet").to_pylist()
    by_key = {(r["lesson_id"], r["student_id"]): r for r in vid_rows}
    assert by_key[("toan12-l1", "hs-01")]["total_watch_seconds"] == 390.00
    assert by_key[("toan12-l1", "hs-01")]["content_coverage_pct"] == 90.00
    assert by_key[("tin12-l1", "hs-01")]["total_watch_seconds"] == 300.00
    assert by_key[("tin12-l1", "hs-01")]["content_coverage_pct"] == 100.00
    assert all(r["content_coverage_pct"] <= 100.00 for r in vid_rows)

    with loaded_service_app("analytics-api") as (settings, app):
        monkeypatch.setattr(settings, "data_dir", str(data_dir.resolve()))
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(temp_dir.resolve()))
        analyst_token = _make_token(settings, "analyst-01", ["analyst"])
        headers = {"Authorization": f"Bearer {analyst_token}"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Video API check
            vid_res = await client.get("/api/v1/videos/engagement", headers=headers)
            assert vid_res.status_code == 200
            body = vid_res.json()
            assert len(body["lessons"]) == 2
            assert len(body["segments"]) > 0
            assert all(l["max_coverage_pct"] <= 100.0 for l in body["lessons"])

            # M04 Completion Rate @ T checks across timestamps T
            t_before = await client.get("/api/v1/courses/TOAN12/overview?as_of_date=2026-10-15", headers=headers)
            assert t_before.status_code == 200 and t_before.json()["completion_rate_pct"] == 0.00

            t_after = await client.get("/api/v1/courses/TOAN12/overview?as_of_date=2026-10-20", headers=headers)
            assert t_after.status_code == 200 and t_after.json()["completion_rate_pct"] == 20.00

            t_zero = await client.get("/api/v1/courses/LY12/overview?as_of_date=2026-10-20", headers=headers)
            assert t_zero.status_code == 200 and t_zero.json()["completion_rate_pct"] is None
