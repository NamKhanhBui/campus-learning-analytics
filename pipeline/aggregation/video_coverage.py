"""Exact interval-union Content Coverage & Watch Time calculator (capped at 100.00%)."""

from __future__ import annotations

from typing import Iterable


def merge_intervals_length(
    intervals: Iterable[tuple[float, float]],
    duration_seconds: float,
) -> float:
    """Compute length of union of [from, to] clipped to [0, duration_seconds]."""
    dur = float(duration_seconds)
    if dur <= 0:
        return 0.0

    clipped: list[tuple[float, float]] = []
    for start, end in intervals:
        s = max(0.0, float(start))
        e = min(dur, float(end))
        if e > s:
            clipped.append((s, e))

    if not clipped:
        return 0.0

    clipped.sort()
    merged_start, merged_end = clipped[0]
    total = 0.0
    for s, e in clipped[1:]:
        if s <= merged_end:
            if e > merged_end:
                merged_end = e
        else:
            total += merged_end - merged_start
            merged_start, merged_end = s, e
    total += merged_end - merged_start
    return min(dur, total)


def compute_watch_time_and_coverage(
    intervals: Iterable[tuple[float, float]],
    played_seconds_list: Iterable[float],
    duration_seconds: float,
) -> tuple[float, float, float | None]:
    """Return (watch_time_seconds, covered_seconds, content_coverage_pct <= 100.00 or None if dur<=0)."""
    dur = float(duration_seconds)
    watch_time = round(sum(max(0.0, float(x)) for x in played_seconds_list), 2)
    if dur <= 0:
        return watch_time, 0.0, None

    covered = round(merge_intervals_length(intervals, dur), 2)
    pct = round(min(100.0, (covered / dur) * 100.0), 2)
    return watch_time, covered, pct
