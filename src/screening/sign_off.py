"""A recruiter decides on a not eligible draft, or again when the candidate changed an answer since.
No HTTP here: the portal calls ``confirm``, ``overturn`` and ``keep``
(docs/decisions/human-sign-off-on-outcomes.md).

    confirm  ──► save the decision  commit ──► send the notice ──► save how it went  commit
    overturn ──► save the decision and the new status  commit, nothing sent
    keep     ──► save that it was looked at again      commit, nothing sent

``confirm`` is the only way a rejection notice goes out: one candidate, one recruiter's click, on a
page that showed them the exact text. The decision is saved before the send, so a failed send never
loses it and a second click finds it and sends nothing. The candidate's phone lock is held
throughout, so a turn can't write its older copy of the state over a decision.

A decision made on an old page is refused: if the candidate wrote since, their answers were
updated, or the notice would now differ from the one shown, the recruiter looks again first.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from sqlalchemy.engine import Engine

from screening.agent import gates
from screening.agent.machine import OUTCOME_CHANGED_FLAG
from screening.agent.nudges import window_closes_at, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import rejection_notice, safe_text
from screening.clock import Clock, local_date
from screening.conversation import phone_lock
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate, SignOff
from screening.sending import Outbound, Senders, send_safely
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import Reason, Status

CATEGORY = "utility"  # Meta's category for an update on something the person asked for

# Where a recruiter can move someone instead of not eligible.
OVERTURN_TO: tuple[Status, ...] = (Status.QUALIFIED, Status.NOT_NOW)

# The reasons a notice gives, since the candidate can fix them, and the wording for each. Any other
# reason is left out: a person explains it if they write.
FIXABLE: dict[Reason, str] = {
    Reason.NO_LICENCE: "licence",
    Reason.LICENCE_MISMATCH: "licence",
    Reason.NO_VEHICLE: "vehicle",
    Reason.BICYCLE_ONLY: "vehicle",
    Reason.NOT_INSURED: "insurance",
}

# The answers the outcome rests on, saved with each decision so a later change can be shown.
_ANSWERS = (
    "age_18_plus", "right_to_work", "postcode", "own_vehicle", "vehicle_type", "licence_held",
    "licence_class", "licence_years_held", "insured_for_rider", "start_date",
)  # fmt: skip

Route = Literal["message", "template", "off", "opted_out"]
Result = Literal[
    "done",
    "already_decided",  # by someone else, or the other way
    "not_a_draft",
    "wrote_since",  # the candidate wrote after the page was opened
    "answers_updated",  # their last message was still being read when the page was opened
    "unread_message",  # their last message is waiting for a retry, and could be a STOP
    "notice_changed",  # it would go another way, or say something else, than the page said
    "reason_needed",
]


@dataclass(frozen=True)
class Notice:
    """What confirming would send, worked out the same way for the page and for the send."""

    route: Route
    text: str
    template: str
    gives_reason: bool
    cost_usd: float | None = None
    window_closes_at: datetime | None = None

    @property
    def sends(self) -> bool:
        return self.route in ("message", "template")

    @property
    def fingerprint(self) -> str:
        """The page carries this, so what goes is exactly what the recruiter read."""
        return f"{self.route}-{hashlib.sha256(self.text.encode()).hexdigest()[:16]}"


@dataclass(frozen=True)
class Review:
    """What a recruiter can decide about a candidate who is waiting for them."""

    again: bool  # they decided before, and an answer changed since
    reasons: list[Reason]  # why they'd be not eligible, by their answers now
    ready_by: date | None
    notice: Notice | None  # None when nothing in their answers fails: no grounds to reject
    moves: tuple[Status, ...]


def open_review(
    session: Session, row: Candidate, settings: Settings, clock: Clock
) -> Review | None:
    """The review waiting on this candidate, or None."""
    assert row.id is not None
    if not sign_offs.waiting_among(session, [row.id]):
        return None
    state = CandidateState.model_validate(row.state)
    today = local_date(clock, settings.country_timezones[state.country])
    # The chat asks about insurance twice before it takes a no. After the outcome nobody asks again,
    # so a no given then is their answer rather than a missing one.
    state.progress.insurance_reasked = True
    answers = gates.decide_outcome(state, settings, today)
    again = sign_offs.has_decided(session, row.id)
    reasons = answers.reasons if again else state.reasons or [r for r in [state.reason] if r]
    notice = None
    if reasons or not again:
        # A draft can hold a reason that a later answer has made untrue. Never tell them that one.
        reason = reasons[0] if len(reasons) == 1 and reasons == answers.reasons else None
        notice = _plan_notice(row, state, reason, settings, clock.now())
    moves = tuple(s for s in OVERTURN_TO if not again or s != row.status)
    return Review(again, reasons, answers.ready_by, notice, moves)


def _plan_notice(
    row: Candidate, state: CandidateState, reason: Reason | None, settings: Settings, now: datetime
) -> Notice:
    kind = FIXABLE.get(reason) if reason else None
    text = rejection_notice(state, settings, kind)
    # One template per wording, since Meta approves each text on its own.
    template = f"rejection_notice_{kind}" if kind else "rejection_notice"

    def notice(route: Route, **values: Any) -> Notice:
        return Notice(route, text, template, gives_reason=kind is not None, **values)

    if state.progress.opted_out:
        return notice("opted_out")
    if not settings.send_rejection_notices:
        return notice("off")
    if window_open(row.last_inbound_at, now, settings):
        assert row.last_inbound_at is not None
        return notice("message", window_closes_at=window_closes_at(row.last_inbound_at, settings))
    return notice("template", cost_usd=settings.template_cost_usd[CATEGORY])


@dataclass(frozen=True)
class Seen:
    """What was on the recruiter's page: the candidate's last message, and their answers."""

    message_id: int
    answers: str


def seen_now(session: Session, row: Candidate) -> Seen:
    assert row.id is not None
    stored = json.dumps(row.state, sort_keys=True, default=str)
    digest = hashlib.sha256(stored.encode()).hexdigest()[:16]
    return Seen(sign_offs.last_inbound_id(session, row.id), digest)


def answers_of(state: CandidateState) -> dict[str, Any]:
    fields = state.fields.model_dump(mode="json")
    return {name: fields[name] for name in _ANSWERS}


async def confirm(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen: Seen,
    shown_notice: str,
    senders: Senders,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Confirm they're not eligible and tell the candidate, once. ``seen`` and ``shown_notice``
    are what the recruiter's page showed."""
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            review = _checked(session, row, "confirmed", recruiter, seen, settings, clock)
            if not isinstance(review, Review):
                return review
            notice = review.notice
            if notice is None or notice.fingerprint != shown_notice:
                return "notice_changed"
            state = CandidateState.model_validate(row.state)
            decision = _decision(
                session, row, state, "confirmed", recruiter, clock, new=Status.NOT_ELIGIBLE,
                reasons=review.reasons, notice="sending" if notice.sends else notice.route,
            )  # fmt: skip
            if not sign_offs.add(session, decision):
                return "already_decided"
            assert decision.id is not None
            decision_id = decision.id
            _set_outcome(state, Status.NOT_ELIGIBLE, review.reasons, None)
            if notice.sends and state.progress.keep_me_pending:
                # The keep-me question was our last message, and now the notice is. An "ok" to
                # the notice isn't consent, so a typed reply no longer answers that question.
                state.last_step = "done"
            store.save_state(session, row, state, settings, clock, actor=recruiter)
            store.log_event(session, clock, recruiter, "draft_confirmed", candidate_id,
                            {"reason": decision.reason, "notice": notice.route})  # fmt: skip
        if notice.sends:
            await _send(engine, candidate_id, decision_id, state, notice, senders, clock)
    return "done"


