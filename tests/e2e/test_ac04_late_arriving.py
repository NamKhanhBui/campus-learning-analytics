"""AC04 E2E Acceptance Test: 7-Day Rolling Window Incremental Gold vs. >7d Requires Backfill Approval."""

from __future__ import annotations

import json
import multiprocessing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import jwt
import pyarrow.parquet as pq
import pytest
from httpx import ASGITransport, AsyncClient

from pipeline.aggregation.backfill import run_approved_backfill
from pipeline.aggregation.build_gold import build_gold_marts
from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.ingest import ingest_batch
from tests.service_loader import loaded_service_app


def _backfill_worker(args: tuple[str, str, str, str, str, str]) -> dict:
    ref_dir, clean_dir, gold_dir, lock_dir, manifest_dir, report_date = args
    return run_approved_backfill(
        target_dates=["2026-10-11"],
        approved=True,
        approved_by="hieu-truong-01",
        ref_dir=Path(ref_dir),
        clean_dir=Path(clean_dir),
        gold_dir=Path(gold_dir),
        lock_dir=Path(lock_dir),
        manifest_dir=Path(manifest_dir),
        report_date_local=report_date,
    )


def _ingest_worker(args: tuple[str, str, str, str, str, str, str, str]) -> dict:
    batch_dir, ref_dir, clean_dir, q_dir, dedup_db, lock_dir, gold_dir, report_date = args
    return ingest_batch(
        batch_dir=Path(batch_dir),
        ref_dir=Path(ref_dir),
        clean_dir=Path(clean_dir),
        quarantine_dir=Path(q_dir),
        dedup_db_path=Path(dedup_db),
        lock_dir=Path(lock_dir),
        gold_dir=Path(gold_dir),
        report_date_local=report_date,
    )


