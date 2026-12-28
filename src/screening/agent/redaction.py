"""Takes ID numbers out of what a candidate types, before anything keeps or reads it
(docs/decisions/whatsapp-boundary.md).

``redact`` runs in two places: ``store.record_inbound``, which every inbound path goes through,
so a number is never written down; and ``run_turn``, on the message, the history and the
memory, so one stored before this rule existed never reaches the model either.

Two kinds of match:

- **By shape.** A number that can only be a document: a DNI or NIE with its letter, a CURP, an
  INE voter key, an RFC with its ending, a Spanish or Mexican passport.
- **By name.** A run of digits right after "DNI", "pasaporte", "licencia número" and so on. The
  shape alone could be a phone number, so the word has to be there.

Phone numbers, postcodes, dates and years are left alone. Known limit: eight bare digits with
no letter and no document word stay, since they could be anything.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

# What the transcript, the history and the model see instead of the number.
ID_REMOVED = "[ID number removed]"

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"  # the control letter is the number modulo 23
_LETTER = "[A-HJ-NP-TV-Z]"
_EIGHT_DIGITS = r"(?:\d{8}|\d{1,2}[. ]\d{3}[. ]\d{3})"
_MONTH_OR_PHONE = (
    r"(?!(?:ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic|jan|apr|aug|dec|tel|cel|mov|tlf)\d)"
)


def _pattern(text: str) -> re.Pattern[str]:
    return re.compile(text, re.IGNORECASE)


_SHAPES = (
    _pattern(rf"\b{_EIGHT_DIGITS}-?{_LETTER}\b"),  # DNI
    _pattern(rf"\b[XYZ][ -]?(?:\d{{7}}|\d[. ]?\d{{3}}[. ]\d{{3}})[ -]?{_LETTER}\b"),  # NIE
    _pattern(r"\b[A-Z]{4}[ -]?\d{6}[ -]?[HMX][ -]?[A-Z]{5}[ -]?[A-Z\d]\d\b"),  # CURP
    _pattern(r"\b[A-Z]{6}[ -]?\d{8}[ -]?[HM][ -]?\d{3}\b"),  # INE voter key
    _pattern(r"\b[A-ZÑ&]{4}\d{6}(?=[A-Z\d]{0,2}\d)[A-Z\d]{3}\b"),  # RFC of a person
    _pattern(rf"\b{_MONTH_OR_PHONE}[A-Z]{{3}}\d{{6}}\b"),  # Spanish passport
    _pattern(r"\b[A-Z]\d{8}\b"),  # Mexican passport
)
# A DNI with a space before its letter: "12345678 Z". The letter could be the next word ("a",
# "y", "e"), so it only counts when it's the right control letter for the number.
_SPACED_DNI = _pattern(rf"\b({_EIGHT_DIGITS}) ({_LETTER})\b")

_DOCUMENT = (
    r"(?:dni|nie|nif|tie|curp|rfc|ine|ife|nss|naf|pasaporte|passport|c[eé]dula|id(?: card)?|"
    r"identity card|identificaci[oó]n|(?:carnet|documento) de identidad|clave de elector|"
    r"seguridad social|social security)"
)
_LICENCE = (
    r"(?:(?:carn[eé]t|licencia|permiso)(?: de (?:conducir|conducci[oó]n|manejo|manejar))?|"
    r"(?:driving |driver'?s )?licen[cs]e)"
)
_NUMBER_WORD = r"(?:n[uú]meros?|n[uú]m\.?|number|no\.|n[º°]\.?|folio|#)"
_LINK = rf"(?:\s*(?:\b(?:es|is|son|el|la|de|del|mi|my|the|con|with)\b|{_NUMBER_WORD}|[:=,-]))"
# Six or more characters with at least five digits: longer than a postcode or a year.
_CODE = r"(?=[A-Z]*\d)(?=(?:[A-Z]*\d){5})[A-Z\d]{6,18}\b"
# The same digits written in groups. A date in groups is not a match.
_GROUPED = (
    r"(?!\d{1,2}[-. ]\d{1,2}[-. ](?:\d{4}\b|\d{2}\b(?![-. ]?\d)))"
    r"[A-Z]?\d(?:[ .-]?\d){6,9}(?!\d)(?:[ -]?[A-Z]\b)?"
)

_NAMED = (
    _pattern(rf"(\b{_DOCUMENT}\b{_LINK}{{0,6}}\s*)(?:{_CODE}|{_GROUPED})"),
    _pattern(rf"(\b{_LICENCE}\b{_LINK}{{0,4}}\s*{_NUMBER_WORD}{_LINK}{{0,3}}\s*)(?:{_CODE})"),
    _pattern(rf"(\b{_LICENCE}\s*(?::|\bes\b|\bis\b)\s*)(?:{_CODE})"),
)
_NAMED_AFTER = _pattern(
    rf"\b(?:{_CODE}|{_GROUPED})(\s*,?\s*(?:es|is)\s+(?:el|mi|my|the)\s+"
    rf"(?:{_NUMBER_WORD}\s+(?:de|of)\s+(?:mi\s+|my\s+)?)?{_DOCUMENT}\b)"
)


def redact(text: str) -> str:
    """``text`` with every ID number swapped for ``ID_REMOVED``. Running it twice changes
    nothing more."""
    for shape in _SHAPES:
        text = shape.sub(ID_REMOVED, text)
    text = _SPACED_DNI.sub(_spaced_dni, text)
    for named in _NAMED:
        text = named.sub(rf"\1{ID_REMOVED}", text)
    return _NAMED_AFTER.sub(rf"{ID_REMOVED}\1", text)


def has_id_number(text: str) -> bool:
    return redact(text) != text


def was_redacted(text: str) -> bool:
    """Whether an ID number was taken out of this message."""
    return ID_REMOVED in text


def redact_all(value: Any) -> Any:
    """``redact`` on every string inside plain JSON data, such as a dumped memory."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [redact_all(v) for v in value]
    if isinstance(value, dict):
        return {k: redact_all(v) for k, v in value.items()}
    return value


def _spaced_dni(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(1))
    if _DNI_LETTERS[int(digits) % 23] != match.group(2).upper():
        return match.group(0)
    if match.group(2).lower() in "aey" and _is_date(digits):
        return match.group(0)
    return ID_REMOVED


def _is_date(digits: str) -> bool:
    """Whether eight digits read as day, month and year, as in "15012027 y"."""
    try:
        date(int(digits[4:]), int(digits[2:4]), int(digits[:2]))
    except ValueError:
        return False
    return digits[4:6] in ("19", "20")
