"""STOP has to work whatever the model does (docs/decisions/logging-security-privacy.md).

The model fails on every call here, unless a test says it's back.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sqlmodel import Session, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.common_answers import CommonAnswers, asks_to_stop
from screening.agent.machine import Inbound
from screening.agent.state import UNREAD_FLAG, CandidateState
from screening.agent.wording import Wording
from screening.conversation import handle_inbound, run_stored_turn, store_inbound
from screening.models import Event
from screening.stall_retry import STALL_FLAG, queue_interrupted
from screening.store import candidates as store
from test_after_the_outcome import _events
from test_scheduler import NAME, PHONE, World, _to_qualified

LOCALES = [("+34600000013", "es", "STOP"), ("+34600000013", "es", "Dame de baja, por favor"),
           ("+525500000013", "es", "Baja"), ("+525500000013", "es", "dejen de escribirme!!"),
           ("+34600000013", "en", "unsubscribe"),
           ("+525500000013", "en", "Please stop")]  # fmt: skip
GOODBYE = {
    "es": "Hecho, no te escribiremos más ni guardaremos tus datos para otras ofertas.",
    "en": "Done. We won't message you again or keep your details for other openings.",
}


class DownGateway(FakeGateway):
    """Every call fails, as when Claude is down or times out."""

    async def extract(self, request, budget_seconds):
        self.extractions = [None]
        return await super().extract(request, budget_seconds)

    async def reply(self, request, budget_seconds):
        self.replies = [None]
        return await super().reply(request, budget_seconds)


def _down(world: World) -> DownGateway:
    world.gateway = DownGateway()
    return world.gateway


def _calls(gateway: FakeGateway) -> int:
    return len(gateway.extract_requests) + len(gateway.reply_requests)


def _new_messages(world: World, since: int) -> list[str]:
    return [m.body for m in world.outbound()[since:]]


async def _silence_for_days(world: World) -> None:
    """Past every retry, both free nudges and the template."""
    await world.wait(timedelta(days=3))


@pytest.mark.parametrize(("phone", "language", "text"), LOCALES)
async def test_a_clear_stop_needs_no_model(engine, settings, monkeypatch, phone, language, text):
    monkeypatch.setattr("test_scheduler.PHONE", f"whatsapp:{phone}")
    world = World(engine, settings)
    await world.say("hola", language=language)
    await world.say(NAME, full_name=NAME, language=language)
    assert len(world.pending()) == 3
    down, sent = _down(world), len(world.outbound())
    await world.inbound(text, "SM-stop")
    state = world.state()
    assert state.country == ("ES" if phone.startswith("+34") else "MX")
    assert state.progress.opted_out
    assert state.fields.keep_me == "no"
    assert world.pending() == []
    assert _calls(down) == 0
    await _silence_for_days(world)
    assert _new_messages(world, sent) == [GOODBYE[language]]


async def test_stop_can_be_the_first_thing_they_say(engine, settings):
    world = World(engine, settings)
    down = _down(world)
    await handle_inbound(engine, phone=PHONE, inbound=Inbound(text="stop"), twilio_sid="SM1",
                         gateway=down, senders=world.senders, settings=settings,
                         clock=world.clock)  # fmt: skip
    assert _calls(down) == 0
    assert len(world.text_sender.sent) == 1
    assert GOODBYE["es"] in world.text_sender.sent[0].text


async def test_stop_works_after_the_outcome(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    status, sent = world.state().status, len(world.outbound())
    down = _down(world)
    await world.inbound("Darme de baja", "SM-stop")
    assert world.state().status == status
    assert world.state().progress.opted_out
    assert _calls(down) == 0
    assert _new_messages(world, sent) == [GOODBYE["es"]]


async def test_stop_cancels_the_retry_of_an_earlier_message(engine, settings):
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound("tengo 25", "SM-stall")
    assert [i.kind for i in world.pending()] == ["stall_retry"]
    sent = len(world.outbound())
    await world.inbound("STOP", "SM-stop")
    assert world.pending() == []
    await _silence_for_days(world)
    assert _new_messages(world, sent) == [GOODBYE["es"]]
    assert STALL_FLAG not in world.state().flags


@pytest.mark.parametrize("model_works", [True, False])
async def test_one_goodbye_whatever_they_write_next(engine, settings, model_works):
    world = World(engine, settings)
    await world.start()
    await world.inbound("STOP", "SM-stop")
    sent = len(world.outbound())
    if not model_works:
        _down(world)
    for n, text in enumerate(("stop", "vale", "¿cuánto pagan?", "por favor no me molestéis más")):
        await world.inbound(text, f"SM-after{n}")
    await _silence_for_days(world)
    assert _new_messages(world, sent) == []


async def test_a_longer_opt_out_is_read_when_the_model_is_back(engine, settings):
    """Until then they only get the holding line for their own message, and no nudge."""
    world = World(engine, settings)
    await world.start()
    _down(world)
    text = "Ya he encontrado trabajo, no quiero que me sigáis escribiendo"
    assert not asks_to_stop(text)
    sent = len(world.outbound())
    await world.inbound(text, "SM-long")
    assert [i.kind for i in world.pending()] == ["stall_retry"]  # the nudge plan is gone
    delays = settings.stalled_turn_retry_minutes
    await world.wait(timedelta(minutes=delays[0]))  # still down
    hold = Wording.default().text("hold", "es", "ES")
    assert _new_messages(world, sent) == [hold]
    world.gateway = FakeGateway([ex(opt_out=True)])
    await world.wait(timedelta(minutes=delays[1]))
    assert world.state().progress.opted_out
    await _silence_for_days(world)
    apology = Wording.default().text("stall_resume_prefix", "es", "ES")
    assert _new_messages(world, sent) == [hold, f"{apology} {GOODBYE['es']}"]


LONG = "Ya he encontrado trabajo, no quiero que me sigáis escribiendo"


@pytest.mark.parametrize("still_down", [True, False], ids=["both-missed", "second-answered"])
async def test_a_longer_opt_out_counts_even_if_they_write_again_first(engine, settings, still_down):
    """The newest message is the one that gets answered, but every one we missed is read."""
    world = World(engine, settings)
    await world.start()
    down = _down(world)
    await world.inbound(LONG, "SM-long")
    await world.inbound("¿Seguís ahí?", "SM-between")
    if still_down:
        await world.inbound("¿Hola?", "SM-newest")
    sent = len(world.outbound())
    # The newest is read first, then the ones that never were, oldest first.
    world.gateway = FakeGateway([ex(), ex(opt_out=True)])
    if still_down:
        await world.wait(timedelta(minutes=settings.stalled_turn_retry_minutes[0]))
    else:
        await world.inbound("¿Hola?", "SM-newest")
    read = [r.message for r in world.gateway.extract_requests]
    assert read == ["¿Hola?", LONG]  # an opt-out settles it, so the rest needn't be read
    assert world.gateway.extract_requests[1].asked is None  # not an answer to the last question
    assert world.state().progress.opted_out
    assert world.state().fields.keep_me == "no"
    assert len(down.extract_requests) >= 2
    await _silence_for_days(world)
    [goodbye] = _new_messages(world, sent)
    assert goodbye.endswith(GOODBYE["es"])


async def test_a_tap_after_a_missed_opt_out_still_reads_it(engine, settings):
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound(LONG, "SM-long")
    world.gateway = FakeGateway([ex(opt_out=True)])
    await handle_inbound(engine, phone=PHONE, inbound=Inbound(text="", pin=(40.4, -3.7)),
                         twilio_sid="SM-pin", gateway=world.gateway, senders=world.senders,
                         settings=settings, clock=world.clock)  # fmt: skip
    assert world.state().progress.opted_out


async def test_a_missed_message_that_is_no_opt_out_is_read_once(engine, settings):
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound("¿Cuánto se tarda?", "SM-missed")
    world.gateway = FakeGateway([ex(age_18_plus=True), ex(age_18_plus=False)])
    await world.inbound("Tengo 25", "SM-newest")
    assert world.state().fields.age_18_plus is True  # only read for an opt-out
    assert not world.state().progress.opted_out
    read = len(world.gateway.extract_requests)
    await world.inbound("vale", "SM-later")
    assert len(world.gateway.extract_requests) == read + 1


async def test_nobody_is_nudged_while_a_message_is_still_unread(engine, settings):
    """It might be an opt-out. They wrote, so they get an answer, and it's read next time."""
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound(LONG, "SM-long")
    world.gateway = FakeGateway([ex(), None])
    await world.inbound("¿Hola?", "SM-again")
    assert not world.state().progress.opted_out
    assert world.pending() == []
    world.gateway = FakeGateway([ex(), ex(opt_out=True)])
    await world.inbound("¿Hay alguien?", "SM-last")
    assert world.state().progress.opted_out


