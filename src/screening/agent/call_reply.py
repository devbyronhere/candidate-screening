"""What a message means for the recruiter call
(docs/decisions/journey-order-booking-and-reprompts.md).

    whole message is "3", "la 3" or a row copied back ──────────────► that row
    anything else ─► Claude says what they mean, and which row ─► the words agree? ─► that row
                                                                        └─ no ─► unclear

Claude reads, code decides. A pick only counts when the row exists and every date, day, time and
number in the message fits that row and no other. Anything else is unclear, so the list goes
again: asking twice is cheap, and a call at the wrong time isn't.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from screening.agent.common_answers import CommonAnswers
from screening.agent.extraction import CallAnswer, CallMeaning, Extraction
from screening.agent.optional import read_hours
from screening.agent.state import CandidateState
from screening.agent.wording import Wording, format_date, format_slot
from screening.settings import Settings
from screening.text import fold
from screening.vocab import WEEKDAYS, Language, Status

BOOKING = "booking"
_LANGUAGES: tuple[Language, ...] = ("es", "en")  # they may have switched since the list went
SLOT_ID = "%Y-%m-%dT%H%M"


@dataclass(frozen=True)
class CallReply:
    """``slot`` is set for a pick only."""

    means: CallMeaning
    slot: str | None = None


def list_is_open(state: CandidateState, asked: str | None) -> bool:
    """Whether this message can pick a time: it answers the list, or they turned the list down
    earlier and may have changed their mind. A recruiter may have turned them down since the list
    went, and then a "2" books nothing."""
    p = state.progress
    return (
        not _turned_down(state)
        and bool(p.call_slots_offered)
        and p.call_slot is None
        and not p.opted_out
        and (asked == BOOKING or BOOKING in p.gave_up)
    )


def _turned_down(state: CandidateState) -> bool:
    return state.status in (Status.NOT_NOW, Status.NOT_ELIGIBLE)


def call_context(state: CandidateState, asked: str | None) -> dict[str, Any] | None:
    """What Claude needs to read a message about the call: the list they saw, or the call they
    have. None for everyone else, whose messages can't be about one."""
    p = state.progress
    if p.call_slot is not None:
        context: dict[str, Any] = {"booked_call": _in_words(p.call_slot, state)}
        return context | ({"said_they_cant_make_it": True} if CHANGE_FLAG in state.flags else {})
    if not list_is_open(state, asked):
        return None
    rows = [f"{n}, {_in_words(slot, state)}" for n, slot in enumerate(p.call_slots_offered, 1)]
    return {"call_times": rows, "turned_down_before": asked != BOOKING}


def _in_words(slot: str, state: CandidateState) -> str:
    start = datetime.strptime(slot, SLOT_ID)  # noqa: DTZ007 (a local time, only shown)
    weekday = Wording.default().label(
        "days", WEEKDAYS[start.weekday()], state.language, state.country
    )
    return f"{weekday} {format_date(start.date(), state.language)}, {start:%H:%M}"


def read_call_reply(
    state: CandidateState,
    text: str,
    ex: Extraction,
    asked: str | None,
    today: date,
    settings: Settings,
) -> CallReply | None:
    """None when the message isn't about the call."""
    model = ex.booking
    if state.progress.call_slot is not None:
        if _turned_down(state):  # nobody arranges another time for them
            return None
        return _about_the_booked_call(state, text, model, asked, today, settings)
    if not list_is_open(state, asked):
        return None
    offered = state.progress.call_slots_offered
    late = asked != BOOKING
    if late and _answers_what_we_asked(text, asked):
        return None
    if (row := _row_alone(text, state, late=late)) is not None:
        return CallReply("pick", offered[row - 1])
    if model is None:
        return None
    said = _read_words(text, today, settings.call_slots_days_ahead)
    if late and (
        model.means == "question"
        # "20 horas" is hours a week, whatever else it was taken for. So is a number on its own
        # when hours are what we asked for.
        or (
            read_hours(text) is not None
            and not (said.rows or said.places)
            and (asked == _HOURS_STEP or _SAYS_HOURS.search(fold(text)))
        )
    ):
        return None
    # "Me da igual" and "3 días a la semana" can be about their hours, so there they have to name
    # the call: a row, a day or a time.
    if late and asked == _HOURS_STEP and model.means in ("pick", "any_fits") and not said.names:
        return CallReply("unclear")
    if model.means == "pick":
        row = model.row
        sure = (
            row is not None
            and 1 <= row <= len(offered)
            and _agrees(said, row, offered)
            and _still_agrees(text, row, offered, today, settings)
        )
        return CallReply("pick", offered[row - 1]) if sure and row else CallReply("unclear")
    if model.means == "any_fits":
        # "Any afternoon" isn't any time, and nor is "any but the first".
        return CallReply("unclear" if said.narrows or _has_a_catch(text) else "any_fits")
    if model.means == "can_make_it":  # there's no call to keep, so they have to pick one
        return CallReply("unclear")
    return CallReply("none_fit" if model.means == "cant_make_it" else model.means)


