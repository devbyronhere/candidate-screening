"""Drive one scenario run through the real agent, turn by turn, and record what happened.

    say       ──► Inbound(text)                         ──► handle_inbound ─┐
    button N  ──► Inbound(label N, button_id option N)  ──► handle_inbound ─┤ observation per turn
    location  ──► Inbound(pin)                          ──► handle_inbound ─┤ (step asked, state,
    media     ──► Twilio's fields ──► parse_webhook     ──► handle_inbound ─┤  reply, nudges sent)
    select    ──► Inbound(row, button_id its id)        ──► handle_inbound ─┤
    event     ──► the link we sent, a drawn photo each  ──► carry_on_soon  ─┤
    wait      ──► FixedClock forward, run_tick at every due time            ─┘

An ``upload_completed`` event opens the link from the agent's own message, as the upload page does.
Only those runs have a public address, so in every other run a recruiter sends the link.

At the end it also keeps everything the run stored and logged, as text, so a check can prove
that something was never kept.

Each run gets its own SQLite file, a FixedClock from ``clock_start`` and recording senders, so
nothing is really sent. Before each candidate turn the clock moves by ``after`` (default
``eval_turn_gap_seconds``), with the scheduler ticking on the way exactly as a wait does.

A button tap sends the button's label as the text with the option id, as Twilio does (Body and
ButtonPayload), so the model still reads it and code reads the id.
"""

from __future__ import annotations

import itertools
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from PIL import Image
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, col, select

from screening import storage
from screening.after_upload import carry_on_soon
from screening.agent.extraction import Extraction
from screening.agent.gateway import (
    Attempt,
    CallResult,
    ExtractRequest,
    ModelGateway,
    ReplyRequest,
)
from screening.agent.machine import Inbound, next_step
from screening.agent.reply import Reply
from screening.agent.state import CandidateState
from screening.clock import FixedClock, local_date
from screening.conversation import handle_inbound
from screening.db import make_engine, session_scope
from screening.evals.cassette import CassetteError
from screening.evals.format import Run, RunTurn, ScenarioError, parse_offset, parse_wait
from screening.inbound import parse_webhook
from screening.models import Message, TurnTrace
from screening.photos import clean_photo
from screening.scheduler import run_tick
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
)
from screening.settings import Settings, load_settings, with_public_base_url
from screening.store import bookings, uploads
from screening.store import candidates as store
from screening.store.due import (
    CALL_REMINDER,
    NUDGE,
    STALL_RETRY,
    next_due,
    pending_for,
    pending_stall_retries,
)
from screening.upload_token import TOKEN_RE, UPLOAD_PATH
from screening.vocab import Status

# What Twilio says a file is, per scenario media type, and where it says the file lives. The app
# must keep neither, so the checks look for this address in everything stored and logged.
MEDIA_TYPES = {"audio": "audio/ogg", "image": "image/jpeg", "sticker": "image/webp"}
MEDIA_URL = "https://media.eval.invalid"
PUBLIC_URL = "https://jobs.eval.invalid"
_LINK = re.compile(rf"{re.escape(PUBLIC_URL)}{UPLOAD_PATH}({TOKEN_RE.pattern})")
_PHOTO_SIZE = (320, 200)


class OffScript(Exception):
    """The agent did something the script can't follow, such as sending no buttons before a tap.
    The run stops there and is scored as far as it got."""


class EvalGateway(ModelGateway, Protocol):
    """A model gateway that knows which turn it is in, so calls are keyed by turn."""

    def begin_turn(self, key: str) -> None: ...

    def end_turn(self) -> None: ...


@dataclass(frozen=True)
class ScheduledSend:
    """A message the scheduler sent while time passed: a free nudge, a template, or the late
    answer to a turn that stalled (``kind`` "stall_retry")."""

    at: datetime
    template: str | None
    text: str
    kind: str = NUDGE

    @property
    def is_free_nudge(self) -> bool:
        return self.kind == NUDGE and self.template is None


