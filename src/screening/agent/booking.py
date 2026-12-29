"""Booking the recruiter call in the chat (docs/decisions/journey-order-booking-and-reprompts.md).

    verified ─► offer: numbered list of free times ─► "2", "la segunda", or "jueves a las 10"
                  ▲                                            │ read by code, never the model
                  └── taken meanwhile, or not clear ◄──────────┤
                                                               └─► desk.claim ─► booked

A slot is written as its local time in the candidate's country, ``2027-01-14T1000``. Times are
never guessed: what doesn't point at exactly one offered slot gets the list again.

The desk is how this reaches the bookings without knowing about the database.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal, Protocol, cast
from zoneinfo import ZoneInfo

from screening.agent.extraction import Extraction
from screening.agent.machine import CHANGE_FLAG, Inbound, failed_try, step_answered
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.settings import Settings
from screening.text import fold
from screening.vocab import WEEKDAYS, Country

BOOKING = "booking"
_SLOT_ID = "%Y-%m-%dT%H%M"

Unbooked = Literal["slot_taken", "unclear"]

# Each leaves the recruiter something to do (agent/summary.py has the sentence).
NO_TIMES_FLAG = "no_free_call_time"
NONE_FIT_FLAG = "no_offered_time_fits"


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
    and says a recruiter will arrange the call, and a flag tells the recruiter. Any other step
    comes back untouched."""
    if step.id != BOOKING or desk is None:
        return step
    slots = [slot_id(s) for s in pick_offer(desk.free(state.country), settings)]
    state.set_flag(NO_TIMES_FLAG, not slots)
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

    A hello after a silence, a question or a voice note isn't a try, so none of them counts
    towards giving up and leaving the call to a recruiter. Nor is "none of those": it's clear, so a
    recruiter takes over at once. "unclear" is the one place that says we didn't understand."""
    p = state.progress
    offered = before.progress.call_slots_offered
    if (desk is None or not offered or p.opted_out or p.call_slot is not None
            or state.country != before.country  # the list they saw was in the other one's time
            or step_answered(before, inbound) != BOOKING):  # fmt: skip
        return None
    text = inbound.text
    asked = any(q.strip() for q in ex.questions)
    slot = None if asked and not asks_for(text) else read_slot(text, offered, today)
    start = slot_start(slot, state.country, settings) if slot else None
    if slot and start is not None:
        if desk.claim(state.country, start):
            p.call_slot = slot
            return None
        return "slot_taken"
    if asked or inbound.media_count or not text.strip() or (returning and _is_greeting(text)):
        return None
    if none_fit(text):
        p.gave_up.append(BOOKING)
        state.add_flag(NONE_FIT_FLAG)
        return None
    failed_try(state, BOOKING, settings)
    return "unclear"


def tell_call(
    step: Step, state: CandidateState, desk: CallDesk | None, now: datetime, *, change: bool
) -> Step:
    """What the message says about the booked call. The time always comes from the booking itself,
    never worked out again from where they live now. It isn't repeated once the call has started, or
    when they've said they can't make it. ``change`` is them saying so in this message."""
    facts = dict(step.facts)
    if "call" in facts and desk is not None and (call := desk.booked()) is not None:
        facts |= {"call": call.slot, "call_country": call.country}
        over = call.starts_at <= now or CHANGE_FLAG in state.flags
        if step.id == "done" and over:
            facts = {}
    if change:
        facts["openings"] = ["booking.change", *facts.get("openings", [])]
    return step.model_copy(update={"facts": facts})


# --- Reading a typed answer -----------------------------------------------------------------------