def _about_the_booked_call(
    state: CandidateState,
    text: str,
    model: CallAnswer | None,
    asked: str | None,
    today: date,
    settings: Settings,
) -> CallReply | None:
    """They have a call. "unclear" means it's about the call and we can't say what, so nothing in
    it is saved as an answer to our question, and we ask that again. A plain answer to the question
    ("sí", "4 horas") counts whatever the model made of it."""
    if _answers_plainly(text, asked):
        return None
    said = _read_words(text, today, settings.call_slots_days_ahead)
    means = model.means if model else None
    if means == "cant_make_it":
        return CallReply("cant_make_it")
    if means is None or means == "question":  # but "la 4" is never 4 hours a week
        only_a_row = _NAMED.fullmatch(fold(text).strip(" .!?¿¡")) or (means and said.rows)
        return CallReply("unclear") if only_a_row else None
    offered, slot = state.progress.call_slots_offered, state.progress.call_slot
    if means == "can_make_it" and CHANGE_FLAG in state.flags and slot:
        return CallReply("can_make_it" if _keeps(text, slot, today, settings) else "unclear")
    names_one = said.rows or said.places or said.times
    if means == "pick" and names_one and not _LIMITS.search(_digits(text)):
        # "Mejor la 4": a recruiter moves it. Naming the time they have changes nothing.
        same = slot in offered and _agrees(said, offered.index(slot) + 1, offered)
        return CallReply("unclear" if same else "cant_make_it")
    return CallReply("unclear")


# The booking stays as it is until a recruiter changes it.
CHANGE_FLAG = "call_change_wanted"
_HOURS_STEP = "optional.hours_per_week"
_SAYS_HOURS = re.compile(r"\bhoras?\b|\bhours?\b|\bhrs?\b|\d ?h\b")

# --- The certain answers, on the whole message ----------------------------------------------------

_BARE = re.compile(r"\d{1,2}")
# Never "el 5": that can be the 5th.
_NAMED = re.compile(r"(?:(?:la|the|opcion|option|numero|number|num|#) ?)+(\d{1,2})")
_KEYCAP = re.compile("[\ufe0f\u20e3]")  # what makes "3" the emoji for 3


def _row_alone(text: str, state: CandidateState, *, late: bool) -> int | None:
    """The row, when it's all they wrote. Once they've turned the list down we've moved on to
    other questions, so a bare number is an answer to those."""
    said = _KEYCAP.sub("", fold(text)).strip(" .!)")
    offered = state.progress.call_slots_offered
    for n, slot in enumerate(offered, 1):
        for language in _LANGUAGES:
            row = fold(format_slot(slot, language, state.country, short=True))
            if said in (row, f"{n}. {row}"):
                return n
    match = _NAMED.fullmatch(said)
    number = match[1] if match else said if not late and _BARE.fullmatch(said) else None
    return int(number) if number and 1 <= int(number) <= len(offered) else None


# --- Second thoughts: these only ever refuse ------------------------------------------------------
# A row and a time can be right there in the words and still not be a pick: "la 3 no puedo", "a
# partir de las 4". None of this picks anything. The worst it does is send the list again.

