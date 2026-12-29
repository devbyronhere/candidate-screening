"""What someone writes once they've had their outcome: a changed answer, a question, a what-if, a
new address, or STOP halfway through (docs/decisions/outcomes-and-statuses.md)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlmodel import select

from conftest import TODAY, ex
from fakes import FakeGateway
from screening.agent.machine import Inbound, apply_extraction, record_opt_out
from screening.agent.state import Gate, PlanAnswer
from screening.db import session_scope
from screening.models import Event
from screening.vocab import Reason, Status
from test_machine import _qualified, _to_keep_me
from test_scheduler import World, _outcome_changes, _to_qualified
from test_turn import SKIPPED, _turn

FLAG = "answers_changed_after_outcome"


def _events(world: World, kind: str) -> list[dict]:
    with session_scope(world.engine) as session:
        return [e.detail for e in session.exec(select(Event).where(Event.kind == kind)).all()]


@pytest.mark.parametrize(
    "text",
    ["Al final no tengo carnet, ¿pasa algo?", "Al final no tengo carnet ¿pasa algo?",
     "I've no licence after all, is that a problem?", "Y sí, al final no tengo carnet",
     "y si, la verdad es que no tengo carnet", "¿Y si ya no lo tengo? Lo perdí ayer",
     "Hola, no tengo carnet al final. ¿Qué hago ahora?"],
)  # fmt: skip
def test_a_changed_answer_counts_beside_a_question(settings, text):
    chat = _qualified(settings)
    assert chat.say(text=text, licence_held=False).id == "plan_to_fix.licence"


@pytest.mark.parametrize(
    "text",
    ["Vale, ¿y si no tuviera carnet?", "Una pregunta: ¿puedo seguir sin carnet?",
     "Si pierdo el carnet, ¿qué pasa?", "If I lose my licence, what happens?",
     "What if I lose my licence, can I still work?", "Hola, ¿qué pasa si no tengo licencia?",
     "Y si no tuviera carnet, qué pasaría", "So what if I had no licence?"],
)  # fmt: skip
def test_a_pure_question_or_what_if_changes_nothing(settings, text):
    """Even when the model reads an answer into it."""
    chat = _qualified(settings)
    chat.say(text=text, licence_held=False)
    assert (chat.state.status, chat.state.fields.licence_class) == (Status.QUALIFIED, "A1")


async def test_a_changed_answer_with_a_question_gets_both(settings):
    """The change is taken, and the question goes to the reply so it's answered too."""
    state = _qualified(settings).state
    asks = ex(licence_held=False, questions=["¿pasa algo?"])
    gateway = FakeGateway([asks], [None])
    result = await _turn(state, "Al final no tengo carnet, ¿pasa algo?", gateway, settings)
    assert result.step is not None
    assert result.step.id == "plan_to_fix.licence"
    assert gateway.reply_requests[0].they_asked == ["¿pasa algo?"]
    assert "Eso te lo dirá un reclutador." in result.text


@pytest.mark.parametrize("language", ["es", "en"])
async def test_a_question_beside_a_change_is_answered_in_a_pre_written_outcome_too(
    settings, language
):
    chat = _qualified(settings, language=language)
    chat.say(licence_held=False)
    asks = ex(plan_has_plan=False, questions=["?"])
    result = await _turn(chat.state, "No, ¿pasa algo?", FakeGateway([asks]), settings)
    assert result.state.status == Status.NOT_ELIGIBLE
    said = {"es": "Eso te lo dirá un reclutador.", "en": "A recruiter will answer that for you."}
    assert result.text.startswith(said[language])
    assert len(result.text) <= settings.reply_max_chars_by_step["outcome_with_tip"]


def test_a_yes_beside_a_question_answers_the_keep_me_question(settings):
    chat = _to_keep_me(settings)
    text = "Sí, ¿cuánto tiempo los guardáis?"
    chat.say(text=text, keep_me="yes", questions=["¿Cuánto tiempo?"])
    assert chat.state.fields.keep_me == "yes"


