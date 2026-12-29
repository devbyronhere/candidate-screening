"""Stalled turns retried on stalled_turn_retry_minutes, and turns a restart cut off, run again
by the scheduler (docs/decisions/model-timeouts-and-fallback.md). Fake model, test clock."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlmodel import Session, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.machine import Inbound
from screening.agent.wording import Wording
from screening.conversation import run_stored_turn, store_inbound
from screening.models import DueItem, TurnTrace
from screening.scheduler import run_tick
from screening.stall_retry import STALL_FLAG, queue_interrupted
from screening.store import candidates as store
from screening.store.due import STALL_RETRY
from test_scheduler import NAME, PHONE, World

HOLD = Wording.default().text("hold", "es", "ES")
SORRY = Wording.default().text("stall_resume_prefix", "es", "ES")
GAVE_UP = Wording.default().text("stall_gave_up", "es", "ES")


async def _stall(world: World) -> None:
    """Hello, then a name the model fails to read on every rung."""
    await world.say("hola")
    world.gateway.extractions.append(None)
    result = await world.inbound(NAME, "SM-stall")
    assert result is not None
    assert result.stalled


def _retry_rows(world: World) -> list[DueItem]:
    with Session(world.engine) as session:
        rows = session.exec(select(DueItem).where(DueItem.kind == STALL_RETRY)).all()
        return sorted(rows, key=lambda r: r.id or 0)


def _flags(world: World) -> list[str]:
    with Session(world.engine) as session:
        return store.load_state(session, world.candidate_id).flags


async def test_a_retry_that_works_answers_with_an_apology(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    world.gateway.extractions.append(ex(full_name=NAME))
    outcomes = await world.wait(timedelta(minutes=2))

    assert [o.outcome for o in outcomes if o.kind == STALL_RETRY] == ["sent"]
    bodies = [m.body for m in world.outbound()]
    assert bodies[-2] == HOLD
    assert bodies[-1].startswith(SORRY)
    with Session(engine) as session:
        state = store.load_state(session, world.candidate_id)
        assert state.fields.full_name == NAME
        assert session.exec(select(TurnTrace.stalled)).all() == [False, True, False]
    # The answered retry's history is what the candidate saw when they wrote: no hold line.
    assert world.gateway.extract_requests[-1].message == NAME
    assert {item.kind for item in world.pending()} == {"nudge"}


async def test_retries_that_keep_failing_give_up_and_flag(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    delays = settings.stalled_turn_retry_minutes
    world.gateway.extractions.extend([None] * len(delays))
    sent_before = len(world.outbound())
    await world.wait(timedelta(minutes=max(delays) + 1))

    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["stalled"] * len(delays)
    assert [r.payload["attempt"] for r in _retry_rows(world)] == list(range(1, len(delays) + 1))
    # A failed retry sends nothing, until the last: then one line, once.
    assert [m.body for m in world.outbound()[sent_before:]] == [GAVE_UP]
    assert STALL_FLAG in _flags(world)
    assert world.pending() == []  # no more retries and no nudges; a recruiter takes over
    with Session(engine) as session:
        assert STALL_FLAG in store.get_candidate(session, world.candidate_id).flags


async def test_a_stalled_turn_gets_no_silence_nudge(engine, settings):
    """They are waiting on us, not quiet: no nudge while retries run, or after giving up."""
    world = World(engine, settings)
    await world.say("hola")  # plans a silence nudge
    assert {item.kind for item in world.pending()} == {"nudge"}
    world.gateway.extractions.append(None)
    await world.inbound(NAME, "SM-stall")
    assert {item.kind for item in world.pending()} == {STALL_RETRY}
    world.gateway.extractions.extend([None] * len(settings.stalled_turn_retry_minutes))
    sent_before = len(world.outbound())
    outcomes = await world.wait(timedelta(hours=3))  # past the silence nudge's time

    assert not [o for o in outcomes if o.kind == "nudge"]
    assert [m.body for m in world.outbound()[sent_before:]] == [GAVE_UP]
    assert world.pending() == []


async def _fail_every_retry(world: World) -> None:
    delays = world.settings.stalled_turn_retry_minutes
    world.gateway.extractions.extend([None] * len(delays))
    await world.wait(timedelta(minutes=max(delays) + 1))


async def test_the_give_up_line_is_in_the_candidates_language(engine, settings):
    world = World(engine, settings)
    await world.say("hello", language="en")
    world.gateway.extractions.append(None)
    await world.inbound(NAME, "SM-stall")
    await _fail_every_retry(world)
    assert world.outbound()[-1].body == Wording.default().text("stall_gave_up", "en", "ES")


async def test_running_the_last_retry_again_does_not_send_the_line_twice(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    await _fail_every_retry(world)
    last = _retry_rows(world)[-1]
    sent_before = len(world.outbound())
    await run_stored_turn(engine, int(last.payload["message_id"]), gateway=world.gateway,
                          senders=world.senders, settings=settings, clock=world.clock,
                          retry_item_id=last.id)  # fmt: skip
    await world.tick()
    assert len(world.outbound()) == sent_before


async def test_a_crash_after_the_save_loses_the_line_rather_than_doubling_it(
    engine, settings, monkeypatch
):
    world = World(engine, settings)
    await _stall(world)
    world.gateway.extractions.extend([None] * len(settings.stalled_turn_retry_minutes))

    async def crash(*args, **kwargs):
        raise RuntimeError("the app stopped here")

    with monkeypatch.context() as patch:
        patch.setattr("screening.conversation._send_and_record", crash)
        await world.wait(timedelta(minutes=20))
    assert STALL_FLAG in _flags(world)
    await world.wait(timedelta(minutes=20))
    assert GAVE_UP not in [m.body for m in world.outbound()]


async def test_a_second_give_up_while_still_flagged_says_nothing_new(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    await _fail_every_retry(world)
    world.gateway.extractions.append(None)
    await world.inbound("¿hola?", "SM-again")
    await _fail_every_retry(world)
    assert [m.body for m in world.outbound()].count(GAVE_UP) == 1


async def test_no_give_up_line_once_the_window_has_closed(engine):
    """Free text can't go after 24 h. The flag is kept, so a recruiter still sees them."""
    settings = make_settings(stalled_turn_retry_minutes=[25 * 60])
    world = World(engine, settings)
    await _stall(world)
    sent_before = len(world.outbound())
    await world.wait(timedelta(hours=26))
    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["window_closed"]
    assert len(world.outbound()) == sent_before
    assert STALL_FLAG in _flags(world)


