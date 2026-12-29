"""Booked recruiter calls. The table's unique constraint decides who gets a time, never a check
made beforehand, so two people tapping the same one can't both have it."""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from screening.clock import Clock
from screening.models import Booking
from screening.settings import Settings
from screening.store import due
from screening.store.candidates import log_event
from screening.vocab import Country


def taken(session: Session, country: Country, since: datetime) -> set[datetime]:
    return set(
        session.exec(
            select(Booking.starts_at).where(Booking.country == country, Booking.starts_at >= since)
        ).all()
    )


def booking_for(session: Session, candidate_id: int) -> Booking | None:
    return session.get(Booking, candidate_id)


def call_starts(session: Session, candidate_ids: Collection[int]) -> dict[int, datetime]:
    rows = session.exec(select(Booking).where(col(Booking.candidate_id).in_(candidate_ids)))
    return {b.candidate_id: b.starts_at for b in rows}


def book(
    session: Session,
    candidate_id: int,
    country: Country,
    starts_at: datetime,
    settings: Settings,
    clock: Clock,
) -> None:
    """Take a time and plan its reminder, in one transaction. Raises the database's
    ``IntegrityError`` when someone else has it. Booking the same one again changes nothing: a turn
    that was cut off after this runs again."""
    now = clock.now()
    booking = session.get(Booking, candidate_id)
    if booking is not None and booking.starts_at == starts_at and booking.country == country:
        return
    if booking is None:
        booking = Booking(candidate_id=candidate_id, country=country, starts_at=starts_at,
                          created_at=now)  # fmt: skip
    booking.country, booking.starts_at = country, starts_at
    session.add(booking)
    session.flush()
    remind_at = starts_at - timedelta(minutes=settings.call_reminder_minutes_before)
    wanted = settings.call_reminder_enabled and remind_at > now
    due.replace_call_reminder(session, candidate_id, starts_at, remind_at if wanted else None)
    log_event(session, clock, "agent", "call_booked", candidate_id,
              {"starts_at": starts_at.isoformat()})  # fmt: skip
