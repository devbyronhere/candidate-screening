"""Candidates waiting for a recruiter, and the decisions made on them
(docs/decisions/human-sign-off-on-outcomes.md).

Three kinds wait: a not eligible draft nobody has decided on, someone a recruiter did decide on who
changed an answer or wrote back to the notice since, and someone whose notice didn't clearly go, so
they may not know. Each decision is one ``sign_off`` row, numbered by ``round``."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from sqlmodel import Session, col, func, select

from screening.agent.machine import OTHER_COUNTRY_FLAG, OUTCOME_CHANGED_FLAG, TO_CHECK_FLAG
from screening.models import Candidate, Event, Message, SignOff
from screening.vocab import Status

# A notice nobody can say arrived: it failed, it was held back for a gap in its text, or it was cut
# off and may have gone ("sending").
NOT_KNOWN = "sending"
UNSETTLED = ("failed", "blocked", NOT_KNOWN)
# One that went, as far as we know, or a recruiter told them.
TOLD = ("sent", "simulated", "recorded", "sample", "contacted")

# They wrote back after the notice, or asked something about it. With an answer that changed, or may
# have, what brings someone back after a decision. The next decision clears them all.
WROTE_FLAG, ASKED_FLAG = "wrote_after_notice", "asked_after_notice"
REVIEW_FLAGS = (OUTCOME_CHANGED_FLAG, OTHER_COUNTRY_FLAG, TO_CHECK_FLAG, WROTE_FLAG, ASKED_FLAG)

# Event kinds about a notice: a send starting and its result, then what a recruiter did about one
# that didn't clearly go: sent it again, told the candidate themselves, or found it had arrived.
NOTICE_SENDING, NOTICE_SENT = "notice_sending", "rejection_notice"
NOTICE_RETRIED, NOTICE_CONTACTED, NOTICE_ARRIVED = (
    "notice_retried", "notice_contacted", "notice_arrived")  # fmt: skip
NOTICE_EVENTS = (NOTICE_SENT, NOTICE_RETRIED, NOTICE_CONTACTED, NOTICE_ARRIVED)


# Candidates whose notice is on its way out right now, so not cut off. In memory on purpose: a
# restart, which is what cuts a send off, empties it. One process only, like the phone lock.
_in_progress: set[int] = set()


@asynccontextmanager
async def sending(candidate_id: int) -> AsyncIterator[None]:
    """Hold this from before the notice is saved as "sending" until its result is saved."""
    _in_progress.add(candidate_id)
    try:
        yield
    finally:
        _in_progress.discard(candidate_id)


def is_sending(candidate_id: int) -> bool:
    return candidate_id in _in_progress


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


def claim_notice(session: Session, decision_id: int, was: str, notice: str) -> bool:
    """Move an unsettled notice on, or return False if someone else already has. The condition is
    in the update itself, so a failed notice is claimed once even without the phone lock. Sending
    again after a cut-off goes from "sending" to "sending", so that one relies on the lock."""
    claimed = session.exec(
        sa.update(SignOff)
        .where(col(SignOff.id) == decision_id, col(SignOff.notice) == was)
        .values(notice=notice)
    )
    return claimed.rowcount == 1


def standing(session: Session, candidate_id: int) -> SignOff | None:
    """The decision that counts now. Keeping a decision doesn't replace it, a new one does."""
    replacing = [d for d in history(session, candidate_id) if d.decision != "kept"]
    return replacing[-1] if replacing else None


def untold(session: Session, candidate_id: int) -> SignOff | None:
    """The standing not eligible decision whose notice didn't clearly go, so the candidate may not
    know. None while it's still being sent."""
    if is_sending(candidate_id):
        return None
    made = standing(session, candidate_id)
    return made if made is not None and made.notice in UNSETTLED else None


def heard_no(session: Session, candidate_id: int) -> bool:
    """Whether they're not eligible by a recruiter's decision, and have been told."""
    made = standing(session, candidate_id)
    return made is not None and made.notice in TOLD


def rejected(session: Session, candidate_id: int) -> bool:
    """Whether they're not eligible by a recruiter's decision, told or not."""
    made = standing(session, candidate_id)
    return made is not None and made.decision == "confirmed"


def sends(session: Session, candidate_id: int, decision_id: int | None) -> list[Event]:
    """Every time this decision's notice was handed to a sender, oldest first."""
    query = select(Event).where(Event.candidate_id == candidate_id, Event.kind == NOTICE_SENDING)
    started = session.exec(query.order_by(col(Event.id))).all()
    return [e for e in started if e.detail["decision"] == decision_id]


def was_cut_off(session: Session, candidate_id: int, decision_id: int) -> bool:
    """Whether an earlier try of this notice may have gone. Call it while a send is running, before
    its result is logged: any other try with no result was cut off by a restart."""
    results = [
        e.detail["status"]
        for e in notice_events(session, candidate_id)
        if e.kind == NOTICE_SENT and e.detail["decision"] == decision_id
    ]
    earlier = len(sends(session, candidate_id, decision_id)) - 1
    return NOT_KNOWN in results or earlier > len(results)


def notice_events(session: Session, candidate_id: int) -> list[Event]:
    """What was tried to tell this candidate, oldest first."""
    query = select(Event).where(
        Event.candidate_id == candidate_id, col(Event.kind).in_(NOTICE_EVENTS)
    )
    return list(session.exec(query.order_by(col(Event.id))).all())


def _is_untold() -> Any:
    later = aliased(SignOff)
    replaced = (
        select(later.id)
        .where(
            later.candidate_id == SignOff.candidate_id,
            col(later.round) > col(SignOff.round),
            later.decision != "kept",
        )
        .exists()
    )
    unsettled = (
        select(SignOff.id)
        .where(SignOff.candidate_id == Candidate.id, col(SignOff.notice).in_(UNSETTLED), ~replaced)
        .exists()
    )
    return sa.and_(unsettled, col(Candidate.id).not_in(tuple(_in_progress)))


def _needs_decision() -> Any:
    decided = select(SignOff.id).where(SignOff.candidate_id == Candidate.id).exists()
    flags = sa.cast(col(Candidate.flags), sa.String)
    back = sa.or_(*(flags.contains(f'"{flag}"', autoescape=True) for flag in REVIEW_FLAGS))
    draft = col(Candidate.status) == Status.NOT_ELIGIBLE.value
    return sa.or_(sa.and_(draft, ~decided), sa.and_(decided, back))


def _is_waiting() -> Any:
    return sa.or_(_needs_decision(), _is_untold())


def needs_decision(session: Session, candidate_id: int) -> bool:
    query = select(Candidate.id).where(Candidate.id == candidate_id, _needs_decision())
    return session.exec(query).first() is not None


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