_NEGATED = re.compile(
    r"\b(?:no|ni|not|cannot|excepto|salvo|menos|except|neither|nor)\b|n['\u2019]t\b"
)
# Not a pick, though every word could stand around one.
_NOT_A_PICK = re.compile(r"\bone second\b|\bi work\b")
# "¿Puede ser el jueves a las 10?" picks a time. Any other question asks about one.
_REQUEST = re.compile(
    r"\b(?:puede ser|podria ser|puedo|podemos|podriamos|me (?:das|pones|reservas|apuntas)|"
    r"(?:can|could) (?:i|we)(?: (?:have|take|get|do|book))?)\b"
)
# An hour with anything that makes it a time and not a row: "a las 4", "10:30", "4 pm".
_TIME = re.compile(
    r"\b(?:(?P<at>a las?|las|at)\s+)?(?P<hour>\d{1,2})(?!\d)"
    r"(?:\s*[:.h]\s*(?P<minute>[0-5]\d)\b|\s*(?P<h>h(?:oras|rs)?)\b)?"
    r"(?:\s+y\s+(?P<part>media|cuarto)\b)?"
    r"(?:\s+(?P<sharp>en punto|o'?clock)\b)?"
    r"(?:\s+(?:(?:de|por|en) la|in the)\s+(?P<half>manana|tarde|noche|morning|afternoon|evening)\b"
    r"|\s*(?P<ampm>[ap])\.?\s?m\b\.?)?"
)
_MARKS_A_TIME = ("at", "minute", "h", "part", "sharp", "half", "ampm")
_PAST_THE_HOUR = {"media": 30, "cuarto": 15}
_ZONE = re.compile(r"\([^)]*\)")  # "(hora de Madrid)", copied from our own message
_NUMBER = re.compile(r"\b\d{1,2}\b")
_ORDINAL_DIGITS = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th|er[oa]?|[oa])\b")  # "2nd", "2ª"
_ORDINALS = {
    word: place
    for place, words in enumerate(
        ("primer primero primera first", "segundo segunda second", "tercer tercero tercera third",
         "cuarto cuarta fourth", "quinto quinta fifth", "sexto sexta sixth",
         "septimo septima seventh", "octavo octava eighth", "noveno novena ninth",
         "decimo decima tenth"), 1)
    for word in words.split()
}  # fmt: skip
# All that can stand around a row's number or a time. Any other word may change what it means:
# "dame 5 minutos", "tengo 2 preguntas", "después de las 4", "half past 2".
_AROUND_TEXT = """
    el la lo de numero num opcion hora horario turno fila por favor porfa porfavor ok okay vale si
    claro perfecto genial bien gracias hola pues entonces me mi te para queda quedo viene va vendria
    parece gusta quiero quisiera prefiero puedo podria solo elijo escojo cojo tomo reservo reserva
    reservame dame ponme pon mejor seria es disponible libre
    the number option time slot row one please pls yes yep sure perfect great good fine thanks thank
    you i d ll s it is that would be we like want prefer take choose pick book go let on
    do with for works work suits best only hi hello then so available free"""
_MONTHS_TEXT = """
    enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre
    january february march april may june july august september october november december"""
_DAY_NAMES = (
    ("lunes", "monday"),
    ("martes", "tuesday"),
    ("miercoles", "wednesday"),
    ("jueves", "thursday"),
    ("viernes", "friday"),
    ("sabado", "saturday"),
    ("domingo", "sunday"),
)
_CALENDAR = [*_MONTHS_TEXT.split(), *(name for names in _DAY_NAMES for name in names)]
_AROUND_A_PICK = frozenset(
    [*_AROUND_TEXT.split(), *_CALENDAR, *(name[:3] for name in _CALENDAR),
     "hoy", "today", "manana", "tomorrow"]
)  # fmt: skip
_WORD = re.compile(r"[a-z]+")
_TOMORROW = re.compile(r"(?<!la )(?<!de )\bmanana\b|\btomorrow\b")
_TODAY = re.compile(r"\bhoy\b|\btoday\b")
_HALF_DAY = 12  # "a las 5" is 17:00 when calls run from 10 to 18


