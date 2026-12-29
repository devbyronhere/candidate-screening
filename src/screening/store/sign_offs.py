"""Not eligible drafts waiting for a recruiter, and the decisions made on them
(docs/decisions/human-sign-off-on-outcomes.md).

A draft is a candidate who is not eligible with no ``sign_off`` row yet."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from screening.models import Candidate, Message, SignOff
from screening.vocab import Status


def get(session: Session, candidate_id: int) -> SignOff | None:
    return session.get(SignOff, candidate_id)


def add(session: Session, decision: SignOff) -> bool:
    """Save the decision, or return False if this candidate already has one. Call it first in its
    transaction: losing the race rolls the whole transaction back."""
    session.add(decision)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return False
    return True


def set_notice(session: Session, candidate_id: int, notice: str) -> None:
    session.exec(
        sa.update(SignOff).where(col(SignOff.candidate_id) == candidate_id).values(notice=notice)
    )


def _is_draft() -> tuple[Any, ...]:
    decided = select(SignOff.candidate_id).where(SignOff.candidate_id == Candidate.id)
    return (col(Candidate.status) == Status.NOT_ELIGIBLE.value, ~decided.exists())


def drafts(session: Session, limit: int) -> list[Candidate]:
    """The drafts to review, the one waiting longest first."""
    return list(
        session.exec(
            select(Candidate)
            .where(*_is_draft())
            .order_by(col(Candidate.status_changed_at), col(Candidate.id))
            .limit(limit)
        ).all()
    )


def count_drafts(session: Session) -> int:
    return session.exec(select(func.count()).select_from(Candidate).where(*_is_draft())).one()


def undecided(session: Session, candidate_ids: Iterable[int | None]) -> set[int]:
    """Which of these candidates are drafts still waiting."""
    query = select(Candidate.id).where(col(Candidate.id).in_(list(candidate_ids)), *_is_draft())
    return {found for found in session.exec(query).all() if found is not None}


def last_inbound_id(session: Session, candidate_id: int) -> int:
    """The candidate's newest message, 0 if they have none. A recruiter's page carries it, so a
    decision made without having seen that message can be told apart."""
    newest = session.exec(
        select(func.max(Message.id)).where(
            Message.candidate_id == candidate_id, Message.direction == "in"
        )
    ).one()
    return newest or 0