class OneBadMessage(FakeGateway):
    """Reads everything except the messages it's told it can't."""

    def __init__(self, *unreadable: str):
        super().__init__()
        self.unreadable = unreadable

    async def extract(self, request, budget_seconds):
        self.extractions = [None if request.message in self.unreadable else ex()]
        return await super().extract(request, budget_seconds)

    def times_read(self, text: str) -> int:
        return sum(r.message == text for r in self.extract_requests)


async def _tap(world: World, option: str, sid: str) -> None:
    await handle_inbound(world.engine, phone=PHONE, inbound=Inbound(text="Sí", button_id=option),
                         twilio_sid=sid, gateway=world.gateway, senders=world.senders,
                         settings=world.settings, clock=world.clock)  # fmt: skip


async def test_a_tap_on_an_old_button_does_not_lose_a_missed_opt_out(engine, settings):
    world = World(engine, settings)
    await world.start()
    await world.say("Tengo 25", age_18_plus=True)
    _down(world)
    await world.inbound(LONG, "SM-long")
    sent = len(world.outbound())
    world.gateway = FakeGateway([ex(opt_out=True)])
    await _tap(world, "age_18_plus:yes", "SM-old-tap")
    assert world.state().progress.opted_out
    assert world.pending() == []
    await _silence_for_days(world)
    assert _new_messages(world, sent) == [GOODBYE["es"]]