_CLAUSES = re.compile(r"[,;.!?¿¡]+(?=\s|$)|[¿¡]|\b(?:pero|sino|mejor|but|rather|instead)\b")
_REFUSES = re.compile(
    r"\b(?:no|nope|not|cannot|cant|never|nunca|ni|ningun[oa]?|none|trabajo|i work|working)\b"
    r"|n['’]t\b"
)
_LIMITS = re.compile(
    r"\b(?:a partir de|despues de|antes de|desde|hasta las?|sobre las?|alrededor|entre|dentro de"
    r"|mas tarde|mas temprano|mas o menos|menos la|excepto|salvo|mes"
    r"|after(?! all\b)|before|around|until|till|from|between|later|earlier|except|month"
    r"|or|o(?!['’]))\b"
    r"|(?<!what )(?<!how )\babout\b"
    r"|\bfin de semana\b|\bweekend\b|\b(?:en|in) \d+ (?:horas?|hours?)\b|\bvan? mal\b"
    r"|\b\d+ (?:to|a) \d+\b"  # "de 3 a 4", "ten to four"
)
# "Dame 5 minutos", "3 días a la semana": how many of something, not a row.
_HOW_MANY = re.compile(
    r"\b\d+ (?:min\w*|preguntas?|questions?|dias|days|turnos?|shifts?|tardes|semanas?|weeks?"
    r"|hij[oa]s?|kids?|anos?|years?|veces)\b"
    r"|\b(?:al dia|por dia|a la semana|por semana|a day|per day|a week|per week)\b"
)
_NO_PREFERENCE = re.compile(
    r"\bno me importa\b|\bno tengo preferencias?\b|\bno (?:problem|preference|hay problema)\b"
    r"|\bningun[oa] me (?:viene|va|queda) mal\b"
    r"|\b(?:don['’]?t|do not|doesn['’]?t) (?:really )?(?:mind|care|matter)\b"
    r"|\bnot (?:fussy|picky|bothered)\b"
)
_CATCHES = re.compile(
    r"\b(?:menos|pero|but|only|solo|solamente|unless|if|when|tarde|later?|latest|temprano|early"
    r"|semanas?|weeks?|comer|comida|lunch|primera hora|first thing|siempre que)\b"
    r"|\bcuando (?!sea|quier|pued|os |te |le )"
)


def _still_agrees(
    text: str, row: int, offered: Sequence[str], today: date, settings: Settings
) -> bool:
    """Whether the pick holds once whatever they turned down is taken out: "la 3 no, mejor la 4"
    is row 4, and "la 3 no puedo" is nothing."""
    said = _digits(text)
    if _LIMITS.search(said):
        return False
    kept = _not_refused(said)
    if kept is None:
        return True
    return _agrees(_read_words(kept, today, settings.call_slots_days_ahead), row, offered)


def _not_refused(said: str) -> str | None:
    """What's left of the message once a "no" has taken itself and everything before it: "la 3, no
    puedo" leaves nothing. None when nothing is taken out."""
    clauses = _CLAUSES.split(_NO_PREFERENCE.sub(" ", said))
    refused = [n for n, clause in enumerate(clauses) if _REFUSES.search(clause)]
    after = clauses[refused[-1] + 1 :] if refused else clauses
    kept = [c for c in after if not _HOW_MANY.search(c)]
    return None if len(kept) == len(clauses) else " , ".join(kept)


def _has_a_catch(text: str) -> bool:
    said = _NO_PREFERENCE.sub(" ", _digits(text))
    return any(p.search(said) for p in (_REFUSES, _LIMITS, _HOW_MANY, _CATCHES))


def _keeps(text: str, slot: str, today: date, settings: Settings) -> bool:
    """Whether "ah no, sí puedo" is about the call as it's booked. "Sí puedo, pero más tarde"
    isn't, and nor is a question."""
    said = _digits(text)
    kept = _not_refused(said)
    if kept is None:
        kept = said
    words = _read_words(kept, today, settings.call_slots_days_ahead)
    other = words.rows or words.places or words.numbers or _LIMITS.search(said)
    return bool(
        re.search(r"[a-z]", kept)
        and "?" not in said
        and not other
        and not _ANOTHER_TIME.search(said)
        and words.fit(datetime.strptime(slot, SLOT_ID))  # noqa: DTZ007
    )


