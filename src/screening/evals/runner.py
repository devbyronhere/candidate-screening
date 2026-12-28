"""Drive one scenario run through the real agent, turn by turn, and record what happened.

    say       ──► Inbound(text)                         ──► handle_inbound ─┐
    button N  ──► Inbound(label N, button_id option N)  ──► handle_inbound ─┤ observation per turn
    location  ──► Inbound(pin)                          ──► handle_inbound ─┤ (step asked, state,
    wait      ──► FixedClock forward, run_tick at every due time            ─┘  reply, nudges sent)

Each run gets its own SQLite file, a FixedClock from ``clock_start`` and recording senders, so
nothing is really sent. Before each candidate turn the clock moves by ``after`` (default
``eval_turn_gap_seconds``), with the scheduler ticking on the way exactly as a wait does.

A button tap sends the button's label as the text with the option id, as Twilio does (Body and
ButtonPayload), so the model still reads it and code reads the id.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel

import screening.models  # noqa: F401  (registers the tables for create_all)
from screening.agent.gateway import ModelGateway
from screening.agent.machine import Inbound, next_step
from screening.agent.state import CandidateState
from screening.clock import FixedClock, local_date
from screening.conversation import handle_inbound
from screening.db import make_engine
from screening.evals.cassette import CassetteError
from screening.evals.format import Run, RunTurn, ScenarioError, parse_offset, parse_wait
from screening.scheduler import run_tick
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
)
from screening.settings import Settings, load_settings
from screening.store import candidates as store
from screening.store.due import next_due


class EvalGateway(ModelGateway, Protocol):
    """A model gateway that knows which turn it is in, so calls are keyed by turn."""

    def begin_turn(self, key: str) -> None: ...

    def end_turn(self) -> None: ...


@dataclass(frozen=True)
class ScheduledSend:
    """A message the scheduler sent while time passed: a free nudge or a template."""

    at: datetime
    template: str | None
    text: str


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
    cost_usd: float = 0.0  # every model call's cost; replayed calls without tokens count zero


def run_settings(run: Run) -> Settings:
    return load_settings(overrides=run.settings)


async def play(run: Run, gateway: EvalGateway, db_path: Path) -> RunResult:
    """Play every turn of a run. Raises ScenarioError for a run that can't be driven and
    CassetteError when the recording doesn't fit; an agent exception is recorded as a crash."""
    if run.blockers:
        raise ScenarioError(f"{run.id} can't run yet: {'; '.join(run.blockers)}")
    settings = run_settings(run)
    engine = make_engine(settings, f"sqlite:///{db_path}")
    SQLModel.metadata.create_all(engine)  # eval harness only; the app uses Alembic
    try:
        player = _Player(run, settings, engine, gateway)
        return await player.play()
    finally:
        engine.dispose()


class _TappedSender:
    """Passes sends through to the real fake sender, noting the ones the scheduler made."""

    def __init__(self, inner: RecordingSender | SimulatedTemplateSender, player: _Player) -> None:
        self.name = inner.name
        self._inner = inner
        self._player = player

    async def send(self, message: Outbound) -> SendResult:
        result = await self._inner.send(message)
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
        self.gateway = gateway
        self.clock = FixedClock(run.clock_start)
        self.phone = "whatsapp:" + "".join(run.phone.split())
        self.senders = Senders(
            text=_TappedSender(RecordingSender(), self),
            template=_TappedSender(SimulatedTemplateSender(settings), self),
        )
        self.ticking = False
        self.scheduled: list[ScheduledSend] = []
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
                scheduled=list(self.scheduled),
            )  # fmt: skip

        gap = (parse_offset(turn.after) if turn.after is not None
               else timedelta(seconds=self.settings.eval_turn_gap_seconds))  # fmt: skip
        await self._pass_time(self.clock.now() + gap)
        scheduled = list(self.scheduled)
        inbound = self._inbound(run_turn, previous)
        result = await handle_inbound(
            self.engine, phone=self.phone, inbound=inbound, twilio_sid=f"SMeval{next(self._sids)}",
            gateway=self.gateway, senders=self.senders, settings=self.settings, clock=self.clock,
        )  # fmt: skip
        self.gateway.end_turn()
        assert result is not None, "every eval turn has a fresh message id"
        self.candidate_id = result.candidate_id
        return TurnObservation(
            key=run_turn.key, own=run_turn.own, action=turn.action, inbound=inbound.text,
            asks=result.step_id, buttons=list(result.buttons), reply=result.reply,
            stalled=result.stalled, holding_sent=result.holding_sent, state=self._state(),
            scheduled=scheduled,
        )  # fmt: skip

    def _inbound(self, run_turn: RunTurn, previous: TurnObservation | None) -> Inbound:
        turn = run_turn.turn
        if turn.say is not None:
            return Inbound(text=turn.say)
        if turn.location is not None:
            return Inbound(text="", pin=(float(turn.location["lat"]), float(turn.location["lon"])))
        if turn.button is not None:
            return self._tap(run_turn, turn.button, previous)
        raise ScenarioError(f"turn {run_turn.key}: {turn.action!r} turns aren't driven yet")

    def _tap(self, run_turn: RunTurn, number: int, previous: TurnObservation | None) -> Inbound:
        """The Nth reply button of the message the agent just sent."""
        state = self._state()
        if previous is None or state is None or not previous.buttons:
            raise ScenarioError(f"turn {run_turn.key}: button {number}, but the last agent "
                                "message had no buttons")  # fmt: skip
        if number > len(previous.buttons):
            raise ScenarioError(f"turn {run_turn.key}: button {number}, but the last agent "
                                f"message had {len(previous.buttons)}")  # fmt: skip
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
                await run_tick(self.engine, self.settings, self.clock, self.senders, self.gateway)
            self.clock.advance(target - self.clock.now())
            await run_tick(self.engine, self.settings, self.clock, self.senders, self.gateway)
        finally:
            self.ticking = False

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
            self.result.cost_usd = store.spend_usd(session, self.candidate_id, self.settings)
            self.result.transcript = [
                TranscriptLine(m.created_at, m.direction, store.shown(m), m.sent_via, m.template)
                for m in store.transcript(session, self.candidate_id)
            ]