def test_ac04_late_arriving_rolling_window_and_approved_backfill(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    ref_dir = data_dir / "reference"
    raw_dir = data_dir / "raw"
    clean_dir = data_dir / "clean" / "events"
    q_dir = data_dir / "quarantine"
    gold_dir = data_dir / "aggregated"
    dedup_db = data_dir / "clean" / "dedup_index.duckdb"
    lock_dir = data_dir / "clean" / "locks"
    manifest_dir = data_dir / "clean" / "_manifests"

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)

    # 1. Baseline AC01 ingest + Gold as of 2026-10-20
    ingest_batch(
        batch_dir=golden["batches"]["ac01"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        lock_dir=lock_dir,
    )
    base_meta = build_gold_marts(
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
        lock_dir=lock_dir,
    )
    assert base_meta["watermark_safe_date"] == "2026-10-13"
    assert base_meta["reconciliation_window"] == {
        "start_date": "2026-10-14",
        "end_date": "2026-10-20",
        "window_days": 7,
    }
    assert base_meta["pending_backfill_events"] == 0

    school_before = {
        r["event_date"].isoformat(): r["dau_count"]
        for r in pq.read_table(gold_dir / "agg_daily_school_activity.parquet").to_pylist()
    }
    assert school_before["2026-10-18"] == 2
    assert "2026-10-11" not in school_before

    # 2. Ingest AC04 late events (evt-late-d2 k=2 & evt-late-d9 k=9) with incremental Gold enabled
    late_res = ingest_batch(
        batch_dir=golden["batches"]["ac04_late"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        lock_dir=lock_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )
    assert late_res["valid_clean"] == 2
    assert late_res["active_partitions_touched"] == ["2026-10-18"]
    assert late_res["backfill_events_count"] == 1

    # Verify Silver flags: D+2 has requires_backfill=False, D+9 has requires_backfill=True
    con = duckdb.connect(":memory:")
    silver_flags = dict(
        con.execute(
            f"SELECT event_id, requires_backfill FROM read_parquet('{clean_dir.as_posix()}/**/*.parquet', hive_partitioning=true) WHERE event_id IN ('evt-late-d2', 'evt-late-d9');"
        ).fetchall()
    )
    con.close()
    assert silver_flags == {"evt-late-d2": False, "evt-late-d9": True}

    # Verify Gold auto-updated for D+2 (2026-10-18) ONLY, NOT for D+9 (2026-10-11)
    school_after_d2 = {
        r["event_date"].isoformat(): r["dau_count"]
        for r in pq.read_table(gold_dir / "agg_daily_school_activity.parquet").to_pylist()
    }
    assert school_after_d2["2026-10-18"] == 3
    assert "2026-10-11" not in school_after_d2

    course_after_d2 = {
        (r["event_date"].isoformat(), r["course_id"]): r["dau_count"]
        for r in pq.read_table(gold_dir / "agg_daily_course_activity.parquet").to_pylist()
    }
    assert course_after_d2[("2026-10-18", "TOAN12")] == 2
    assert ("2026-10-11", "TOAN12") not in course_after_d2

    funnel_after_d2 = {
        r["lesson_id"]: r
        for r in pq.read_table(gold_dir / "agg_lesson_completion_funnel.parquet").to_pylist()
    }
    assert funnel_after_d2["toan12-l2"]["completed_count"] == 2
    assert funnel_after_d2["toan12-l2"]["drop_off_count"] == 0

    at_risk_after_d2 = {
        r["enrollment_id"]: r
        for r in pq.read_table(gold_dir / "mart_need_support_students.parquet").to_pylist()
    }
    assert "enr-02" not in at_risk_after_d2
    assert "enr-05" in at_risk_after_d2
    assert at_risk_after_d2["enr-05"]["last_active_date"] is None
    assert at_risk_after_d2["enr-05"]["days_inactive"] == 18

    meta_after_d2 = json.loads((gold_dir / "gold_metadata.json").read_text(encoding="utf-8"))
    assert meta_after_d2["pending_backfill_events"] == 1
    assert meta_after_d2["pending_backfill_dates"] == ["2026-10-11"]

    # 3. Unapproved backfill MUST fail explicitly without modifying Silver or Gold
    with pytest.raises(PermissionError, match="approved"):
        run_approved_backfill(
            target_dates=["2026-10-11"],
            approved=False,
            approved_by="",
            ref_dir=ref_dir,
            clean_dir=clean_dir,
            gold_dir=gold_dir,
            lock_dir=lock_dir,
            manifest_dir=manifest_dir,
            report_date_local="2026-10-20",
        )

    # 4. Run approved backfill CONCURRENTLY with an unrelated active-window ingest batch under Partition Lock!
    concurrent_batch = raw_dir / "batch_concurrent_d2"
    concurrent_batch.mkdir(parents=True, exist_ok=True)
    extra_ev = {
        "eventId": "evt-conc-01",
        "schemaVersion": "1.0.0",
        "enrollmentId": "enr-07",
        "studentId": "hs-06",
        "courseId": "TIN12",
        "versionId": "TIN12-2026-V1",
        "lessonId": "tin12-l2",
        "eventType": "lesson_opened",
        "eventTime": "2026-10-19T02:00:00Z",
        "receivedAt": "2026-10-20T03:00:00Z",
        "payload": {"device": "desktop", "referrer": "direct_link"},
    }
    (concurrent_batch / "events.jsonl").write_text(json.dumps(extra_ev) + "\n", encoding="utf-8")

    ctx = multiprocessing.get_context("spawn")
    p_bf = ctx.Process(
        target=_backfill_worker,
        args=((str(ref_dir), str(clean_dir), str(gold_dir), str(lock_dir), str(manifest_dir), "2026-10-20"),),
    )
    p_in = ctx.Process(
        target=_ingest_worker,
        args=((
            str(concurrent_batch),
            str(ref_dir),
            str(clean_dir),
            str(q_dir),
            str(dedup_db),
            str(lock_dir),
            str(gold_dir),
            "2026-10-20",
        ),),
    )
    p_bf.start()
    p_in.start()
    p_bf.join(timeout=30.0)
    p_in.join(timeout=30.0)
    assert p_bf.exitcode == 0
    assert p_in.exitcode == 0

    # Verify approved backfill promoted evt-late-d9 and updated Gold 2026-10-11 & 2026-10-19 cleanly
    con2 = duckdb.connect(":memory:")
    prom_flag = con2.execute(
        f"SELECT requires_backfill FROM read_parquet('{clean_dir.as_posix()}/**/*.parquet', hive_partitioning=true) WHERE event_id = 'evt-late-d9';"
    ).fetchone()[0]
    con2.close()
    assert prom_flag is False

    school_final = {
        r["event_date"].isoformat(): r["dau_count"]
        for r in pq.read_table(gold_dir / "agg_daily_school_activity.parquet").to_pylist()
    }
    assert school_final["2026-10-11"] == 1
    assert school_final["2026-10-19"] == 1
    assert school_final["2026-10-18"] == 3

    at_risk_final = {
        r["enrollment_id"]: r
        for r in pq.read_table(gold_dir / "mart_need_support_students.parquet").to_pylist()
    }
    assert at_risk_final["enr-05"]["last_active_date"].isoformat() == "2026-10-11"
    assert at_risk_final["enr-05"]["last_opened_lesson"] == "toan12-l1"
    assert at_risk_final["enr-05"]["days_inactive"] == 9

    meta_final = json.loads((gold_dir / "gold_metadata.json").read_text(encoding="utf-8"))
    assert meta_final["pending_backfill_events"] == 0
    assert meta_final["pending_backfill_dates"] == []
    assert (manifest_dir / "backfill_audit.jsonl").exists()


def _make_jwt(settings: object, sub: str, roles: list[str]) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": sub,
            "email": f"{sub}@thpt.edu.vn",
            "roles": roles,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


@pytest.mark.asyncio
async def test_ac04_watermark_and_ops_backfill_api_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Watermark API, Ops batch checkpoint listing, RBAC on backfill approve, and Gold sync."""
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
    build_gold_marts(
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )
    ingest_batch(
        batch_dir=golden["batches"]["ac04_late"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        gold_dir=gold_dir,
        report_date_local="2026-10-20",
    )

    with loaded_service_app("analytics-api") as (settings, app):
        monkeypatch.setattr(settings, "data_dir", str(data_dir.resolve()))
        monkeypatch.setattr(settings, "duckdb_temp_dir", str(temp_dir.resolve()))
        ops_headers = {"Authorization": f"Bearer {_make_jwt(settings, 'ops-01', ['data_ops'])}"}
        analyst_headers = {"Authorization": f"Bearer {_make_jwt(settings, 'analyst-01', ['analyst'])}"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            wm = await client.get("/api/v1/watermark", headers=analyst_headers)
            assert wm.status_code == 200
            assert wm.json()["watermark_safe_date"] == "2026-10-13"
            assert wm.json()["pending_backfill_events"] == 1
            assert wm.json()["pending_backfill_dates"] == ["2026-10-11"]

            batches_res = await client.get("/api/v1/ops/batches", headers=ops_headers)
            assert batches_res.status_code == 200
            assert all("last_completed_chunk" in b for b in batches_res.json()["batches"])

            pending_res = await client.get("/api/v1/ops/backfill-pending", headers=ops_headers)
            assert pending_res.status_code == 200
            assert pending_res.json()["total_pending_events"] == 1
            assert pending_res.json()["dates"][0]["event_date"] == "2026-10-11"

            # Analyst cannot execute backfill write -> 403 Forbidden
            forbidden_res = await client.post(
                "/api/v1/ops/backfill/approve",
                headers=analyst_headers,
                json={"target_dates": ["2026-10-11"], "approved": True, "approved_by": "analyst-01"},
            )
            assert forbidden_res.status_code == 403

            # Data Ops approves backfill -> 200 OK & clears pending watermark
            approve_res = await client.post(
                "/api/v1/ops/backfill/approve",
                headers=ops_headers,
                json={"target_dates": ["2026-10-11"], "approved": True, "approved_by": "van-hanh-01"},
            )
            assert approve_res.status_code == 200
            assert approve_res.json()["promoted_events"] == 1

            wm_after = await client.get("/api/v1/ops/watermark", headers=ops_headers)
            assert wm_after.status_code == 200
            assert wm_after.json()["pending_backfill_events"] == 0
            assert wm_after.json()["pending_backfill_dates"] == []

