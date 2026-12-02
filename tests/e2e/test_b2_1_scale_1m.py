"""B2.1 Scale Verification: 1,000,000 THPT telemetry events generation + chunked ingestion + reconciliation."""

from __future__ import annotations

import os
import time
from pathlib import Path

import duckdb
import psutil

from pipeline.generator.generate_events import generate_events_stream
from pipeline.ingestion.ingest import ingest_batch


def test_b2_1_one_million_events_ingestion(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"

    proc = psutil.Process(os.getpid())

    t0 = time.perf_counter()
    gen = generate_events_stream(
        total_events=1_000_000,
        seed=20261116,
        ref_dir=ref_dir,
        raw_dir=raw_dir,
        batch_id="scale_1m",
        duplicate_rate=0.01,
        conflict_rate=0.005,
        error_rate=0.005,
        chunk_size=100_000,
    )
    t1 = time.perf_counter()

    expected = gen["manifest"]["expectedCounts"]
    summary = ingest_batch(
        batch_dir=gen["batch_dir"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=100_000,
        max_memory="8GB",
    )
    t2 = time.perf_counter()

    assert summary["total_received"] == 1_000_000
    assert summary["valid_clean"] == expected["valid_clean"]
    assert summary["duplicate_ignored"] == expected["duplicate"]
    assert summary["conflict_quarantined"] == expected["conflict"]
    assert summary["invalid_quarantined"] == expected["invalid"]
    assert (
        summary["valid_clean"]
        + summary["duplicate_ignored"]
        + summary["conflict_quarantined"]
        + summary["invalid_quarantined"]
        == 1_000_000
    )

    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    silver_cnt = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{clean_dir}/**/*.parquet', hive_partitioning=true);"
    ).fetchone()[0]
    con.close()
    assert silver_cnt == summary["valid_clean"]

    peak_rss_mb = proc.memory_info().peak_wset / (1024 * 1024)
    assert peak_rss_mb < 2048.0  # Well inside 8GB budget

    print(
        f"\n[1M BENCHMARK] gen={t1 - t0:.2f}s | ingest={t2 - t1:.2f}s | "
        f"peak_rss={peak_rss_mb:.1f} MB | reconciliation={summary['reconciliation_equation']}"
    )
