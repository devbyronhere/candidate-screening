"""Candidates, their messages, traces and summaries."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import string
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from screening.agent.booking import booked_call
from screening.agent.cost import cost_usd, over_limit
from screening.agent.machine import message_shown
from screening.agent.redaction import redact
from screening.agent.rules import country_from_phone
from screening.agent.state import CandidateState, Progress
from screening.agent.summary import summary_data, summary_text
from screening.agent.turn import HistoryMessage, TurnResult
from screening.clock import Clock
from screening.models import (
    BUTTON_ID_MAX_LENGTH,
    NAME_SEARCH_MAX_LENGTH,
    Booking,
    Candidate,
    CandidateStore,
    Event,
    Message,
    Summary,
    TurnTrace,
)
from screening.sending import WEB_ADDRESS_PREFIX, Button, Delivery
from screening.settings import Settings
from screening.store import sign_offs
from screening.text import fold
from screening.upload_token import hide_upload_links
from screening.vocab import WEB_CHAT, WHATSAPP, Attachment, Country

# The key for hashing phone numbers in logs and traces, from the host's secrets. No fallback: with
# a key that's in the repo, anyone could turn a hash back into a phone number by trying them all.
HASH_KEY_ENV = "PHONE_HASH_KEY"

# The event for the moment they asked us to stop. The portal shows its date.
OPTED_OUT = "opted_out"


def phone_hash_key() -> bytes:
    """The key, or an error that says how to set it. The app calls this at start-up."""
    key = os.environ.get(HASH_KEY_ENV)
    if not key:
        raise RuntimeError(
            f"Set {HASH_KEY_ENV} to a long random value (for example `openssl rand -hex 32`)."
        )
    return key.encode()


def hash_phone(phone: str) -> str:
    return hmac.new(phone_hash_key(), phone.encode(), hashlib.sha256).hexdigest()


def get_or_create(
    session: Session, phone: str, settings: Settings, clock: Clock, *, is_sample: bool = False
) -> tuple[Candidate, CandidateState]:
    """``is_sample`` marks a new candidate as made up, so nothing is ever sent to them."""
    row = session.exec(select(Candidate).where(Candidate.phone == phone)).first()
    if row is not None:
        return row, CandidateState.model_validate(row.state)
    country = country_from_phone(phone, settings)
    state = CandidateState(phone=phone, country=country, language=settings.default_language)
    return _add(session, state, clock, is_sample=is_sample), state


# Letters only and random, so it's never shaped like a phone number and nobody can guess one.
_WEB_KEY_LENGTH = 26


def start_web_chat(
    session: Session, country: Country, settings: Settings, clock: Clock
) -> Candidate:
    """A new candidate on the web chat page. They picked the country, so we never ask which one
    they mean, though they can still change it."""
    key = "".join(secrets.choice(string.ascii_lowercase) for _ in range(_WEB_KEY_LENGTH))
    state = CandidateState(phone=WEB_ADDRESS_PREFIX + key, country=country,
                           language=settings.default_language)  # fmt: skip
    state.progress.country_settled = True
    return _add(session, state, clock, channel=WEB_CHAT)


def find_web_chat(session: Session, key: str) -> Candidate | None:
    return session.exec(
        select(Candidate).where(
            Candidate.phone == WEB_ADDRESS_PREFIX + key, Candidate.channel == WEB_CHAT
        )
    ).first()


def web_chats_since(session: Session, since: datetime) -> int:
    query = select(sa.func.count()).select_from(Candidate)
    return session.exec(
        query.where(Candidate.channel == WEB_CHAT, Candidate.created_at > since)
    ).one()


def _add(
    session: Session,
    state: CandidateState,
    clock: Clock,
    *,
    is_sample: bool = False,
    channel: str = WHATSAPP,
) -> Candidate:
    now = clock.now()
    row = Candidate(
        phone=state.phone,
        phone_hash=hash_phone(state.phone),
        channel=channel,
        is_sample=is_sample,
        country=state.country,
        language=state.language,
        status=state.status.value,
        flags=[],
        state=state.model_dump(mode="json"),
        waiting_since=now,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()
    log_event(session, clock, "agent", "candidate_created", row.id, {"country": state.country})
    return row


def get_candidate(session: Session, candidate_id: int) -> Candidate:
    row = session.get(Candidate, candidate_id)
    if row is None:
        raise LookupError(f"no candidate {candidate_id}")
    return row


def load_state(session: Session, candidate_id: int) -> CandidateState:
    return CandidateState.model_validate(get_candidate(session, candidate_id).state)


def save_state(
    session: Session,
    row: Candidate,
    state: CandidateState,
    settings: Settings,
    clock: Clock,
    actor: str = "agent",
) -> None:
    """Store the state and refresh the filter columns, the store links and the summary. ``actor``
    is who changed it, for the event log: the agent, or a recruiter's username."""
    before = row.status
    flagged = set(sign_offs.REVIEW_FLAGS)
    was_flagged, is_flagged = bool(flagged & set(row.flags)), bool(flagged & set(state.flags))
    f = state.fields
    row.state = state.model_dump(mode="json")
    row.country = state.country
    row.language = state.language
    row.status = state.status.value
    row.reason = state.reason.value if state.reason else None
    row.ready_by = state.ready_by
    row.keep_me = f.keep_me
    row.full_name = f.full_name
    row.full_name_search = fold(f.full_name)[:NAME_SEARCH_MAX_LENGTH] if f.full_name else None
    row.postcode = f.postcode
    row.vehicle_type = f.vehicle_type
    row.last_step = state.last_step
    row.flags = list(state.flags)
    row.updated_at = clock.now()
    # A draft nobody has decided on yet keeps its place in the queue when an answer changes, and so
    # does someone already waiting whose last photo makes them verified.
    assert row.id is not None
    came_back = is_flagged and not was_flagged and sign_offs.has_decided(session, row.id)
    if came_back or (before != row.status and not (was_flagged and is_flagged)):
        row.waiting_since = row.updated_at
    session.add(row)
    _save_stores(session, row, state)
    _save_summary(session, row, state, settings, clock)
    if before != row.status:
        detail = {"from": before, "to": row.status, "reason": row.reason}
        log_event(session, clock, actor, "status_changed", row.id, detail)


