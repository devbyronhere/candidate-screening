"""A recruiter decides on a not eligible draft, or again when the candidate changed an answer since.
No HTTP here: the portal calls these (docs/decisions/human-sign-off-on-outcomes.md).

    confirm        ──► save the decision  commit ──► send the notice ──► save how it went  commit
    overturn       ──► save the decision and the new status  commit, nothing sent
    keep           ──► save that it was looked at again      commit, nothing sent
    retry_notice   ──► save who tried again  commit ──► send ──► save how it went  commit
    mark_contacted ──► save that a recruiter told them       commit, nothing sent
    mark_arrived   ──► save that it did arrive               commit, nothing sent

A send can go, fail, or be cut off (a restart, or a connection that dropped), and then nobody here
knows whether it arrived. ``find_arrival`` asks Twilio, and a recruiter confirms before it's resent.

``confirm``, and ``retry_notice`` when that didn't clearly go, are the only ways a rejection notice
goes out: one candidate, one recruiter's click, on a page that showed them the exact text. The
decision is saved before the send, so a failed send never loses it and a second click finds it and
sends nothing. The candidate's phone lock is held throughout, so a turn can't write its older copy
of the state over a decision.

A decision made on an old page is refused: if the candidate wrote since, their answers were
updated, or the notice would now differ from the one shown, the recruiter looks again first.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy.engine import Engine

from screening.after_outcome import answers_of, only_acknowledges
from screening.agent import gates
from screening.agent.machine import OUTCOME_CHANGED_FLAG
from screening.agent.nudges import window_closes_at, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import rejection_notice, safe_text
from screening.clock import Clock, SystemClock, local_date
from screening.conversation import phone_lock
from screening.db import Session, session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Candidate, SignOff
from screening.sending import Outbound, Senders, has_gap, may_have_gone, send_safely
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import WEB_CHAT, Reason, Status

log = logging.getLogger(__name__)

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

Route = Literal[
    "message",
    "template",
    "off",
    "opted_out",
    "blocked",  # a placeholder in the text wasn't filled in, so it never goes
]
Result = Literal[
    "done",
    "already_decided",  # by someone else, or the other way in another tab
    "not_a_draft",
    "wrote_since",  # the candidate wrote after the page was opened
    "answers_updated",  # their last message was still being read when the page was opened
    "unread_message",  # their last message is waiting for a retry, and could be a STOP
    "notice_changed",  # it would go another way, or say something else, than the page said
    "reason_needed",
    "already_retried",  # someone else tried the failed notice again, or told them
    "check_first",  # it may have arrived, and the recruiter hasn't said they checked
    "it_arrived",  # Twilio's log has it, so it isn't sent again
    "decision_replaced",  # the failed notice belongs to a decision that no longer stands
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
        return f"{self.route}-{_digest(self.text)}"


@dataclass(frozen=True)
class Review:
    """What a recruiter can decide about a candidate who is waiting for them."""

    again: bool  # they decided before, and an answer changed or the candidate wrote back since
    changed: bool  # an answer changed since the draft or the last decision
    reasons: list[Reason]  # why they'd be not eligible, by their answers now
    ready_by: date | None
    notice: Notice | None  # None when nothing in their answers fails, or they've heard this one
    moves: tuple[Status, ...]
    told: str | None = None  # as in ``SignOff.notice``: how they heard this same rejection already


def open_review(
    session: Session, row: Candidate, settings: Settings, clock: Clock
) -> Review | None:
    """The review waiting on this candidate, or None."""
    assert row.id is not None
    if not sign_offs.needs_decision(session, row.id):
        return None
    state = CandidateState.model_validate(row.state)
    answers = _outcome_now(state, settings, clock)
    again = sign_offs.has_decided(session, row.id)
    changed = OUTCOME_CHANGED_FLAG in state.flags
    # A draft keeps the reason it was made for, until an answer behind it changes.
    by_answers = again or changed
    reasons = answers.reasons if by_answers else state.reasons or [r for r in [state.reason] if r]
    told = _told_the_same(session, row.id, state, reasons)
    notice = None
    if told is None and (reasons or not by_answers):
        notice = _plan_notice(row, state, reasons, answers.reasons, settings, clock.now())
    # Verified is qualified with the documents in, so there's nothing to move them to there.
    stands = Status.QUALIFIED if row.status == Status.VERIFIED else row.status
    moves = tuple(s for s in OVERTURN_TO if not again or s != stands)
    return Review(again, changed, reasons, answers.ready_by, notice, moves, told)


def _told_the_same(
    session: Session, candidate_id: int, state: CandidateState, reasons: list[Reason]
) -> str | None:
    """How they already heard this rejection, if neither their answers nor the reasons have changed
    since. Nobody is rejected twice for the same thing."""
    made = sign_offs.standing(session, candidate_id)
    if made is None or made.notice not in sign_offs.TOLD:
        return None
    same = made.answers == answers_of(state) and reasons == state.reasons
    return made.notice if same else None


def _outcome_now(state: CandidateState, settings: Settings, clock: Clock) -> gates.Outcome:
    """What their answers come to today."""
    today = local_date(clock, settings.country_timezones[state.country])
    # The chat asks about insurance twice before it takes a no. After the outcome nobody asks again,
    # so a no given then is their answer rather than a missing one.
    asked = state.model_copy(deep=True)
    asked.progress.insurance_reasked = True
    return gates.decide_outcome(asked, settings, today)


@dataclass(frozen=True)
class Try:
    """A recruiter's go at telling someone after the notice failed."""

    by: str
    at: datetime
    status: str  # as in ``SignOff.notice``


