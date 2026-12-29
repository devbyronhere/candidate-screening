"""The demo's test clock: move time forward and send whatever falls due
(docs/decisions/sender-interface-and-simulated-templates.md, How the test clock works).

    jump(+h)            offset += h, capped at test_clock_max_jump_hours      ─┐
    jump_to_next_event  offset moves to the earliest open due item             ├─► run_tick
    reset               offset back to zero, the one move backwards            ─┘

Time is real time plus one offset stored in the database, so the webhook and the scheduler
agree on it. Everything here refuses to run unless ``test_clock_enabled`` is on.
"""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.engine import Engine
from sqlmodel import Session

from screening.db import session_scope
from screening.scheduler import TickOutcome, run_tick
from screening.sending import Senders
from screening.settings import Settings
from screening.store.clock_offset import database_clock, get_offset, set_offset
from screening.store.due import next_due


class TestClockError(Exception):
    """A test clock move that isn't allowed: the clock is off, or the jump is too big."""

    __test__ = False  # not a pytest test class


@dataclass(frozen=True)
class ClockMove:
    """What a move did, for the portal's test clock panel."""

    offset_before: timedelta
    offset_after: timedelta
    now: datetime
    outcomes: list[TickOutcome]


async def jump(engine: Engine, settings: Settings, senders: Senders, hours: float) -> ClockMove:
    """Move the clock forward by ``hours`` and run a tick."""
    _require_enabled(settings)
    if hours <= 0:
        raise TestClockError("the test clock only moves forward")
    return await _move_by(engine, settings, senders, timedelta(hours=hours))


async def jump_to_next_event(engine: Engine, settings: Settings, senders: Senders) -> ClockMove:
    """Move the clock to the earliest unsent due item and run a tick, so it fires. If it is
    already due, the clock stays put and the tick sends it."""
    _require_enabled(settings)
    clock = database_clock(engine)
    with Session(engine) as session:
        item = next_due(session)
    if item is None:
        raise TestClockError("nothing is due")
    return await _move_by(engine, settings, senders, max(item.due_at - clock.now(), timedelta(0)))


async def reset(engine: Engine, settings: Settings, senders: Senders) -> ClockMove:
    """Back to real time, for a fresh run on reseeded data. The one move backwards allowed."""
    _require_enabled(settings)
    with session_scope(engine) as session:
        before = get_offset(session)
        set_offset(session, timedelta(0))
    return await _tick(engine, settings, senders, before)


async def _move_by(
    engine: Engine, settings: Settings, senders: Senders, delta: timedelta
) -> ClockMove:
    cap = timedelta(hours=settings.test_clock_max_jump_hours)
    if delta > cap:
        raise TestClockError(
            f"a jump is capped at {settings.test_clock_max_jump_hours:g} hours "
            "(test_clock_max_jump_hours)"
        )
    with session_scope(engine) as session:
        before = get_offset(session)
        set_offset(session, before + delta)
    return await _tick(engine, settings, senders, before)


async def _tick(
    engine: Engine, settings: Settings, senders: Senders, before: timedelta
) -> ClockMove:
    clock = database_clock(engine)
    outcomes = await run_tick(engine, settings, clock, senders)
    with Session(engine) as session:
        after = get_offset(session)
    return ClockMove(before, after, clock.now(), outcomes)


class EngineClockPanel:
    """The portal's Test clock panel (``screening.web.clock_panel.ClockPanel``) over the moves
    above. Each method returns one status line; a refused move is reported, not raised. The
    portal logs the button presses itself, so nothing is logged here."""

    def __init__(self, engine: Engine, settings: Settings, senders: Senders) -> None:
        self._engine = engine
        self._settings = settings
        self._senders = senders

    async def next_event(self) -> str:
        return await self._report(jump_to_next_event(self._engine, self._settings, self._senders))

    async def jump(self, hours: float) -> str:
        return await self._report(jump(self._engine, self._settings, self._senders, hours))

    async def reset(self) -> str:
        return await self._report(reset(self._engine, self._settings, self._senders))

    @staticmethod
    async def _report(move: Awaitable[ClockMove]) -> str:
        try:
            return describe(await move)
        except TestClockError as exc:
            return f"Not moved: {exc}."


def describe(move: ClockMove) -> str:
    """One line for the panel, such as "Test clock +25 h: 1 sent (resume), 2 skipped"."""
    hours = move.offset_after.total_seconds() / 3600
    sent = [o.rule_id or o.kind for o in move.outcomes if o.outcome == "sent"]
    others = len(move.outcomes) - len(sent)
    parts = [f"{len(sent)} sent" + (f" ({', '.join(sent)})" if sent else "")]
    if others:
        parts.append(f"{others} skipped or failed")
    return f"Test clock +{hours:.1f} h: {', '.join(parts)}"


def _require_enabled(settings: Settings) -> None:
    if not settings.test_clock_enabled:
        raise TestClockError("the test clock is off (test_clock_enabled)")
