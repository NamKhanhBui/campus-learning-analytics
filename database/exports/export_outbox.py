"""Transactional Outbox exporter (FOR UPDATE SKIP LOCKED -> atomic JSONL + SHA-256 manifest)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import asyncpg

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_RAW_DIR = ROOT_DIR / "data" / "raw"


def get_dsn() -> str:
    raw = os.getenv(
        "DATABASE_URL",
        "postgresql://cla_user:cla_secret_2026@localhost:5432/campus_lms",
    )
    return raw.replace("postgresql+asyncpg://", "postgresql://")


def _to_utc_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def row_to_bronze_envelope(row: dict[str, Any]) -> dict[str, Any]:
    """Convert an OLTP telemetry_events row into the canonical Bronze JSON Envelope."""
    raw_payload = row["payload"]
    if isinstance(raw_payload, str):
        raw_payload = json.loads(raw_payload)

    ev_ts = row["event_timestamp"]
    rc_ts = row["created_at"]
    if ev_ts.tzinfo is None:
        ev_ts = ev_ts.replace(tzinfo=timezone.utc)
    if rc_ts.tzinfo is None:
        rc_ts = rc_ts.replace(tzinfo=timezone.utc)
    # Safeguard invariant: eventTime <= receivedAt
    if ev_ts > rc_ts:
        ev_ts = rc_ts

    return {
        "eventId": row["event_id"],
        "schemaVersion": row.get("schema_version") or "1.0.0",
        "enrollmentId": row["enrollment_id"],
        "studentId": row["student_id"],
        "courseId": row["course_id"],
        "versionId": row["course_version_id"],
        "lessonId": row.get("lesson_id"),
        "eventType": row["event_type"],
        "eventTime": _to_utc_z(ev_ts),
        "receivedAt": _to_utc_z(rc_ts),
        "payload": raw_payload,
    }


def write_bronze_batch_atomic(
    rows: list[dict[str, Any]],
    raw_dir: Path = DEFAULT_RAW_DIR,
    batch_id: str | None = None,
) -> dict[str, Any]:
    """Write events.jsonl + manifest.json atomically into data/raw/batch_{batch_id}/."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    bid = batch_id or f"{now.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"

    staging_dir = raw_dir / f".tmp_batch_{bid}"
    target_dir = raw_dir / f"batch_{bid}"
    staging_dir.mkdir(parents=True, exist_ok=True)

    jsonl_lines = [
        json.dumps(row_to_bronze_envelope(r), ensure_ascii=False, separators=(",", ":"))
        for r in rows
    ]
    jsonl_bytes = ("\n".join(jsonl_lines) + "\n").encode("utf-8") if jsonl_lines else b""
    checksum = hashlib.sha256(jsonl_bytes).hexdigest()

    events_tmp = staging_dir / "events.jsonl"
    events_tmp.write_bytes(jsonl_bytes)

    manifest = {
        "batchId": bid,
        "checksum": checksum,
        "hashAlgorithm": "sha256",
        "recordCount": len(rows),
        "exportedAt": _to_utc_z(now),
        "status": "READY",
    }
    manifest_tmp = staging_dir / "manifest.json"
    manifest_tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    os.replace(staging_dir, target_dir)
    manifest["batchDir"] = str(target_dir)
    return manifest


async def export_outbox_pg(
    dsn: str | None = None,
    raw_dir: Path = DEFAULT_RAW_DIR,
    batch_size: int = 10_000,
) -> dict[str, Any] | None:
    """Lock unexported Outbox rows with FOR UPDATE SKIP LOCKED, write Bronze batch, then mark exported."""
    conn = await asyncpg.connect(dsn or get_dsn())
    try:
        async with conn.transaction():
            records = await conn.fetch(
                """
                SELECT event_id,
                       event_type,
                       enrollment_id,
                       student_id,
                       course_id,
                       course_version_id,
                       lesson_id,
                       schema_version,
                       payload,
                       event_timestamp,
                       created_at
                FROM telemetry_events
                WHERE is_exported = FALSE
                ORDER BY created_at ASC, event_id ASC
                LIMIT $1
                FOR UPDATE SKIP LOCKED;
                """,
                batch_size,
            )
            if not records:
                return None

            rows = [dict(r) for r in records]
            manifest = write_bronze_batch_atomic(rows, raw_dir=raw_dir)
            event_ids = [r["event_id"] for r in rows]
            await conn.execute(
                "UPDATE telemetry_events SET is_exported = TRUE WHERE event_id = ANY($1::varchar[]);",
                event_ids,
            )
            return manifest
    finally:
        await conn.close()


if __name__ == "__main__":
    res = asyncio.run(export_outbox_pg())
    if res is None:
        print("No unexported telemetry_events found.")
    else:
        print(f"Exported batch: {res}")
