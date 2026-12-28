"""The demo's test clock offset, stored in one row so it survives a restart and the webhook and
scheduler read the same time (docs/decisions/sender-interface-and-simulated-templates.md)."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session

from screening.clock import Clock, OffsetClock, SystemClock
from screening.models import TestClockOffset


def get_offset(session: Session) -> timedelta:
    row = session.get(TestClockOffset, 1)
    return timedelta(seconds=row.offset_seconds) if row else timedelta(0)


def set_offset(session: Session, offset: timedelta) -> None:
    if offset < timedelta(0):
        raise ValueError("the test clock only moves forward")
    now = SystemClock().now()
    row = session.get(TestClockOffset, 1) or TestClockOffset(id=1, updated_at=now)
    row.offset_seconds = offset.total_seconds()
    row.updated_at = now
    session.add(row)


def database_clock(engine: Engine) -> Clock:
    """Real time plus the stored offset, read fresh on every call."""

    def offset() -> timedelta:
        with Session(engine) as session:
            return get_offset(session)

    return OffsetClock(offset)
