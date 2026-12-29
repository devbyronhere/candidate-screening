"""Booking the recruiter call in the chat (docs/decisions/journey-order-booking-and-reprompts.md).

    verified ─► offer: numbered list of free times ─► tap, number, or "jueves a las 10"
                  ▲                                            │ read by code, never the model
                  └── taken meanwhile, or not clear ◄──────────┤
                                                               └─► desk.claim ─► booked

A slot is written as its local time in the candidate's country, ``2027-01-14T1000``. No colon,
since a button id is "step:option". Times are never guessed: what doesn't point at exactly one
offered slot gets the list again.

The desk is how this reaches the bookings without knowing about the database.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from datetime import date, datetime, time, timedelta
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

from screening.agent.extraction import Extraction
from screening.agent.machine import Inbound, failed_try, step_answered
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import Settings
from screening.text import fold
from screening.vocab import WEEKDAYS, Country

BOOKING = "booking"
_SLOT_ID = "%Y-%m-%dT%H%M"

Unbooked = Literal["slot_taken", "unclear"]


class CallDesk(Protocol):
    """Which call times are free, and the one way to take one."""

    def free(self, country: Country) -> list[datetime]: ...

    def claim(self, country: Country, start: datetime) -> bool:
        """False when it's gone: someone else took it, or it's too soon now."""
        ...


# --- Slots ----------------------------------------------------------------------------------------


def slot_id(start: datetime) -> str:
    return start.strftime(_SLOT_ID)


def slot_start(slot: str, country: Country, settings: Settings) -> datetime | None:
    zone = ZoneInfo(settings.country_timezones[country])
    try:
        return datetime.strptime(slot, _SLOT_ID).replace(tzinfo=zone)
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
    and says a recruiter will arrange the call. Any other step comes back untouched."""
    if step.id != BOOKING or desk is None:
        return step
    slots = [slot_id(s) for s in pick_offer(desk.free(state.country), settings)]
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
    desk: CallDesk | None,
    settings: Settings,
    *,
    today: date,
    returning: bool,
) -> Unbooked | None:
    """Book the call if this message picks a time, and say what went wrong if it tried to.

    A greeting after a silence, a question or a voice note isn't a try, so none of them counts
    towards giving up and leaving the call to a recruiter."""
    p = state.progress
    offered = before.progress.call_slots_offered
    if (desk is None or not offered or p.opted_out or p.call_slot is not None
            or step_answered(before, inbound) != BOOKING):  # fmt: skip
        return None
    tapped = (inbound.button_id or "").rpartition(":")[2]
    slot = tapped if inbound.button_id else read_slot(inbound.text, offered, today)
    start = slot_start(slot, state.country, settings) if slot else None
    if slot and start is not None:
        if desk.claim(state.country, start):
            p.call_slot = slot
            return None
        return "slot_taken"
    if returning or inbound.media_count or not inbound.text.strip() or any(ex.questions):
        return None
    failed_try(state, BOOKING, settings)
    return "unclear"


# --- Reading a typed answer -----------------------------------------------------------------------

_NEGATED = re.compile(
    r"\b(?:no|ni|not|cannot|excepto|salvo|menos|except|neither|nor)\b|n['\u2019]t\b"
)
_CLOCK = re.compile(r"\b(\d{1,2})\s*(?:[:.h]\s*([0-5]\d)\b|h\b)")
_AT_HOUR = re.compile(
    r"\b(?:a las?|las?|at)\s+(\d{1,2})\s+"
    r"(?:y (media)|(?:(?:de|por) la (?:manana|tarde|noche)|en punto|o'?clock|am|pm)\b)|"
    r"\b(?:a las?|at)\s+(\d{1,2})\b|\b(\d{1,2})\s*(?:am|pm|o'?clock)\b"
)
_NUMBER = re.compile(r"\b\d{1,2}\b")
_FIRST = re.compile(r"\b(?:primer[oa]?|first)\b")
_DAY_NAMES = (
    ("lunes", "monday"),
    ("martes", "tuesday"),
    ("miercoles", "wednesday"),
    ("jueves", "thursday"),
    ("viernes", "friday"),
    ("sabado", "saturday"),
    ("domingo", "sunday"),
)
_WORD = re.compile(r"[a-z]+")
_TOMORROW = re.compile(r"(?<!la )(?<!de )\bmanana\b|\btomorrow\b")
_TODAY = re.compile(r"\bhoy\b|\btoday\b")
_HALF_DAY = 12  # "a las 5" is 17:00 when calls run from 10 to 18


def read_slot(text: str, offered: Sequence[str], today: date) -> str | None:
    """The offered slot a message points at: its number, "jueves a las 10", or the row's own
    words. None unless exactly one fits. Any "no" in it means None: "a las 10 no puedo" names the
    time they can't do."""
    said = fold(text)
    if _NEGATED.search(said):
        return None
    slots = [(slot, _naive(slot)) for slot in offered]
    times, rest = _times(said)
    days = _days(rest, today)
    numbers = [int(n) for n in _NUMBER.findall(rest)]
    if times or days is not None:
        fits = [
            slot
            for slot, (day, at) in slots
            if (not times or at in times)
            and (days is None or days(day))
            and (not numbers or day.day in numbers)
        ]
        return fits[0] if len(fits) == 1 else None
    if len(numbers) == 1 and 1 <= numbers[0] <= len(offered):
        return offered[numbers[0] - 1]
    if not numbers and _FIRST.search(rest):
        return offered[0]
    return None


def _naive(slot: str) -> tuple[date, time]:
    day, _, at = slot.partition("T")
    return date.fromisoformat(day), time(int(at[:2]), int(at[2:]))


def _times(said: str) -> tuple[set[time], str]:
    """The times of day in it, both halves of the clock, and the text without them."""
    found: set[time] = set()

    def keep(hour: str, minute: str | int) -> None:
        for h in (int(hour), int(hour) + _HALF_DAY):
            if h < 24:
                found.add(time(h, int(minute)))

    def clock(match: re.Match[str]) -> str:
        keep(match[1], match[2] or 0)
        return " "

    def at_hour(match: re.Match[str]) -> str:
        keep(match[1] or match[3] or match[4], 30 if match[2] else 0)
        return " "

    rest = _AT_HOUR.sub(at_hour, _CLOCK.sub(clock, said))
    return found, rest


class _Days:
    def __init__(self, weekdays: Collection[int], dates: Collection[date]) -> None:
        self._weekdays, self._dates = weekdays, dates

    def __call__(self, day: date) -> bool:
        return day.weekday() in self._weekdays or day in self._dates


def _days(said: str, today: date) -> _Days | None:
    words = _WORD.findall(said)
    weekdays = {
        i for i, names in enumerate(_DAY_NAMES) for word in words
        if any(word == name or (len(word) == 3 and name.startswith(word)) for name in names)
    }  # fmt: skip
    dates = set()
    if _TODAY.search(said):
        dates.add(today)
    if _TOMORROW.search(said):
        dates.add(today + timedelta(days=1))
    return _Days(weekdays, dates) if weekdays or dates else None
