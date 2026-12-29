"""What happens once every required photo is in: the candidate is verified, and WhatsApp carries on
with booking the call (docs/decisions/journey-order-booking-and-reprompts.md).

    last photo saved ─► due item, in the same transaction ─┬─► the upload page runs it at once
                                                           └─► or the next scheduler tick does
         ─► verified ─► "Thanks! Now let's book your call" and the free times

Going through a due item means a restart between the photo and the message loses neither, and the
two callers can't both send it. It's saved before it's sent, so it can never go twice.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.engine import Engine

from screening.agent import booking
from screening.agent.machine import mark_asked, next_step
from screening.agent.nudges import may_have_said_stop, plan_nudges, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import button_labels, nudge_text, question_text, safe_text
from screening.call_desk import DatabaseCallDesk
from screening.clock import Clock, local_date
from screening.conversation import phone_lock, step_buttons
from screening.db import session_scope
from screening.sending import Outbound, Senders, send_safely
from screening.settings import Settings
from screening.stall_retry import STALL_FLAG
from screening.store import candidates as store
from screening.store import due
from screening.vocab import UTILITY, Status

log = logging.getLogger(__name__)

TEMPLATE = "book_call"


async def carry_on_soon(
    engine: Engine, candidate_id: int, settings: Settings, clock: Clock, senders: Senders
) -> None:
    """For the upload page's background task. A failure leaves the due item for the next tick."""
    try:
        with session_scope(engine) as session:
            items = [i.id for i in due.pending_uploads_done(session, candidate_id)]
        for item_id in items:
            if item_id is not None:
                await carry_on(engine, item_id, settings, clock, senders)
    except Exception as exc:
        log.error("could not carry on after an upload: %s", type(exc).__name__)


async def carry_on(
    engine: Engine, item_id: int, settings: Settings, clock: Clock, senders: Senders
) -> str | None:
    """Mark them verified and send the next message. Returns what happened to the due item, or
    None when someone else closed it first.

    Every try is counted, and what we're about to say is saved, before anything is sent. So a
    database that can't be written to sends nothing, and an error after the send can't send it
    again. An error before it raises, and leaves the item due for another try. After
    ``uploads_done_max_attempts`` tries a recruiter gets a flag instead."""
    with session_scope(engine) as session:
        candidate_id = due.get(session, item_id).candidate_id
        assert candidate_id is not None
        phone = store.get_candidate(session, candidate_id).phone
    async with phone_lock(phone):  # never in the middle of a turn
        with session_scope(engine) as session:
            item = due.get_open(session, item_id)
            if item is None:
                return None
            tries = due.count_try(session, item)
        if tries > settings.uploads_done_max_attempts:  # the last one couldn't save its flag
            return _give_up(engine, item_id, candidate_id, settings, clock)
        try:
            ready = _prepare(engine, item_id, candidate_id, phone, settings, clock)
        except Exception:
            if tries < settings.uploads_done_max_attempts:
                raise
            return _give_up(engine, item_id, candidate_id, settings, clock)
        if isinstance(ready, str):
            return ready
        return await _send(engine, item_id, candidate_id, ready, senders, clock)


@dataclass(frozen=True)
class _Ready:
    """A message whose step is already saved as asked."""

    outbound: Outbound
    in_window: bool
    safe_text: str
    is_sample: bool
    channel: str


def _prepare(
    engine: Engine, item_id: int, candidate_id: int, phone: str, settings: Settings, clock: Clock
) -> _Ready | str:
    """Work out the message, and save the state and the closed due item with it. If the app stops
    before it goes, the nudge planned here offers the times instead. Text means nothing to send."""
    desk = DatabaseCallDesk(engine, candidate_id, settings, clock)
    with session_scope(engine) as session:
        item = due.get(session, item_id)
        now = clock.now()
        row = store.get_candidate(session, candidate_id)
        state = CandidateState.model_validate(row.state)
        if state.status is not Status.QUALIFIED:
            due.mark_done(session, item, now, "not_wanted")
            return "not_wanted"
        state.status = Status.VERIFIED
        if state.progress.opted_out:  # they said STOP: keep the photos, send nothing
            store.save_state(session, row, state, settings, clock)
            due.mark_done(session, item, now, "opted_out")
            return "opted_out"
        # Whatever we couldn't read may have asked us to stop, so a recruiter looks first. If it's
        # read after all, that turn's reply has the times, and the flag goes.
        waiting = due.pending_stall_retries(session, candidate_id)
        if waiting or may_have_said_stop(state) or STALL_FLAG in state.flags:
            state.add_flag(booking.UPLOADS_DONE_FAILED_FLAG)
            store.save_state(session, row, state, settings, clock)
            due.mark_done(session, item, now, "unread_message")
            return "unread_message"

        today = local_date(clock, settings.country_timezones[state.country])
        step = next_step(state, settings, today)
        in_window = window_open(row.last_inbound_at, now, settings)
        if in_window:
            step = booking.offer(step, state, desk, settings)
            outbound = Outbound(
                to=phone,
                text=question_text(step, state),
                buttons=step_buttons(step, button_labels(step, state, settings)),
            )
        else:  # the times would be old by the time they answer, so they get them then
            outbound = Outbound(to=phone, text=nudge_text(f"template.{TEMPLATE}", state),
                                template=TEMPLATE, category=UTILITY)  # fmt: skip
        ready = _Ready(outbound, in_window, safe_text(state), row.is_sample, row.channel)
        state.progress.asked_after_message = store.newest_message_id(session, candidate_id)
        mark_asked(state, step)
        store.save_state(session, row, state, settings, clock)
        if row.last_inbound_at is not None:
            plan = plan_nudges(state, row.last_inbound_at, settings, now)
            due.replace_nudges(session, candidate_id, plan, row.last_inbound_at)
        due.mark_done(session, item, now, "sending")
        return ready


async def _send(
    engine: Engine, item_id: int, candidate_id: int, ready: _Ready, senders: Senders, clock: Clock
) -> str:
    sender = senders.pick(ready.outbound, ready.in_window, ready.channel)
    assert sender is not None, "a template always has a sender"
    delivery = await send_safely(sender, ready.outbound, is_sample=ready.is_sample,
                                 safe_text=ready.safe_text)  # fmt: skip
    outcome = "failed" if delivery.result.status == "failed" else "sent"
    try:
        with session_scope(engine) as session:
            row = store.get_candidate(session, candidate_id)
            store.record_delivery(session, row, delivery, clock, ready.outbound.template)
            due.mark_done(session, due.get(session, item_id), clock.now(), outcome)
    except Exception as exc:  # it went, so it mustn't be tried again: only the record is missing
        log.error("a sent message could not be recorded: %s", type(exc).__name__)
    return outcome


def _give_up(
    engine: Engine, item_id: int, candidate_id: int, settings: Settings, clock: Clock
) -> str:
    with session_scope(engine) as session:
        row = store.get_candidate(session, candidate_id)
        state = CandidateState.model_validate(row.state)
        state.add_flag(booking.UPLOADS_DONE_FAILED_FLAG)
        store.save_state(session, row, state, settings, clock)
        due.mark_done(session, due.get(session, item_id), clock.now(), "error")
    return "error"