@pytest.mark.parametrize("gave_up", [True, False], ids=["after-the-last-retry", "before-it"])
async def test_a_recruiter_is_told_until_the_missed_message_is_read(engine, settings, gave_up):
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound(LONG, "SM-long")
    if gave_up:
        await world.wait(timedelta(hours=1))
        assert world.state().flags == [STALL_FLAG]
    world.gateway = OneBadMessage(LONG)
    await world.inbound("¿Hola?", "SM-again")
    assert UNREAD_FLAG in world.state().flags
    world.gateway = FakeGateway([ex(), ex()])
    await world.inbound("¿Hay alguien?", "SM-last")
    assert not {UNREAD_FLAG, STALL_FLAG} & set(world.state().flags)
    assert world.pending() != []


async def test_a_longer_opt_out_then_stop_gets_one_goodbye(engine, settings):
    """STOP lands while the longer one is being read, so that reply is dropped."""
    world = World(engine, settings)
    await world.start()
    sent = len(world.outbound())
    stop: list[int | None] = []

    class StopArrives(FakeGateway):
        async def extract(self, request, budget_seconds):
            stop.append(store_inbound(engine, phone=PHONE, inbound=Inbound(text="STOP"),
                                      twilio_sid="SM-stop", settings=settings,
                                      clock=world.clock))  # fmt: skip
            return await super().extract(request, budget_seconds)

    world.gateway = StopArrives([ex(opt_out=True)])
    await world.inbound(LONG, "SM-long")
    assert _new_messages(world, sent) == []
    assert stop[0] is not None
    await run_stored_turn(engine, stop[0], gateway=world.gateway, senders=world.senders,
                          settings=settings, clock=world.clock)  # fmt: skip
    await _silence_for_days(world)
    assert _new_messages(world, sent) == [GOODBYE["es"]]


