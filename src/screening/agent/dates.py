"""Resolve the candidate's own words for a date against today. The model never does date maths.

    "ya", "now"                 today, nothing to confirm
    "1 de febrero", "5/3"       that day, day first as both countries write it
    "el lunes 25", "the 25th"   the next 25th, since they named the day
    "el lunes que viene"        worked out from today, marked relative so it gets confirmed
    "en marzo", "early March"   a guessed day from ``month_part_days``, marked relative too

``relative`` means code worked the day out, so the agent says the date back before using it
(docs/design.md section 3).
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from datetime import date, datetime, time

import dateparser
from dateparser.search import search_dates

from screening.settings import MonthPart, Settings
from screening.vocab import WEEKDAYS

_NOW_WORDS = frozenset(
    {
        "now", "right now", "right away", "straight away", "immediately", "today", "asap",
        "ya", "ya mismo", "ahora", "ahora mismo", "hoy", "hoy mismo", "inmediato", "de inmediato",
        "inmediatamente", "cuanto antes", "lo antes posible",
    }
)  # fmt: skip

_MONTH_NAMES: tuple[tuple[str, ...], ...] = (
    ("enero", "january", "jan"),
    ("febrero", "february", "feb"),
    ("marzo", "march", "mar"),
    ("abril", "april", "apr"),
    ("mayo", "may"),
    ("junio", "june", "jun"),
    ("julio", "july", "jul"),
    ("agosto", "august", "aug"),
    ("septiembre", "setiembre", "september", "sept", "sep"),
    ("octubre", "october", "oct"),
    ("noviembre", "november", "nov"),
    ("diciembre", "december", "dec"),
)
_MONTH_NUMBER = {name: n for n, names in enumerate(_MONTH_NAMES, 1) for name in names}
_MONTHS = "|".join(sorted(_MONTH_NUMBER, key=len, reverse=True))
_MONTH_ONLY = re.compile(rf"\b({_MONTHS})\b")

_DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th|º)?"
# "1 de febrero", "2 d marzo", "2nd of March", then "March 2" and "abril, el día 10".
_DAY_MONTH = (
    re.compile(rf"\b{_DAY}\s*(?:(?:de|d|of|del)\s+)?(?P<month>{_MONTHS})\b"),
    re.compile(rf"\b(?P<month>{_MONTHS})\b[\s,]*(?:(?:el|the|d[ií]a)\s+)*{_DAY}(?![\d/])\b"),
)
_YEAR = re.compile(r"\b(20\d{2})\b")

_WEEKDAY_NAMES: dict[str, int] = {
    name: number
    for number, names in enumerate(
        (
            ("lunes", "monday"), ("martes", "tuesday"), ("miércoles", "miercoles", "wednesday"),
            ("jueves", "thursday"), ("viernes", "friday"), ("sábado", "sabado", "saturday"),
            ("domingo", "sunday"),
        )
    )
    for name in names
}  # fmt: skip
assert len(set(_WEEKDAY_NAMES.values())) == len(WEEKDAYS)
_WEEKDAYS = "|".join(_WEEKDAY_NAMES)
# A day of the month with no month: "el 18", "el lunes 25", "Monday the 25th", "the 25th". Not a
# time or a length ("a las 18", "en 2 semanas").
_NOT_A_DAY = (
    r"(?!\s*(?:d[ií]as?|semanas?|mes(?:es)?|a[ñn]os?|days?|weeks?|months?|years?|h|hrs|am|pm)\b)"
    r"(?![:/.-]\d)"
)
_DAY_ONLY = re.compile(
    rf"\b(?:(?P<weekday>{_WEEKDAYS})[\s,]+(?:(?:el|the|d[ií]a)\s+)*|(?:el|the|d[ií]a)\s+)"
    rf"{_DAY}\b{_NOT_A_DAY}"
)

# Day first, as Spain and Mexico both write it: "5/3" is 5 March. "12/31" isn't a date here.
_NUMERIC = re.compile(
    r"\b(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})\b"
    r"|\b(?P<d>\d{1,2})[/.-](?P<m>\d{1,2})(?:[/.-](?P<y>\d{4}|\d{2}))?\b"
)
_WHOLE_MONTH = re.compile(r"\b(?:mes|month)\b")
_NEXT_MONTH = re.compile(r"\b(?:mes que viene|pr[oó]ximo mes|next month)\b")
_MONTH_PARTS: tuple[tuple[MonthPart, re.Pattern[str]], ...] = (
    ("start", re.compile(r"\b(?:principios?|inicios?|comienzos?|early|beginning|start)\b")),
    ("middle", re.compile(r"\b(?:mediados|mitad|mid|middle)\b")),
    ("end", re.compile(r"\b(?:finales|final|fines|fin|late|end)\b")),
)  # fmt: skip

_PERIOD = r"(semana|mes|a[ñn]o)"
_RELATIVE_FIXES = (
    # dateparser takes "pasado mañana" for tomorrow, and can't read "la semana que viene" or a
    # bare "próxima semana"; it does read "dentro de 1 semana".
    (re.compile(r"\bpasado\s+ma[ñn]ana\b"), "dentro de 2 días"),
    (re.compile(rf"\b(?:(?:el|la)\s+)?{_PERIOD}\s+(?:que|q)\s+viene\b"), r"dentro de 1 \1"),
    (re.compile(rf"\b(?:(?:el|la)\s+)?pr[oó]xim[oa]\s+{_PERIOD}\b"), r"dentro de 1 \1"),
    # It reads "el lunes que viene" poorly too.
    (re.compile(r"\bel\s+(\w+)\s+(?:que|q)\s+viene\b"), r"próximo \1"),
    (re.compile(r"\ben\s+(\w+)\s+(d[ií]as|semanas|meses)\b"), r"dentro de \1 \2"),
)
_NUMBER_WORDS = {
    "un": "1", "una": "1", "uno": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5",
    "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10",
}  # fmt: skip
_NUMBER_WORD_RE = re.compile(
    r"\b(" + "|".join(_NUMBER_WORDS) + r")\b(?=\s+(d[ií]as?|semanas?|meses?))"
)


@dataclass(frozen=True)
class ResolvedDate:
    value: date
    relative: bool


def resolve_date(text: str, today: date, settings: Settings) -> ResolvedDate | None:
    """Turn a date in Spanish or English into a real date, or None if it isn't one."""
    cleaned = text.strip().lower()
    if cleaned.strip(" .,!¡") in _NOW_WORDS:
        return ResolvedDate(today, relative=False)
    if not cleaned:
        return None
    if (match := _NUMERIC.search(cleaned)) is not None:
        year = match["year"] or match["y"]
        if year is not None and len(year) == 2:
            year = f"20{year}"
        return _named_day(
            int(match["day"] or match["d"]), int(match["month"] or match["m"]), year, today
        )
    for pattern in _DAY_MONTH:
        if (match := pattern.search(cleaned)) is not None:
            given = _YEAR.search(cleaned)
            month = _MONTH_NUMBER[match["month"]]
            return _named_day(int(match["day"]), month, given[1] if given else None, today)
    if (match := _DAY_ONLY.search(cleaned)) is not None:
        return _day_only(match, today)
    if (vague := _month_or_part(cleaned, today, settings)) is not None:
        return vague
    return _parsed(cleaned, today)


