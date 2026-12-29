"""Due items: nudges and reminders the scheduler sends when their time comes
(docs/decisions/scheduler-in-app-due-items.md). State lives in rows, so a restart loses nothing
and the next tick sends anything overdue."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlmodel import Session, col, select

from screening.agent.nudges import PlannedNudge
from screening.models import DueItem

NUDGE = "nudge"
STALL_RETRY = "stall_retry"
UPLOADS_DONE = "uploads_done"  # their photos are in, so the chat moves on to booking the call
CALL_REMINDER = "call_reminder"


def replace_nudges(
    session: Session,
    candidate_id: int,
    planned: Sequence[PlannedNudge],
    based_on: datetime,
) -> None:
    """Drop the candidate's unsent nudges and store the new plan. Called after every message
    from them, since each one opens a new window."""
    pending = session.exec(
        select(DueItem).where(
            DueItem.candidate_id == candidate_id,
            DueItem.kind == NUDGE,
            col(DueItem.done_at).is_(None),
        )
    )
    for item in pending:
        session.delete(item)
    for nudge in planned:
        payload = {
            "rule_id": nudge.rule_id,
            "phase": nudge.phase,
            "template": nudge.template,
            "category": nudge.category,
            "based_on": based_on.isoformat(),
        }
        session.add(DueItem(kind=NUDGE, candidate_id=candidate_id, due_at=nudge.due_at,
                            payload=payload))  # fmt: skip


def add_stall_retry(
    session: Session,
    candidate_id: int,
    *,
    message_id: int,
    attempt: int,
    stalled_at: datetime,
    due_at: datetime,
) -> None:
    """A retry of the turn for ``message_id``, which stalled at ``stalled_at``."""
    payload = {"message_id": message_id, "attempt": attempt, "stalled_at": stalled_at.isoformat()}
    session.add(DueItem(kind=STALL_RETRY, candidate_id=candidate_id, due_at=due_at,
                        payload=payload))  # fmt: skip


def add_uploads_done(session: Session, candidate_id: int, now: datetime) -> None:
    """Due at once. The upload page runs it straight after answering the browser; if the app stops
    in between, the next tick does."""
    session.add(DueItem(kind=UPLOADS_DONE, candidate_id=candidate_id, due_at=now, payload={}))


def count_failure(session: Session, item: DueItem) -> int:
    """Note that running it raised, and leave it due. Returns how many times that makes."""
    failures = int(item.payload.get("failures", 0)) + 1
    item.payload = {**item.payload, "failures": failures}
    session.add(item)
    return failures


def replace_call_reminder(
    session: Session, candidate_id: int, starts_at: datetime, remind_at: datetime | None
) -> None:
    """The one reminder before a booked call; None plans none, as when the call is too soon."""
    for item in pending_for(session, candidate_id):
        if item.kind == CALL_REMINDER:
            session.delete(item)
    if remind_at is not None:
        session.add(DueItem(kind=CALL_REMINDER, candidate_id=candidate_id, due_at=remind_at,
                            payload={"starts_at": starts_at.isoformat()}))  # fmt: skip


def pending_stall_retries(session: Session, candidate_id: int) -> list[DueItem]:
    return [i for i in pending_for(session, candidate_id) if i.kind == STALL_RETRY]


def pending_uploads_done(session: Session, candidate_id: int) -> list[DueItem]:
    return [i for i in pending_for(session, candidate_id) if i.kind == UPLOADS_DONE]


def get(session: Session, item_id: int) -> DueItem:
    item = session.get(DueItem, item_id)
    if item is None:
        raise LookupError(f"no due item {item_id}")
    return item


def get_open(session: Session, item_id: int) -> DueItem | None:
    """The row, if it still has to run: None once a turn or another tick has closed it."""
    item = session.get(DueItem, item_id)
    return item if item is not None and item.done_at is None else None


def due_now(session: Session, now: datetime) -> list[DueItem]:
    return list(
        session.exec(
            select(DueItem)
            .where(col(DueItem.done_at).is_(None), DueItem.due_at <= now)
            .order_by(col(DueItem.due_at), col(DueItem.id))
        ).all()
    )


def next_due(session: Session) -> DueItem | None:
    """The next unsent item, for the test clock's Next event button."""
    return session.exec(
        select(DueItem)
        .where(col(DueItem.done_at).is_(None))
        .order_by(col(DueItem.due_at), col(DueItem.id))
        .limit(1)
    ).first()


def pending_for(session: Session, candidate_id: int) -> list[DueItem]:
    return list(
        session.exec(
            select(DueItem)
            .where(DueItem.candidate_id == candidate_id, col(DueItem.done_at).is_(None))
            .order_by(col(DueItem.due_at))
        ).all()
    )


def mark_done(session: Session, item: DueItem, now: datetime, outcome: str) -> None:
    item.done_at = now
    item.payload = {**item.payload, "outcome": outcome}
    session.add(item)
