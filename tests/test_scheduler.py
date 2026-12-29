"""Inbound turns, the scheduler tick and the test clock, on a real SQLite file with a fake model.

The goes-quiet tests follow evals/scenarios/goes-quiet-and-returns.yaml: two free nudges and one
template, then nothing; a reply opens a new window with its own nudges and a one-line recap.
"""

from __future__ import annotations

import asyncio
import itertools
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.extraction import ShiftGrid
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.agent.wording import Wording
from screening.clock import Clock, FixedClock
from screening.clock_control import (
    EngineClockPanel,
    TestClockError,
    jump,
    jump_to_next_event,
    reset,
)
from screening.conversation import InboundResult, handle_inbound, run_stored_turn, store_inbound
from screening.db import session_scope
from screening.models import DueItem, Event, Message, TurnTrace
from screening.scheduler import (
    TickOutcome,
    make_senders,
    run_tick,
    scheduler_lifespan,
    start_scheduler,
)
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
)
from screening.settings import Settings
from screening.store import candidates as store
from screening.store.clock_offset import database_clock, get_offset
from screening.store.due import next_due, pending_for
from screening.vocab import Status

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
PHONE = "whatsapp:+34600000013"
NAME = "Lucía Ferrer Gil"


class World:
    """One candidate, a fake model, recording senders and a clock, driven turn by turn."""

    def __init__(self, engine, settings: Settings, clock: Clock | None = None) -> None:
        self.engine = engine
        self.settings = settings
        self.clock = clock or FixedClock(T0)
        self.gateway = FakeGateway()
        self.text_sender = RecordingSender()
        self.senders = Senders(text=self.text_sender, template=SimulatedTemplateSender(settings))
        self._sids = itertools.count(1)
        self._candidate_id: int | None = None

    @property
    def candidate_id(self) -> int:
        """The candidate's id. Only known once they have sent a first message."""
        assert self._candidate_id is not None
        return self._candidate_id

    async def say(self, text: str = "hola", sid: str | None = None, **fields) -> InboundResult:
        self.gateway.extractions.append(ex(**fields))
        result = await self.inbound(text, sid or f"SM{next(self._sids)}")
        assert result is not None
        self._candidate_id = result.candidate_id
        return result

    async def inbound(self, text: str, sid: str | None) -> InboundResult | None:
        return await handle_inbound(
            self.engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=sid,
            gateway=self.gateway, senders=self.senders, settings=self.settings, clock=self.clock,
        )  # fmt: skip

    async def start(self) -> None:
        """Two turns: hello, then the name. The candidate is now at the age question."""
        await self.say("hola")
        self.advance(timedelta(minutes=1))
        await self.say(NAME, full_name=NAME)

    def advance(self, delta: timedelta) -> None:
        assert isinstance(self.clock, FixedClock)
        self.clock.advance(delta)

    async def wait(self, delta: timedelta) -> list[TickOutcome]:
        """Let time pass with the scheduler ticking at every due time, as the real one would."""
        target = self.clock.now() + delta
        outcomes: list[TickOutcome] = []
        while (item := self._next()) is not None and item.due_at <= target:
            self.advance(max(item.due_at - self.clock.now(), timedelta(0)))
            outcomes += await self.tick()
        self.advance(target - self.clock.now())
        return outcomes + await self.tick()

    async def tick(self) -> list[TickOutcome]:
        return await run_tick(self.engine, self.settings, self.clock, self.senders, self.gateway)

    def _next(self) -> DueItem | None:
        with Session(self.engine) as session:
            return next_due(session)

    def state(self) -> CandidateState:
        with Session(self.engine) as session:
            return store.load_state(session, self.candidate_id)

    def pending(self) -> list[DueItem]:
        with Session(self.engine) as session:
            return pending_for(session, self.candidate_id)

    def outbound(self) -> list[Message]:
        with Session(self.engine) as session:
            return [m for m in store.transcript(session, self.candidate_id) if m.direction == "out"]

    def last_inbound_at(self) -> datetime:
        with Session(self.engine) as session:
            at = store.get_candidate(session, self.candidate_id).last_inbound_at
        assert at is not None
        return at


def _sent(outcomes: list[TickOutcome], phase: str) -> list[str]:
    return [o.rule_id or "" for o in outcomes if o.outcome == "sent" and o.phase == phase]


