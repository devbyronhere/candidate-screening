"""What happens once every required photo is in: the candidate is verified, and WhatsApp carries on
with booking the call (docs/decisions/journey-order-booking-and-reprompts.md).

    last photo saved ─► due item, in the same transaction ─┬─► the upload page runs it at once
                                                           └─► or the next scheduler tick does
         ─► verified ─► "Thanks! Now let's book your call" and the free times

Going through a due item means a restart between the photo and the message loses neither, and the
two callers can't both send it.
"""

from __future__ import annotations

import logging

from sqlalchemy.engine import Engine

from screening.agent import booking
from screening.agent.machine import mark_asked, next_step
from screening.agent.nudges import plan_nudges, window_open
from screening.agent.state import CandidateState
from screening.agent.wording import button_labels, list_button, nudge_text, question_text, safe_text
from screening.call_desk import DatabaseCallDesk
from screening.clock import Clock, local_date
from screening.conversation import phone_lock, step_buttons
from screening.db import session_scope
from screening.sending import Outbound, Senders, send_safely
from screening.settings import Settings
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
    None when someone else closed it first."""
    with session_scope(engine) as session:
        candidate_id = due.get(session, item_id).candidate_id
        assert candidate_id is not None
        phone = store.get_candidate(session, candidate_id).phone
    async with phone_lock(phone):  # never in the middle of a turn
        desk = DatabaseCallDesk(engine, candidate_id, settings, clock)
        with session_scope(engine) as session:
            item = due.get_open(session, item_id)
            if item is None:
                return None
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

            today = local_date(clock, settings.country_timezones[state.country])
            step = next_step(state, settings, today)
            is_open = window_open(row.last_inbound_at, now, settings)
            if is_open:
                step = booking.offer(step, state, desk, settings)
                outbound = Outbound(
                    to=phone,
                    text=question_text(step, state),
                    buttons=step_buttons(step, button_labels(step, state, settings)),
                    list_button=list_button(step, state),
                )
            else:  # the times would be old by the time they answer, so they get them then
                outbound = Outbound(to=phone, text=nudge_text(f"template.{TEMPLATE}", state),
                                    template=TEMPLATE, category=UTILITY)  # fmt: skip
            sender = senders.pick(outbound, is_open)
            assert sender is not None, "a template always has a sender"
            delivery = await send_safely(sender, outbound, safe_text=safe_text(state))

            state.progress.asked_after_message = store.newest_message_id(session, candidate_id)
            mark_asked(state, step)
            store.save_state(session, row, state, settings, clock)
            store.record_delivery(session, row, delivery, clock, outbound.template)
            if row.last_inbound_at is not None:
                plan = plan_nudges(state, row.last_inbound_at, settings, now)
                due.replace_nudges(session, candidate_id, plan, row.last_inbound_at)
            outcome = "failed" if delivery.result.status == "failed" else "sent"
            due.mark_done(session, item, now, outcome)
            return outcome
