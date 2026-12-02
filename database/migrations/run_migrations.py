"""PostgreSQL migration runner for database/ddl/*.sql."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg

DDL_DIR = Path(__file__).resolve().parent.parent / "ddl"


def get_dsn() -> str:
    raw = os.getenv(
        "DATABASE_URL",
        "postgresql://cla_user:cla_secret_2026@localhost:5432/campus_lms",
    )
    return raw.replace("postgresql+asyncpg://", "postgresql://")


async def run_migrations(dsn: str | None = None) -> list[str]:
    conn = await asyncpg.connect(dsn or get_dsn())
    applied: list[str] = []
    try:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        rows = await conn.fetch("SELECT filename FROM schema_migrations;")
        already_applied = {r["filename"] for r in rows}

        sql_files = sorted(DDL_DIR.glob("*.sql"))
        for sql_file in sql_files:
            if sql_file.name in already_applied:
                continue
            sql_text = sql_file.read_text(encoding="utf-8")
            async with conn.transaction():
                await conn.execute(sql_text)
                await conn.execute(
                    "INSERT INTO schema_migrations (filename) VALUES ($1);",
                    sql_file.name,
                )
            applied.append(sql_file.name)
    finally:
        await conn.close()
    return applied


if __name__ == "__main__":
    migrated = asyncio.run(run_migrations())
    if migrated:
        print(f"Applied migrations: {', '.join(migrated)}")
    else:
        print("Database schema is up to date.")