async def test_a_retry_that_works_plans_nudges_from_its_reply(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    world.gateway.extractions.append(ex(full_name=NAME))
    await world.wait(timedelta(minutes=2))
    outcomes = await world.wait(timedelta(hours=2))

    assert [o.rule_id for o in outcomes if o.kind == "nudge" and o.outcome == "sent"] == ["silence"]


async def test_a_later_message_that_works_clears_the_flag(engine):
    settings = make_settings(stalled_turn_retry_minutes=[])
    world = World(engine, settings)
    await _stall(world)
    assert STALL_FLAG in _flags(world)  # no retries configured: flagged and told at once
    assert [m.body for m in world.outbound()[-2:]] == [HOLD, GAVE_UP]
    await world.say(NAME, full_name=NAME)
    assert STALL_FLAG not in _flags(world)


async def test_running_a_retry_twice_sends_once(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    (row,) = _retry_rows(world)
    assert row.id is not None
    world.advance(timedelta(minutes=1))
    world.gateway.extractions.extend([ex(full_name=NAME), ex(full_name=NAME)])
    message_id = int(row.payload["message_id"])
    for _ in range(2):
        await run_stored_turn(engine, message_id, gateway=world.gateway, senders=world.senders,
                              settings=settings, clock=world.clock,
                              retry_item_id=row.id)  # fmt: skip
    await world.tick()

    assert sum(m.body.startswith(SORRY) for m in world.outbound()) == 1
    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["sent"]


async def test_a_retry_sees_the_redacted_message_and_still_explains(engine, settings):
    world = World(engine, settings)
    await world.start()
    world.gateway.extractions.append(None)
    await world.inbound("sí, mi DNI es 00000000T", "SM-stall")
    world.gateway.extractions.append(ex(age_18_plus=True))
    await world.wait(timedelta(minutes=2))

    assert world.gateway.extract_requests[-1].message == "sí, mi DNI es [ID number removed]"
    assert "enlace seguro" in world.outbound()[-1].body


async def test_a_new_message_before_the_retry_supersedes_it(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    world.advance(timedelta(seconds=30))
    await world.say("Lucía Ferrer Gil, perdona", full_name=NAME)
    sent_before = len(world.outbound())
    await world.wait(timedelta(minutes=20))

    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["superseded"]
    assert not any(m.body.startswith(SORRY) for m in world.outbound()[sent_before:])


async def test_a_stored_message_with_no_turn_yet_supersedes_the_retry(engine, settings):
    """Its own turn is about to run, so the old message must not be answered first."""
    world = World(engine, settings)
    await _stall(world)
    store_inbound(engine, phone=PHONE, inbound=Inbound(text="¿hola?"), twilio_sid="SM-new",
                  settings=settings, clock=world.clock)  # fmt: skip
    sent_before = len(world.outbound())
    await world.wait(timedelta(minutes=2))

    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["superseded"]
    assert len(world.outbound()) == sent_before


async def test_a_turn_cut_off_by_a_restart_runs_at_start_up(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    # Stored by the webhook, then the app stopped before the turn ran: no trace, no reply.
    message_id = store_inbound(engine, phone=PHONE, inbound=Inbound(text=NAME),
                               twilio_sid="SM-cut", settings=settings,
                               clock=world.clock)  # fmt: skip
    assert message_id is not None
    world.advance(timedelta(minutes=3))

    assert queue_interrupted(engine, settings, world.clock) == [message_id]
    assert queue_interrupted(engine, settings, world.clock) == []  # already queued
    world.gateway.extractions.append(ex(full_name=NAME))
    outcomes = await world.tick()

    assert [o.outcome for o in outcomes if o.kind == STALL_RETRY] == ["sent"]
    assert world.outbound()[-1].body.startswith(SORRY)
    with Session(engine) as session:
        assert store.load_state(session, world.candidate_id).fields.full_name == NAME
        assert store.turn_ran(session, message_id)
    assert queue_interrupted(engine, settings, world.clock) == []


async def test_a_restart_answers_the_newest_message_past_a_waiting_retry(engine, settings):
    """An older message was waiting for its retry when the newer one was cut off."""
    world = World(engine, settings)
    await _stall(world)
    newest = store_inbound(engine, phone=PHONE, inbound=Inbound(text=NAME), twilio_sid="SM-cut",
                           settings=settings, clock=world.clock)  # fmt: skip
    assert queue_interrupted(engine, settings, world.clock) == [newest]
    world.gateway.extractions.append(ex(full_name=NAME))
    await world.wait(timedelta(minutes=20))

    assert sorted(r.payload["outcome"] for r in _retry_rows(world)) == ["sent", "superseded"]
    with Session(engine) as session:
        assert store.load_state(session, world.candidate_id).fields.full_name == NAME


class _BrokenGateway(FakeGateway):
    async def extract(self, request, budget_seconds):
        raise RuntimeError("database is locked")


async def test_a_turn_that_raises_is_retried(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    working = world.gateway
    world.gateway = _BrokenGateway()
    with pytest.raises(RuntimeError):
        await world.inbound(NAME, "SM-crash")
    world.gateway = working
    working.extractions.append(ex(full_name=NAME))
    await world.wait(timedelta(minutes=2))

    assert world.outbound()[-1].body.startswith(SORRY)
    with Session(engine) as session:
        assert store.load_state(session, world.candidate_id).fields.full_name == NAME


async def test_a_turn_that_keeps_raising_ends_with_a_flag_and_one_line(engine, settings):
    world = World(engine, settings)
    await world.say("hola")
    world.gateway = _BrokenGateway()
    with pytest.raises(RuntimeError):
        await world.inbound(NAME, "SM-crash")
    await world.wait(timedelta(minutes=max(settings.stalled_turn_retry_minutes) + 1))

    tries = len(settings.stalled_turn_retry_minutes)
    assert [r.payload["outcome"] for r in _retry_rows(world)] == ["error"] * tries
    assert STALL_FLAG in _flags(world)
    assert world.outbound()[-1].body == GAVE_UP


async def test_a_give_up_line_that_is_the_first_message_says_it_is_an_ai(engine, settings):
    world = World(engine, settings)
    world.gateway = _BrokenGateway()
    with pytest.raises(RuntimeError):
        await world.inbound("hola", "SM-crash")
    with Session(engine) as session:
        world._candidate_id = session.exec(select(DueItem.candidate_id)).one()
    await world.wait(timedelta(minutes=max(settings.stalled_turn_retry_minutes) + 1))
    (only,) = world.outbound()
    assert "(IA)" in only.body
    assert only.body.endswith(GAVE_UP)


async def test_a_tick_without_the_model_leaves_the_retry_waiting(engine, settings):
    world = World(engine, settings)
    await _stall(world)
    world.advance(timedelta(minutes=2))
    await run_tick(engine, settings, world.clock, world.senders)  # the test clock panel
    (row,) = _retry_rows(world)
    assert row.done_at is None
