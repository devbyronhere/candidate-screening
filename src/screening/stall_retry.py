"""Stalled and interrupted turns get run again (docs/decisions/model-timeouts-and-fallback.md,
docs/decisions/twilio-webhook-ack-then-reply.md).

    turn stalls ──────────► "give me a moment" goes out, the state isn't saved, no nudges, and a
                            stall_retry row is due at stalled_at + stalled_turn_retry_minutes[0]
    turn raises ──────────► the same retries, though nothing goes out yet
    app starts ───────────► a message stored but never answered (the app stopped mid-turn) gets
                            a stall_retry row due now
    tick ─► run_stored_turn(message id, retry row id)
        superseded     the candidate wrote again since; that message got its own turn, so the
                       old one is never answered after it
        sent           the reply opens with "perdona la espera", the state is saved, nudges are
                       planned again and the system_stalled flag is cleared
        stalled        nothing is sent (they already have "give me a moment"); the next delay
                       gets a row. After the last, the candidate is flagged system_stalled for
                       a recruiter, with nothing more scheduled, and gets one line saying a
                       recruiter will message them
        error          the turn raised; the same as stalled from there

The rows hold everything: the job takes a row id and keeps no state of its own. The row is
closed in the turn's save transaction, beside its trace, so running it twice sends once.

The give-up line goes out after that transaction, never before: a crash between the two loses
the line, but can't send it twice. While the flag stays on they aren't told again.

Someone who has been told they're not eligible goes back to To review on the first stall, since
the notice promised a second look and a later "ok" would hide this message. Their give-up line
says that a recruiter will look again, not that they'll carry on.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.engine import Engine

from screening.after_outcome import only_acknowledges
from screening.agent.nudges import window_open
from screening.agent.state import CandidateState
from screening.agent.turn import TurnResult, on_its_own
from screening.agent.wording import Wording
from screening.clock import Clock
from screening.db import Session, session_scope
from screening.models import Candidate, DueItem, Message
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, sign_offs

# A flag, not a status (docs/decisions/model-timeouts-and-fallback.md): the portal shows it as a
# badge on the candidate.
STALL_FLAG = "system_stalled"


def resume_text(result: TurnResult, text: str) -> str:
    """The retried reply, opening with an apology for the wait."""
    prefix = Wording.default().text(
        "stall_resume_prefix", result.state.language, result.state.country
    )
    return f"{prefix} {text}"


def gave_up_text(session: Session, candidate_id: int, state: CandidateState) -> str:
    """Can be the first whole message they get from us, so it says it's an AI then too."""
    rejected = sign_offs.rejected(session, candidate_id)
    return on_its_own("after_notice.look_again" if rejected else "stall_gave_up", state)


def retry_wanted(
    session: Session, item_id: int, message: Message, settings: Settings, clock: Clock
) -> bool:
    """Whether a retry row should still run its turn. Call with the phone lock held. A row
    that shouldn't is closed here, with the reason."""
    item = due.get_open(session, item_id)
    if item is None:
        return False
    candidate = store.get_candidate(session, message.candidate_id)
    assert message.id is not None
    if store.turn_ran(session, message.id):
        _close(session, item, "answered", clock)
        return False
    if store.has_newer_inbound(session, message):
        _close(session, item, "superseded", clock)
        return False
    if not window_open(candidate.last_inbound_at, clock.now(), settings):
        if not CandidateState.model_validate(candidate.state).progress.opted_out:
            _give_up(session, candidate, settings, clock)
        _close(session, item, "window_closed", clock)
        return False
    return True


def before_save(
    session: Session,
    candidate: Candidate,
    result: TurnResult,
    *,
    message_id: int,
    retry_item_id: int | None,
    send_status: str | None,
    settings: Settings,
    clock: Clock,
) -> bool:
    """Call in a turn's save transaction, before its state is saved. Returns whether to send
    the give-up line once that transaction is committed.

    A turn that worked closes any retry still waiting (its own as sent, older ones as
    superseded) and clears system_stalled. A stalled turn closes them and schedules the next
    try, or flags the candidate when the tries have run out.
    """
    assert candidate.id is not None
    retry = due.get(session, retry_item_id) if retry_item_id is not None else None
    for item in due.pending_stall_retries(session, candidate.id):
        if item.id != retry_item_id:
            _close(session, item, "superseded", clock)

    if not result.stalled:
        if retry is not None:
            _close(session, retry, "failed" if send_status == "failed" else "sent", clock)
        if STALL_FLAG in result.state.flags:
            result.state.flags.remove(STALL_FLAG)
            store.log_event(session, clock, "agent", "stall_cleared", candidate.id)
        return False

    return _next_try(session, candidate, message_id, retry, "stalled", settings, clock)


