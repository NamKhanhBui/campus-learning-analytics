"""Global DuckDB out-of-core deduplication & conflict engine (SET max_memory = '8GB')."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow as pa

from pipeline.duckdb_config import open_duckdb
from pipeline.ingestion.validate import QuarantineRecord, ValidatedEvent


@dataclass(slots=True)
class DedupResult:
    clean_events: list[ValidatedEvent]
    duplicate_count: int
    conflict_records: list[QuarantineRecord]


class GlobalDeduplicator:
    """Out-of-core DuckDB deduplicator indexing eventId + payload_sha256 and (attemptId, questionId)."""

    def __init__(self, db_path: Path, max_memory: str = "8GB") -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.con = open_duckdb(db_path, temp_fallback=db_path.parent, max_memory=max_memory)
        self._init_schema()

    def _init_schema(self) -> None:
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS silver_event_index (
                event_id VARCHAR PRIMARY KEY,
                payload_sha256 VARCHAR NOT NULL
            );
            CREATE TABLE IF NOT EXISTS qa_answer_index (
                attempt_id VARCHAR NOT NULL,
                question_id VARCHAR NOT NULL,
                is_correct BOOLEAN NOT NULL,
                PRIMARY KEY (attempt_id, question_id)
            );
            CREATE TABLE IF NOT EXISTS batch_manifest (
                batch_id VARCHAR PRIMARY KEY,
                status VARCHAR NOT NULL,
                total_received BIGINT NOT NULL,
                valid_clean BIGINT NOT NULL,
                duplicate_ignored BIGINT NOT NULL,
                conflict_quarantined BIGINT NOT NULL,
                invalid_quarantined BIGINT NOT NULL,
                checksum VARCHAR,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

    def deduplicate_chunk(
        self,
        validated_events: list[ValidatedEvent],
        batch_id: str,
    ) -> DedupResult:
        res = self.stage_chunk(validated_events, batch_id=batch_id)
        self.commit_staged_chunk(res)
        return res

    def stage_chunk(
        self,
        validated_events: list[ValidatedEvent],
        batch_id: str,
    ) -> DedupResult:
        if not validated_events:
            return DedupResult(clean_events=[], duplicate_count=0, conflict_records=[])

        # 1. Probe global DuckDB indices FIRST without mutating DB state yet
        cand_tbl = pa.table(
            {
                "pos": pa.array(range(len(validated_events)), type=pa.int32()),
                "event_id": pa.array([e.event_id for e in validated_events], type=pa.string()),
                "payload_sha256": pa.array([e.payload_sha256 for e in validated_events], type=pa.string()),
                "is_qa": pa.array([e.is_qa for e in validated_events], type=pa.bool_()),
                "attempt_id": pa.array([e.attempt_id for e in validated_events], type=pa.string()),
                "question_id": pa.array([e.question_id for e in validated_events], type=pa.string()),
                "is_correct": pa.array([e.is_correct for e in validated_events], type=pa.bool_()),
            }
        )
        self.con.register("v_cand", cand_tbl)
        probe_rows = self.con.execute(
            """
            SELECT c.pos,
                   CASE
                       WHEN s.event_id IS NOT NULL AND s.payload_sha256 = c.payload_sha256 THEN 1
                       WHEN s.event_id IS NOT NULL AND s.payload_sha256 <> c.payload_sha256 THEN 2
                       WHEN c.is_qa AND q.attempt_id IS NOT NULL AND q.is_correct <> c.is_correct THEN 3
                       ELSE 0
                   END AS status_code
            FROM v_cand c
            LEFT JOIN silver_event_index s ON s.event_id = c.event_id
            LEFT JOIN qa_answer_index q
                   ON c.is_qa AND q.attempt_id = c.attempt_id AND q.question_id = c.question_id
            ORDER BY c.pos;
            """
        ).fetchall()
        self.con.unregister("v_cand")

        dup_count = 0
        conflicts: list[QuarantineRecord] = []

        # 2. Intra-chunk dedup ONLY among events not already resolved globally
        seen_events: dict[str, str] = {}
        seen_qa: dict[tuple[str, str], bool] = {}
        clean_events: list[ValidatedEvent] = []

        for pos, status_code in probe_rows:
            ev = validated_events[pos]
            if status_code == 1:
                dup_count += 1
                continue
            if status_code == 2:
                conflicts.append(
                    QuarantineRecord(
                        batch_id=batch_id,
                        row_number=ev.row_number,
                        event_id=ev.event_id,
                        error_code="ERR_EVENT_CONFLICT",
                        error_detail="Duplicate eventId globally with differing payload",
                        raw_payload=ev.raw_payload,
                    )
                )
                continue
            if status_code == 3:
                conflicts.append(
                    QuarantineRecord(
                        batch_id=batch_id,
                        row_number=ev.row_number,
                        event_id=ev.event_id,
                        error_code="ERR_EVENT_CONFLICT",
                        error_detail="Conflicting isCorrect globally for (attemptId, questionId)",
                        raw_payload=ev.raw_payload,
                    )
                )
                continue

            # New relative to global Silver: check intra-chunk order
            prev_sha = seen_events.get(ev.event_id)
            if prev_sha is not None:
                if prev_sha == ev.payload_sha256:
                    dup_count += 1
                else:
                    conflicts.append(
                        QuarantineRecord(
                            batch_id=batch_id,
                            row_number=ev.row_number,
                            event_id=ev.event_id,
                            error_code="ERR_EVENT_CONFLICT",
                            error_detail="Duplicate eventId within chunk with differing payload",
                            raw_payload=ev.raw_payload,
                        )
                    )
                continue

            if ev.is_qa and ev.attempt_id is not None and ev.question_id is not None:
                qa_key = (ev.attempt_id, ev.question_id)
                if qa_key in seen_qa and seen_qa[qa_key] != bool(ev.is_correct):
                    conflicts.append(
                        QuarantineRecord(
                            batch_id=batch_id,
                            row_number=ev.row_number,
                            event_id=ev.event_id,
                            error_code="ERR_EVENT_CONFLICT",
                            error_detail="Conflicting isCorrect for (attemptId, questionId) within chunk",
                            raw_payload=ev.raw_payload,
                        )
                    )
                    continue
                seen_qa[qa_key] = bool(ev.is_correct)

            seen_events[ev.event_id] = ev.payload_sha256
            clean_events.append(ev)

        return DedupResult(
            clean_events=clean_events,
            duplicate_count=dup_count,
            conflict_records=conflicts,
        )

    def commit_staged_chunk(self, res: DedupResult) -> None:
        clean_events = res.clean_events
        if not clean_events:
            return
        clean_tbl = pa.table(
            {
                "pos": pa.array(range(len(clean_events)), type=pa.int32()),
                "event_id": pa.array([e.event_id for e in clean_events], type=pa.string()),
                "payload_sha256": pa.array([e.payload_sha256 for e in clean_events], type=pa.string()),
                "is_qa": pa.array([e.is_qa for e in clean_events], type=pa.bool_()),
                "attempt_id": pa.array([e.attempt_id for e in clean_events], type=pa.string()),
                "question_id": pa.array([e.question_id for e in clean_events], type=pa.string()),
                "is_correct": pa.array([e.is_correct for e in clean_events], type=pa.bool_()),
            }
        )
        self.con.register("v_clean", clean_tbl)
        self.con.execute("BEGIN TRANSACTION;")
        try:
            self.con.execute(
                "INSERT INTO silver_event_index SELECT event_id, payload_sha256 FROM v_clean;"
            )
            self.con.execute(
                """
                INSERT INTO qa_answer_index
                SELECT attempt_id, question_id, is_correct
                FROM (
                    SELECT attempt_id, question_id, is_correct,
                           ROW_NUMBER() OVER (PARTITION BY attempt_id, question_id ORDER BY pos) AS rn
                    FROM v_clean
                    WHERE is_qa
                ) sub
                WHERE rn = 1
                ON CONFLICT (attempt_id, question_id) DO NOTHING;
                """
            )
            self.con.execute("COMMIT;")
        except Exception:
            self.con.execute("ROLLBACK;")
            raise
        finally:
            self.con.unregister("v_clean")

    def upsert_batch_manifest(
        self,
        *,
        batch_id: str,
        status: str,
        total_received: int,
        valid_clean: int,
        duplicate_ignored: int,
        conflict_quarantined: int,
        invalid_quarantined: int,
        checksum: str | None,
    ) -> None:
        now_utc = datetime.now(timezone.utc)
        self.con.execute(
            """
            INSERT INTO batch_manifest (
                batch_id, status, total_received, valid_clean,
                duplicate_ignored, conflict_quarantined, invalid_quarantined,
                checksum, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (batch_id) DO UPDATE SET
                status = excluded.status,
                total_received = excluded.total_received,
                valid_clean = excluded.valid_clean,
                duplicate_ignored = excluded.duplicate_ignored,
                conflict_quarantined = excluded.conflict_quarantined,
                invalid_quarantined = excluded.invalid_quarantined,
                checksum = excluded.checksum,
                updated_at = excluded.updated_at;
            """,
            [
                batch_id,
                status,
                total_received,
                valid_clean,
                duplicate_ignored,
                conflict_quarantined,
                invalid_quarantined,
                checksum,
                now_utc,
            ],
        )

    def close(self) -> None:
        self.con.close()
