"""Booking the recruiter call in the chat (docs/decisions/journey-order-booking-and-reprompts.md).

    verified ─► offer: numbered list of free times ─► "2", "la segunda", or "jueves a las 10"
                  ▲                                            │ read in agent/call_reply.py
                  └── taken meanwhile, or not clear ◄──────────┤
                                                               └─► desk.claim ─► booked

A slot is written as its local time in the candidate's country, ``2027-01-14T1000``. Times are
never guessed: what doesn't point at exactly one offered slot gets the list again.

The desk is how this reaches the bookings without knowing about the database.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, Protocol, cast
from zoneinfo import ZoneInfo

from screening.agent.call_reply import BOOKING, CHANGE_FLAG, SLOT_ID, CallReply, list_is_open
from screening.agent.extraction import Extraction
from screening.agent.machine import (
    OUTCOME_CHANGED_FLAG,
    Applied,
    Inbound,
    failed_try,
    no_usable_answer,
    step_answered,
)
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import Settings
from screening.vocab import WEEKDAYS, Country

Unbooked = Literal["slot_taken", "unclear"]

# Each leaves the recruiter something to do (agent/summary.py has the sentence).
NO_TIMES_FLAG = "no_free_call_time"
NONE_FIT_FLAG = "no_offered_time_fits"
UPLOADS_DONE_FAILED_FLAG = "uploads_done_failed"


@dataclass(frozen=True)
class BookedCall:
    """A row of the bookings. ``slot`` is its local time in the country it was booked for."""

    slot: str
    country: Country
    starts_at: datetime


def booked_call(starts_at: datetime, country: str, settings: Settings) -> BookedCall:
    where = cast("Country", country)  # a plain string in the database
    local = starts_at.astimezone(ZoneInfo(settings.country_timezones[where]))
    return BookedCall(slot_id(local), where, starts_at)


class CallDesk(Protocol):
    """Which call times are free, the one way to take one, and the one they have."""

    def free(self, country: Country) -> list[datetime]: ...

    def booked(self) -> BookedCall | None: ...

    def claim(self, country: Country, start: datetime) -> bool:
        """False when it's gone: someone else took it, or it's too soon now."""
        ...


# --- Slots ----------------------------------------------------------------------------------------


def slot_id(start: datetime) -> str:
    return start.strftime(SLOT_ID)


def slot_start(slot: str, country: Country, settings: Settings) -> datetime | None:
    zone = ZoneInfo(settings.country_timezones[country])
    try:
        return datetime.strptime(slot, SLOT_ID).replace(tzinfo=zone)
    except ValueError:
        return None


def call_times(country: Country, now: datetime, settings: Settings) -> list[datetime]:
    """Every time a call could start from now on, booked or not, in the country's own time."""
    rules = settings.call_slots
    zone = ZoneInfo(settings.country_timezones[country])
    earliest = now + timedelta(minutes=settings.call_min_notice_minutes)
    today = now.astimezone(zone).date()
    length = timedelta(minutes=rules.minutes)
    out: list[datetime] = []
    for ahead in range(settings.call_slots_days_ahead + 1):
        day = today + timedelta(days=ahead)
        if WEEKDAYS[day.weekday()] not in rules.days:
            continue
        start = datetime.combine(day, rules.start, zone)
        while start + length <= datetime.combine(day, rules.end, zone):
            if start >= earliest:
                out.append(start)
            start += length
    return out


def pick_offer(free: Sequence[datetime], settings: Settings) -> list[datetime]:
    """The soonest free times, a few per day and spread over it, so one busy day doesn't rule
    someone out."""
    by_day: dict[date, list[datetime]] = {}
    for start in free:
        by_day.setdefault(start.date(), []).append(start)
    out: list[datetime] = []
    for times in by_day.values():
        room = settings.call_slots_offered - len(out)
        out += _spread(times, min(room, settings.call_slots_offered_per_day))
        if len(out) >= settings.call_slots_offered:
            break
    return out


def _spread(times: list[datetime], count: int) -> list[datetime]:
    if len(times) <= count:
        return times
    if count == 1:
        return times[:1]
    step = (len(times) - 1) / (count - 1)
    return [times[round(i * step)] for i in range(count)]


def offer(
    step: Step,
    state: CandidateState,
    desk: CallDesk | None,
    settings: Settings,
    unbooked: Unbooked | None = None,
) -> Step:
    """The booking step with the times free right now. With none, or no desk, it stays as it is
    and says a recruiter will arrange the call, and a flag tells the recruiter. Any other step
    comes back untouched."""
    if step.id != BOOKING or desk is None:
        return step
    slots = [slot_id(s) for s in pick_offer(desk.free(state.country), settings)]
    state.set_flag(NO_TIMES_FLAG, not slots)
    # Whatever we couldn't send after their photos came in, this is it.
    state.set_flag(UPLOADS_DONE_FAILED_FLAG, False)
    if not slots:
        return step
    facts = step.facts | {
        "call_times": slots,
        "variant": "again" if state.progress.call_slots_offered else "first",
    }
    kind = step.kind
    if kind != "outcome":
        kind = "reask" if unbooked else "ask"
    reason = "slot_taken" if unbooked == "slot_taken" else None
    return step.model_copy(
        update={"kind": kind, "options": slots, "facts": facts, "reask_reason": reason}
    )