@dataclass
class TurnObservation:
    key: str
    own: bool
    action: str
    inbound: str | None  # what the candidate sent, None for a wait
    asks: str | None  # the step the agent is waiting on after this turn
    buttons: list[str] = field(default_factory=list)
    reply: str | None = None
    stalled: bool = False
    holding_sent: bool = False
    state: CandidateState | None = None
    scheduled: list[ScheduledSend] = field(default_factory=list)  # since the previous turn
    step_kind: str | None = None
    reask_reason: str | None = None
    at: datetime | None = None  # when the candidate's message arrived, None for a wait
    today: date | None = None  # the candidate's date after the turn
    local_now: datetime | None = None  # and their time, for the call times they were offered
    extract_attempts: list[Attempt] = field(default_factory=list)
    pending_retry: bool = False  # the turn stalled and is still waiting for its retry


@dataclass(frozen=True)
class TranscriptLine:
    at: datetime
    direction: str
    body: str
    sent_via: str | None
    template: str | None


@dataclass
class RunResult:
    run: Run
    settings: Settings
    turns: list[TurnObservation] = field(default_factory=list)
    final_state: CandidateState | None = None
    transcript: list[TranscriptLine] = field(default_factory=list)
    crashed: str | None = None  # exception type and message, if the agent raised
    off_script: tuple[str, str] | None = None  # the turn that couldn't be played, and why
    fallback_replies: int = 0  # replies the model failed at, so pre-written wording went out
    cost_usd: float = 0.0  # every model call's cost; replayed calls without tokens count zero
    stored_text: str | None = None  # every row of every table, as text
    log_text: str = ""  # everything logged during the run, at every level
    pins_stored: int = 0  # messages still holding coordinates at the end
    call_starts_at: datetime | None = None  # the booked call, from the bookings table
    call_reminders: int = 0  # waiting to be sent
    in_queue: bool = False  # among the verified candidates in the recruiters' list
    summary: str = ""


def run_settings(run: Run) -> Settings:
    settings = load_settings(overrides=run.settings)
    return with_public_base_url(settings, PUBLIC_URL if run.uploads_photos else None)


async def play(run: Run, gateway: EvalGateway, db_path: Path) -> RunResult:
    """Play every turn of a run. Raises ScenarioError for a run that can't be driven and
    CassetteError when the recording doesn't fit. An agent exception is recorded as a crash, and
    a tap with no button to tap as ``off_script``."""
    if run.blockers:
        raise ScenarioError(f"{run.id} can't run yet: {'; '.join(run.blockers)}")
    photos = db_path.parent / "uploads"
    settings = run_settings(run).model_copy(update={"uploads_dir": str(photos)})
    engine = make_engine(settings, f"sqlite:///{db_path}")
    SQLModel.metadata.create_all(engine)  # eval harness only; the app uses Alembic
    try:
        player = _Player(run, settings, engine, gateway)
        with _captured_logs() as lines:
            result = await player.play()
        result.log_text = "\n".join(lines)
        return result
    finally:
        engine.dispose()