def after_crash(
    session: Session, message_id: int, retry_item_id: int | None, settings: Settings, clock: Clock
) -> bool:
    """Call when a turn raised, so the message isn't lost: nothing else would answer it before the
    next restart. It gets the same retries as a stalled turn. Returns whether to send the give-up
    line, as ``before_save`` does. A crash after the turn was saved changes nothing."""
    message = store.get_message(session, message_id)
    candidate = store.get_candidate(session, message.candidate_id)
    assert candidate.id is not None
    retry = None
    if retry_item_id is not None:
        if (retry := due.get_open(session, retry_item_id)) is None:
            return False
    elif store.turn_ran(session, message_id) or any(
        int(i.payload["message_id"]) == message_id
        for i in due.pending_stall_retries(session, candidate.id)
    ):
        return False
    store.log_event(session, clock, "agent", "turn_failed", candidate.id)
    return _next_try(session, candidate, message_id, retry, "error", settings, clock)


def _next_try(
    session: Session,
    candidate: Candidate,
    message_id: int,
    retry: DueItem | None,
    outcome: str,
    settings: Settings,
    clock: Clock,
) -> bool:
    """Close this try and add the next one, or flag the candidate when they have run out. Returns
    whether to tell them so."""
    attempt, stalled_at = 0, clock.now()
    if retry is not None:
        attempt = int(retry.payload["attempt"])
        stalled_at = datetime.fromisoformat(retry.payload["stalled_at"])
        _close(session, retry, outcome, clock)
    message = store.get_message(session, message_id)
    assert candidate.id is not None
    says_something = message.attachment is not None or not only_acknowledges(message.body, settings)
    if says_something and sign_offs.heard_no(session, candidate.id):
        state = CandidateState.model_validate(candidate.state)
        state.add_flag(sign_offs.WROTE_FLAG)
        store.save_state(session, candidate, state, settings, clock)
    if _schedule(session, candidate, message_id, attempt + 1, stalled_at, settings, clock):
        return False
    store.forget_pins(session, message)  # that was the last try at reading it
    if store.has_newer_inbound(session, message):
        return False  # they wrote again while this ran: that message's own turn answers them
    newly_flagged = STALL_FLAG not in CandidateState.model_validate(candidate.state).flags
    _give_up(session, candidate, settings, clock)
    return newly_flagged and window_open(candidate.last_inbound_at, clock.now(), settings)


def queue_interrupted(engine: Engine, settings: Settings, clock: Clock) -> list[int]:
    """At start-up: give each message whose turn never started a retry row due now, so the
    first tick answers it. Only inside the 24 h window, since free text can't go after it."""
    now = clock.now()
    since = now - timedelta(hours=settings.whatsapp_window_hours)
    queued: list[int] = []
    with session_scope(engine) as session:
        for message in store.unanswered_inbound(session, since):
            assert message.id is not None
            waiting = due.pending_stall_retries(session, message.candidate_id)
            if any(int(item.payload["message_id"]) == message.id for item in waiting):
                continue  # a row for an older message is closed as superseded when it falls due
            due.add_stall_retry(session, message.candidate_id, message_id=message.id,
                                attempt=1, stalled_at=now, due_at=now)  # fmt: skip
            store.log_event(session, clock, "scheduler", "turn_interrupted",
                            message.candidate_id)  # fmt: skip
            queued.append(message.id)
    return queued


def _schedule(
    session: Session,
    candidate: Candidate,
    message_id: int,
    attempt: int,
    stalled_at: datetime,
    settings: Settings,
    clock: Clock,
) -> bool:
    """Add try number ``attempt``. False when the delays have run out."""
    assert candidate.id is not None
    delays = settings.stalled_turn_retry_minutes
    if attempt > len(delays):
        return False
    due_at = stalled_at + timedelta(minutes=delays[attempt - 1])
    due.add_stall_retry(session, candidate.id, message_id=message_id, attempt=attempt,
                        stalled_at=stalled_at, due_at=due_at)  # fmt: skip
    return True


def _give_up(session: Session, candidate: Candidate, settings: Settings, clock: Clock) -> None:
    """Keep the stored state as it was, plus the flag, so a recruiter picks the chat up. Someone
    already rejected goes to To review too, unless they're there for a notice that didn't go."""
    state = CandidateState.model_validate(candidate.state)
    state.add_flag(STALL_FLAG)
    assert candidate.id is not None
    if sign_offs.rejected(session, candidate.id) and not sign_offs.untold(session, candidate.id):
        state.add_flag(sign_offs.WROTE_FLAG)
    store.save_state(session, candidate, state, settings, clock)
    store.log_event(session, clock, "agent", "stall_gave_up", candidate.id)


def _close(session: Session, item: DueItem, outcome: str, clock: Clock) -> None:
    due.mark_done(session, item, clock.now(), outcome)
    if outcome not in ("stalled", "error"):  # this message won't be read again
        store.forget_pins(session, store.get_message(session, int(item.payload["message_id"])))
    detail = {"attempt": item.payload.get("attempt"), "outcome": outcome}
    store.log_event(session, clock, "scheduler", "stall_retry", item.candidate_id, detail)