def _save_stores(session: Session, row: Candidate, state: CandidateState) -> None:
    assert row.id is not None
    for link in session.exec(select(CandidateStore).where(CandidateStore.candidate_id == row.id)):
        session.delete(link)
    session.flush()
    chosen = state.fields.stores_chosen
    for d in state.fields.stores_in_reach:
        is_chosen = chosen == "all" or (isinstance(chosen, list) and d.store_id in chosen)
        session.add(CandidateStore(candidate_id=row.id, store_id=d.store_id,
                                   distance_km=d.km, chosen=is_chosen))  # fmt: skip
    commute = state.fields.commute_to
    if commute is not None and commute.store_id not in {
        d.store_id for d in state.fields.stores_in_reach
    }:
        session.add(CandidateStore(candidate_id=row.id, store_id=commute.store_id,
                                   distance_km=commute.km, chosen=True, commute=True))  # fmt: skip


def _save_summary(
    session: Session, row: Candidate, state: CandidateState, settings: Settings, clock: Clock
) -> None:
    assert row.id is not None
    summary = session.get(Summary, row.id) or Summary(candidate_id=row.id, text="", data={},
                                                      generated_at=clock.now())  # fmt: skip
    booking = session.get(Booking, row.id)
    call = booked_call(booking.starts_at, booking.country, settings) if booking else None
    summary.text = summary_text(state, settings, call)
    summary.data = summary_data(state, settings)
    summary.generated_at = clock.now()
    session.add(summary)