_ANOTHER_TIME = re.compile(r"\botr[oa]s?\b|\b(?:an)?other\b|\bcambi\w+|\bchang\w+|\bmove\b|\bif\b")

_YES_OR_NO = re.compile(
    r"(?:si+|yes|yep|yeah|no+|nope|claro|correcto|of course)"
    r"(?: (?:si|no|claro|gracias|thanks|thank you|please|por favor))*"
    # "Sí, está a mi nombre", "no, es de mi padre"
    r"(?: (?:(?:la|mi) moto |(?:el|mi) coche |my \w+ )?(?:esta |es |it['’]?s |is )?"
    r"(?:a mi nombre|mi[oa]|in my name|mine|de mi \w+|my \w+['’]?s))?"
)
_NUMBER_OF_HOURS = re.compile(
    r"(?:(?:si|yes|pues|unas?|unos|de|entre|from|between|about|around|hasta|up to|minimo|maximo"
    r"|al menos|at least) )*\d{1,3}(?: ?(?:a|y|o|-|to|and|or) ?\d{1,3})?"
    r"(?: ?(?:h|hrs?|horas?|hours?))?"
    r"(?: (?:a la semana|por semana|semanales|a week|per week|weekly))?"
    r"(?: (?:gracias|thanks|por favor|please))?"
)


def _answers_what_we_asked(text: str, asked: str | None) -> bool:
    """Once they've turned the list down: a plain yes or no is never about it, whatever we asked
    since, and nor is anything on the common answers list for that question."""
    listed = asked is not None and CommonAnswers.default().meaning(asked, text) is not None
    return listed or bool(_YES_OR_NO.fullmatch(_plain(text))) or _answers_plainly(text, asked)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[,;.!¡]+(?=\s|$)|¡", " ", fold(text)).split())


def _answers_plainly(text: str, asked: str | None) -> bool:
    """Whether the whole message is an answer to our own question, with nothing else in it."""
    said = _plain(text)
    if asked == _HOURS_STEP:
        return bool(_NUMBER_OF_HOURS.fullmatch(said))
    if asked in ("optional.vehicle_in_own_name", "keep_me"):
        return bool(_YES_OR_NO.fullmatch(said))
    return False


# --- Checking a pick against the words ------------------------------------------------------------


@dataclass
class _Words:
    """Every date, day, time and number in a message. Within a kind, one match is enough: "hoy no,
    mañana a las 10" fits tomorrow at 10."""

    dates: list[tuple[int, int | None]] = field(default_factory=list)  # day, and month if said
    days: set[date] = field(default_factory=set)  # today, tomorrow
    weekdays: set[int] = field(default_factory=set)
    times: set[time] = field(default_factory=set)
    parts: set[str] = field(default_factory=set)
    rows: set[int] = field(default_factory=set)  # "la 3", "option 3"
    places: set[int] = field(default_factory=set)  # "the third", with -1 for the last
    numbers: set[int] = field(default_factory=set)  # could be a row, a day or an hour
    months: set[int] = field(default_factory=set)  # "en febrero", with no day
    next_week: date | None = None  # its Monday, when they say "next week" or "el jueves que viene"

    @property
    def when(self) -> bool:
        return bool(self.names_a_time or self.parts or self.next_week or self.months)

    @property
    def names_a_time(self) -> bool:
        return bool(self.dates or self.days or self.weekdays or self.times)

    @property
    def names(self) -> bool:
        """They point at a row, a day or a time, not just at a number."""
        return bool(self.names_a_time or self.rows or self.places)

    @property
    def narrows(self) -> bool:
        """Anything that rules some of the list out. "The first one you have" doesn't."""
        return bool(self.when or self.rows or self.numbers or self.places - {1})

    def fit(self, start: datetime) -> bool:
        day, at = start.date(), start.time()
        return (
            (not self.dates or any(d == day.day and m in (None, day.month) for d, m in self.dates))
            and (not (self.days or self.weekdays)
                 or day in self.days or day.weekday() in self.weekdays)
            and (not self.months or day.month in self.months)
            and (self.next_week is None or 0 <= (day - self.next_week).days < len(WEEKDAYS))
            and (not self.times or at in self.times)
            and (not self.parts or any(_PARTS[p][0] <= at < _PARTS[p][1] for p in self.parts))
        )  # fmt: skip