def test_a_sooner_start_is_compared_with_the_outcome_they_were_told(settings):
    """Told not now for a start 60 days away. Weeks later that date is in range, but nobody has
    told them so."""
    chat = _to_keep_me(settings)
    chat.say(keep_me="yes")
    chat.today = TODAY + timedelta(days=40)
    chat.say(text="hola de nuevo")
    assert chat.state.status == Status.NOT_NOW  # no answer changed
    step = chat.say(text="Puedo empezar ya", start_date_text="ya")
    assert (step.kind, chat.state.status) == ("outcome", Status.QUALIFIED)


def test_a_sooner_start_is_flagged_once_a_recruiter_has_decided(settings):
    chat = _to_keep_me(settings)
    later = TODAY + timedelta(days=40)
    decided: frozenset[Gate] = frozenset({"start_date"})
    apply_extraction(chat.state, ex(start_date_text="ya"), Inbound(), settings, later, decided)
    assert chat.state.status == Status.NOT_NOW
    assert FLAG in chat.state.flags


def test_a_new_address_near_other_stores_asks_for_the_stores_again(settings):
    chat = _qualified(settings)
    step = chat.say(text="Me he mudado, ahora 28013", location_text="28013")
    assert (step.id, step.kind) == ("store_choice", "ask")
    step = chat.say(button="store_all")
    assert (step.id, step.kind, chat.state.status) == ("upload", "outcome", Status.QUALIFIED)
    assert chat.state.fields.stores_chosen == "all"
    assert FLAG not in chat.state.flags


