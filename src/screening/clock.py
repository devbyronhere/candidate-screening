"""The only place that reads system time.

Two kinds of time (see docs/decisions/sender-interface-and-simulated-templates.md):

- **Clock time**, for anything dated: the 24 h window, due items, link expiry, retention.
  In the demo and in evals this is real time plus one stored offset (the test clock),
  so the window and nudges can be fast-forwarded.
- **A monotonic stopwatch**, for in-turn timers: the holding message, the turn budget,
  short send retries. These must never jump when the test clock does.

Everything else in the code takes a ``Clock`` and never calls ``datetime.now()``;
ruff's banned-API rule enforces that.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    """Source of the current time. Always timezone-aware UTC."""

    def now(self) -> datetime: ...


class SystemClock:
    """Real time, used in production."""

    def now(self) -> datetime:
        return datetime.now(UTC)


class OffsetClock:
    """Real time plus an offset, used by the demo's test clock.

    The offset is read through a callable on every call, so the webhook and the
    scheduler always agree on the time and a jump takes effect at once. The offset
    itself lives in the database so it survives a restart.
    """

    def __init__(self, offset: Callable[[], timedelta]) -> None:
        self._offset = offset

    def now(self) -> datetime:
        return datetime.now(UTC) + self._offset()


class FixedClock:
    """A clock that only moves when told to. For tests and scripted evals."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware start time")
        self._now = start.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        if delta < timedelta(0):
            raise ValueError("The clock only moves forward")
        self._now += delta


def local_date(clock: Clock, tz: str) -> date:
    """Today's date in a local timezone, for resolving 'next Monday' and similar."""
    return clock.now().astimezone(ZoneInfo(tz)).date()


class Stopwatch:
    """Monotonic elapsed time for in-turn timers. Unaffected by the test clock."""

    def __init__(self) -> None:
        self._start = time.monotonic()

    def elapsed(self) -> float:
        return time.monotonic() - self._start

    def remaining(self, budget_seconds: float) -> float:
        return max(0.0, budget_seconds - self.elapsed())