def tries(session: Session, candidate_id: int) -> dict[int, list[Try]]:
    """Every try after a failed notice, by decision."""
    found: dict[int, list[Try]] = {}
    for event in sign_offs.notice_events(session, candidate_id):
        made = found.setdefault(event.detail.get("decision", 0), [])
        if event.kind == sign_offs.NOTICE_RETRIED:
            made.append(Try(event.actor, event.created_at, "sending"))
        elif event.kind == sign_offs.NOTICE_CONTACTED:
            made.append(Try(event.actor, event.created_at, "contacted"))
        elif event.kind == sign_offs.NOTICE_ARRIVED:
            made.append(Try(event.actor, event.created_at, "arrived"))
        elif made:  # how that try went; with none before it, it's the first send
            made[-1] = replace(made[-1], status=event.detail["status"])
    return found


@dataclass(frozen=True)
class Untold:
    """A decision that stands, whose notice failed or was cut off: what sending it again would send
    now."""

    decision_id: int
    status: str  # as in ``SignOff.notice``: "failed", or "sending" for one that was cut off
    tries: int
    notice: Notice
    replied: bool  # it may have arrived, and they've written something since for a recruiter

    @property
    def not_known(self) -> bool:
        """It may have arrived, so a recruiter checks before it goes again."""
        return self.status == sign_offs.NOT_KNOWN

    @property
    def token(self) -> str:
        """The page carries this, so a second click never repeats a try that failed too."""
        return f"{self.decision_id}-{self.tries}"


def open_retry(session: Session, row: Candidate, settings: Settings, clock: Clock) -> Untold | None:
    """The unsettled notice waiting on this candidate, or None. A changed answer comes first: the
    new decision settles what they're told."""
    assert row.id is not None
    decision = sign_offs.untold(session, row.id)
    if decision is None or sign_offs.needs_decision(session, row.id):
        return None
    assert decision.id is not None
    state = CandidateState.model_validate(row.state)
    current = _outcome_now(state, settings, clock).reasons
    notice = _plan_notice(row, state, state.reasons, current, settings, clock.now())
    made = tries(session, row.id).get(decision.id, [])
    replied = decision.notice == sign_offs.NOT_KNOWN and any(
        m.direction == "in"
        and m.created_at > decision.decided_at
        and (m.attachment is not None or not only_acknowledges(m.body, settings))
        for m in store.transcript(session, row.id)
    )
    return Untold(decision.id, decision.notice, len(made), notice, replied)


# Whether a notice that was cut off got there, as far as Twilio's own log can say.
Arrival = Literal[
    "arrived",
    "on_its_way",  # Twilio has it, and it isn't delivered yet
    "did_not_arrive",  # Twilio has it, and says it failed
    "not_there",  # Twilio never got it
    "unknown",  # we couldn't ask, or the log isn't clear
    "sample",  # a made-up candidate is never messaged
]
_DELIVERED = frozenset({"delivered", "read"})
_UNDELIVERED = frozenset({"failed", "undelivered", "canceled"})