async def test_the_same_outcome_after_a_new_address_is_no_change_in_the_log(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.say("Me he mudado al 28013", location_text="28013")
    await world.say("todas")
    assert world.state().status == Status.QUALIFIED
    assert _outcome_changes(world) == []


async def test_a_new_address_after_stop_is_only_marked_for_the_recruiter(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.inbound("STOP", "SM-stop")
    sent = len(world.outbound())
    world.gateway.extractions.append(ex(location_text="28013"))
    assert await world.inbound("Me he mudado al 28013", "SM-after") is None
    assert len(world.outbound()) == sent
    assert world.state().status == Status.QUALIFIED
    assert "incomplete:stores_chosen" in world.state().flags


async def test_a_slip_put_right_is_not_logged_as_a_change(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.say("Al final no tengo carnet", licence_held=False)
    await world.say("Perdona, sí tengo el A1", licence_class="A1")
    assert world.state().status == Status.QUALIFIED
    assert _outcome_changes(world) == []


async def test_a_new_reason_for_the_same_status_is_logged(engine, settings):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.say("Ya no tengo carnet", licence_held=False)
    await world.say("no")
    await world.say("Tengo el A1, pero no seguro", licence_class="A1", insured_for_rider="no")
    await world.say("No", insured_for_rider="no")
    await world.say("no")
    assert world.state().reason == Reason.NOT_INSURED
    assert [(c["from"], c["to"], c["reason"]) for c in _outcome_changes(world)] == [
        ("qualified", "not_eligible", "no_licence"),
        ("not_eligible", "not_eligible", "not_insured"),
    ]


@pytest.mark.parametrize("said", [{"text": "STOP"}, {"text": "Dejad ya de darme la lata"}])
async def test_stop_while_the_chat_is_open_again_keeps_the_last_outcome(engine, settings, said):
    world = World(engine, settings)
    await _to_qualified(world)
    await world.say("Al final no tengo carnet", licence_held=False)
    assert world.state().status == Status.IN_PROGRESS
    if said["text"] != "STOP":
        world.gateway.extractions.append(ex(opt_out=True))
    await world.inbound(said["text"], "SM-stop")
    state = world.state()
    assert state.progress.opted_out
    assert (state.status, state.progress.outcome_told) == (Status.QUALIFIED, True)
    assert FLAG in state.flags  # their answers say otherwise, so a recruiter looks
    assert _events(world, "outcome_kept") == [{"status": "qualified", "reason": None}]
    assert _outcome_changes(world) == []
    # What they say after that is still worked out, saved and logged, with no message.
    world.gateway.extractions.append(ex(plan_has_plan=False))
    assert await world.inbound("Y no me lo voy a sacar", "SM-after") is None
    assert world.state().status == Status.NOT_ELIGIBLE
    assert len(_outcome_changes(world)) == 1


def test_the_kept_outcome_has_its_reasons_and_date(settings):
    chat = _to_keep_me(settings)
    before = chat.state.model_copy(deep=True)
    assert chat.say(insured_for_rider="no", text="No tengo seguro").id == "insured_for_rider"
    record_opt_out(chat.state)
    kept, told = chat.state, before
    assert (kept.status, kept.reason, kept.reasons, kept.ready_by) == (
        told.status, told.reason, told.reasons, told.ready_by,
    )  # fmt: skip


def test_a_plan_is_not_guessed_at_with_two_things_missing(settings):
    chat = _qualified(settings)
    chat.say(licence_held=False, insured_for_rider="no")
    for _ in range(4):
        if chat.asks == "insured_for_rider":
            chat.say(insured_for_rider="no")
        elif chat.asks.startswith("plan_to_fix"):
            chat.say(plan_has_plan=False)
    assert set(chat.state.reasons) == {Reason.NO_LICENCE, Reason.NOT_INSURED}
    plans = {g: p.model_copy() for g, p in chat.state.progress.plans.items()}
    chat.say(text="Lo tendré en marzo", plan_has_plan=True, plan_ready_by_text="1 de marzo")
    assert chat.state.progress.plans == plans
    assert chat.state.status == Status.NOT_ELIGIBLE


@pytest.mark.parametrize("answer", [{"confirmation": "yes"}, {"keep_me": "yes"}])
def test_a_bare_yes_after_the_outcome_is_not_a_plan(settings, answer):
    chat = _qualified(settings)
    chat.say(licence_held=False)
    chat.say(plan_has_plan=False)
    # Not on the common answers list, which would drop the plan before the guard sees it.
    chat.say(text="sí, me parece bien", plan_has_plan=True, **answer)
    assert chat.state.progress.plans == {"licence": PlanAnswer(has_plan=False)}
    assert chat.state.status == Status.NOT_ELIGIBLE


def test_a_plan_we_cannot_read_keeps_the_one_they_gave(settings):
    chat = _qualified(settings)
    chat.say(licence_held=False)
    chat.say(plan_has_plan=True, plan_ready_by_text="1 de marzo")
    known = PlanAnswer(has_plan=True, ready_by=date(2027, 3, 1))
    assert chat.state.progress.plans == {"licence": known}
    chat.say(text="cuando pueda", plan_ready_by_text="cuando pueda")
    assert chat.state.progress.plans == {"licence": known}


@pytest.mark.parametrize(
    ("language", "text"),
    [("es", "Gracias"), ("es", "vale, muchas gracias!"), ("en", "Thanks"), ("en", "ok thank you")],
)
async def test_thanks_after_the_outcome_is_not_an_answer_we_missed(settings, language, text):
    state = _to_keep_me(settings).state
    state.language = language
    result = await _turn(state, text, FakeGateway([ex()], [None]), settings)
    assert result.step is not None
    assert result.step.id == "keep_me"  # still open, so it's asked again
    assert "no he entendido" not in result.text
    assert "didn't understand" not in result.text
    again = await _turn(result.state, text, FakeGateway([ex()], [None]), settings)
    assert again.step is not None
    assert again.step.id == "done"  # and it can't go on for ever
    assert SKIPPED[language] not in again.text
