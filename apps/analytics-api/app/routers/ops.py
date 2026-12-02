"""Pipeline Operations, Checkpoint, Watermark & Approved Backfill endpoints (Screen 5 — /api/v1/ops/*)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.security import AnalyticsUser, require_ops_access
from app.db.duckdb_client import get_data_paths, read_watermark_metadata

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline.aggregation.backfill import list_pending_backfill, run_approved_backfill  # noqa: E402

router = APIRouter(prefix="/ops", tags=["Pipeline Operations"])


class BackfillApproveRequest(BaseModel):
    target_dates: list[str] | None = None
    approved: bool = False
    approved_by: str = Field(default="")


@router.get("/watermark")
def get_ops_watermark(_: AnalyticsUser = Depends(require_ops_access)) -> dict[str, Any]:
    return read_watermark_metadata()


@router.get("/batches")
def list_batch_manifests(_: AnalyticsUser = Depends(require_ops_access)) -> dict[str, Any]:
    manifests_dir = get_data_paths()["manifests"]
    by_batch: dict[str, dict[str, Any]] = {}

    if manifests_dir.exists():
        # Merge checkpoint records first so in-progress / FAILED crashed runs show up immediately
        for cf in sorted(manifests_dir.glob("checkpoint_*.json")):
            ckpt = json.loads(cf.read_text(encoding="utf-8"))
            bid = ckpt["batch_id"]
            by_batch[bid] = {
                "batch_id": bid,
                "status": ckpt["status"],
                "checksum": ckpt.get("checksum_sha256"),
                "last_completed_chunk": int(ckpt.get("last_completed_chunk", 0)),
                "total_received": int(ckpt.get("total_received", 0)),
                "valid_clean": int(ckpt.get("valid_clean", 0)),
                "duplicate_ignored": int(ckpt.get("duplicate_ignored", 0)),
                "conflict_quarantined": int(ckpt.get("conflict_quarantined", 0)),
                "invalid_quarantined": int(ckpt.get("invalid_quarantined", 0)),
                "backfill_events_count": int(ckpt.get("backfill_events_count", 0)),
                "completed_at_utc": ckpt.get("updated_at_utc"),
            }

        for mf in sorted(manifests_dir.glob("batch_*.json"), reverse=True):
            data = json.loads(mf.read_text(encoding="utf-8"))
            bid = data["batch_id"]
            prev = by_batch.get(bid, {})
            merged = {**prev, **data}
            merged.setdefault("last_completed_chunk", prev.get("last_completed_chunk", 0))
            by_batch[bid] = merged

    items = sorted(
        by_batch.values(),
        key=lambda row: str(row.get("completed_at_utc") or row.get("batch_id") or ""),
        reverse=True,
    )
    totals = {
        "total_received": 0,
        "valid_clean": 0,
        "duplicate_ignored": 0,
        "conflict_quarantined": 0,
        "invalid_quarantined": 0,
    }
    for row in items:
        for k in totals:
            totals[k] += int(row.get(k, 0))

    return {"totals": totals, "batches": items}


@router.get("/backfill-pending")
def get_pending_backfills(_: AnalyticsUser = Depends(require_ops_access)) -> dict[str, Any]:
    paths = get_data_paths()
    pending = list_pending_backfill(
        clean_dir=paths["clean"],
        max_memory=settings.duckdb_max_memory,
    )
    audit_path = paths["manifests"] / "backfill_audit.jsonl"
    audits: list[dict[str, Any]] = []
    if audit_path.exists():
        for line in reversed(audit_path.read_text(encoding="utf-8").splitlines()):
            if line.strip():
                audits.append(json.loads(line))
    return {**pending, "audit_history": audits[:50]}


@router.post("/backfill/approve")
def approve_backfill(
    payload: BackfillApproveRequest,
    user: AnalyticsUser = Depends(require_ops_access),
) -> dict[str, Any]:
    if not user.roles.intersection({"data_ops", "admin"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ vai trò data_ops hoặc admin mới có quyền phê duyệt backfill",
        )
    if not payload.approved or not payload.approved_by.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phải xác nhận approved=true và ghi rõ danh tính approved_by",
        )

    paths = get_data_paths()
    watermark = read_watermark_metadata()
    try:
        res = run_approved_backfill(
            target_dates=payload.target_dates,
            approved=payload.approved,
            approved_by=payload.approved_by,
            ref_dir=paths["reference"],
            clean_dir=paths["clean"],
            gold_dir=paths["aggregated"],
            lock_dir=paths["clean"].parent / "locks",
            manifest_dir=paths["manifests"],
            report_date_local=watermark.get("report_date_local"),
            max_memory=settings.duckdb_max_memory,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return res


@router.get("/quarantine")
def list_quarantine_records(
    batch_id: str | None = None,
    error_code: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    _: AnalyticsUser = Depends(require_ops_access),
) -> dict[str, Any]:
    q_dir = get_data_paths()["quarantine"]
    records: list[dict[str, Any]] = []

    if q_dir.exists():
        pattern = f"batch_{batch_id}.jsonl" if batch_id else "batch_*.jsonl"
        for qf in sorted(q_dir.glob(pattern), reverse=True):
            with qf.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    if error_code and rec.get("error_code") != error_code:
                        continue
                    records.append(rec)
                    if len(records) >= limit:
                        return {"items": records, "returned": len(records)}

    return {"items": records, "returned": len(records)}