@pytest.mark.parametrize("tries", [1, 3])
async def test_a_message_that_can_never_be_read_is_left_to_a_recruiter(engine, tries):
    settings = make_settings(missed_message_max_tries=tries)
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound(LONG, "SM-long")
    world.gateway = OneBadMessage(LONG)
    for n in range(tries):
        await world.inbound("¿Hola?", f"SM-{n}")
        assert world.pending() == []
        assert UNREAD_FLAG in world.state().flags
    assert world.gateway.times_read(LONG) == tries
    sent = len(world.outbound())
    await _silence_for_days(world)
    assert _new_messages(world, sent) == []  # it may have asked us to stop
    await _tap(world, "full_name:yes", "SM-old-tap")  # says nothing we can read
    assert world.pending() == []
    await world.inbound("Sigo aquí", "SM-back")
    assert world.gateway.times_read(LONG) == tries
    assert world.pending() != []
    assert UNREAD_FLAG in world.state().flags  # nobody has read it yet
    [event] = _events(world, "missed_message_given_up")
    assert event == {"tries": tries}


async def test_each_missed_message_has_its_own_tries(engine, settings):
    world = World(engine, settings)
    await world.start()
    _down(world)
    await world.inbound(LONG, "SM-long")
    await world.inbound("¿Cuánto se tarda?", "SM-fine")
    world.gateway = OneBadMessage(LONG)
    await world.inbound("¿Hola?", "SM-1")
    await world.inbound("¿Hola?", "SM-2")
    assert world.gateway.times_read("¿Cuánto se tarda?") == 1  # read once, so not again
    assert world.gateway.times_read(LONG) == 2
    world.gateway = FakeGateway([ex(), ex(opt_out=True)])
    await world.inbound("¿Hola?", "SM-3")
    assert world.state().progress.opted_out
    assert UNREAD_FLAG not in world.state().flags


async def test_no_nudge_goes_out_if_the_model_never_comes_back(engine, settings):
    world = World(engine, settings)
    await world.start()
    _down(world)
    sent = len(world.outbound())
    await world.inbound("Ya he encontrado trabajo, no quiero que me sigáis escribiendo", "SM-long")
    await _silence_for_days(world)
    texts = [Wording.default().text(key, "es", "ES") for key in ("hold", "stall_gave_up")]
    assert _new_messages(world, sent) == texts
    assert STALL_FLAG in world.state().flags  # a recruiter reads it


async def test_stop_during_a_running_turn_drops_that_turns_reply(engine, settings):
    world = World(engine, settings)
    await world.start()
    reading, go = asyncio.Event(), asyncio.Event()

    class Slow(FakeGateway):
        async def extract(self, request, budget_seconds):
            reading.set()
            await go.wait()
            return await super().extract(request, budget_seconds)

    world.gateway = Slow([ex(age_18_plus=True)])
    sent = len(world.outbound())
    first = asyncio.create_task(world.inbound("tengo 25", "SM-slow"))
    await reading.wait()
    second = asyncio.create_task(world.inbound("STOP", "SM-stop"))
    await asyncio.sleep(0)
    go.set()
    await asyncio.gather(first, second)
    assert _new_messages(world, sent) == [GOODBYE["es"]]
    state = world.state()
    assert state.progress.opted_out
    assert state.fields.age_18_plus is True  # what they told us is still saved
    assert world.pending() == []