def record_inbound(
    session: Session,
    row: Candidate,
    body: str,
    clock: Clock,
    *,
    twilio_sid: str | None,
    button_id: str | None = None,
    pin: tuple[float, float] | None = None,
    media_count: int = 0,
    attachment: Attachment | None = None,
    sent_at: datetime | None = None,
) -> Message | None:
    """Store an incoming message. Returns None when this Twilio message was already stored, so
    a retried webhook never runs a turn twice.

    ID numbers are taken out here, on the one path into the message table, so the webhook, the
    catch-up job and every later retry only ever see the redacted text.

    ``sent_at`` is for a message found late: the 24 h window runs from when it was sent."""
    assert row.id is not None
    body = hide_upload_links(redact(body))
    if twilio_sid is not None and sid_stored(session, twilio_sid):
        return None
    now = clock.now()
    before = row.last_inbound_at
    if sent_at is None:
        row.last_inbound_at = now
    else:
        now = min(sent_at, now)
        row.last_inbound_at = max(before, now) if before is not None else now
    # Written before the savepoint below. SQLite commits a savepoint that comes first in its
    # transaction, which would keep the message even if this update then failed.
    session.add(row)
    session.flush()
    latitude, longitude = pin if pin is not None else (None, None)
    if button_id is not None:
        button_id = button_id[:BUTTON_ID_MAX_LENGTH]  # our ids are short; anything longer is junk
    message = Message(candidate_id=row.id, direction="in", body=body, button_id=button_id,
                      latitude=latitude, longitude=longitude, media_count=media_count,
                      attachment=attachment, twilio_sid=twilio_sid, status="received",
                      sent_at=sent_at, created_at=now)  # fmt: skip
    try:
        with session.begin_nested():
            session.add(message)
    except IntegrityError:
        row.last_inbound_at = before
        session.add(row)
        return None  # a concurrent duplicate won the race
    return message


def record_outbound(
    session: Session,
    row: Candidate,
    body: str,
    clock: Clock,
    *,
    sent_via: str,
    status: str,
    template: str | None = None,
    cost_usd: float | None = None,
    buttons: Sequence[Button] = (),
) -> Message:
    """Store a message we sent. An upload link is left out: recruiters and the model read these,
    and whoever has the link can use it."""
    assert row.id is not None
    body = hide_upload_links(body)
    message = Message(candidate_id=row.id, direction="out", body=body, status=status,
                      sent_via=sent_via, template=template, cost_usd=cost_usd,
                      buttons=[{"id": b.id, "label": b.label} for b in buttons] or None,
                      created_at=clock.now())  # fmt: skip
    session.add(message)
    session.flush()
    return message


BLOCKED_FLAG = "message_blocked"


def record_delivery(
    session: Session, row: Candidate, delivery: Delivery, clock: Clock, template: str | None = None
) -> Message:
    """Store what ``send_safely`` sent. If it had to swap in the safe wording, flag the candidate:
    that wording says a recruiter will write to them."""
    sent = delivery.result
    if delivery.blocked and BLOCKED_FLAG not in row.flags:
        _add_flag(session, row, BLOCKED_FLAG)
        log_event(session, clock, "agent", BLOCKED_FLAG, row.id)
    return record_outbound(session, row, delivery.text, clock, sent_via=sent.sent_via,
                           status=sent.status, template=template, cost_usd=sent.cost_usd,
                           buttons=delivery.buttons)  # fmt: skip


def _add_flag(session: Session, row: Candidate, flag: str) -> None:
    """Into the stored state as well as the column, so later turns keep it."""
    state = CandidateState.model_validate(row.state)
    state.add_flag(flag)
    row.state = state.model_dump(mode="json")
    row.flags = list(state.flags)
    session.add(row)


def shown(message: Message) -> str:
    """The message as a transcript shows it, with a stand-in for a pin or a file."""
    return message_shown(message.body, message.attachment)


def forget_pins(session: Session, message: Message) -> None:
    """Drop the coordinates of ``message`` and any pin before it, once they're no longer needed:
    the turn has turned them into a postcode. That a pin was shared stays."""
    session.exec(
        sa.update(Message)
        .where(col(Message.candidate_id) == message.candidate_id)
        .where(col(Message.id) <= message.id)
        .values(latitude=None, longitude=None)
    )


def media_to_delete(session: Session) -> list[str]:
    """The SIDs of inbound messages whose photos or voice notes are still at Twilio."""
    query = (
        select(Message.twilio_sid)
        .where(col(Message.media_count) > 0, col(Message.media_deleted_at).is_(None))
        .order_by(col(Message.id))
    )
    return [sid for sid in session.exec(query).all() if sid is not None]


def mark_media_deleted(session: Session, twilio_sid: str, clock: Clock) -> None:
    session.exec(
        sa.update(Message)
        .where(col(Message.twilio_sid) == twilio_sid)
        .values(media_deleted_at=clock.now())
    )


# Messages are always in id order, the order we handled them in. Their times can go backwards:
# a test clock reset does that, and so does a message the catch-up job found late.