def read_slot(text: str, offered: Sequence[str], today: date) -> str | None:
    """The offered slot a message points at: its number, "the second one", "jueves a las 10", or
    the row's own words. None unless exactly one fits, and every word in it could be part of
    picking one. Any "no" in it means None: "a las 10 no puedo" names the time they can't do. So
    does a question, unless it asks for the time itself."""
    said = _ORDINAL_DIGITS.sub(r"\1", _ZONE.sub(" ", fold(text)))
    if _NEGATED.search(said) or _NOT_A_PICK.search(said) or ("?" in said and not asks_for(text)):
        return None
    slots = [(slot, _naive(slot)) for slot in offered]
    times, rest = _times(_REQUEST.sub(" ", said))
    days = _days(rest, today)
    numbers = [int(n) for n in _NUMBER.findall(rest)]
    words = _WORD.findall(rest)
    if any(w not in _ORDINALS and w not in _AROUND_A_PICK for w in words):
        return None
    ordinals = [_ORDINALS[w] for w in words if w in _ORDINALS]
    if times or days is not None:
        fits = [
            slot
            for slot, (day, at) in slots
            if (not times or at in times)
            and (days is None or days(day))
            and (not numbers or day.day in numbers)
        ]
        return fits[0] if len(fits) == 1 and not ordinals else None
    rows = numbers + ordinals
    return offered[rows[0] - 1] if len(rows) == 1 and 1 <= rows[0] <= len(offered) else None


def asks_for(text: str) -> bool:
    """ "¿Puede ser la 3?" asks for a time, where "¿la 3 es hoy?" asks about one."""
    return _REQUEST.search(fold(text)) is not None


# "Ninguna me viene bien", "I can't do any of those". A clear answer: nothing we offered fits.
_NONE_FIT = re.compile(
    r"\bningun[oa]\b(?! (?:preferencia|duda|pregunta))|\bningun (?:horario|dia|hueco)\b|"
    r"\bnone\b|\bneither\b|"
    r"(?:n['\u2019]t|\bnot|\bcannot)\b.*\bany\b(?! (?:questions?|preference|idea))|"
    r"\bno (?:puedo|me (?:vienen?|van?|quedan?|sirven))\b(?: \w+){0,3} (?:es|est)[oa]s\b|"
    r"\b(?:those|these)\b.*(?:n['\u2019]t|\bnot)\b"
)


def none_fit(text: str) -> bool:
    return "?" not in text and _NONE_FIT.search(fold(text)) is not None


# All a greeting is made of. Someone back after an hour says hello before they answer.
_GREETING_WORDS = frozenset(
    """hola buenas buenos dias tardes noches que tal ya estoy aqui de vuelta sigo perdon perdona
    disculpa gracias hi hello hey good morning afternoon evening i m am back here again there sorry
    thanks""".split()  # noqa: SIM905
)


def _is_greeting(text: str) -> bool:
    words = _WORD.findall(fold(text))
    return bool(words) and all(word in _GREETING_WORDS for word in words)


def _naive(slot: str) -> tuple[date, time]:
    day, _, at = slot.partition("T")
    return date.fromisoformat(day), time(int(at[:2]), int(at[2:]))


def _times(said: str) -> tuple[set[time], str]:
    """The times of day in it and the text without them. Both halves of the clock, unless they say
    which: "a las 5" can be 17:00, "a las 10 de la noche" is never 10:00."""
    found: set[time] = set()

    def take(match: re.Match[str]) -> str:
        hour = int(match["hour"])
        if hour >= 24 or not any(match[mark] for mark in _MARKS_A_TIME):
            return match[0]  # a row or a date
        minute = int(match["minute"] or _PAST_THE_HOUR.get(match["part"] or "", 0))
        late = hour + _HALF_DAY if hour < _HALF_DAY else hour
        if match["ampm"] == "a" or (match["half"] == "noche" and hour == _HALF_DAY):
            hours = {hour % _HALF_DAY}
        elif match["half"] in ("manana", "morning"):
            hours = {hour}  # "las 12 de la mañana" is noon in Spain
        elif match["ampm"] or match["half"]:
            hours = {late}
        else:
            hours = {hour, late}
        found.update(time(h, minute) for h in hours)
        return " "

    return found, _TIME.sub(take, said)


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