async def find_arrival(
    engine: Engine, candidate_id: int, decision_id: int, senders: Senders, settings: Settings
) -> Arrival:
    """Look for the notice that was cut off in Twilio's log. Our own transcript can't tell: a
    message is stored there after the send, so one that was cut off never is."""
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        phone, channel, is_sample = row.phone, row.channel, row.is_sample
        tried = [e.detail for e in sign_offs.sends(session, candidate_id, decision_id)]
    if is_sample:
        return "sample"
    if channel == WEB_CHAT:
        return "not_there"  # their chat page shows our transcript, so what isn't in it never went
    if senders.log is None or not tried:
        return "unknown"
    try:
        logged = await senders.log.sent_to(phone)
    except Exception as exc:
        log.warning("could not look up a rejection notice: %s", type(exc).__name__)
        return "unknown"
    slack = timedelta(seconds=settings.notice_lookup_slack_seconds)
    # Every try counts, not only the latest: an earlier one can have got there unseen.
    started = [datetime.fromisoformat(t["started"]) - slack for t in tried]
    texts = {t["text"] for t in tried}
    recent = [m for m in logged if m.created_at >= min(started)]
    ours = [m for m in recent if _digest(m.body) in texts]
    statuses = {m.status for m in ours}
    if statuses & _DELIVERED:
        return "arrived"
    if statuses - _UNDELIVERED:
        return "on_its_way"
    if any(m.created_at >= max(started) for m in ours):
        return "did_not_arrive"
    # Another message to them since then could be ours with its text changed on the way.
    if len(recent) > len(ours):
        return "unknown"
    return "did_not_arrive" if ours else "not_there"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _plan_notice(
    row: Candidate,
    state: CandidateState,
    reasons: list[Reason],
    current: list[Reason],
    settings: Settings,
    now: datetime,
) -> Notice:
    # A later answer can have made the reason untrue (``current``). Never tell them that one.
    reason = reasons[0] if len(reasons) == 1 and reasons == current else None
    kind = FIXABLE.get(reason) if reason else None
    text = rejection_notice(state, settings, kind)
    # One template per wording, since Meta approves each text on its own.
    template = f"rejection_notice_{kind}" if kind else "rejection_notice"

    def notice(route: Route, **values: Any) -> Notice:
        return Notice(route, text, template, gives_reason=kind is not None, **values)

    if has_gap(text):  # ``send_safely`` would swap it for other words, which nobody read
        return notice("blocked")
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
    async with phone_lock(_phone(engine, candidate_id)), sign_offs.sending(candidate_id):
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
            if notice.sends:
                _close_questions(state)
            store.save_state(session, row, state, settings, clock, actor=recruiter)
            store.log_event(session, clock, recruiter, "draft_confirmed", candidate_id,
                            {"reason": decision.reason, "notice": notice.route})  # fmt: skip
        if notice.sends:
            await _send(engine, candidate_id, decision_id, state, notice, senders, clock)
    return "done"


async def retry_notice(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    seen: Seen,
    shown_try: str,
    shown_notice: str,
    checked: bool,
    senders: Senders,
    settings: Settings,
    clock: Clock,
) -> Result:
    """Send a notice again, as it would go now. The decision stays as it was. Only ever a
    recruiter's click: nothing retries a notice on its own.

    One that was cut off may have arrived, and nobody should be rejected twice. So it needs
    ``checked``, the recruiter's word that it didn't, and Twilio's log is asked once more."""
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            untold = _checked_retry(session, row, recruiter, shown_try, settings, clock)
            if not isinstance(untold, Untold):
                return untold
            stale = _stale_page(session, row, seen)
            if stale is not None:
                return stale
            notice = untold.notice
            if not notice.sends or notice.fingerprint != shown_notice:
                return "notice_changed"
        arrival: Arrival | None = None
        if untold.not_known:
            if not checked:
                return "check_first"
            arrival = await find_arrival(
                engine, candidate_id, untold.decision_id, senders, settings
            )
            if arrival in ("arrived", "on_its_way"):
                return "it_arrived"
        async with sign_offs.sending(candidate_id):
            with session_scope(engine) as session:
                row = store.get_candidate(session, candidate_id)
                # A message that came in while Twilio was asked could be a STOP.
                stale = _stale_page(session, row, seen)
                if stale is not None:
                    return stale
                if not sign_offs.claim_notice(
                    session, untold.decision_id, untold.status, "sending"
                ):
                    return "already_retried"
                state = CandidateState.model_validate(row.state)
                _close_questions(state)
                store.save_state(session, row, state, settings, clock, actor=recruiter)
                store.log_event(session, clock, recruiter, sign_offs.NOTICE_RETRIED, candidate_id,
                                {"decision": untold.decision_id, "notice": notice.route,
                                 "was": untold.status, "arrival": arrival})  # fmt: skip
            await _send(engine, candidate_id, untold.decision_id, state, notice, senders, clock)
    return "done"


