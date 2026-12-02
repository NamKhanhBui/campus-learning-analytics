"""Docker / standalone Pipeline Worker: Outbox Export -> Chunked Ingestion -> Gold Marts."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from pathlib import Path

from database.exports.export_dimensions import DEFAULT_REF_DIR, export_dimensions_pg
from database.exports.export_outbox import DEFAULT_RAW_DIR, export_outbox_pg
from pipeline.aggregation.build_gold import DEFAULT_CLEAN_DIR, DEFAULT_GOLD_DIR, build_gold_marts
from pipeline.ingestion.ingest import DEFAULT_DEDUP_DB, DEFAULT_QUARANTINE_DIR, ingest_batch

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("pipeline.worker")


async def run_cycle() -> None:
    data_root = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parents[1] / "data")))
    ref_dir = data_root / "reference"
    raw_dir = data_root / "raw"
    clean_dir = data_root / "clean" / "events"
    manifests_dir = data_root / "clean" / "_manifests"
    q_dir = data_root / "quarantine"
    dedup_db = data_root / "clean" / "dedup_index.duckdb"
    gold_dir = data_root / "aggregated"

    await export_dimensions_pg(output_dir=ref_dir)

    while True:
        exported = await export_outbox_pg(raw_dir=raw_dir)
        if exported is None:
            break
        logger.info("Exported Outbox batch %s (%s events)", exported["batchId"], exported["recordCount"])

    ingested_any = False
    if raw_dir.exists():
        for batch_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir() and p.name.startswith("batch_")):
            events_file = batch_dir / "events.jsonl"
            if not events_file.exists():
                continue
            bid = batch_dir.name.removeprefix("batch_")
            manifest_done = manifests_dir / f"batch_{bid}.json"
            if manifest_done.exists():
                data = json.loads(manifest_done.read_text(encoding="utf-8"))
                if data.get("status") == "COMPLETED":
                    continue
            res = ingest_batch(
                batch_dir=batch_dir,
                ref_dir=ref_dir,
                clean_dir=clean_dir,
                quarantine_dir=q_dir,
                dedup_db_path=dedup_db,
                manifest_dir=manifests_dir,
                gold_dir=gold_dir,
            )
            logger.info("Ingested batch %s | %s", res["batch_id"], res["reconciliation_equation"])
            ingested_any = True

    if not (gold_dir / "fact_enrollment_completion.parquet").exists() and not ingested_any:
        build_gold_marts(ref_dir=ref_dir, clean_dir=clean_dir, gold_dir=gold_dir)
        logger.info("Initialized Gold Data Marts baseline.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Campus Learning Analytics Pipeline Worker")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=int(os.getenv("PIPELINE_POLL_SECONDS", "15")))
    args = parser.parse_args()

    while True:
        try:
            asyncio.run(run_cycle())
        except Exception as exc:
            logger.exception("Pipeline worker cycle failed: %s", exc)
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
