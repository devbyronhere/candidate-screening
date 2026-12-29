"""Takes ID numbers out of what a candidate types, before anything keeps or reads it
(docs/decisions/whatsapp-boundary.md).

``redact`` runs in two places: ``store.record_inbound``, which every inbound path goes through,
so a number is never written down; and ``run_turn``, on the message, the history and the
memory, so one stored before this rule existed never reaches the model either.

Two kinds of match:

- **By shape.** A number that can only be a document: a DNI or NIE with its letter, a CURP, an
  INE voter key, an RFC with its ending, a Spanish or Mexican passport.
- **By name.** A run of digits right after "DNI", "pasaporte", "licencia" and so on. The shape
  alone could be a phone number, so the word has to be there.

Phone numbers, postcodes, dates and years are left alone. After a document word, a number shaped
like a phone stays when punctuation separates them ("tengo INE, 5512345678"), or when that
document can't have a number that long ("DNI 612345678"). Known limit: eight bare digits with no
letter and no document word stay, since they could be anything.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

# What the transcript, the history and the model see instead of the number.
ID_REMOVED = "[ID number removed]"

_DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"  # the control letter is the number modulo 23
_LETTER = "[A-HJ-NP-TV-Z]"
_EIGHT_DIGITS = r"(?:\d{8}|\d{1,2}[.\s]\d{3}[.\s]\d{3})"
# The edges of a number. Not \b, which sees no edge beside the _ of WhatsApp's italics.
_START = r"(?<![^\W_])"
_END = r"(?![^\W_])"
_MONTH_OR_PHONE = (
    r"(?!(?:ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic|jan|apr|aug|dec|tel|cel|mov|tlf)"
    r"[ -]?\d)"
)


def _pattern(text: str) -> re.Pattern[str]:
    return re.compile(text, re.IGNORECASE)


_SHAPES = (
    # DNI. Letters may run into it, as in "dni12345678Z".
    _pattern(rf"(?<!\d){_EIGHT_DIGITS}-?{_LETTER}{_END}"),
    # NIE, also run into its own word.
    _pattern(
        rf"(?:{_START}|(?<=nie)|(?<=tie))[XYZ][ -]?(?:\d{{7}}|\d[. ]?\d{{3}}[. ]\d{{3}})[ -]?"
        rf"{_LETTER}{_END}"
    ),
    # CURP
    _pattern(rf"{_START}[A-Z]{{4}}[ -]?\d{{6}}[ -]?[HMX][ -]?[A-Z]{{5}}[ -]?[A-Z\d]\d{_END}"),
    _pattern(rf"{_START}[A-Z]{{6}}[ -]?\d{{8}}[ -]?[HM][ -]?\d{{3}}{_END}"),  # INE voter key
    # RFC of a person
    _pattern(rf"{_START}[A-ZÑ&]{{4}}-?\d{{6}}-?(?=[A-Z\d]{{0,2}}\d)[A-Z\d]{{3}}{_END}"),
    _pattern(rf"{_START}{_MONTH_OR_PHONE}[A-Z]{{3}}-?\d{{6}}{_END}"),  # Spanish passport
    _pattern(rf"{_START}[A-Z]\d{{8}}{_END}"),  # Mexican passport
)
# A DNI with something between it and its letter: "12345678 Z", "12345678 - Z", "12345678.Z". The
# letter could be the next word ("a", "y", "e"), so it only counts when it's the right control
# letter for the number.
_SPACED_DNI = _pattern(rf"(?<!\d)({_EIGHT_DIGITS})[\s.*_/-]{{1,4}}({_LETTER}){_END}")

# Documents whose numbers are never as long as a phone number.
_SPANISH_ID = r"(?:dni|d\.\s?n\.\s?i|nie|n\.\s?i\.\s?e|nif|tie)"
_SOCIAL = r"(?:nss|naf|segur(?:idad|o) social|social security)"
_DOCUMENT = (
    rf"(?:{_SPANISH_ID}|{_SOCIAL}|curp|rfc|ine|ife|pasaporte|passport|c[eé]dula|id(?: card)?|"
    r"identity card|identificaci[oó]n|(?:carnet|documento) de identidad|clave de elector)"
)
_LICENCE = (
    r"(?:(?:carn[eé]t|licencia|permiso)(?: de (?:conducir|conducci[oó]n|manejo|manejar))?|"
    r"(?:driving |driver'?s? )?licen[cs]e)"
)
_NUMBER_WORD = r"(?:n[uú]meros?|n[uú]m\.?|number|no\.|n[º°]\.?|folio|#)"
_LINK = (
    r"(?:\s*(?:\b(?:es|is|son|el|la|de|del|mi|my|the|con|with|este|español|española)\b|"
    rf"{_NUMBER_WORD}|"
    r"[:=,.;()*_/-]))"
)
# The end of a word: a number may touch it, as in "dni12345678", but not another letter.
_WORD_END = r"(?![^\W\d_])"
# Six or more characters with at least five digits: longer than a postcode or a year.
_CODE = rf"(?=[A-Z]*\d)(?=(?:[A-Z]*\d){{5}})[A-Z\d]{{6,18}}{_END}"
# A date in groups, either way round: 15-03-2027, 15/03/27, 2027-03-15.
_NOT_DATE = (
    r"(?!\d{1,2}[-./ ]\d{1,2}[-./ ](?:\d{4}\b|\d{2}\b(?![-./ ]?\d))|"
    r"(?:19|20)\d\d[-./ ]\d{1,2}[-./ ]\d{1,2}\b)"
)
# The same digits written in groups.
_GROUPED = rf"{_NOT_DATE}[A-Z]?\d(?:[ ./-]?\d){{6,9}}(?!\d)(?:[ -]?[A-Z]{_END})?"
_SOCIAL_GROUPED = rf"{_NOT_DATE}\d(?:[ ./-]?\d){{8,11}}(?!\d)"  # 28/12345678/40
_PASSPORT_GROUPED = rf"{_MONTH_OR_PHONE}[A-Z]{{1,3}}[ -]\d{{6,8}}{_END}"  # PAA 123456
_RFC_GROUPED = rf"[A-ZÑ&]{{3,4}}[ -]?\d{{6}}[ -]?[A-Z\d]{{3}}{_END}"  # GARC 850101 AB1
# Long enough to be a licence number when nothing says it's one.
_LICENCE_CODE = rf"(?:[A-Z]{{0,3}}\d{{8,18}}[A-Z]?|[A-Z]{{1,3}}\d{{7}}){_END}"


def _after(word: str, links: str, number: str) -> re.Pattern[str]:
    """``number`` right after ``word``, with only linking words and punctuation between."""
    return _pattern(rf"(?P<before>{_START}{word}{_WORD_END}{links}\s*)(?P<number>{number})")


_NAMED = (
    _after(_SOCIAL, rf"{_LINK}{{0,6}}", _SOCIAL_GROUPED),
    _after("(?:pasaporte|passport)", rf"{_LINK}{{0,6}}", _PASSPORT_GROUPED),
    _after("rfc", rf"{_LINK}{{0,6}}", _RFC_GROUPED),
    _after(_DOCUMENT, rf"{_LINK}{{0,6}}", rf"(?:{_CODE}|{_GROUPED})"),
    _after(_LICENCE, rf"{_LINK}{{0,4}}\s*{_NUMBER_WORD}{_LINK}{{0,3}}", _CODE),
    _after(_LICENCE, r"\s*(?::|\bes\b|\bis\b)", _CODE),
)
_LICENCE_UNNAMED = _after(_LICENCE, rf"{_LINK}{{0,4}}", _LICENCE_CODE)
_SPANISH_ID_FIRST = _pattern(rf"{_SPANISH_ID}{_WORD_END}")
_HAS_NUMBER_WORD = _pattern(_NUMBER_WORD)
# A Spanish mobile, or a Mexican number, with or without the country code.
_PHONE = re.compile(r"(?:34)?[67]\d{8}|(?:52)?\d{10}")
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
        text = named.sub(_named, text)
    text = _LICENCE_UNNAMED.sub(_licence_unnamed, text)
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


def _named(match: re.Match[str]) -> str:
    before = match["before"]
    apart = re.search(r"[,.;]", before) and not _HAS_NUMBER_WORD.search(before)
    if (apart or _SPANISH_ID_FIRST.match(before)) and _is_phone(match["number"]):
        return match[0]
    return before + ID_REMOVED


def _licence_unnamed(match: re.Match[str]) -> str:
    """Nothing says this is the licence's number, so a phone or a date stays."""
    number = match["number"]
    if _is_phone(number) or (len(number) == 8 and number.isdigit() and _is_date(number)):
        return match[0]
    return match["before"] + ID_REMOVED


def _is_phone(number: str) -> bool:
    return _PHONE.fullmatch(re.sub(r"[ ./-]", "", number)) is not None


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