def _date_or_none(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _named_day(day: int, month: int, year: str | None, today: date) -> ResolvedDate | None:
    if year is not None:
        value = _date_or_none(int(year), month, day)
        return ResolvedDate(value, relative=False) if value else None
    # No year given: the next time that day comes round, today included. 29 February can be
    # up to eight years off.
    for number in range(today.year, today.year + 9):
        value = _date_or_none(number, month, day)
        if value is not None and value >= today:
            return ResolvedDate(value, relative=False)
    return None


def _day_only(match: re.Match[str], today: date) -> ResolvedDate | None:
    day = int(match["day"])
    year, month = today.year, today.month
    for _ in range(12):
        value = _date_or_none(year, month, day)
        if value is not None and value >= today:
            weekday = match["weekday"]
            # "El martes 25" when the 25th is a Monday: one of the two is wrong, so check.
            agrees = weekday is None or _WEEKDAY_NAMES[weekday] == value.weekday()
            return ResolvedDate(value, relative=not agrees)
        year, month = (year, month + 1) if month < 12 else (year + 1, 1)
    return None


def _month_or_part(text: str, today: date, settings: Settings) -> ResolvedDate | None:
    """A month with no day: "en marzo", "a finales de febrero", "end of the month"."""
    parts: list[MonthPart] = [name for name, pattern in _MONTH_PARTS if pattern.search(text)]
    day = settings.month_part_days[parts[0] if parts else "start"]
    if (match := _MONTH_ONLY.search(text)) is not None:
        month = _MONTH_NUMBER[match[1]]
        given = _YEAR.search(text)
        year = int(given[1]) if given else today.year + (month < today.month)
    elif parts and _WHOLE_MONTH.search(text):
        year, month = today.year, today.month
        if _NEXT_MONTH.search(text) or day < today.day:
            year, month = (year, month + 1) if month < 12 else (year + 1, 1)
    else:
        return None
    value = date(year, month, day)
    if (year, month) == (today.year, today.month):
        value = max(value, today)  # "en enero" said on 13 January can't mean the 1st
    return ResolvedDate(value, relative=True)


def _parsed(text: str, today: date) -> ResolvedDate | None:
    """Everything counted from today: "tomorrow", "el lunes que viene", "in two weeks"."""
    candidate = _NUMBER_WORD_RE.sub(lambda m: _NUMBER_WORDS[m.group(1)], text)
    for pattern, repl in _RELATIVE_FIXES:
        candidate = pattern.sub(repl, candidate)
    parser_settings = {
        "RELATIVE_BASE": datetime.combine(today, time(12)),
        "PREFER_DATES_FROM": "future",
        "RETURN_AS_TIMEZONE_AWARE": False,
    }
    with warnings.catch_warnings():
        # dateparser warns about a pytz deprecation inside the library on some versions.
        warnings.simplefilter("ignore")
        parsed = dateparser.parse(candidate, languages=["es", "en"], settings=parser_settings)  # type: ignore[arg-type]
        if parsed is None:
            found = search_dates(candidate, languages=["es", "en"], settings=parser_settings)  # type: ignore[arg-type]
            parsed = found[0][1] if found else None
    if parsed is None:
        return None
    return ResolvedDate(parsed.date(), relative=True)
