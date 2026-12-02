"""AC08 E2E Acceptance Test: Server-side RBAC Enforcement across all roles & endpoints."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from pipeline.aggregation.build_gold import build_gold_marts  # noqa: E402
from pipeline.generator.golden_dataset import materialize_golden_dataset  # noqa: E402
from pipeline.ingestion.ingest import ingest_batch  # noqa: E402
from tests.service_loader import loaded_service_app  # noqa: E402


def _token(settings: object, sub: str, roles: list[str], assigned_courses: list[str] | None = None) -> str:
    now = datetime.now(timezone.utc)
    claims: dict = {
        "sub": sub,
        "email": f"{sub}@thpt.edu.vn",
        "roles": roles,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
    }
    if assigned_courses is not None:
        claims["assigned_courses"] = assigned_courses
    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


@pytest.mark.asyncio
async def test_ac08_rbac_matrix_enforcement(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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
    ingest_batch(
        batch_dir=golden["batches"]["ac03"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
    )
    build_gold_marts(
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )

    with loaded_service_app("analytics-api") as (settings, app):
        monkeypatch.setattr(settings, "data_dir", str(data_dir.resolve()))
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(temp_dir.resolve()))

        inst_headers = {"Authorization": f"Bearer {_token(settings, 'gv-toan-01', ['instructor'])}"}  # Resolved via dim_courses!
        analyst_headers = {"Authorization": f"Bearer {_token(settings, 'chuyen-vien-01', ['analyst'])}"}
        ops_headers = {"Authorization": f"Bearer {_token(settings, 'van-hanh-01', ['data_ops'])}"}
        stu_headers = {"Authorization": f"Bearer {_token(settings, 'hs-01', ['student'])}"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Instructor (gv-toan-01 assigned TOAN12 only)
            assert (await client.get("/api/v1/courses/TOAN12/overview", headers=inst_headers)).status_code == 200
            assert (await client.get("/api/v1/courses/TOAN12/funnel", headers=inst_headers)).status_code == 200
            at_risk_res = await client.get("/api/v1/courses/TOAN12/at-risk", headers=inst_headers)
            assert at_risk_res.status_code == 200
            assert all(item["course_id"] == "TOAN12" for item in at_risk_res.json()["items"])

            # Accessing unassigned course TIN12 MUST return 403 Forbidden
            assert (await client.get("/api/v1/courses/TIN12/overview", headers=inst_headers)).status_code == 403
            assert (await client.get("/api/v1/courses/TIN12/funnel", headers=inst_headers)).status_code == 403
            assert (await client.get("/api/v1/courses/TIN12/at-risk", headers=inst_headers)).status_code == 403
            assert (await client.get("/api/v1/overview?course_id=TIN12", headers=inst_headers)).status_code == 403
            assert (await client.get("/api/v1/videos/engagement?course_id=TIN12", headers=inst_headers)).status_code == 403
            assert (await client.get("/api/v1/questions/statistics?course_id=TIN12", headers=inst_headers)).status_code == 403

            # Scoped overview automatically returns only TOAN12
            inst_ov = await client.get("/api/v1/overview", headers=inst_headers)
            assert inst_ov.status_code == 200
            assert {b["course_id"] for b in inst_ov.json()["breakdown"]} == {"TOAN12"}
            # Instructor blocked from ops endpoints
            assert (await client.get("/api/v1/ops/batches", headers=inst_headers)).status_code == 403

            # 2. Analyst: full school-wide read without PII
            an_ov = await client.get("/api/v1/overview", headers=analyst_headers)
            assert an_ov.status_code == 200
            assert {b["course_id"] for b in an_ov.json()["breakdown"]} == {"TOAN12", "TIN12", "LY12"}
            assert (await client.get("/api/v1/courses/TIN12/overview", headers=analyst_headers)).status_code == 200
            assert (await client.get("/api/v1/questions/statistics", headers=analyst_headers)).status_code == 200

            # 3. Data Ops: ops/* allowed, ALL student/course reporting endpoints 403
            assert (await client.get("/api/v1/ops/batches", headers=ops_headers)).status_code == 200
            assert (await client.get("/api/v1/ops/quarantine", headers=ops_headers)).status_code == 200
            assert (await client.get("/api/v1/ops/watermark", headers=ops_headers)).status_code == 200
            assert (await client.get("/api/v1/overview", headers=ops_headers)).status_code == 403
            assert (await client.get("/api/v1/courses/TOAN12/at-risk", headers=ops_headers)).status_code == 403
            assert (await client.get("/api/v1/videos/engagement", headers=ops_headers)).status_code == 403
            assert (await client.get("/api/v1/questions/statistics", headers=ops_headers)).status_code == 403

            # 4. Student: 403 Forbidden everywhere
            for path in ("/api/v1/overview", "/api/v1/courses/TOAN12/overview", "/api/v1/ops/batches", "/api/v1/watermark"):
                assert (await client.get(path, headers=stu_headers)).status_code == 403