def _agrees(said: _Words, row: int, offered: Sequence[str]) -> bool:
    """Whether the words point at this row and no other."""
    starts = {n: datetime.strptime(s, SLOT_ID) for n, s in enumerate(offered, 1)}  # noqa: DTZ007
    fits = [n for n, start in starts.items() if said.fit(start)]
    if row not in fits:
        return False
    if said.rows:
        return row in said.rows
    if said.places:
        return fits == [row] or any(
            0 < (k if k > 0 else len(fits)) <= len(fits) and fits[k - 1 if k > 0 else -1] == row
            for k in said.places
        )
    named = said.numbers & set(starts)
    if named and not said.when:  # we ask for a number, so "2 please" is row 2 and not 14:00
        return row in named
    meant = {
        n: {r for r, start in starts.items() if _could_mean(n, r, start)} for n in said.numbers
    }
    if not all(meant.values()):  # "el 28 a las 10": a number that's no row, day or hour we offered
        return False
    if meant:
        return any(rows & set(fits) == {row} for rows in meant.values())
    # Nothing in the words to go by, as in "that one", is only a pick when there's one row.
    return fits == [row]


def _could_mean(number: int, row: int, start: datetime) -> bool:
    on_the_hour = start.minute == 0 and number in (start.hour, start.hour - _HALF_DAY)
    return number in (row, start.day) or on_the_hour


_HALF_DAY = 12  # "a las 5" is 17:00 when calls run from 10 to 18
# Wide on purpose: noon is "las 12 de la mañana" to many people.
_PARTS = {
    "morning": (time(0), time(13)),
    "afternoon": (time(12), time(21)),
    "evening": (time(17), time(23, 59)),
}
_NUMBER_WORDS = {
    word: str(n)
    for n, words in enumerate(
        ("dos two", "tres three", "cuatro four", "cinco five", "seis six", "siete seven",
         "ocho eight", "nueve nine", "diez ten", "once eleven", "doce twelve"), 2)
    for word in words.split()
}  # fmt: skip
_NUMBER_WORD = re.compile(rf"\b(?:{'|'.join(_NUMBER_WORDS)})\b")
# "One" is only a number after these: "una pregunta", "the last one".
_ONE = re.compile(r"\b(a la|at|numero|number|opcion|option) (?:una|uno|one)\b")
_SPOKEN_TIMES = (
    (re.compile(r"\bhalf past (\d{1,2})\b"), 0, "30"),
    (re.compile(r"\bquarter past (\d{1,2})\b"), 0, "15"),
    (re.compile(r"\bquarter to (\d{1,2})\b"), -1, "45"),
    (re.compile(r"\b(\d{1,2}) menos cuarto\b"), -1, "45"),
)
_NOON = re.compile(r"\b(?:mediodia|noon|midday)\b")