def history(session: Session, candidate_id: int, limit: int) -> list[HistoryMessage]:
    """The last ``limit`` messages, oldest first, as the agent sees them."""
    rows = session.exec(
        select(Message)
        .where(Message.candidate_id == candidate_id)
        .order_by(col(Message.id).desc())
        .limit(limit)
    ).all()
    return [
        HistoryMessage("candidate" if m.direction == "in" else "agent", shown(m))
        for m in reversed(rows)
    ]


def sid_stored(session: Session, twilio_sid: str) -> bool:
    query = select(Message.id).where(Message.twilio_sid == twilio_sid)
    return session.exec(query).first() is not None


def get_message(session: Session, message_id: int) -> Message:
    message = session.get(Message, message_id)
    if message is None:
        raise LookupError(f"no message {message_id}")
    return message


def history_before(session: Session, message: Message, limit: int) -> list[HistoryMessage]:
    """What the agent sees when it answers ``message``: the last ``limit`` messages, oldest
    first, leaving out the message itself and any candidate message that came after it, which
    its own turn answers. Replies sent after it stay in, since they were said before this turn."""
    later_inbound = (col(Message.direction) == "in") & (col(Message.id) > message.id)
    rows = session.exec(
        select(Message)
        .where(Message.candidate_id == message.candidate_id)
        .where(col(Message.id) != message.id)
        .where(~later_inbound)
        .order_by(col(Message.id).desc())
        .limit(limit)
    ).all()
    return [
        HistoryMessage("candidate" if m.direction == "in" else "agent", shown(m))
        for m in reversed(rows)
    ]


def sent_before_question(session: Session, message: Message, asked_after: int) -> bool:
    """Whether the candidate sent ``message`` before our last question went out. ``asked_after`` is
    the newest message stored just before that question, so the question is our next one. A message
    found late has a new id, so its own time settles it."""
    assert message.id is not None
    if message.id <= asked_after:
        return True
    if message.sent_at is None:
        return False
    asked_at = session.exec(
        select(Message.created_at)
        .where(
            Message.candidate_id == message.candidate_id,
            Message.direction == "out",
            col(Message.id) > asked_after,
            col(Message.id) < message.id,
        )
        .order_by(col(Message.id))
    ).first()
    return asked_at is not None and message.sent_at < asked_at


def has_newer_inbound(session: Session, message: Message) -> bool:
    """Whether the candidate wrote again after ``message``."""
    newer = session.exec(
        select(Message.id).where(
            Message.candidate_id == message.candidate_id,
            Message.direction == "in",
            col(Message.id) > message.id,
        )
    ).first()
    return newer is not None


def inbound_before(session: Session, message: Message) -> datetime | None:
    """When the candidate last wrote before ``message``, for the welcome-back recap."""
    earlier = session.exec(
        select(Message.created_at)
        .where(Message.candidate_id == message.candidate_id)
        .where(Message.direction == "in")
        .where(col(Message.id) < message.id)
        .order_by(col(Message.id).desc())
    ).first()
    return earlier


def turn_ran(session: Session, message_id: int) -> bool:
    """True once a turn has answered this message, so running it again does nothing. A stalled
    turn didn't answer it: its retry runs the message again."""
    query = select(TurnTrace.id).where(
        TurnTrace.message_id == message_id, col(TurnTrace.stalled).is_(False)
    )
    return session.exec(query).first() is not None


def missed_before(session: Session, message: Message, progress: Progress) -> dict[int, str]:
    """What they typed before ``message`` that no turn could read, because each one stalled or
    never ran, and that hasn't been read or given up on since. By id, oldest first."""
    read = select(TurnTrace.message_id).where(
        col(TurnTrace.message_id).is_not(None), col(TurnTrace.stalled).is_(False)
    )
    rows = session.exec(
        select(Message)
        .where(
            Message.candidate_id == message.candidate_id,
            Message.direction == "in",
            col(Message.id) < message.id,
            (col(Message.id) > (progress.read_up_to or 0))
            | col(Message.id).in_(progress.unread_tries),
            col(Message.button_id).is_(None),
            col(Message.id).not_in(read),
        )
        .order_by(col(Message.id))
    ).all()
    return {m.id: m.body for m in rows if m.id is not None and m.body.strip()}