# The three goes-quiet branches


async def test_back_within_the_window_gets_one_nudge_and_a_recap(engine, settings):
    world = World(engine, settings)
    await world.start()
    outcomes = await world.wait(timedelta(hours=3))
    assert _sent(outcomes, "in_window") == ["silence"]
    assert _sent(outcomes, "outside_window") == []
    # It asks the pending question again, so a bare "sí" back is the answer to it.
    assert world.outbound()[-1].body == "¡Sigamos, Lucía! ¿Tienes 18 años o más?"

    await world.say("Perdona, se me fue el santo al cielo", age_18_plus=True)
    assert world.gateway.reply_requests[-1].step["returning"] is True
    back = world.last_inbound_at()
    assert [(n.payload["rule_id"], n.due_at - back) for n in world.pending()] == [
        ("silence", timedelta(minutes=60)),
        ("before_close", timedelta(hours=22)),
        ("resume", timedelta(hours=25)),
    ]


async def test_back_after_the_window_gets_two_free_nudges_and_one_template(engine, settings):
    world = World(engine, settings)
    await world.start()
    quiet_from = world.last_inbound_at()
    outcomes = await world.wait(timedelta(hours=30))
    assert _sent(outcomes, "in_window") == ["silence", "before_close"]
    assert _sent(outcomes, "outside_window") == ["resume"]

    template = world.outbound()[-1]
    assert (template.template, template.status, template.sent_via) == (
        "resume_application", "simulated", "simulated_template",
    )  # fmt: skip
    assert template.cost_usd == settings.template_cost_usd["utility"]
    assert template.created_at - quiet_from == timedelta(hours=25)
    assert "Lucía" in template.body

    await world.say("Hola, sigo interesada", age_18_plus=True)
    assert world.gateway.reply_requests[-1].step["returning"] is True
    assert world.pending()[0].due_at == world.last_inbound_at() + timedelta(minutes=60)
    again = await world.wait(timedelta(hours=3))
    assert _sent(again, "in_window") == ["silence"]


async def test_never_returns_gets_two_free_nudges_and_one_template_then_nothing(engine, settings):
    world = World(engine, settings)
    await world.start()
    outcomes = await world.wait(timedelta(days=7))
    assert _sent(outcomes, "in_window") == ["silence", "before_close"]
    assert _sent(outcomes, "outside_window") == ["resume"]
    assert world.pending() == []
    with Session(engine) as session:
        assert store.get_candidate(session, world.candidate_id).status == Status.IN_PROGRESS


# Why a due nudge is skipped


async def test_a_nudge_planned_before_the_last_message_is_skipped_as_stale(engine, settings):
    world = World(engine, settings)
    await world.start()
    sent_before = len(world.outbound())
    with session_scope(engine) as session:
        session.add(DueItem(kind="nudge", candidate_id=world.candidate_id, due_at=T0,
                            payload={"rule_id": "silence", "phase": "in_window",
                                     "based_on": T0.isoformat()}))  # fmt: skip
    outcomes = await world.tick()
    assert [(o.rule_id, o.outcome) for o in outcomes] == [("silence", "stale")]
    assert len(world.outbound()) == sent_before


async def test_free_nudges_skip_once_the_window_has_closed(engine, settings):
    world = World(engine, settings)
    await world.start()
    world.advance(timedelta(hours=26))  # the app was down: no tick until now
    outcomes = await world.tick()
    assert [(o.rule_id, o.outcome) for o in outcomes] == [
        ("silence", "window_closed"), ("before_close", "window_closed"), ("resume", "sent"),
    ]  # fmt: skip


async def test_two_overdue_nudges_send_only_the_later_one(engine, settings):
    world = World(engine, settings)
    await world.start()
    sent_before = len(world.outbound())
    world.advance(timedelta(hours=23))  # the app was down for both
    outcomes = await world.tick()
    assert [(o.rule_id, o.outcome) for o in outcomes] == [
        ("silence", "overtaken"), ("before_close", "sent"),
    ]  # fmt: skip
    assert len(world.outbound()) == sent_before + 1


