"""Resolve the candidate's own words for a date against today. The model never does date maths.

"El lunes que viene" becomes a real date and gets confirmed out loud. A month on its own
("en marzo") becomes the first of that month, the earliest it could mean, so a ready-by date is
never later than the candidate meant (Assumption, logged in docs/open-questions.md).
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from datetime import date, datetime, time

import dateparser
from dateparser.search import search_dates

_NOW_WORDS = {"now", "today", "ya", "hoy", "ya mismo", "inmediato", "inmediatamente", "asap"}
_MONTHS = (
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|"
    "diciembre|january|february|march|april|may|june|july|august|september|october|november|"
    "december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec"
)
_EXPLICIT_DAY = re.compile(
    rf"\b\d{{1,2}}\s*(de\s+)?({_MONTHS})\b|\b({_MONTHS})\s+\d{{1,2}}\b|\b\d{{1,2}}[/.-]\d{{1,2}}",
    re.IGNORECASE,
)
_MONTH_ONLY = re.compile(rf"\b({_MONTHS})\b", re.IGNORECASE)
_RELATIVE_FIXES = (
    # dateparser reads "el lunes que viene" poorly; rewrite the common forms first.
    (re.compile(r"\bel\s+(\w+)\s+que\s+viene\b", re.IGNORECASE), r"próximo \1"),
    (re.compile(r"\ben\s+(\w+)\s+(d[ií]as|semanas|meses)\b", re.IGNORECASE), r"dentro de \1 \2"),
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


def resolve_date(text: str, today: date) -> ResolvedDate | None:
    """Turn a date in Spanish or English into a real date, or None if it isn't one."""
    cleaned = text.strip().lower()
    if not cleaned:
        return None
    if cleaned in _NOW_WORDS:
        return ResolvedDate(today, relative=True)
    explicit = bool(_EXPLICIT_DAY.search(cleaned))
    candidate = _NUMBER_WORD_RE.sub(lambda m: _NUMBER_WORDS[m.group(1)], cleaned)
    for pattern, repl in _RELATIVE_FIXES:
        candidate = pattern.sub(repl, candidate)
    settings = {
        "RELATIVE_BASE": datetime.combine(today, time(12)),
        "PREFER_DATES_FROM": "future",
        "PREFER_DAY_OF_MONTH": "first",
        "RETURN_AS_TIMEZONE_AWARE": False,
    }
    with warnings.catch_warnings():
        # dateparser warns about a pytz deprecation inside the library on some versions.
        warnings.simplefilter("ignore")
        parsed = dateparser.parse(candidate, languages=["es", "en"], settings=settings)  # type: ignore[arg-type]
        if parsed is None:
            found = search_dates(candidate, languages=["es", "en"], settings=settings)  # type: ignore[arg-type]
            parsed = found[0][1] if found else None
    if parsed is None:
        return None
    value = parsed.date()
    if not explicit and _MONTH_ONLY.search(cleaned):
        value = value.replace(day=1)
        if value < today.replace(day=1):
            value = value.replace(year=value.year + 1)
    return ResolvedDate(value, relative=not explicit)
