"""Candidates waiting for a recruiter, and the decisions made on them
(docs/decisions/human-sign-off-on-outcomes.md).

Two kinds wait: a not eligible draft nobody has decided on, and someone a recruiter did decide on
who changed an answer since. Each decision is one ``sign_off`` row, numbered by ``round``."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from screening.agent.machine import OUTCOME_CHANGED_FLAG
from screening.models import Candidate, Message, SignOff
from screening.vocab import Status


def has_decided(session: Session, candidate_id: int) -> bool:
    """Whether a recruiter has ever decided on this candidate. From then on their status is the
    recruiter's: a changed answer goes back to them instead of changing it."""
    return latest(session, candidate_id) is not None


def history(session: Session, candidate_id: int) -> list[SignOff]:
    """Every decision on this candidate, oldest first."""
    query = select(SignOff).where(SignOff.candidate_id == candidate_id)
    return list(session.exec(query.order_by(col(SignOff.round))).all())


def latest(session: Session, candidate_id: int) -> SignOff | None:
    query = select(SignOff).where(SignOff.candidate_id == candidate_id)
    return session.exec(query.order_by(col(SignOff.round).desc()).limit(1)).first()


def next_round(session: Session, candidate_id: int) -> int:
    made = latest(session, candidate_id)
    return made.round + 1 if made is not None else 1


def add(session: Session, decision: SignOff) -> bool:
    """Save the decision, or return False if this round already has one. Call it first in its
    transaction: losing the race rolls the whole transaction back."""
    session.add(decision)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return False
    return True


def set_notice(session: Session, decision_id: int, notice: str) -> None:
    session.exec(sa.update(SignOff).where(col(SignOff.id) == decision_id).values(notice=notice))


def _is_waiting() -> Any:
    decided = select(SignOff.id).where(SignOff.candidate_id == Candidate.id).exists()
    changed = sa.cast(col(Candidate.flags), sa.String).contains(
        f'"{OUTCOME_CHANGED_FLAG}"', autoescape=True
    )
    draft = col(Candidate.status) == Status.NOT_ELIGIBLE.value
    return sa.or_(sa.and_(draft, ~decided), sa.and_(decided, changed))


def waiting(session: Session, limit: int) -> list[Candidate]:
    """The candidates to review, the one waiting longest first."""
    return list(
        session.exec(
            select(Candidate)
            .where(_is_waiting())
            .order_by(col(Candidate.waiting_since), col(Candidate.id))
            .limit(limit)
        ).all()
    )


def count_waiting(session: Session) -> int:
    return session.exec(select(func.count()).select_from(Candidate).where(_is_waiting())).one()


def waiting_among(session: Session, candidate_ids: Iterable[int | None]) -> set[int]:
    """Which of these candidates are waiting for a recruiter."""
    query = select(Candidate.id).where(col(Candidate.id).in_(list(candidate_ids)), _is_waiting())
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