async def mark_contacted(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    shown_try: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    """The recruiter told them another way, so the notice is settled. Sends nothing."""
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            untold = _checked_retry(session, row, recruiter, shown_try, settings, clock)
            if not isinstance(untold, Untold):
                return untold
            return _settle(session, row, untold, "contacted", sign_offs.NOTICE_CONTACTED,
                           recruiter, settings, clock)  # fmt: skip


async def mark_arrived(
    engine: Engine,
    candidate_id: int,
    *,
    recruiter: str,
    shown_try: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    """The recruiter found that a notice that was cut off did arrive: it counts as sent."""
    async with phone_lock(_phone(engine, candidate_id)):
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            untold = _checked_retry(session, row, recruiter, shown_try, settings, clock)
            if not isinstance(untold, Untold):
                return untold
            if not untold.not_known:
                return "already_retried"  # it clearly failed since
            return _settle(session, row, untold, "sent", sign_offs.NOTICE_ARRIVED,
                           recruiter, settings, clock)  # fmt: skip


def _settle(
    session: Session,
    row: Candidate,
    untold: Untold,
    notice: str,
    kind: str,
    recruiter: str,
    settings: Settings,
    clock: Clock,
) -> Result:
    if not sign_offs.claim_notice(session, untold.decision_id, untold.status, notice):
        return "already_retried"
    if untold.replied:  # what they wrote still needs a look, so they keep their place in To review
        waiting_since = row.waiting_since
        state = CandidateState.model_validate(row.state)
        state.add_flag(sign_offs.WROTE_FLAG)
        store.save_state(session, row, state, settings, clock, actor=recruiter)
        row.waiting_since = waiting_since
    store.log_event(session, clock, recruiter, kind, row.id, {"decision": untold.decision_id})
    return "done"


def _checked_retry(
    session: Session,
    row: Candidate,
    recruiter: str,
    shown_try: str,
    settings: Settings,
    clock: Clock,
) -> Untold | Result:
    """The unsettled notice the page showed, or why it can't be settled now. A repeat of the
    recruiter's own click counts as done."""
    assert row.id is not None
    untold = open_retry(session, row, settings, clock)
    if untold is not None and untold.token == shown_try:
        return untold
    standing = [d for d in sign_offs.history(session, row.id) if d.decision != "kept"]
    if not standing:
        return "not_a_draft"
    decision_id = standing[-1].id
    assert decision_id is not None
    replaced = shown_try.partition("-")[0] != str(decision_id)
    if replaced or sign_offs.needs_decision(session, row.id):
        return "decision_replaced"
    made = tries(session, row.id).get(decision_id, [])
    return "done" if made and made[-1].by == recruiter else "already_retried"


def _close_questions(state: CandidateState) -> None:
    """Our last message was a question, and now it's the notice. An "ok" to the notice isn't
    consent, a call time or an optional answer, so a typed reply no longer answers any of them."""
    state.last_step = "done"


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
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        is_sample = row.is_sample
        sender = senders.pick(outbound, notice.route == "message", row.channel)
        assert sender is not None, "a message inside the window and a template always have a sender"
        # Enough to find it in Twilio's log should the send be cut off: a hash, never the text,
        # and real time, since Twilio's log doesn't follow the test clock.
        store.log_event(
            session, clock, "portal", sign_offs.NOTICE_SENDING, candidate_id,
            {"decision": decision_id, "text": _digest(notice.text),
             "started": SystemClock().now().isoformat()},
        )  # fmt: skip
    delivery = await send_safely(sender, outbound, is_sample=is_sample,
                                 safe_text=safe_text(state))  # fmt: skip
    if may_have_gone(delivery.result):
        delivery = replace(delivery, result=replace(delivery.result, status="unknown"))
    if delivery.blocked:  # safe wording went instead of the notice, so they haven't been told
        status = "failed"
    elif delivery.result.status == "unknown":
        status = sign_offs.NOT_KNOWN
    else:
        status = delivery.result.status
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        store.record_delivery(session, row, delivery, clock, outbound.template)
        # This try clearly failed, but an earlier one that was cut off may still have arrived.
        unclear = status == "failed" and sign_offs.was_cut_off(session, candidate_id, decision_id)
        sign_offs.set_notice(session, decision_id, sign_offs.NOT_KNOWN if unclear else status)
        store.log_event(
            session, clock, "portal", sign_offs.NOTICE_SENT, candidate_id,
            {"decision": decision_id, "status": status, "error": delivery.result.error},
        )  # fmt: skip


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
            _looked_at(state)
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
    """The recruiter's outcome on the state."""
    state.status = status
    state.reasons = [] if status is Status.QUALIFIED else list(reasons)
    state.reason = state.reasons[0] if state.reasons else None
    state.ready_by = ready_by if status is Status.NOT_NOW else None
    _looked_at(state)


def _looked_at(state: CandidateState) -> None:
    """A recruiter has seen what brought them back, so the next message starts over."""
    for flag in sign_offs.REVIEW_FLAGS:
        state.set_flag(flag, False)
    state.progress.answers_before_change = None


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
    return _stale_page(session, row, seen) or review


def _stale_page(session: Session, row: Candidate, seen: Seen) -> Result | None:
    """Why the recruiter has to look at the candidate again before anything goes, if they do."""
    assert row.id is not None
    now = seen_now(session, row)
    if now.message_id != seen.message_id:
        return "wrote_since"
    if now.answers != seen.answers:
        return "answers_updated"
    if due.pending_stall_retries(session, row.id):
        return "unread_message"
    return None