async def _send(
    engine: Engine,
    candidate_id: int,
    decision_id: int,
    state: CandidateState,
    notice: Notice,
    senders: Senders,
    clock: Clock,
) -> None:
    outbound = Outbound(to=state.phone, text=notice.text)
    if notice.route == "template":
        outbound = Outbound(to=state.phone, text=notice.text, template=notice.template,
                            category=CATEGORY)  # fmt: skip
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
        sign_offs.set_notice(session, decision_id, status)
        store.log_event(session, clock, "portal", "rejection_notice", candidate_id,
                        {"status": status, "error": delivery.result.error})  # fmt: skip


async def overturn(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen: Seen,
    new_status: Status,
    note: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Move them to the status the recruiter picked, with their reason. Sends nothing."""
    note = note.strip()
    if new_status not in OVERTURN_TO or not _note_ok(note):
        return "reason_needed"
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            review = _checked(session, row, "overturned", recruiter, seen, settings, clock)
            if not isinstance(review, Review):
                return review
            if new_status not in review.moves:
                return "reason_needed"
            state = CandidateState.model_validate(row.state)
            decision = _decision(session, row, state, "overturned", recruiter, clock,
                                 new=new_status, note=note)  # fmt: skip
            if not sign_offs.add(session, decision):
                return "already_decided"
            _set_outcome(state, new_status, review.reasons, review.ready_by)
            store.save_state(session, row, state, settings, clock, actor=recruiter)
            # Never the note: events hold codes only, and it could say anything.
            store.log_event(session, clock, recruiter, "draft_overturned", candidate_id,
                            {"to": new_status.value})  # fmt: skip
    return "done"


async def keep(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen: Seen,
    note: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Look at the changed answers and leave the decision as it was. Sends nothing."""
    note = note.strip()
    if not _note_ok(note):
        return "reason_needed"
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            review = _checked(session, row, "kept", recruiter, seen, settings, clock)
            if not isinstance(review, Review):
                return review
            if not review.again:
                return "not_a_draft"  # a new draft has no decision to keep
            state = CandidateState.model_validate(row.state)
            decision = _decision(session, row, state, "kept", recruiter, clock,
                                 new=Status(row.status), note=note)  # fmt: skip
            if not sign_offs.add(session, decision):
                return "already_decided"
            state.set_flag(OUTCOME_CHANGED_FLAG, False)
            store.save_state(session, row, state, settings, clock, actor=recruiter)
            store.log_event(session, clock, recruiter, "decision_kept", candidate_id,
                            {"status": row.status})  # fmt: skip
    return "done"


def _note_ok(note: str) -> bool:
    return 0 < len(note) <= SIGN_OFF_NOTE_MAX_LENGTH


def _decision(
    session: Session,
    row: Candidate,
    state: CandidateState,
    decision: str,
    recruiter: str,
    clock: Clock,
    *,
    new: Status,
    reasons: Sequence[Reason] = (),
    note: str | None = None,
    notice: str = "none",
) -> SignOff:
    assert row.id is not None
    return SignOff(
        candidate_id=row.id, round=sign_offs.next_round(session, row.id), decision=decision,
        decided_by=recruiter, decided_at=clock.now(), old_status=row.status, new_status=new.value,
        reason=reasons[0].value if reasons else row.reason, answers=answers_of(state), note=note,
        notice=notice,
    )  # fmt: skip


def _set_outcome(
    state: CandidateState, status: Status, reasons: list[Reason], ready_by: date | None
) -> None:
    """The recruiter's outcome on the state. The changed answer has now been looked at."""
    state.status = status
    state.reasons = [] if status is Status.QUALIFIED else list(reasons)
    state.reason = state.reasons[0] if state.reasons else None
    state.ready_by = ready_by if status is Status.NOT_NOW else None
    state.set_flag(OUTCOME_CHANGED_FLAG, False)


def _phone(engine: Engine, candidate_id: int) -> str:
    with session_scope(engine) as session:
        return store.get_candidate(session, candidate_id).phone


def _checked(
    session: Session,
    row: Candidate,
    decision: str,
    recruiter: str,
    seen: Seen,
    settings: Settings,
    clock: Clock,
) -> Review | Result:
    """The review being decided, or why it can't be now. A repeat of the recruiter's own click
    counts as done."""
    assert row.id is not None
    review = open_review(session, row, settings, clock)
    if review is None:
        made = sign_offs.latest(session, row.id)
        if made is None:
            return "not_a_draft"
        same = (made.decision, made.decided_by) == (decision, recruiter)
        return "done" if same else "already_decided"
    now = seen_now(session, row)
    if now.message_id != seen.message_id:
        return "wrote_since"
    if now.answers != seen.answers:
        return "answers_updated"
    if due.pending_stall_retries(session, row.id):
        return "unread_message"
    return review
