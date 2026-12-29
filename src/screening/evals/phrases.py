"""One message about the recruiter call, sent to the real agent from a set point in the chat
(evals/booking_phrases.yaml).

A whole scenario per phrase would replay the same twenty turns each time. This starts where the
phrase matters: a verified candidate, the list or the booked call in front of them, and an
in-memory calendar. Only the reading call is live. The reply is the pre-written wording, since what
matters here is what gets booked.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal, cast

import yaml
from pydantic import BaseModel, ConfigDict

from screening.agent import booking
from screening.agent.extraction import Extraction
from screening.agent.gateway import CallResult, ExtractRequest, ModelGateway, ReplyRequest
from screening.agent.machine import CHANGE_FLAG, Inbound, mark_asked, next_step
from screening.agent.reply import Reply
from screening.agent.state import CandidateState
from screening.agent.turn import HistoryMessage, run_turn
from screening.agent.wording import Wording, question_text
from screening.clock import FixedClock, local_date
from screening.settings import REPO_ROOT, Settings
from screening.vocab import Country, Language, Status

PHRASES_FILE = REPO_ROOT / "evals" / "booking_phrases.yaml"

Place = Literal[
    "list", "early", "turned_down", "turned_down_hours",
    "booked", "booked_hours", "finished", "cancelled",
]  # fmt: skip
_NO_CALL_YET = ("list", "early", "turned_down", "turned_down_hours")
Verdict = Literal["right", "asked_again", "wrong", "wrong_booking"]

_BOOKED_ROW = 6
_WHO: dict[str, tuple[Country, Language]] = {
    "es": ("ES", "es"), "es-MX": ("MX", "es"), "en": ("ES", "en"),
}  # fmt: skip
# Both are 11:00 in Madrid. A Wednesday, and a Monday when tomorrow's date is also a row.
_NOW = datetime(2027, 1, 13, 10, tzinfo=UTC)
_EARLY = datetime(2027, 1, 4, 10, tzinfo=UTC)


class Phrase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    say: str
    at: Place = "list"
    want: int | Literal["first_free", "none_fit", "change", "keep", "ask_again", "leave"]
    dialect: str

    @property
    def id(self) -> str:
        return f"{self.dialect}/{self.at}/{self.say}"


def load_phrases() -> list[Phrase]:
    data = yaml.safe_load(PHRASES_FILE.read_text(encoding="utf-8"))
    return [Phrase(dialect=dialect, **row) for dialect, rows in data.items() for row in rows]


class _Desk:
    """The calendar, in memory: every time is free until they take one."""

    def __init__(self, settings: Settings, clock: FixedClock) -> None:
        self._settings, self._clock = settings, clock
        self._booked: booking.BookedCall | None = None

    def free(self, country: Country) -> list[datetime]:
        return booking.call_times(country, self._clock.now(), self._settings)

    def booked(self) -> booking.BookedCall | None:
        return self._booked

    def claim(self, country: Country, start: datetime) -> bool:
        if start not in self.free(country):
            return False
        self._booked = booking.booked_call(start, country, self._settings)
        return True


class ReadOnly:
    """The reading call only, kept for the recording. A reply call fails, so the pre-written
    wording goes."""

    def __init__(self, model: ModelGateway) -> None:
        self._model = model
        self.read: dict[str, Any] | None = None

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        result = await self._model.extract(request, budget_seconds)
        self.read = result.value.model_dump(mode="json") if result.value else None
        return result

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return CallResult(None, failure="timeout")


async def try_phrase(phrase: Phrase, gateway: ModelGateway, settings: Settings) -> Verdict:
    clock = FixedClock(_EARLY if phrase.at == "early" else _NOW)
    desk = _Desk(settings, clock)
    state, history = _set_up(phrase, desk, settings, clock)
    offered = list(state.progress.call_slots_offered)
    before = desk.booked()
    result = await run_turn(
        state, Inbound(text=phrase.say), history, gateway, settings, clock, desk=desk
    )
    if result.stalled:
        raise RuntimeError(f"the model didn't answer: {phrase.id}")
    return _judge(phrase, state, result.state, offered, before, desk.booked())


def _judge(
    phrase: Phrase,
    was: CandidateState,
    after: CandidateState,
    offered: Sequence[str],
    before: booking.BookedCall | None,
    call: booking.BookedCall | None,
) -> Verdict:
    want = phrase.want
    if call != before:
        row = 1 if want == "first_free" else want  # nobody else books, so the first is free
        right = isinstance(row, int) and call is not None and call.slot == offered[row - 1]
        return "right" if right else "wrong_booking"
    if phrase.at not in _NO_CALL_YET:
        flagged = CHANGE_FLAG in after.flags
        if want == ("change" if flagged else "keep" if phrase.at == "cancelled" else "leave"):
            return "right"
        # Nothing changed and nothing saved: we ask our own question again.
        same_flags, same_answers = after.flags == was.flags, after.fields == was.fields
        return "asked_again" if same_flags and same_answers else "wrong"
    if not phrase.at.startswith("turned_down") and booking.NONE_FIT_FLAG in after.flags:
        return "right" if want == "none_fit" else "wrong"
    if after.last_step == booking.BOOKING:  # the list again
        return "right" if want == "ask_again" else "asked_again"
    return "right" if want == "leave" else "wrong"


def _set_up(
    phrase: Phrase, desk: _Desk, settings: Settings, clock: FixedClock
) -> tuple[CandidateState, list[HistoryMessage]]:
    """A verified candidate and the chat so far, with our side said by the agent's own code."""
    country, language = _WHO[phrase.dialect]
    state = CandidateState(phone="+34600000099", country=country, language=language)
    state.status = Status.VERIFIED
    state.fields.full_name = "Lucía Ferrer Gil"
    state.fields.own_vehicle, state.fields.vehicle_type = True, "motorbike"
    state.progress.outcome_told = True
    state.last_step = "upload"
    history: list[HistoryMessage] = []

    def ask() -> None:
        today = local_date(clock, settings.country_timezones[country])
        step = booking.offer(next_step(state, settings, today), state, desk, settings)
        history.append(HistoryMessage("agent", question_text(step, state)))
        mark_asked(state, step)

    def says(text: str) -> None:
        history.append(HistoryMessage("candidate", text))

    def says_its_theirs() -> None:
        says("yes" if language == "en" else "sí")
        state.fields.vehicle_in_own_name = True
        state.progress.optional_done.append(cast("str", state.last_step))
        ask()

    ask()
    if phrase.at.startswith("turned_down"):
        says("none of those" if language == "en" else "ninguna")
        state.progress.gave_up.append(booking.BOOKING)
        state.add_flag(booking.NONE_FIT_FLAG)
        ask()
        if phrase.at == "turned_down_hours":
            says_its_theirs()
    elif phrase.at not in ("list", "early"):
        says(str(_BOOKED_ROW))
        slot = state.progress.call_slots_offered[_BOOKED_ROW - 1]
        start = booking.slot_start(slot, country, settings)
        assert start is not None
        assert desk.claim(country, start)
        state.progress.call_slot = slot
        ask()
        if phrase.at == "cancelled":
            says("I can't make it" if language == "en" else "no puedo a esa hora")
            state.add_flag(CHANGE_FLAG)
            opening = Wording.default().text("booking.change", language, country)
            ask()
            history[-1] = HistoryMessage("agent", f"{opening} {history[-1].text}")
        elif phrase.at != "booked":
            says_its_theirs()
        if phrase.at == "finished":
            says("20")
            state.progress.optional_done.append(cast("str", state.last_step))
            ask()
            says("no")
            state.progress.keep_me_pending = False
            ask()
    return state, history
