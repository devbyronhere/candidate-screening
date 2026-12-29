"""The call desk the agent books at: free times and the claim, backed by the database.

agent/booking.py ──► CallDesk.free / claim ──► store/bookings.py ──► unique (country, time)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from screening.agent.booking import BookedCall, booked_call, call_times
from screening.clock import Clock
from screening.db import session_scope
from screening.settings import Settings
from screening.store import bookings
from screening.vocab import Country


@dataclass(frozen=True)
class DatabaseCallDesk:
    """One candidate's view of the desk. Each call is its own short transaction, so nothing is
    held while the model thinks."""

    engine: Engine
    candidate_id: int
    settings: Settings
    clock: Clock

    def free(self, country: Country) -> list[datetime]:
        now = self.clock.now()
        with session_scope(self.engine) as session:
            gone = bookings.taken(session, country, now)
        return [t for t in call_times(country, now, self.settings) if t not in gone]

    def booked(self) -> BookedCall | None:
        with session_scope(self.engine) as session:
            row = bookings.booking_for(session, self.candidate_id)
            return booked_call(row.starts_at, row.country, self.settings) if row else None

    def claim(self, country: Country, start: datetime) -> bool:
        """Checked against the times we offer, so an old list or a made-up button id can't book
        three in the morning."""
        if start not in call_times(country, self.clock.now(), self.settings):
            return False
        try:
            with session_scope(self.engine) as session:
                bookings.book(session, self.candidate_id, country, start.astimezone(UTC),
                              self.settings, self.clock)  # fmt: skip
        except IntegrityError:
            return False
        return True