def settle(
    state: CandidateState,
    before: CandidateState,
    inbound: Inbound,
    ex: Extraction,
    applied: Applied,
    desk: CallDesk | None,
    settings: Settings,
    *,
    returning: bool,
) -> Unbooked | None:
    """Book the call if this message picks a time, and say what went wrong if it tried to.
    ``applied.call`` is what it means for the call (agent/call_reply.py).

    A hello after a silence, a question, a voice note or news about another answer ("ya no tengo
    seguro") isn't a try, so none of them counts towards giving up and leaving the call to a
    recruiter. Nor is "none of those": it's clear, so a recruiter takes over at once. "unclear" is
    the one place that says we didn't understand."""
    reply = applied.call
    p = state.progress
    asked = step_answered(before, inbound)
    if desk is None or not list_is_open(before, asked) or p.opted_out:
        return None
    if state.country != before.country:  # the list they saw was in the other one's time
        if BOOKING in p.gave_up:
            p.call_slots_offered = []
        return None
    means = reply.means if reply else None
    late = asked != BOOKING  # they had turned the list down, and we'd moved on
    if late and means is None:
        return None
    if means == "none_fit":
        if not late:
            p.gave_up.append(BOOKING)
        state.add_flag(NONE_FIT_FLAG)
        _back_to_the_call(state)
        return None
    if late:  # they've changed their mind
        _reopen(state)
    if means in ("pick", "any_fits"):
        picked = reply.slot if reply else None
        wanted = [picked] if picked else [slot_id(t) for t in desk.free(state.country)]
        if any(_claim(slot, state, desk, settings) for slot in wanted):
            _back_to_the_call(state)
            return None
        return "slot_taken"
    asks = means == "question" or (means is None and any(q.strip() for q in ex.questions))
    if asks or inbound.media_count or not inbound.text.strip() or (means is None and returning):
        return None
    changed = OUTCOME_CHANGED_FLAG in state.flags and OUTCOME_CHANGED_FLAG not in before.flags
    if means is None and (applied.learned or changed or applied.other_country):
        return None
    if not late:
        failed_try(state, BOOKING, settings)
    no_usable_answer(applied, BOOKING, inbound.text)
    return "unclear"


def _claim(slot: str, state: CandidateState, desk: CallDesk, settings: Settings) -> bool:
    start = slot_start(slot, state.country, settings)
    if start is None or not desk.claim(state.country, start):
        return False
    state.progress.call_slot = slot
    return True


def _reopen(state: CandidateState) -> None:
    """The call is theirs to pick again, so a recruiter has nothing to arrange."""
    if BOOKING in state.progress.gave_up:
        state.progress.gave_up.remove(BOOKING)
    for flag in (NONE_FIT_FLAG, f"failed_twice:{BOOKING}"):
        state.set_flag(flag, False)


def _back_to_the_call(state: CandidateState) -> None:
    """The message was about the call, whatever we asked last, so the next one says what came of
    it before anything else."""
    state.last_step = BOOKING


def keep_call(
    state: CandidateState, reply: CallReply | None, desk: CallDesk | None, now: datetime
) -> bool:
    """They said they couldn't make the call and now they can. The booking never moved, so with
    the flag gone the reminder goes as planned. Too late once the call was due to start: a
    recruiter has someone to write to."""
    if reply is None or reply.means != "can_make_it" or state.progress.opted_out:
        return False
    booked = desk.booked() if desk else None
    if booked is None or booked.starts_at <= now:
        return False
    state.set_flag(CHANGE_FLAG, False)
    return True


def tell_call(
    step: Step,
    state: CandidateState,
    desk: CallDesk | None,
    now: datetime,
    *,
    change: bool,
    kept: bool = False,
) -> Step:
    """What the message says about the booked call. The time always comes from the booking itself,
    never worked out again from where they live now. It isn't repeated once the call has started, or
    when they've said they can't make it. ``change`` is them saying so in this message, and
    ``kept`` is them taking it back. After STOP nothing says a recruiter will write, since the same
    message says we won't."""
    facts = dict(step.facts)
    if kept:
        if step.id == "done":  # which would say the time again
            facts = {}
        facts |= {
            "call": state.progress.call_slot,
            "openings": ["booking.kept", *facts.get("openings", [])],
        }
    if "call" in facts and desk is not None and (call := desk.booked()) is not None:
        facts |= {"call": call.slot, "call_country": call.country}
        over = call.starts_at <= now or CHANGE_FLAG in state.flags
        if step.id == "done" and over and not kept:
            facts = {}
    if change and not state.progress.opted_out:
        facts["openings"] = ["booking.change", *facts.get("openings", [])]
    return step.model_copy(update={"facts": facts})
