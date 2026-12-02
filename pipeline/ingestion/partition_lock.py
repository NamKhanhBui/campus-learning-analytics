"""Cross-platform Partition & Resource Locking via `filelock` (Windows & Linux/Docker safe)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import date
from pathlib import Path

from filelock import FileLock

DEFAULT_LOCK_TIMEOUT = 120.0


def _normalize_date_str(value: str | date) -> str:
    return value.isoformat() if isinstance(value, date) else str(value).strip()


@contextmanager
def acquire_partition_locks(
    lock_dir: Path,
    event_dates: Iterable[str | date],
    *,
    timeout: float = DEFAULT_LOCK_TIMEOUT,
) -> Iterator[list[Path]]:
    """Acquire sorted `event_date=YYYY-MM-DD.lock` locks cleanly using `filelock` (no fcntl)."""
    lock_dir.mkdir(parents=True, exist_ok=True)
    normalized = sorted({_normalize_date_str(d) for d in event_dates if _normalize_date_str(d)})
    if not normalized:
        yield []
        return

    acquired_paths: list[Path] = []
    with ExitStack() as stack:
        for d_str in normalized:
            lock_path = lock_dir / f"event_date={d_str}.lock"
            lock = FileLock(str(lock_path), timeout=timeout)
            stack.enter_context(lock)
            acquired_paths.append(lock_path)
        yield acquired_paths


@contextmanager
def acquire_resource_lock(
    lock_dir: Path,
    resource_name: str,
    *,
    timeout: float = DEFAULT_LOCK_TIMEOUT,
) -> Iterator[Path]:
    """Acquire a named cross-process lock (e.g., `dedup_index`, `gold_update`) via `filelock`."""
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / f"{resource_name}.lock"
    lock = FileLock(str(lock_path), timeout=timeout)
    with lock:
        yield lock_path
