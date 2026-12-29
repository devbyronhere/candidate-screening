"""A recruiter signs off a not eligible draft. No HTTP here: the portal calls ``confirm`` and
``overturn`` (docs/decisions/human-sign-off-on-outcomes.md).

    confirm  ──► save the decision  commit ──► send the notice ──► save how it went  commit
    overturn ──► save the decision and the new status  commit, nothing sent

The decision is saved before the send, so a failed send never loses it and a second click finds
it and sends nothing. The candidate's phone lock is held throughout, so a turn can't write its
older copy of the state over an overturn.

A decision made on an old page is refused: if the candidate wrote since, or the notice would now
go another way than the recruiter was shown, they look again first.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy.engine import Engine

from screening.agent.nudges import window_closes_at, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import rejection_notice, safe_text
from screening.clock import Clock
from screening.conversation import phone_lock
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate, SignOff
from screening.sending import Outbound, Senders, send_safely
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import Status

TEMPLATE = "rejection_notice"
CATEGORY = "utility"  # Meta's category for an update on something the person asked for

# Where an overturned draft can go.
OVERTURN_TO: tuple[Status, ...] = (Status.QUALIFIED, Status.NOT_NOW)

Route = Literal["message", "template", "off", "opted_out"]
Result = Literal[
    "done",
    "already_decided",  # by someone else, or the other way
    "not_a_draft",
    "wrote_since",  # the candidate wrote after the page was opened
    "unread_message",  # their last message is waiting for a retry, and could be a STOP
    "notice_changed",  # it would go another way than the page said
    "reason_needed",
]


@dataclass(frozen=True)
class Notice:
    """What confirming would send, worked out the same way for the page and for the send."""

    route: Route
    text: str
    cost_usd: float | None = None
    window_closes_at: datetime | None = None

    @property
    def sends(self) -> bool:
        return self.route in ("message", "template")


def plan_notice(row: Candidate, settings: Settings, now: datetime) -> Notice:
    state = CandidateState.model_validate(row.state)
    text = rejection_notice(state, settings)
    if state.progress.opted_out:
        return Notice("opted_out", text)
    if not settings.send_rejection_notices:
        return Notice("off", text)
    if window_open(row.last_inbound_at, now, settings):
        assert row.last_inbound_at is not None
        return Notice("message", text,
                      window_closes_at=window_closes_at(row.last_inbound_at, settings))  # fmt: skip
    return Notice("template", text, cost_usd=settings.template_cost_usd[CATEGORY])


async def confirm(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen_message: int,
    shown_route: str,
    senders: Senders,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Confirm the draft and tell the candidate, once. ``seen_message`` and ``shown_route`` are
    what the recruiter's page showed."""
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            refused = _refused(session, row, "confirmed", recruiter, seen_message)
            if refused is not None:
                return refused
            state = CandidateState.model_validate(row.state)
            notice = plan_notice(row, settings, clock.now())
            if notice.route != shown_route:
                return "notice_changed"
            decision = SignOff(
                candidate_id=candidate_id, decision="confirmed", decided_by=recruiter,
                decided_at=clock.now(), draft_reason=row.reason, new_status=row.status,
                notice="sending" if notice.sends else notice.route,
            )  # fmt: skip
            if not sign_offs.add(session, decision):
                return "already_decided"
            if notice.sends and state.progress.keep_me_pending:
                # The keep-me question was our last message, and now the notice is. An "ok" to
                # the notice isn't consent, so a typed reply no longer answers that question.
                state.last_step = "done"
                store.save_state(session, row, state, settings, clock, actor=recruiter)
            store.log_event(session, clock, recruiter, "draft_confirmed", candidate_id,
                            {"reason": row.reason, "notice": notice.route})  # fmt: skip
        if notice.sends:
            await _send(engine, candidate_id, state, notice, senders, clock)
    return "done"


async def _send(
    engine: Engine,
    candidate_id: int,
    state: CandidateState,
    notice: Notice,
    senders: Senders,
    clock: Clock,
) -> None:
    outbound = Outbound(to=state.phone, text=notice.text)
    if notice.route == "template":
        outbound = Outbound(to=state.phone, text=notice.text, template=TEMPLATE, category=CATEGORY)
    sender = senders.pick(outbound, window_open=notice.route == "message")
    assert sender is not None, "a message inside the window and a template always have a sender"
    with session_scope(engine) as session:
        is_sample = store.get_candidate(session, candidate_id).is_sample
    delivery = await send_safely(sender, outbound, is_sample=is_sample,
                                 safe_text=safe_text(state))  # fmt: skip
    # Safe wording instead of the notice means they haven't been told.
    status = "failed" if delivery.blocked else delivery.result.status
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        store.record_delivery(session, row, delivery, clock, outbound.template)
        sign_offs.set_notice(session, candidate_id, status)
        store.log_event(session, clock, "portal", "rejection_notice", candidate_id,
                        {"status": status, "error": delivery.result.error})  # fmt: skip


async def overturn(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen_message: int,
    new_status: Status,
    note: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Move the draft to the status the recruiter picked, with their reason. Sends nothing."""
    note = note.strip()
    if new_status not in OVERTURN_TO or not note or len(note) > SIGN_OFF_NOTE_MAX_LENGTH:
        return "reason_needed"
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            refused = _refused(session, row, "overturned", recruiter, seen_message)
            if refused is not None:
                return refused
            decision = SignOff(
                candidate_id=candidate_id, decision="overturned", decided_by=recruiter,
                decided_at=clock.now(), draft_reason=row.reason, new_status=new_status.value,
                note=note, notice="none",
            )  # fmt: skip
            if not sign_offs.add(session, decision):
                return "already_decided"
            state = CandidateState.model_validate(row.state)
            state.status = new_status
            if new_status is Status.QUALIFIED:
                state.reason, state.reasons = None, []
            store.save_state(session, row, state, settings, clock, actor=recruiter)
            # Never the note: events hold codes only, and it could say anything.
            store.log_event(session, clock, recruiter, "draft_overturned", candidate_id,
                            {"to": new_status.value})  # fmt: skip
    return "done"


def _phone(engine: Engine, candidate_id: int) -> str:
    with session_scope(engine) as session:
        return store.get_candidate(session, candidate_id).phone


def _refused(
    session: Session, row: Candidate, decision: str, recruiter: str, seen_message: int
) -> Result | None:
    """Why this decision can't be made now, or None. A repeat of the recruiter's own click counts
    as done."""
    assert row.id is not None
    made = sign_offs.get(session, row.id)
    if made is not None:
        same = (made.decision, made.decided_by) == (decision, recruiter)
        return "done" if same else "already_decided"
    if row.status != Status.NOT_ELIGIBLE:
        return "not_a_draft"
    if sign_offs.last_inbound_id(session, row.id) != seen_message:
        return "wrote_since"
    if due.pending_stall_retries(session, row.id):
        return "unread_message"
    return None