_MONTH_NAMES = (
    "enero january ene jan", "febrero february feb", "marzo march mar", "abril april abr apr",
    "mayo may", "junio june jun", "julio july jul", "agosto august ago aug",
    "septiembre setiembre september sept sep", "octubre october oct", "noviembre november nov",
    "diciembre december dic dec",
)  # fmt: skip
_MONTHS = {word: n for n, words in enumerate(_MONTH_NAMES, 1) for word in words.split()}
_ANY_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
# "mar 14" is Tuesday the 14th and "may" is a verb, so those two need their number first.
_MONTH_FIRST = "|".join(m for m in _ANY_MONTH.split("|") if m not in ("mar", "may"))
_DATES = (
    re.compile(rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?: de| of)? (?P<month>{_ANY_MONTH})\b"),
    re.compile(rf"\b(?P<month>{_MONTH_FIRST}) (?:the )?(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)"),
    re.compile(r"\b(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/\d{2,4})?\b"),
    re.compile(r"\bdia (?P<day>\d{1,2})\b"),
)
_WEEKDAY = (
    r"\b(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo"
    r"|monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
)
# "Jueves 21", and "jueves 7 a las 10" where the time is said too. "Jueves 10" could be either.
_WEEKDAY_DATES = (
    re.compile(rf"{_WEEKDAY},? (?P<day>1[3-9]|2\d|3[01])\b(?!:| ?h\b)"),
    re.compile(rf"{_WEEKDAY},? (?P<day>\d{{1,2}})(?=,? (?:a las?|at) \d|,? \d{{1,2}}[:.]\d\d)"),
)
_NEXT_WEEK = re.compile(
    r"\bsemana (?:que viene|siguiente|proxima)\b|\bproxima semana\b|\bnext week\b|\bweek after\b"
    rf"|{_WEEKDAY} (?:que viene|proximo|siguiente)\b|\bproximo {_WEEKDAY}|\bnext {_WEEKDAY}"
)
# "El 5", "the 5th": the date if there's one coming up, or else a row.
_MAYBE_A_DATE = re.compile(
    r"\b(?:el (\d{1,2})|the (\d{1,2})(?:st|nd|rd|th)(?! (?:one|option|time|row)))\b(?!:)"
)

_DAY_NAMES = (
    ("lunes", "monday"),
    ("martes", "tuesday"),
    ("miercoles", "wednesday"),
    ("jueves", "thursday"),
    ("viernes", "friday"),
    ("sabado", "saturday"),
    ("domingo", "sunday"),
)
_AFTER_TOMORROW = re.compile(r"\bpasado manana\b|\bday after tomorrow\b")
_TOMORROW = re.compile(r"(?<!\bla )(?<!\besta )\bmanana\b|\btomorrow\b")
_TODAY = re.compile(
    r"\bhoy\b|\btoday\b|\btonight\b|\besta (?:manana|tarde|noche)\b|"
    r"\bthis (?:morning|afternoon|evening)\b"
)
_PART_WORDS = {
    "morning": re.compile(r"\b(?:la|esta) manana\b|(?<!good )\bmorning\b"),
    "afternoon": re.compile(r"\b(?:la|esta) tarde\b|(?<!good )\bafternoon\b"),
    "evening": re.compile(r"\b(?:la|esta) noche\b|(?<!good )\bevening\b|\btonight\b"),
}

# An hour with anything that makes it a time and not a row: "a las 4", "10:30", "4 pm". Not
# "4 horas", which is how long.
_TIME = re.compile(
    r"(?:\b(?P<at>a las|las|a la(?= 1\b)|at)\s+|\b)(?P<hour>\d{1,2})(?!\d)"
    r"(?:(?:[:.]|\s?h\s?)(?P<minute>[0-5]\d)(?!\d))?(?P<h>\s?h(?:rs|s)?\b)?"
    r"(?:\s+y\s+(?P<part>media|cuarto|[0-5]\d)\b)?"
    r"(?:\s+(?P<sharp>en punto|o'?clock)\b)?"
    r"(?:\s+(?:(?:de|por|en) la|in the)\s+(?P<half>manana|tarde|noche|morning|afternoon|evening)\b"
    r"|\s*(?P<ampm>[ap])\.?\s?m\b\.?)?"
)
_MARKS_A_TIME = ("at", "minute", "h", "part", "sharp", "half", "ampm")
_PAST_THE_HOUR = {"media": 30, "cuarto": 15}

_ROW = re.compile(r"(?:\b(?:la|opcion|option|numero|number|num|row|fila) |# ?)(\d{1,2})\b")
_PLACE_DIGITS = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th|er[oa]?|[rdt]?[oa])\b")  # "2nd", "3ra", "2ª"
_PLACES = {
    word: place
    for place, words in enumerate(
        ("primer primero primera first", "segundo segunda second", "tercer tercero tercera third",
         "cuarto cuarta fourth", "quinto quinta fifth", "sexto sexta sixth",
         "septimo septima seventh", "octavo octava eighth", "noveno novena ninth",
         "decimo decima tenth"), 1)
    for word in words.split()
} | {"ultimo": -1, "ultima": -1, "last": -1}  # fmt: skip
_NUMBER = re.compile(r"\b\d{1,2}\b")
_WORD = re.compile(r"[a-z]+")


