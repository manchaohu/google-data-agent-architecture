"""Injectable clock utilities for deterministic compilation and 24-hour expiration tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, Optional


DEFAULT_EPOCH = datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc)


class FakeClock:
    """Mutable UTC clock injected into compiler and executor for reproducible tests."""

    def __init__(self, initial_time: Optional[datetime] = None) -> None:
        dt = initial_time or DEFAULT_EPOCH
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        self._now = dt.astimezone(timezone.utc)

    def now(self) -> datetime:
        """Return the current UTC timestamp."""
        return self._now

    def __call__(self) -> datetime:
        return self._now

    def set_time(self, dt: datetime) -> datetime:
        """Set the clock to a specific timestamp (naive timestamps assumed UTC)."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        self._now = dt.astimezone(timezone.utc)
        return self._now

    def advance(
        self,
        *,
        days: float = 0,
        hours: float = 0,
        minutes: float = 0,
        seconds: float = 0,
        microseconds: float = 0,
    ) -> datetime:
        """Advance the fake clock forward by the given duration."""
        delta = timedelta(
            days=days,
            hours=hours,
            minutes=minutes,
            seconds=seconds,
            microseconds=microseconds,
        )
        self._now = self._now + delta
        return self._now


def coerce_clock(clock: Optional[object]) -> Callable[[], datetime]:
    """Normalize None, FakeClock, or a zero-arg callable into a UTC clock callable."""
    if clock is None:
        return lambda: datetime.now(timezone.utc)
    if isinstance(clock, FakeClock):
        return clock.now
    if callable(clock):
        return clock  # type: ignore[return-value]
    raise TypeError(f"Unsupported clock object: {clock!r}")