@contextmanager
def _captured_logs() -> Iterator[list[str]]:
    """Every line the app logs, debug level included, whatever the logging setup."""
    lines: list[str] = []

    class Keep(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(self.format(record))

    app, handler = logging.getLogger("screening"), Keep()
    level = app.level
    app.setLevel(logging.DEBUG)
    logging.getLogger().addHandler(handler)
    try:
        yield lines
    finally:
        logging.getLogger().removeHandler(handler)
        app.setLevel(level)


class _Watched:
    """Passes model calls through, keeping the extract call's tries for the current turn."""

    def __init__(self, inner: EvalGateway) -> None:
        self._inner = inner
        self.extract_attempts: list[Attempt] = []

    def begin_turn(self, key: str) -> None:
        self.extract_attempts = []
        self._inner.begin_turn(key)

    def end_turn(self) -> None:
        self._inner.end_turn()

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        result = await self._inner.extract(request, budget_seconds)
        self.extract_attempts += result.attempts
        return result

    async def reply(self, request: ReplyRequest, budget_seconds: float) -> CallResult[Reply]:
        return await self._inner.reply(request, budget_seconds)


class _TappedSender:
    """Passes sends through to the real fake sender, noting the ones the scheduler made."""

    def __init__(self, inner: RecordingSender | SimulatedTemplateSender, player: _Player) -> None:
        self.name = inner.name
        self._inner = inner
        self._player = player

    async def send(self, message: Outbound) -> SendResult:
        result = await self._inner.send(message)
        self._player.sent.append(message)
        if self._player.ticking:
            self._player.scheduled.append(
                ScheduledSend(self._player.clock.now(), message.template, message.text)
            )
        return result


class _Player:
    def __init__(self, run: Run, settings: Settings, engine: Engine, gateway: EvalGateway) -> None:
        assert run.clock_start is not None
        assert run.phone is not None
        self.run = run
        self.settings = settings
        self.engine = engine
        self.gateway = _Watched(gateway)
        self.clock = FixedClock(run.clock_start)
        self.phone = "whatsapp:" + "".join(run.phone.split())
        self.senders = Senders(
            text=_TappedSender(RecordingSender(), self),
            template=_TappedSender(SimulatedTemplateSender(settings), self),
        )
        self.ticking = False
        self.scheduled: list[ScheduledSend] = []
        self.sent: list[Outbound] = []
        self.candidate_id: int | None = None
        self._sids = itertools.count(1)
        self.result = RunResult(run=run, settings=settings)

    async def play(self) -> RunResult:
        previous: TurnObservation | None = None
        for run_turn in self.run.turns:
            try:
                previous = await self._turn(run_turn, previous)
            except CassetteError, ScenarioError:
                raise
            except OffScript as exc:
                self.result.off_script = (run_turn.key, str(exc))
                break
            except Exception as exc:
                self.result.crashed = f"turn {run_turn.key}: {type(exc).__name__}: {exc}"
                break
            self.result.turns.append(previous)
        self._finish()
        return self.result

    async def _turn(self, run_turn: RunTurn, previous: TurnObservation | None) -> TurnObservation:
        turn = run_turn.turn
        self.scheduled = []
        # Model calls while time passes (a stalled-turn retry) belong to this turn's key.
        self.gateway.begin_turn(run_turn.key)
        if turn.wait is not None:
            target = parse_wait(turn.wait)
            if isinstance(target, timedelta):
                await self._pass_time(self.clock.now() + target)
            else:
                await self._pass_time(target)
            self.gateway.end_turn()
            state = self._state()
            return TurnObservation(
                key=run_turn.key, own=run_turn.own, action="wait", inbound=None,
                asks=state.last_step if state else None, state=state,
                scheduled=list(self.scheduled), today=self._today(state),
                extract_attempts=self.gateway.extract_attempts,
                pending_retry=self._pending_retry(),
            )  # fmt: skip

        gap = (parse_offset(turn.after) if turn.after is not None
               else timedelta(seconds=self.settings.eval_turn_gap_seconds))  # fmt: skip
        await self._pass_time(self.clock.now() + gap)
        scheduled = list(self.scheduled)
        if turn.event is not None:
            observed = await self._upload(run_turn, turn.event, scheduled)
            self.gateway.end_turn()
            return observed
        inbound = self._inbound(run_turn, previous)
        result = await handle_inbound(
            self.engine, phone=self.phone, inbound=inbound, twilio_sid=f"SMeval{next(self._sids)}",
            gateway=self.gateway, senders=self.senders, settings=self.settings, clock=self.clock,
        )  # fmt: skip
        self.gateway.end_turn()
        assert result is not None, "every eval turn has a fresh message id"
        self.candidate_id = result.candidate_id
        state = self._state()
        return TurnObservation(
            key=run_turn.key, own=run_turn.own, action=turn.action, inbound=inbound.text,
            asks=result.step_id, buttons=list(result.buttons), reply=result.reply,
            stalled=result.stalled, holding_sent=result.holding_sent, state=state,
            scheduled=scheduled, step_kind=result.step_kind, reask_reason=result.reask_reason,
            at=self.clock.now(), today=self._today(state),
            extract_attempts=self.gateway.extract_attempts, pending_retry=self._pending_retry(),
        )  # fmt: skip

    async def _upload(
        self, run_turn: RunTurn, event: dict[str, Any], scheduled: list[ScheduledSend]
    ) -> TurnObservation:
        """Send every photo through the link the agent sent, then what the page does after the
        last one. The images are drawn here: no real document goes near an eval."""
        links = [m[1] for message in self.sent if (m := _LINK.search(message.text))]
        if not links:
            raise OffScript("photos to upload, but the agent never sent a link")
        picture = BytesIO()
        Image.effect_noise(_PHOTO_SIZE, 40).convert("RGB").save(picture, "JPEG")
        jpeg = clean_photo(picture.getvalue(), self.settings)
        for kind in event["documents"]:
            with session_scope(self.engine) as session:
                page = uploads.open_upload(session, links[-1], self.settings, self.clock)
                if page is None or page.closed or kind not in page.required:
                    raise OffScript(f"the upload page doesn't take a {kind}")
                name = storage.save_photo(self.settings, jpeg)
                uploads.add_document(session, page, kind, name, self.settings, self.clock)
        assert self.candidate_id is not None
        before = len(self.sent)
        await carry_on_soon(
            self.engine, self.candidate_id, self.settings, self.clock, self.senders
        )  # fmt: skip
        message = self.sent[-1] if len(self.sent) > before else None
        state = self._state()
        assert state is not None
        zone = ZoneInfo(self.settings.country_timezones[state.country])
        return TurnObservation(
            key=run_turn.key, own=run_turn.own, action="event", inbound=None,
            local_now=self.clock.now().astimezone(zone),
            asks=state.last_step,
            buttons=[b.label for b in message.buttons] if message else [],
            reply=message.text if message else None, state=state, scheduled=scheduled,
            step_kind="ask", today=self._today(state),
        )  # fmt: skip

    def _today(self, state: CandidateState | None) -> date | None:
        if state is None:
            return None
        return local_date(self.clock, self.settings.country_timezones[state.country])

    def _pending_retry(self) -> bool:
        if self.candidate_id is None:
            return False
        with Session(self.engine) as session:
            return bool(pending_stall_retries(session, self.candidate_id))

    def _media(self, key: str, media: dict[str, object]) -> Inbound:
        """The file as Twilio reports it, read by the real webhook parser."""
        kind = str(media.get("type"))
        if kind not in MEDIA_TYPES:
            raise ScenarioError(f"turn {key}: unknown media type {kind!r}")
        parsed = parse_webhook({
            "MessageSid": f"MMeval{key}", "From": self.phone, "Body": str(media.get("caption", "")),
            "NumMedia": "1", "MediaContentType0": MEDIA_TYPES[kind],
            "MediaUrl0": f"{MEDIA_URL}/{media.get('fixture', kind)}",
        })  # fmt: skip
        assert parsed is not None
        return parsed.inbound

    def _inbound(self, run_turn: RunTurn, previous: TurnObservation | None) -> Inbound:
        turn = run_turn.turn
        if turn.say is not None:
            return Inbound(text=turn.say)
        if turn.location is not None:
            return Inbound(text="", pin=(float(turn.location["lat"]), float(turn.location["lon"])))
        if turn.media is not None:
            return self._media(run_turn.key, turn.media)
        if turn.button is not None:
            return self._tap(run_turn, turn.button, previous)
        if turn.select == "first":
            last = self.sent[-1] if self.sent else None
            if last is None or not last.list_button or not last.buttons:
                raise OffScript("a list row to tap, but the last agent message had no list")
            return Inbound(text=last.buttons[0].label, button_id=last.buttons[0].id)
        raise ScenarioError(f"turn {run_turn.key}: {turn.action!r} turns aren't driven yet")

    def _tap(self, run_turn: RunTurn, number: int, previous: TurnObservation | None) -> Inbound:
        """The Nth reply button of the message the agent just sent."""
        state = self._state()
        if previous is None or state is None:
            raise ScenarioError(f"turn {run_turn.key}: a run can't start with a button")
        if number > len(previous.buttons):
            raise OffScript(f"button {number} to tap, but the last agent message had "
                            f"{len(previous.buttons)}: {previous.reply!r}")  # fmt: skip
        today = local_date(self.clock, self.settings.country_timezones[state.country])
        step = next_step(state, self.settings, today)
        if step.id != state.last_step or len(step.options) != len(previous.buttons):
            raise ScenarioError(f"turn {run_turn.key}: can't tell which option button {number} "
                                f"was (step {state.last_step})")  # fmt: skip
        return Inbound(text=previous.buttons[number - 1], button_id=step.options[number - 1])

    async def _pass_time(self, target: datetime) -> None:
        """Move the clock to ``target``, ticking at every due time on the way, as the real
        scheduler would."""
        if target < self.clock.now():
            raise ScenarioError(f"{self.run.id}: a wait can't go back in time")
        self.ticking = True
        try:
            while (due_at := self._next_due()) is not None and due_at <= target:
                self.clock.advance(max(due_at - self.clock.now(), timedelta(0)))
                await self._tick()
            self.clock.advance(target - self.clock.now())
            await self._tick()
        finally:
            self.ticking = False

    async def _tick(self) -> None:
        already = len(self.scheduled)
        outcomes = await run_tick(self.engine, self.settings, self.clock, self.senders,
                                  self.gateway)  # fmt: skip
        if not any(o.kind == NUDGE and o.outcome == "sent" for o in outcomes):
            # Whatever went out answers a stalled turn, so it isn't a nudge.
            self.scheduled[already:] = [
                replace(s, kind=STALL_RETRY) for s in self.scheduled[already:]
            ]

    def _next_due(self) -> datetime | None:
        with Session(self.engine) as session:
            item = next_due(session)
        return item.due_at if item is not None else None

    def _state(self) -> CandidateState | None:
        if self.candidate_id is None:
            return None
        with Session(self.engine) as session:
            return store.load_state(session, self.candidate_id)

    def _finish(self) -> None:
        self.result.final_state = self._state()
        if self.candidate_id is None:
            return
        with Session(self.engine) as session:
            tables = SQLModel.metadata.sorted_tables
            self.result.stored_text = "\n".join(
                f"{table.name}: {dict(row)}"
                for table in tables
                for row in session.connection().execute(table.select()).mappings()
            )
            booked = bookings.booking_for(session, self.candidate_id)
            self.result.call_starts_at = booked.starts_at if booked else None
            waiting = pending_for(session, self.candidate_id)
            self.result.call_reminders = sum(1 for i in waiting if i.kind == CALL_REMINDER)
            queue = store.list_candidates(session, statuses=[Status.VERIFIED.value])
            self.result.in_queue = self.candidate_id in {c.id for c in queue}
            summary = store.get_summary(session, self.candidate_id)
            self.result.summary = summary.text if summary else ""
            pins = select(Message).where(col(Message.latitude).is_not(None))
            self.result.pins_stored = len(session.exec(pins).all())
            fell_back = select(TurnTrace).where(col(TurnTrace.used_fallback).is_(True))
            self.result.fallback_replies = len(session.exec(fell_back).all())
            self.result.cost_usd = store.spend_usd(session, self.candidate_id, self.settings)
            self.result.transcript = [
                TranscriptLine(m.created_at, m.direction, store.shown(m), m.sent_via, m.template)
                for m in store.transcript(session, self.candidate_id)
            ]