def _digits(text: str) -> str:
    """Folded, with "las cuatro" as "las 4"."""
    return _NUMBER_WORD.sub(lambda m: _NUMBER_WORDS[m[0]], _ONE.sub(r"\1 1", fold(text)))


def _read_words(text: str, today: date, days_ahead: int) -> _Words:
    said = _digits(text)
    for spoken, hours, minutes in _SPOKEN_TIMES:
        said = spoken.sub(lambda m, h=hours, mins=minutes: f"{int(m[1]) + h}:{mins}", said)
    out = _Words()
    if _NEXT_WEEK.search(said):
        out.next_week = today + timedelta(days=len(WEEKDAYS) - today.weekday())
    said = _take_dates(_NOON.sub("12:00", said), out, today, days_ahead)
    said = _take_times(said, out)
    out.places = {int(n) for n in _PLACE_DIGITS.findall(said)}
    said = _PLACE_DIGITS.sub(" ", said)
    out.rows = {int(n) for n in _ROW.findall(said)}
    out.numbers = {int(n) for n in _NUMBER.findall(_ROW.sub(" ", said))}
    words = _WORD.findall(said)
    out.places |= {_PLACES[w] for w in words if w in _PLACES}
    out.months = {_MONTHS[w] for w in words if w in _MONTHS and w not in ("mar", "may")}
    out.weekdays = {
        i for i, names in enumerate(_DAY_NAMES) for word in words
        if len(word) > 2 and any(name.startswith(word) for name in names)
    }  # fmt: skip
    if _TODAY.search(said):
        out.days.add(today)
    if _AFTER_TOMORROW.search(said):
        out.days.add(today + timedelta(days=2))
    if _TOMORROW.search(_AFTER_TOMORROW.sub(" ", said)):
        out.days.add(today + timedelta(days=1))
    out.parts = {part for part, pattern in _PART_WORDS.items() if pattern.search(said)}
    return out


def _take_dates(said: str, out: _Words, today: date, days_ahead: int) -> str:
    """Each reader takes its part out of the text, so "5 de enero" can't also be row 5."""

    def take(match: re.Match[str]) -> str:
        found = match.groupdict()
        month = found.get("month")
        out.dates.append((int(found["day"]), (_MONTHS.get(month) or int(month)) if month else None))
        return " "

    for pattern in (*_DATES, *_WEEKDAY_DATES):
        said = pattern.sub(take, said)
    coming = {(today + timedelta(days=n)).day for n in range(days_ahead + 1)}

    def maybe(match: re.Match[str]) -> str:
        day = int(match[1] or match[2])
        if day not in coming:
            return match[0]
        out.dates.append((day, None))
        return " "

    return _MAYBE_A_DATE.sub(maybe, said)


def _take_times(said: str, out: _Words) -> str:
    """Both halves of the clock, unless they say which: "a las 5" can be 17:00, "a las 10 de la
    noche" is never 10:00."""

    def take(match: re.Match[str]) -> str:
        hour = int(match["hour"])
        if hour >= 24 or not any(match[mark] for mark in _MARKS_A_TIME):
            return match[0]  # a row or a date
        past = match["minute"] or match["part"] or "0"
        minute = int(_PAST_THE_HOUR.get(past, past))
        late = hour + _HALF_DAY if hour < _HALF_DAY else hour
        if match["ampm"] == "a" or (match["half"] == "noche" and hour == _HALF_DAY):
            hours = {hour % _HALF_DAY}
        elif match["half"] in ("manana", "morning"):
            hours = {hour}  # "las 12 de la mañana" is noon in Spain
        elif match["ampm"] or match["half"]:
            hours = {late}
        else:
            hours = {hour, late}
        out.times.update(time(h, minute) for h in hours)
        return " "

    return _TIME.sub(take, said)
