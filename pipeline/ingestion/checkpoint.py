"""Batch Manifest, SHA-256 Checksum Verification, and Chunk Checkpoint/Resume Manager."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CHUNK_PARQUET_RE = re.compile(r"^part-(?P<batch>.+)-(?P<chunk>\d{5})\.parquet$")


def compute_file_sha256(file_path: Path, buf_size: int = 1024 * 1024) -> str:
    """Stream-compute SHA-256 digest without loading the file into RAM."""
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(buf_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


@dataclass(slots=True)
class BatchCheckpoint:
    batch_id: str
    status: str
    checksum_sha256: str
    chunk_size: int
    last_completed_chunk: int = 0
    total_received: int = 0
    valid_clean: int = 0
    duplicate_ignored: int = 0
    conflict_quarantined: int = 0
    invalid_quarantined: int = 0
    quarantine_offset: int = 0
    partitions_touched: list[str] = field(default_factory=list)
    active_partitions_touched: list[str] = field(default_factory=list)
    backfill_events_count: int = 0
    updated_at_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BatchCheckpoint":
        return cls(
            batch_id=str(data["batch_id"]),
            status=str(data["status"]),
            checksum_sha256=str(data["checksum_sha256"]),
            chunk_size=int(data["chunk_size"]),
            last_completed_chunk=int(data.get("last_completed_chunk", 0)),
            total_received=int(data.get("total_received", 0)),
            valid_clean=int(data.get("valid_clean", 0)),
            duplicate_ignored=int(data.get("duplicate_ignored", 0)),
            conflict_quarantined=int(data.get("conflict_quarantined", 0)),
            invalid_quarantined=int(data.get("invalid_quarantined", 0)),
            quarantine_offset=int(data.get("quarantine_offset", 0)),
            partitions_touched=list(data.get("partitions_touched", [])),
            active_partitions_touched=list(data.get("active_partitions_touched", [])),
            backfill_events_count=int(data.get("backfill_events_count", 0)),
            updated_at_utc=str(data.get("updated_at_utc", "")),
        )


class BatchCheckpointStore:
    """Atomic file-backed checkpoint store with PENDING/PROCESSING/COMPLETED/FAILED transitions."""

    def __init__(self, manifest_dir: Path) -> None:
        self.manifest_dir = manifest_dir
        self.manifest_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, batch_id: str) -> Path:
        return self.manifest_dir / f"checkpoint_{batch_id}.json"

    def load(self, batch_id: str) -> BatchCheckpoint | None:
        path = self.path_for(batch_id)
        if not path.exists():
            return None
        return BatchCheckpoint.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save(self, ckpt: BatchCheckpoint) -> Path:
        ckpt.updated_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        target = self.path_for(ckpt.batch_id)
        tmp = self.manifest_dir / f".tmp-checkpoint_{ckpt.batch_id}.json"
        tmp.write_text(json.dumps(ckpt.to_dict(), indent=2), encoding="utf-8")
        os.replace(tmp, target)
        return target

    def init_or_load(
        self,
        *,
        batch_id: str,
        checksum_sha256: str,
        chunk_size: int,
    ) -> BatchCheckpoint:
        existing = self.load(batch_id)
        if existing is not None:
            if existing.checksum_sha256 != checksum_sha256:
                raise ValueError(
                    f"Batch '{batch_id}' checksum mismatch: expected {existing.checksum_sha256}, got {checksum_sha256}"
                )
            if existing.status in ("PROCESSING", "FAILED") and existing.chunk_size != chunk_size:
                raise ValueError(
                    f"Cannot resume batch '{batch_id}' with changed chunk_size "
                    f"({existing.chunk_size} -> {chunk_size})"
                )
            return existing

        fresh = BatchCheckpoint(
            batch_id=batch_id,
            status="PENDING",
            checksum_sha256=checksum_sha256,
            chunk_size=chunk_size,
        )
        self.save(fresh)
        return fresh


def cleanup_uncommitted_chunk_artifacts(
    *,
    batch_id: str,
    clean_dir: Path,
    quarantine_dir: Path,
    ckpt: BatchCheckpoint,
) -> int:
    """Remove partial `.tmp` files and uncommitted chunk Parquet files before resuming."""
    removed = 0
    if clean_dir.exists():
        # Always clean orphaned .tmp files belonging to this batch across all partitions
        for tmp_path in clean_dir.rglob(f".tmp-part-{batch_id}-*.parquet"):
            tmp_path.unlink(missing_ok=True)
            removed += 1

        # Remove committed-name chunk files >= last_completed_chunk in case crash hit mid-commit
        for part_path in clean_dir.rglob(f"part-{batch_id}-*.parquet"):
            match = CHUNK_PARQUET_RE.match(part_path.name)
            if match and match.group("batch") == batch_id:
                chunk_idx = int(match.group("chunk"))
                if chunk_idx >= ckpt.last_completed_chunk:
                    part_path.unlink(missing_ok=True)
                    removed += 1

    # Restore staging quarantine file length cleanly to last committed offset
    q_tmp_path = quarantine_dir / f".tmp-batch_{batch_id}.jsonl"
    if q_tmp_path.exists():
        current_size = q_tmp_path.stat().st_size
        if ckpt.last_completed_chunk == 0:
            q_tmp_path.unlink(missing_ok=True)
        elif current_size > ckpt.quarantine_offset:
            with q_tmp_path.open("r+b") as q_fh:
                q_fh.truncate(ckpt.quarantine_offset)
    return removed
