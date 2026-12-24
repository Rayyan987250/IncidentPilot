"""Normalize investigation timestamps to timezone-aware UTC."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from app.investigation.errors import InvestigationError

NAIVE_ASSUMED_UTC = "naive_timestamp_assumed_utc"


def as_utc(value: datetime | None, *, field: str) -> tuple[datetime | None, bool]:
    """Return UTC datetime and whether a naive value was assumed to be UTC.

    Naive timestamps are never interpreted in local time. They are treated as
    UTC and the caller must record that assumption.
    """
    if value is None:
        return None, False
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=UTC), True
    return value.astimezone(UTC), False


def normalize_window(
    start: datetime | None,
    end: datetime | None,
) -> tuple[datetime | None, datetime | None, tuple[str, ...]]:
    notes: list[str] = []
    utc_start, naive_start = as_utc(start, field="time_window_start")
    utc_end, naive_end = as_utc(end, field="time_window_end")
    if naive_start or naive_end:
        notes.append(NAIVE_ASSUMED_UTC)
    if utc_start is not None and utc_end is not None and utc_start > utc_end:
        raise InvestigationError(
            "time_window_start must be before or equal to time_window_end",
            code="invalid_time_window",
        )
    return utc_start, utc_end, tuple(notes)


def parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    utc, _naive = as_utc(parsed, field="timestamp")
    return utc


def from_epoch_ms(ts_ms: int | None) -> datetime | None:
    if ts_ms is None:
        return None
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC)


def duration_seconds(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return max(0.0, (end - start).total_seconds())


def offset_timezone(hours: int, minutes: int = 0) -> timezone:
    return timezone(timedelta(hours=hours, minutes=minutes))
