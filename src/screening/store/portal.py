"""Queries and writes the recruiter portal needs beyond the ones in ``candidates``."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlmodel import Session, col, func, select

from screening.clock import Clock
from screening.models import Candidate, CandidateStore, Event
from screening.store.candidates import OPTED_OUT, log_event

# The actor column now fits any recruiter username (both allow 64). Clipping to its length
# stays as a guard, so a future mismatch shortens the log entry rather than failing the
# insert on Postgres. Ignored: SQLModel adds ``__table__`` at runtime, so the type checker can't
# see it.
_ACTOR_MAX: int = Event.__table__.c.actor.type.length  # type: ignore[attr-defined]


def get_candidate(session: Session, candidate_id: int) -> Candidate | None:
    return session.get(Candidate, candidate_id)


def candidate_stores(session: Session, candidate_id: int) -> list[CandidateStore]:
    """The stores in reach, plus any commute store, nearest first."""
    return list(
        session.exec(
            select(CandidateStore)
            .where(CandidateStore.candidate_id == candidate_id)
            .order_by(col(CandidateStore.distance_km))
        ).all()
    )


def opted_out(session: Session, rows: Sequence[Candidate]) -> dict[int, datetime | None]:
    """Who asked us to stop, and when. No date for one stored before that was logged."""
    ids = [r.id for r in rows if r.id is not None and r.state["progress"].get("opted_out")]
    asked = select(Event.candidate_id, func.min(col(Event.created_at))).where(
        Event.kind == OPTED_OUT, col(Event.candidate_id).in_(ids)
    )
    when = dict(session.exec(asked.group_by(col(Event.candidate_id))).all())
    return {id_: when.get(id_) for id_ in ids}


def log_portal_event(
    session: Session,
    clock: Clock,
    actor: str,
    kind: str,
    detail: dict[str, Any] | None = None,
) -> None:
    """An audit event from the portal: logins and test clock moves. Never a password."""
    log_event(session, clock, actor[:_ACTOR_MAX], kind, None, detail)