def unanswered_inbound(session: Session, since: datetime) -> list[Message]:
    """Each candidate's latest message since ``since`` that no turn ever started on: the app
    stopped between storing it and running its turn. Oldest first."""
    traced = select(TurnTrace.message_id).where(col(TurnTrace.message_id).is_not(None))
    rows = session.exec(
        select(Message)
        .where(Message.direction == "in", col(Message.created_at) >= since)
        .order_by(col(Message.id))
    ).all()
    latest: dict[int, Message] = {}
    for message in rows:
        latest[message.candidate_id] = message
    traced_ids = set(session.exec(traced).all())
    return [m for m in latest.values() if m.id not in traced_ids]


def save_trace(
    session: Session,
    row: Candidate,
    result: TurnResult,
    *,
    step_before: str | None,
    prompt_version: str,
    message_id: int | None,
    clock: Clock,
) -> TurnTrace:
    assert row.id is not None
    trace = TurnTrace(
        candidate_id=row.id,
        message_id=message_id,
        step_before=step_before,
        step_after=result.step.id if result.step else None,
        prompt_version=prompt_version,
        stalled=result.stalled,
        used_fallback=result.used_fallback,
        alert=result.alert,
        problems=list(result.problems),
        shadow=list(result.shadow),
        attempts=[asdict(a) for a in result.attempts],
        steps=[asdict(t) for t in result.trace],
        learned=list(result.applied.learned) if result.applied else [],
        allowed_facts=result.allowed_facts,
        created_at=clock.now(),
    )
    session.add(trace)
    return trace


COST_LIMIT_FLAG = "cost_limit_reached"


def spend_usd(session: Session, candidate_id: int, settings: Settings) -> float:
    """What every model call in this candidate's turn traces has cost so far."""
    traces = session.exec(select(TurnTrace).where(TurnTrace.candidate_id == candidate_id)).all()
    return cost_usd((a for t in traces for a in t.attempts), settings)


def check_cost_limit(session: Session, row: Candidate, settings: Settings, clock: Clock) -> bool:
    """Flag the candidate for a recruiter the first time their spend passes the limit.

    Never stops the conversation: a candidate must not hit a dead end because of our costs.
    The flag goes into the stored state too, so later turns keep it and it fires only once.
    Returns True when it fired. Reason codes only in the event, never message text.
    """
    assert row.id is not None
    if COST_LIMIT_FLAG in row.flags:
        return False
    session.flush()  # count the trace this turn just added
    spent = spend_usd(session, row.id, settings)
    if not over_limit(spent, settings):
        return False
    _add_flag(session, row, COST_LIMIT_FLAG)
    detail = {"spent_usd": round(spent, 4), "limit_usd": settings.max_cost_per_screening_usd}
    log_event(session, clock, "agent", COST_LIMIT_FLAG, row.id, detail)
    return True


def log_event(
    session: Session,
    clock: Clock,
    actor: str,
    kind: str,
    candidate_id: int | None,
    detail: dict[str, Any] | None = None,
) -> None:
    session.add(Event(actor=actor, kind=kind, candidate_id=candidate_id, detail=detail or {},
                      created_at=clock.now()))  # fmt: skip


def list_candidates(
    session: Session,
    *,
    statuses: Sequence[str] = (),
    country: str | None = None,
    search: str | None = None,
    limit: int = 200,
) -> list[Candidate]:
    """For the recruiter list: newest activity first, with optional filters."""
    query = select(Candidate)
    if statuses:
        query = query.where(col(Candidate.status).in_(statuses))
    if country:
        query = query.where(Candidate.country == country)
    if search:
        # Both sides folded the same way, so "alvaro" finds "Álvaro" and the other way round.
        query = query.where(col(Candidate.full_name_search).contains(fold(search), autoescape=True))
    query = query.order_by(col(Candidate.updated_at).desc()).limit(limit)
    return list(session.exec(query).all())


def transcript(session: Session, candidate_id: int) -> list[Message]:
    return list(
        session.exec(
            select(Message).where(Message.candidate_id == candidate_id).order_by(col(Message.id))
        ).all()
    )


def newest_message_id(session: Session, candidate_id: int) -> int:
    newest = select(sa.func.max(Message.id)).where(Message.candidate_id == candidate_id)
    return session.exec(newest).one() or 0


def get_summary(session: Session, candidate_id: int) -> Summary | None:
    return session.get(Summary, candidate_id)