async def test_no_holding_line_after_stop(engine, settings):
    world = World(engine, settings.model_copy(update={"holding_message_after_seconds": 0}))
    await world.start()
    await world.inbound("STOP", "SM-stop")
    sent = len(world.outbound())

    class Slow(FakeGateway):
        async def extract(self, request, budget_seconds):
            await asyncio.sleep(0.05)
            return await super().extract(request, budget_seconds)

    world.gateway = Slow()
    await world.inbound("vale", "SM-after")
    assert _new_messages(world, sent) == []


async def test_stop_is_saved_with_the_message_even_if_its_turn_never_runs(engine, settings):
    """The app stopped before the turn, then they wrote again: the first message is never answered,
    and it still counts."""
    world = World(engine, settings)
    await world.start()
    sent = len(world.outbound())
    assert store_inbound(engine, phone=PHONE, inbound=Inbound(text="STOP"), twilio_sid="SM-stop",
                         settings=settings, clock=world.clock) is not None  # fmt: skip
    assert world.state().progress.opted_out
    assert world.pending() == []
    queue_interrupted(engine, settings, world.clock)
    _down(world)
    await world.inbound("hola?", "SM-again")
    await _silence_for_days(world)
    assert _new_messages(world, sent) == []


async def test_a_stop_found_after_the_window_closed_is_saved_and_not_flagged(engine, settings):
    world = World(engine, settings)
    await world.start()
    sent = len(world.outbound())
    message_id = store_inbound(engine, phone=PHONE, inbound=Inbound(text="STOP"),
                               twilio_sid="SM-stop", settings=settings,
                               clock=world.clock)  # fmt: skip
    assert message_id is not None
    queue_interrupted(engine, settings, world.clock)
    world.advance(timedelta(hours=30))
    await world.tick()
    assert _new_messages(world, sent) == []
    assert world.state().progress.opted_out
    assert STALL_FLAG not in world.state().flags


async def test_a_repeated_webhook_and_turn_say_goodbye_once(engine, settings):
    world = World(engine, settings)
    await world.start()
    sent = len(world.outbound())
    await world.inbound("STOP", "SM-stop")
    await world.inbound("STOP", "SM-stop")
    with Session(engine) as session:
        stop = [m for m in store.transcript(session, world.candidate_id) if m.body == "STOP"]
        assert len(stop) == 1
        assert stop[0].id is not None
        events = session.exec(select(Event).where(Event.kind == "opted_out")).all()
        assert len(events) == 1
    await run_stored_turn(engine, stop[0].id, gateway=world.gateway, senders=world.senders,
                          settings=settings, clock=world.clock)  # fmt: skip
    assert _new_messages(world, sent) == [GOODBYE["es"]]


async def test_a_question_beside_an_opt_out_gets_only_the_goodbye(engine, settings):
    world = World(engine, settings)
    await world.start()
    sent = len(world.outbound())
    world.gateway.extractions.append(ex(opt_out=True, questions=["¿Me podéis borrar?"]))
    await world.inbound("Dejad de escribirme ya, ¿me podéis borrar?", "SM-stop")
    assert _new_messages(world, sent) == [GOODBYE["es"]]


@pytest.mark.parametrize(
    "text",
    ["para", "Para, ¿qué moto?", "no", "nunca", "alto", "cancelar", "no me interesa", "¿stop?",
     "Vivo en Baja California", "stop, that's the wrong country", "la baja", "nada", "ya no",
     "me dieron de baja en Glovo"],
)  # fmt: skip
def test_anything_that_could_be_an_answer_is_left_to_the_model(text):
    assert not asks_to_stop(text)


def test_no_stop_phrase_is_an_answer_to_any_question():
    phrases = CommonAnswers.default().phrases
    for text in phrases["any_step"]["stop"]:
        assert asks_to_stop(text)
        assert [s for s in phrases if CommonAnswers.default().meaning(s, text)] == ["any_step"]


def test_candidates_saved_before_this_still_load():
    old = CandidateState(phone=PHONE, country="ES", language="es").model_dump(mode="json")
    del old["progress"]["goodbye_sent"]
    assert CandidateState.model_validate(old).progress.goodbye_sent is False