async def test_a_message_sent_before_the_question_is_not_its_answer(engine, settings):
    """ "Sí" and "sí, todo bien" sent together: the second arrives before our next question."""
    world = World(engine, settings)
    await world.start()  # asked their age
    ids = [
        store_inbound(engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=sid,
                      settings=settings, clock=world.clock)
        for text, sid in (("Sí", "SM-a"), ("Sí, claro", "SM-b"))
    ]  # fmt: skip
    world.gateway.extractions += [ex(age_18_plus=True), ex(right_to_work="yes")]
    for message_id in ids:
        assert message_id is not None
        await run_stored_turn(engine, message_id, gateway=world.gateway, senders=world.senders,
                              settings=settings, clock=world.clock)  # fmt: skip
    asked = [r.asked and r.asked["id"] for r in world.gateway.extract_requests[-2:]]
    assert asked == ["age_18_plus", None]


async def test_a_late_tap_on_an_older_button_changes_nothing(engine, settings):
    world = World(engine, settings)
    await world.start()
    sender = world.text_sender
    assert [b.id for b in sender.sent[-1].buttons] == ["age_18_plus:yes", "age_18_plus:no"]

    async def tap(sid: str) -> InboundResult:
        result = await handle_inbound(
            engine, phone=PHONE, inbound=Inbound(text="Sí", button_id="age_18_plus:yes"),
            twilio_sid=sid, gateway=world.gateway, senders=world.senders, settings=settings,
            clock=world.clock,
        )  # fmt: skip
        assert result is not None
        return result

    assert (await tap("SM-1st")).step_id == "right_to_work"
    calls = len(world.gateway.extract_requests)
    assert (await tap("SM-2nd")).step_id == "right_to_work"
    assert len(world.gateway.extract_requests) == calls
    with Session(engine) as session:
        assert store.load_state(session, world.candidate_id).fields.right_to_work is None


async def test_a_candidate_with_an_outcome_is_not_nudged(engine, settings):
    world = World(engine, settings)
    await world.start()
    with session_scope(engine) as session:  # a recruiter closes the candidate meanwhile
        row = store.get_candidate(session, world.candidate_id)
        state = store.load_state(session, world.candidate_id)
        state.status = Status.NOT_NOW
        store.save_state(session, row, state, settings, world.clock)
    outcomes = await world.wait(timedelta(hours=2))
    assert [(o.rule_id, o.outcome) for o in outcomes] == [("silence", "not_wanted")]


async def test_opting_out_in_the_chat_drops_the_nudge_plan(engine, settings):
    world = World(engine, settings)
    await world.start()
    assert len(world.pending()) == 3
    await world.say("no me escribas más", opt_out=True)
    assert world.pending() == []


async def test_a_tick_run_twice_sends_once(engine, settings):
    world = World(engine, settings)
    await world.start()
    world.advance(timedelta(minutes=61))
    first, second = await world.tick(), await world.tick()
    assert [o.outcome for o in first] == ["sent"]
    assert second == []


async def test_an_unknown_kind_is_marked_done_and_logged(engine, settings):
    world = World(engine, settings)
    with session_scope(engine) as session:
        session.add(DueItem(kind="mystery", due_at=T0, payload={}))
    assert [o.outcome for o in await world.tick()] == ["unknown_kind"]
    with Session(engine) as session:
        assert session.exec(select(Event.kind)).all() == ["due_item_skipped"]
        assert next_due(session) is None


async def test_a_send_that_raises_is_recorded_as_failed(engine, settings):
    class Broken:
        name = "broken"

        async def send(self, message: Outbound) -> SendResult:
            raise ConnectionError

    world = World(engine, settings)
    await world.start()
    world.senders = Senders(text=Broken(), template=world.senders.template)
    world.advance(timedelta(minutes=61))
    assert [o.outcome for o in await world.tick()] == ["failed"]
    assert (world.outbound()[-1].status, world.outbound()[-1].sent_via) == ("failed", "broken")


# Inbound turns


async def test_a_retried_webhook_runs_no_second_turn(engine, settings):
    world = World(engine, settings)
    await world.say("hola", sid="SM42")
    assert await world.inbound("hola", "SM42") is None
    assert len(world.gateway.extract_requests) == 1
    with Session(engine) as session:
        assert len(store.transcript(session, world.candidate_id)) == 2


