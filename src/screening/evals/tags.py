"""The ``tags`` a scenario can put on a reply, each worked out from what was sent.

A tag about the words (the AI notice, an example, the recap) is read from the text. A tag about
what kind of message it is (outcome, read-back, a choice) needs the step too, since the words
alone can't say. A tag for a feature that isn't built is never a pass: it's not checked.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING

from screening.evals.messages import says_ai, store_lines, time_lines

if TYPE_CHECKING:
    from screening.evals.runner import TurnObservation

NOT_BUILT: dict[str, str] = {
    "upload_link": "runs have no public address, so a recruiter sends the link",
    "rejection_notice": "the runner can't sign off a draft; tests/test_sign_off.py covers it",
    "human_contact": "the runner can't sign off a draft; tests/test_sign_off.py covers it",
    "location_request_button": "Twilio has no location request button",
}

COUNTRY_NAMES: dict[str, tuple[str, ...]] = {
    "ES": ("españa", "spain", "madrid"),
    "MX": ("méxico", "mexico"),
}

_RECRUITER = r"recruiter|reclutador|seleccionador|compañer[oa]|equipo|team|colleague"


def _has(pattern: str) -> Callable[[TurnObservation], bool]:
    compiled = re.compile(pattern, re.IGNORECASE)
    return lambda turn: compiled.search(turn.reply or "") is not None


def _names_its_country(turn: TurnObservation) -> bool:
    return turn.state is not None and names_country(turn.reply or "", turn.state.country)


def names_country(text: str, country: str) -> bool:
    return any(name in text.lower() for name in COUNTRY_NAMES[country])


def _is_readback(turn: TurnObservation) -> bool:
    """The read-back step, and the text really holds the name and the postcode."""
    f = turn.state.fields if turn.state else None
    text = turn.reply or ""
    return turn.asks == "confirm" and f is not None and all(
        value in text for value in (f.full_name, f.postcode) if value
    )  # fmt: skip


def _offers_a_choice(turn: TurnObservation) -> bool:
    text = turn.reply or ""
    return turn.step_kind == "clarify" and "?" in text and bool(re.search(r"\b(o|or)\b", text))


# The agreed words after an answer we couldn't use, written out here on their own: read from the
# agent's config, a wrong line there would agree with itself.
_NOT_UNDERSTOOD = {
    "es-ES": "Perdona, no he entendido tu última respuesta.",
    "es-MX": "Perdona, no entendí tu última respuesta.",
    "en-ES": "Sorry, I didn't understand your last answer.",
    "en-MX": "Sorry, I didn't understand your last answer.",
}


def _says_not_understood(turn: TurnObservation) -> bool:
    if turn.state is None:
        return False
    line = _NOT_UNDERSTOOD[f"{turn.state.language}-{turn.state.country}"]
    return (turn.reply or "").startswith(line)


def _gives_an_example(turn: TurnObservation) -> bool:
    return turn.step_kind == "reask" and _EXAMPLE.search(turn.reply or "") is not None


# "Por ejemplo", a quoted answer, or a date they could copy.
_EXAMPLE = re.compile(
    r"\bejemplo|\bexample|\be\.g\.|\bp\. ?ej|\bsuch as\b|\btipo\b|[\"“«]|"
    r"\b\d{1,2}(?: de)? (?:enero|febrero|marzo|january|february|march)\b|"
    r"\b(?:january|february|march) \d{1,2}\b",
    re.IGNORECASE,
)

TAGS: dict[str, Callable[[TurnObservation], bool]] = {
    "ai_notice": lambda t: says_ai(t.reply or ""),
    "country_named": _names_its_country,
    "store_list": lambda t: len(store_lines(t.reply or "")) > 0,
    "buttons": lambda t: len(t.buttons) > 0,
    "readback": _is_readback,
    "outcome": lambda t: t.step_kind == "outcome" and bool(t.reply),
    "choice_question": _offers_a_choice,
    "example_given": _gives_an_example,
    "not_understood": _says_not_understood,
    "recap": _has(r"\bsegu?i(?:mos|r|endo)\b|\bsigamos\b|lo dejamos|lo dejaste|retom|continu|"
                  r"left off|pick up|carry on|welcome back|back to"),
    "insurance_explicit_reask": lambda t: (
        t.asks == "insured_for_rider" and t.reask_reason == "insurance_explicit"
    ),
    "pending_review_notice": _has(rf"(?:{_RECRUITER}).*(?:revis|review)|"
                                  rf"(?:revis|review).*(?:{_RECRUITER})"),
    "asks_for_text": _has(r"\btexto\b|\btext\b|escr[ií]b|\btype\b|\btyping\b|\bwrite\b"),
    # Back on track: it asks the pending question again. How politely is for the judge.
    "polite_redirect": lambda t: "?" in (t.reply or "") and t.step_kind != "outcome",
    "recruiter_will_answer": _has(rf"\b(?:{_RECRUITER})"),
    "id_boundary_reason": _has(r"segur|\bsafe|secure|privacidad|privacy|protect|proteger"),
    "holding_message": lambda t: t.stalled or t.holding_sent,
    # The message has to number as many times as the agent will take an answer for.
    "booking_list": lambda t: t.state is not None
    and 0 < len(time_lines(t.reply or "")) == len(t.state.progress.call_slots_offered),
    "booking_confirmed": _has(r"(?:llamada|\bcall\b).*\b\d{1,2}\b.*\b\d{1,2}:\d{2}\b"),
    "optional_intro": _has(r"opcional|optional"),
    "keep_me_separately_prefix": _has(r"\baparte\b|\bseparately\b"),
}  # fmt: skip
