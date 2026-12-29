"""The optional questions after the call is booked: asked once, skipped freely, read by code
(docs/decisions/journey-order-booking-and-reprompts.md)."""

from __future__ import annotations

import re

from screening.agent.extraction import Extraction
from screening.agent.state import CandidateState, HoursRange
from screening.agent.steps import OPTIONAL_STEPS
from screening.text import fold

# Answers a question about the call or the optional questions can be misheard as: "el jueves a las
# 10" isn't a new start date, and "de 12 a 20" isn't an availability. Anything else someone says
# here, such as losing their licence, still counts.
_SOUNDS_ALIKE = {
    "start_date_text": None,
    "shift_grid": None,
    "preferred_schedule": None,
    "availability": None,
    "availability_options": None,
    "confirmation": None,
    "keep_me": None,
}

_YES = re.compile(r"^(?:si+|yes|yep|yeah|claro|correcto|of course)\b")
_NO = re.compile(r"^no+\b(?! (?:se|lo se|quiero|importa|idea|puedo|podre|want|sure)\b)")
_HOURS = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d)?(?!\d|[.,]\d)")  # "20", "20h", "17,5"
_CLOCK = re.compile(r"\ba las? \d|\bat \d|\d:\d\d")  # a time of day, not a number of hours
_PER_DAY = re.compile(r"\bdias?\b|\bdiari|\bdaily\b|\bdays?\b|\bturnos?\b|\bshifts?\b")
_NO_LIMIT = re.compile(
    r"\b(?:maxim[oa]s?|las que (?:pueda|haya|sean)|cuantas mas|as many|as much|maximum)\b"
)
_AT_LEAST = re.compile(r"\b(?:minimo|al menos|mas de|at least|more than|over|minimum)\b")
_WEEK_HOURS = 168  # A sanity bound on input, not a tunable choice.


def without_lookalikes(ex: Extraction) -> Extraction:
    return ex.model_copy(update=_SOUNDS_ALIKE)


def only_side_notes(ex: Extraction) -> Extraction:
    """What's left of a message whose answer code has read: questions, notes and what to call
    them. "Está a mi nombre" must not become an own vehicle, or a name."""
    kept = ("language", "opt_out", "preferred_name", "contact_time", "notes", "questions",
            "memory_ops", "evidence")  # fmt: skip
    return ex.model_copy(update={n: None for n in Extraction.model_fields if n not in kept})


def read_optional(
    state: CandidateState, asked: str, text: str, tapped: str | None, ex: Extraction
) -> bool:
    """Store the answer to an optional question. False when there's none in the message."""
    if asked == "optional.vehicle_in_own_name":
        answer = tapped or read_yes_no(text) or ex.confirmation
        if answer not in ("yes", "no"):
            return False
        state.fields.vehicle_in_own_name = answer == "yes"
        return True
    hours = read_hours(text)
    if hours is None:
        return False
    state.fields.hours_per_week = hours
    return True


def optional_answered(state: CandidateState, asked: str) -> None:
    """Once is enough, whatever they said: an optional question is never asked twice."""
    if asked in OPTIONAL_STEPS and asked not in state.progress.optional_done:
        state.progress.optional_done.append(asked)


def read_yes_no(text: str) -> str | None:
    said = fold(text).lstrip("¡!¿., ")
    if _YES.search(said):
        return "yes"
    return "no" if _NO.search(said) else None


# Which call someone means, after they booked one: "a esa hora", "el jueves", "a las 12". Not "los
# lunes" or "de lunes a viernes", which are about the job.
_WHICH = (
    r"(?:es[ae] (?:hora|dia|momento)|la (?:llamada|cita)|a las? \d|\d:\d\d|"
    r"(?:el|este) (?:lunes|martes|miercoles|jueves|viernes)|that (?:time|day)|the call|at \d|"
    r"(?:mon|tues|wednes|thurs|fri)day\b)"
)
_CANT = (
    r"(?:no (?:puedo|podre|voy a poder|me (?:va|viene|queda))|"
    r"ca(?:n['\u2019]?t|nnot|n not)|won['\u2019]?t be able|not able|unable)\b"
)
_ANOTHER_TIME = re.compile(
    rf"\b{_CANT}.*\b{_WHICH}|\b(?:mejor|better|instead)\b.*\b{_WHICH}|"
    rf"\b{_WHICH}.*\b(?:mejor|better|instead)\b|"
    r"\b(?:cambi|mov|aplaz|retras|adelant|pospon|cancel|anul|chang|mov|reschedul|postpon)\w*"
    r"(?: \w+){0,3} (?:hora|llamada|cita|dia|time|call|day)\b|\breschedul|"
    r"\b(?:otr[oa] (?:hora|dia|momento)|(?:an)?other (?:time|day)|different (?:time|day))\b|"
    r"\bal final no (?:puedo|podre|voy a poder)\b|\bme (?:ha )?surgi(?:o|do)\b|"
    r"\bcan['\u2019]?t make it\b|\bsomething(?:['\u2019]s| has)? c[ao]me up\b"
)
_ABOUT_WORK = re.compile(r"\btrabaj|\bto work\b")


def wants_another_time(text: str) -> bool:
    """Whether someone with a call booked says they can't make it, or asks to move it."""
    said = fold(text)
    return _ANOTHER_TIME.search(said) is not None and _ABOUT_WORK.search(said) is None


def read_hours(text: str) -> HoursRange | None:
    """Hours a week: "20" is 20 to 20, "de 12 a 20" is a range, "todas las que pueda" has no
    maximum. Hours a day or per shift aren't hours a week, so they stay in the transcript."""
    said = fold(text)
    found = sorted(float(n.replace(",", ".")) for n in _HOURS.findall(said))
    if _PER_DAY.search(said) or _CLOCK.search(said):
        return None
    if len(found) > 2 or any(not 0 < n <= _WEEK_HOURS for n in found):
        return None
    if _NO_LIMIT.search(said) and not found:
        return HoursRange()
    if not found:
        return None
    open_ended = len(found) == 1 and _AT_LEAST.search(said)
    return HoursRange(min=found[0], max=None if open_ended else found[-1])