async def test_a_short_pause_gets_no_recap(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    world.advance(timedelta(minutes=10))
    await world.say(NAME, full_name=NAME)
    assert world.gateway.reply_requests[-1].step["returning"] is False


async def test_a_stalled_turn_sends_hold_and_leaves_the_state(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    world.gateway.extractions.append(None)  # the model fails all the way
    result = await world.inbound(NAME, "SM99")
    assert result is not None
    assert result.stalled
    assert result.reply == Wording.default().text("hold", "es", "ES")
    with Session(engine) as session:
        state = store.load_state(session, world.candidate_id)
        assert (state.last_step, state.fields.full_name) == ("full_name", None)
        assert session.exec(select(TurnTrace.stalled)).all() == [False, True]
    assert world.outbound()[-1].body == result.reply
    # No nudges while they wait on us: only the first retry of the stalled turn.
    assert [item.kind for item in world.pending()] == ["stall_retry"]


async def test_a_slow_turn_sends_and_stores_the_holding_message(engine):
    settings = make_settings(holding_message_after_seconds=0.01)

    class SlowGateway(FakeGateway):
        async def extract(self, request, budget_seconds):
            await asyncio.sleep(0.05)
            return await super().extract(request, budget_seconds)

    world = World(engine, settings)
    await world.say("hola")
    world.gateway = SlowGateway()
    result = await world.say("eh")
    assert result.holding_sent
    holding = Wording.default().text("holding", "es", "ES")
    assert [m.text for m in world.text_sender.sent][1:] == [holding, result.reply]
    assert [m.body for m in world.outbound()][1:] == [holding, result.reply]


async def test_buttons_come_back_with_the_reply(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    result = await world.say(NAME, full_name=NAME)
    assert result.step_id == "age_18_plus"
    assert result.buttons == ["Sí", "No"]


# Senders and the APScheduler job


def test_make_senders_simulates_templates_and_refuses_without_a_real_sender():
    senders = make_senders(make_settings())
    assert isinstance(senders.template, SimulatedTemplateSender)
    with pytest.raises(RuntimeError, match="simulated_templates"):
        make_senders(make_settings(simulated_templates=False))


async def test_start_scheduler_adds_one_interval_job(engine, settings):
    scheduler = start_scheduler(engine, settings, FixedClock(T0), make_senders(settings))
    try:
        job = scheduler.get_job("due_items_tick")
        assert job is not None
        assert job.trigger.interval == timedelta(seconds=settings.scheduler_tick_seconds)
        assert (job.max_instances, job.coalesce) == (1, True)
    finally:
        scheduler.shutdown(wait=False)


async def test_starting_the_scheduler_queues_a_message_a_restart_cut_off(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    message_id = store_inbound(engine, phone=PHONE, inbound=Inbound(text=NAME),
                               twilio_sid="SM-cut", settings=settings,
                               clock=world.clock)  # fmt: skip
    scheduler = start_scheduler(engine, settings, world.clock, world.senders)
    scheduler.shutdown(wait=False)  # before its first tick: only what start-up queued is there
    assert [n.payload["message_id"] for n in world.pending() if n.kind == "stall_retry"] == [
        message_id
    ]


# The test clock


async def test_test_clock_jumps_fire_each_nudge_in_turn_then_reset(engine, settings):
    world = World(engine, settings, database_clock(engine))
    await world.say("hola")
    await world.say(NAME, full_name=NAME)

    first = await jump(engine, settings, world.senders, 1)
    assert first.offset_after == timedelta(hours=1)
    assert _sent(first.outcomes, "in_window") == ["silence"]

    second = await jump_to_next_event(engine, settings, world.senders)
    assert _sent(second.outcomes, "in_window") == ["before_close"]
    third = await jump_to_next_event(engine, settings, world.senders)
    assert _sent(third.outcomes, "outside_window") == ["resume"]
    assert timedelta(hours=24) < third.offset_after < timedelta(hours=26)
    with pytest.raises(TestClockError, match="nothing is due"):
        await jump_to_next_event(engine, settings, world.senders)

    back = await reset(engine, settings, world.senders)
    assert (back.offset_before, back.offset_after) == (third.offset_after, timedelta(0))


async def test_test_clock_refuses_big_backward_and_disabled_moves(engine, settings):
    senders = make_senders(settings)
    with pytest.raises(TestClockError, match="capped"):
        await jump(engine, settings, senders, settings.test_clock_max_jump_hours + 1)
    with pytest.raises(TestClockError, match="forward"):
        await jump(engine, settings, senders, 0)
    off = make_settings(test_clock_enabled=False)
    for move in (jump(engine, off, senders, 1), jump_to_next_event(engine, off, senders),
                 reset(engine, off, senders)):  # fmt: skip
        with pytest.raises(TestClockError, match="off"):
            await move
    with Session(engine) as session:
        assert get_offset(session) == timedelta(0)


async def test_next_event_beyond_the_cap_is_refused(engine, settings):
    far = database_clock(engine).now() + timedelta(hours=settings.test_clock_max_jump_hours + 1)
    with session_scope(engine) as session:
        session.add(DueItem(kind="nudge", due_at=far, payload={}))
    with pytest.raises(TestClockError, match="capped"):
        await jump_to_next_event(engine, settings, make_senders(settings))


# Adapters for the portal


async def test_clock_panel_reports_each_move_in_one_line(engine, settings):
    world = World(engine, settings, database_clock(engine))
    await world.say("hola")
    await world.say(NAME, full_name=NAME)
    panel = EngineClockPanel(engine, settings, world.senders)
    assert await panel.jump(1) == "Test clock +1.0 h: 1 sent (silence)"
    assert (await panel.next_event()).endswith("1 sent (before_close)")
    assert await panel.reset() == "Test clock +0.0 h: 0 sent"
    assert await panel.jump(settings.test_clock_max_jump_hours + 1) == (
        f"Not moved: a jump is capped at {settings.test_clock_max_jump_hours:g} hours "
        "(test_clock_max_jump_hours)."
    )


async def test_clock_panel_reports_nothing_due_instead_of_raising(engine, settings):
    panel = EngineClockPanel(engine, settings, make_senders(settings))
    assert await panel.next_event() == "Not moved: nothing is due."


async def test_scheduler_lifespan_runs_the_tick_while_the_app_runs(engine, settings):
    world = World(engine, settings)
    await world.start()
    clock = FixedClock(T0 + timedelta(hours=settings.whatsapp_window_hours + 2))
    hook = scheduler_lifespan(engine, settings, clock, world.senders)
    assert world.pending()
    async with hook():
        for _ in range(100):  # the first tick runs at once, in the background
            if not world.pending():
                break
            await asyncio.sleep(0.02)
        assert world.pending() == []
    assert world.outbound()[-1].template is not None  # and it did send


async def test_a_due_row_that_breaks_is_closed_and_its_text_stays_out_of_the_logs(
    engine, settings, monkeypatch, caplog
):
    """The error quotes the nudge, as a database error can: with its values, and a name in it."""
    world = World(engine, settings)
    await world.start()

    def broken(_session, _row, delivery, _clock, _template=None):
        raise RuntimeError(f"could not save {delivery.text}")

    monkeypatch.setattr(store, "record_delivery", broken)
    outcomes = await world.wait(timedelta(hours=settings.whatsapp_window_hours + 2))
    assert outcomes
    assert "error" in {o.outcome for o in outcomes}
    assert world.pending() == []  # closed, so it can't fail again every minute
    assert "RuntimeError" in caplog.text
    assert NAME.split()[0] not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_database_errors_leave_the_values_out(engine):
    with pytest.raises(IntegrityError) as error, session_scope(engine) as session:
        session.add(Message(candidate_id=999, direction="out", body=f"Hola, {NAME}",
                            status="sent", created_at=T0))  # fmt: skip
    assert NAME not in str(error.value)


async def test_an_answer_sent_while_we_repeat_the_question_still_counts(engine, settings):
    world = World(engine, settings)
    await world.start()  # asked their age
    ids = [
        store_inbound(engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=sid,
                      settings=settings, clock=world.clock)
        for text, sid in (("¿Cuánto pagan?", "SM-a"), ("Sí", "SM-b"), ("Sí", "SM-c"))
    ]  # fmt: skip
    world.gateway.extractions += [ex(questions=["¿Cuánto pagan?"]), ex(age_18_plus=True), ex()]
    for message_id in ids:
        assert message_id is not None
        await run_stored_turn(engine, message_id, gateway=world.gateway, senders=world.senders,
                              settings=settings, clock=world.clock)  # fmt: skip
    asked = [r.asked and r.asked["id"] for r in world.gateway.extract_requests[-3:]]
    assert asked == ["age_18_plus", "age_18_plus", None]  # the last one: a different question
    with Session(engine) as session:
        assert store.load_state(session, world.candidate_id).fields.age_18_plus is True


async def test_shutdown_lets_a_running_retry_save_what_it_sent(engine, settings, monkeypatch):
    monkeypatch.setattr("screening.scheduler._tick_lock", asyncio.Lock())  # this test's loop
    world = World(engine, settings)
    store_inbound(engine, phone=PHONE, inbound=Inbound(text="hola"), twilio_sid="SM-cut",
                  settings=settings, clock=world.clock)  # fmt: skip
    sending = asyncio.Event()
    send = world.text_sender.send

    async def slow_send(message):
        result = await send(message)
        sending.set()
        await asyncio.sleep(0.1)  # sent, not saved yet
        return result

    monkeypatch.setattr(world.text_sender, "send", slow_send)
    hook = scheduler_lifespan(engine, settings, world.clock, world.senders, world.gateway)
    async with hook():
        await asyncio.wait_for(sending.wait(), timeout=5)
    with Session(engine) as session:
        assert [m.direction for m in session.exec(select(Message)).all()] == ["in", "out"]
    async with hook():  # the next start has nothing left to send
        await asyncio.sleep(0.1)
    assert len(world.text_sender.sent) == 1


async def _to_qualified(world: World) -> None:
    await world.say(full_name=NAME, age_18_plus=True, right_to_work="yes", location_text="28010")
    await world.say(store_choice="all")
    await world.say(own_vehicle=True, vehicle_type="motorbike", licence_class="A1",
                    insured_for_rider="yes", availability="weekends",
                    preferred_schedule="flexible", start_date_text="now", experience_years=0,
                    shift_grid=ShiftGrid(mon=None, tue=None, wed=None, thu=None, fri=None,
                                         sat=["dinner"], sun=None))  # fmt: skip
    await world.say("sí")
    await world.say("sí")
    assert world.state().status == Status.QUALIFIED


def _outcome_changes(world: World) -> list[dict]:
    with session_scope(world.engine) as session:
        rows = session.exec(select(Event).where(Event.kind == "outcome_changed")).all()
        return [row.detail for row in rows]


async def test_an_outcome_that_changes_is_logged_with_the_old_and_new_status(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    asked = await world.say("Al final no tengo carnet", licence_held=False)
    assert asked.step_id == "plan_to_fix.licence"
    assert _outcome_changes(world) == []  # nothing decided yet
    await world.say("no")
    assert world.state().status == Status.NOT_ELIGIBLE
    assert _outcome_changes(world) == [
        {"from": "qualified", "to": "not_eligible", "reason": "no_licence"}
    ]


async def test_after_stop_a_changed_answer_is_saved_and_nothing_is_sent(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.inbound("STOP", "SM-stop")  # read by code, so no extraction is used up
    sent = len(world.text_sender.sent)
    world.gateway.extractions.append(ex(licence_held=False))
    assert await world.inbound("Ya no tengo carnet", "SM-after-stop") is None
    assert len(world.text_sender.sent) == sent
    assert world.state().status == Status.NOT_NOW
    assert _outcome_changes(world) == [
        {"from": "qualified", "to": "not_now", "reason": "no_licence"}
    ]


async def test_once_a_recruiter_has_decided_a_changed_answer_is_only_flagged(
    engine, settings, monkeypatch
):
    asked_about: list[int] = []

    def decided(session: Session, candidate_id: int) -> bool:
        asked_about.append(candidate_id)
        return True

    monkeypatch.setattr("screening.store.outcome_changes.has_decided", decided)
    world = World(engine, settings)
    await _to_qualified(world)
    await world.say("Al final no tengo carnet", licence_held=False)
    assert set(asked_about) == {world.candidate_id}
    assert world.state().status == Status.QUALIFIED
    assert "answers_changed_after_outcome" in world.state().flags
    assert _outcome_changes(world) == []


async def test_a_verified_candidate_keeps_the_status_and_is_flagged(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    with session_scope(world.engine) as session:
        row = store.get_candidate(session, world.candidate_id)
        state = store.load_state(session, world.candidate_id)
        state.status = Status.VERIFIED
        store.save_state(session, row, state, world.settings, world.clock)
    await world.say("Al final no tengo carnet", licence_held=False)
    assert world.state().status == Status.VERIFIED
    assert "answers_changed_after_outcome" in world.state().flags
    assert _outcome_changes(world) == []
