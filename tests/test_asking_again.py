"""How a question is asked again: what opens it, and an example they could really copy
(docs/decisions/reply-checks-and-allowed-facts.md)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

import pytest

from conftest import TODAY, ex, make_settings
from fakes import FakeGateway
from screening.agent.dates import resolve_date
from screening.agent.machine import Inbound
from screening.agent.turn import run_turn
from screening.clock import FixedClock
from screening.vocab import Status
from test_machine import _finish_work_fit, _through_location, _to_keep_me
from test_turn import LOCALES, NOT_UNDERSTOOD, SKIPPED, _asked, _turn

NO_PROBLEM = {"es": "No pasa nada. ", "en": "No problem. "}
QUOTED = re.compile(r'"([^"]+)"')


def _examples(text: str) -> list[str]:
    said = re.split(r"Por ejemplo: |For example: ", text)
    assert len(said) == 2, text
    return QUOTED.findall(said[1])


# "I don't know yet"


@pytest.mark.parametrize(("country", "language"), LOCALES)
@pytest.mark.parametrize("step_id", ["start_date", "plan_to_fix.licence", "location"])
async def test_not_knowing_yet_is_no_problem_and_still_counts(settings, step_id, country, language):
    text = "Todavía no lo sé, ya veremos" if language == "es" else "No idea yet, we'll see"
    gateway = FakeGateway([ex()])
    first = await _turn(_asked(step_id, country, language), text, gateway, settings)
    assert first.step is not None
    assert first.step.id == step_id
    assert first.text.startswith(NO_PROBLEM[language])
    assert NOT_UNDERSTOOD[country, language] not in first.text
    assert _examples(first.text)
    assert first.text.count("?") == 1
    assert gateway.reply_requests == []
    second = await _turn(first.state, text, FakeGateway([ex()]), settings)
    assert second.step is not None
    assert second.step.id != step_id
    assert second.text.startswith(SKIPPED[language])


async def test_not_sure_is_still_an_answer_where_it_is_one(settings):
    state = _asked("insured_for_rider", "ES", "es")
    state.fields.insured_for_rider = None
    result = await _turn(state, "no lo sé", FakeGateway([ex()]), settings)
    assert result.state.fields.insured_for_rider == "not_sure"


# Experience, with no amount


@pytest.mark.parametrize(
    ("language", "text"),
    [("es", "Bastante"), ("es", "Sí, hace tiempo"), ("es", "sí, bastante, con mi primo"),
     ("es", "un poco"), ("en", "a lot"), ("en", "Yes, for a while")],
)  # fmt: skip
@pytest.mark.parametrize("model_works", [True, False])
async def test_some_experience_is_only_asked_how_long(settings, language, text, model_works):
    state = _asked("experience", "ES", language)
    state.fields.start_date = TODAY
    gateway = FakeGateway([ex()], [] if model_works else [None])
    result = await _turn(state, text, gateway, settings)
    assert result.step is not None
    assert (result.step.id, result.step.kind) == ("experience", "reask")
    assert result.step.reask_reason == "how_long"
    assert gateway.reply_requests[0].step["reask_reason"] == "how_long"
    assert NOT_UNDERSTOOD["ES", language] not in result.text
    if not model_works:
        assert ("¿Cuánto tiempo" if language == "es" else "how long") in result.text
        assert "¿Has repartido" not in result.text
        assert "Have you done" not in result.text


async def test_junk_to_the_experience_question_is_still_not_understood(settings):
    state = _asked("experience", "ES", "es")
    state.fields.start_date = TODAY
    result = await _turn(state, "asdf", FakeGateway([ex()]), settings)
    assert result.text.startswith(NOT_UNDERSTOOD["ES", "es"])


# Clear answers that only need a detail


@pytest.mark.parametrize(
    ("step_id", "text", "said"),
    [
        ("licence_class", "sí, tengo carnet", {"licence_held": True}),
        ("start_date", "el 1 de enero de 2026", {"start_date_text": "el 1 de enero de 2026"}),
        ("location", "La Paz o por ahí", {"location_text": "Centro"}),
        ("availability", "media jornada o findes",
         {"availability_options": ["part_time", "weekends"]}),
    ],
)  # fmt: skip
async def test_a_clear_answer_that_needs_a_detail_is_understood(settings, step_id, text, said):
    state = _asked(step_id, "MX" if step_id == "location" else "ES", "es")
    if step_id == "licence_class":
        state.fields.licence_held = state.fields.licence_class = None
    if step_id == "availability":
        state.fields.availability = None
        state.progress.clarify_availability = ["part_time", "weekends"]
    result = await _turn(state, text, FakeGateway([ex(**said)]), settings)
    assert result.step is not None
    assert result.step.id == step_id
    assert result.state.progress.attempts != {}  # it was a try, just not an unclear one
    assert result.applied is not None
    assert result.applied.not_understood is None


# The read-back


def _refused(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped", licence_class="AM")
    _finish_work_fit(chat)
    assert chat.say(text="no", confirmation="no").reask_reason == "what_to_change"
    return chat


@pytest.mark.parametrize("text", ["ok", "vale", "Va", "sí", "okay"])
async def test_ok_after_whats_wrong_never_confirms(settings, text):
    state = _refused(settings).state
    for read in (ex(), ex(confirmation="yes")):
        result = await _turn(state, text, FakeGateway([read], [None]), settings)
        assert result.step is not None
        assert (result.step.id, result.step.reask_reason) == ("confirm", "what_to_change")
        assert not result.state.is_confirmed("readback")
        assert result.state.status == Status.IN_PROGRESS
        assert NOT_UNDERSTOOD["ES", "es"] not in result.text
        fixed = await _turn(result.state, "2 años", FakeGateway([ex(experience_years=2)]),
                            settings)  # fmt: skip
        assert fixed.step is not None
        assert (fixed.step.id, fixed.step.reask_reason) == ("confirm", None)
        assert fixed.step.facts["readback"]["experience_years"] == 2


def test_a_tap_on_yes_still_confirms_after_whats_wrong(settings):
    chat = _refused(settings)
    chat.say(text="Sí", button="confirm:yes")
    assert chat.state.is_confirmed("readback")


def test_a_second_no_to_the_readback_is_understood(settings):
    chat = _refused(settings)
    chat.say(text="no", confirmation="no")
    assert chat.applied.not_understood is None


# Choices


@pytest.mark.parametrize(("country", "language"), LOCALES)
async def test_junk_to_a_choice_says_so_and_offers_the_same_two(settings, country, language):
    state = _asked("vehicle_type", country, language)
    state.fields.vehicle_type = None
    options = ex(vehicle_options=["motorbike", "bicycle"])
    asked = await _turn(state, "bike", FakeGateway([options]), settings)
    assert asked.step is not None
    assert asked.step.kind == "clarify"
    result = await _turn(asked.state, "asdf", FakeGateway([ex()]), settings)
    assert result.step is not None
    assert result.step.kind == "clarify"
    assert result.text.startswith(NOT_UNDERSTOOD[country, language])
    bikes = ["moto", "bici"] if language == "es" else ["motorbike", "bicycle"]
    assert _examples(result.text) == bikes


async def test_junk_to_an_availability_choice_offers_the_same_two(settings):
    state = _asked("availability", "ES", "es")
    state.fields.availability = None
    options = ex(availability_options=["part_time", "weekends"])
    asked = await _turn(state, "media jornada o findes", FakeGateway([options]), settings)
    result = await _turn(asked.state, "asdf", FakeGateway([ex()]), settings)
    assert result.text.startswith(NOT_UNDERSTOOD["ES", "es"])
    assert _examples(result.text) == ["media jornada", "fines de semana"]


@pytest.mark.parametrize(
    ("country", "vehicle", "example"),
    [("ES", "moped", "AM"), ("ES", "motorbike", "A1"), ("ES", "car", "B"),
     ("MX", "motorbike", "A1"), ("MX", "car", "A")],
)  # fmt: skip
async def test_the_licence_example_is_one_of_the_options(settings, country, vehicle, example):
    state = _asked("licence_class", country, "es")
    state.fields.vehicle_type = vehicle
    state.fields.licence_held = state.fields.licence_class = None
    result = await _turn(state, "asdf", FakeGateway([ex()]), settings)
    assert result.step is not None
    assert result.step.id == "licence_class"
    first, none = _examples(result.text)
    assert first == example
    assert first in result.step.options
    assert none == ("ninguno" if country == "ES" else "ninguna")


# Dates


@pytest.mark.parametrize("language", ["es", "en"])
@pytest.mark.parametrize("day", [0, 17, 45, 180, 330, 350, 364])
@pytest.mark.parametrize("limit", [30, 5])
async def test_a_date_example_is_always_one_we_can_take(language, day, limit):
    """Copied back as it is, it's a start date inside the limit, whatever day they read it."""
    settings = make_settings(start_date_max_days=limit)
    today = date(2027, 1, 1) + timedelta(days=day)
    clock = FixedClock(datetime(today.year, today.month, today.day, 12, tzinfo=UTC))

    async def said(state) -> str:
        result = await run_turn(state, Inbound(text="asdf"), [], FakeGateway([ex()]), settings,
                                clock)  # fmt: skip
        return _examples(result.text)[0]

    start = _asked("start_date", "ES", language)
    readback = _asked("confirm", "ES", language)
    readback.fields.start_date, readback.fields.experience_years = today, 1.0
    readback.progress.readback_refused = True
    birthday = _asked("plan_to_fix.age", "ES", language)
    birthday.fields.age_18_plus = False
    plan = _asked("plan_to_fix.licence", "ES", language)
    for state in (start, readback, birthday, plan):
        text = await said(state)
        resolved = resolve_date(text, today, settings)
        assert resolved is not None, text
        assert not resolved.relative
        assert today < resolved.value <= today + timedelta(days=limit), text


async def test_thanks_before_the_outcome_is_still_an_answer_we_missed(settings):
    result = await _turn(_asked("start_date", "ES", "es"), "gracias", FakeGateway([ex()]), settings)
    assert result.text.startswith(NOT_UNDERSTOOD["ES", "es"])


async def test_not_knowing_about_consent_asks_once_more(settings):
    state = _to_keep_me(settings).state
    result = await _turn(state, "no sé", FakeGateway([ex()]), settings)
    assert result.text.startswith("No pasa nada. ")
    assert result.state.fields.keep_me == "no"
