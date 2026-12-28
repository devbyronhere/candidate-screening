"""The pre-written wording: what goes out when the model fails, and the parts code always writes
(docs/decisions/reply-checks-and-allowed-facts.md, docs/design.md)."""

from __future__ import annotations

import pytest

from conftest import Chat, ex
from screening.agent.machine import pending_step, readback_facts
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.agent.wording import (
    Wording,
    fallback_text,
    format_grid,
    format_readback,
    nudge_text,
)
from screening.settings import load_settings
from screening.twilio_api import QUICK_REPLY_MAX_TITLE
from screening.vocab import Country, Language, Reason, Status

W = Wording.default()
LOCALES: list[tuple[Language, Country]] = [("es", "ES"), ("es", "MX"), ("en", "ES"), ("en", "MX")]


def _state(
    language: Language = "es",
    country: Country = "ES",
    name: str | None = "Lucía Ferrer Gil",
    last_step: str | None = "x",
) -> CandidateState:
    state = CandidateState(phone="+34600000001", country=country, language=language)
    state.fields.full_name = name
    state.last_step = last_step
    return state


def _outcome(status: Status, **facts) -> Step:
    return Step(id="keep_me", kind="outcome", outcome=status, facts=facts)


# --- Outcomes -------------------------------------------------------------------------------


def test_not_now_says_what_is_missing_and_the_ready_by_date():
    step = _outcome(Status.NOT_NOW, reason="no_licence", ready_by="2027-03-02")
    text = fallback_text(step, _state())
    assert "hace falta un carnet de conducir" in text
    assert "2 de marzo" in text
    assert "guardemos tus datos" in text
    assert "licencia de manejo" in fallback_text(step, _state(country="MX"))


def test_not_now_without_a_date_says_later():
    text = fallback_text(_outcome(Status.NOT_NOW, reason="no_vehicle", ready_by=None), _state())
    assert "hace falta un vehículo" in text
    assert "más adelante" in text


@pytest.mark.parametrize(("language", "country"), LOCALES)
@pytest.mark.parametrize("reason", list(Reason))
def test_every_reason_has_plain_words(reason, language, country):
    assert W.label("reasons", reason.value, language, country) != reason.value


@pytest.mark.parametrize("status", [Status.QUALIFIED, Status.NOT_NOW, Status.NOT_ELIGIBLE])
@pytest.mark.parametrize(("language", "country"), LOCALES)
def test_an_outcome_with_no_name_has_no_hole_in_it(status, language, country):
    text = fallback_text(_outcome(status, reason="no_licence"), _state(language, country, None))
    assert ", !" not in text
    assert ", ." not in text
    assert ", " not in text[:20]
    named = fallback_text(_outcome(status, reason="no_licence"), _state(language, country))
    assert ", Lucía" in named


# --- The AI notice --------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["es", "en"])
@pytest.mark.parametrize("step_id", ["full_name", "age_18_plus", "own_vehicle"])
def test_the_first_message_says_it_is_an_ai_whatever_it_asks(step_id, language):
    step = Step(id=step_id, kind="ask", facts={"min_age": 18})
    first = fallback_text(step, _state(language, last_step=None))
    notice = W.text("ai_notice", language, "ES")
    assert first.startswith(notice)
    assert ("(IA)" if language == "es" else "(AI)") in notice
    assert notice not in fallback_text(step, _state(language))  # once is enough


def test_asking_the_name_again_does_not_say_hello_again():
    text = fallback_text(Step(id="full_name", kind="reask"), _state(last_step="full_name"))
    assert (
        text == "Perdona, no lo he entendido bien. ¿Cómo te llamas? Nombre y apellidos, por favor."
    )


# --- Licences -------------------------------------------------------------------------------


@pytest.mark.parametrize(("language", "country"), LOCALES)
def test_licence_options_say_what_each_class_covers_and_fit_a_button(language, country):
    for vehicle in load_settings().licence_rules[country].values():
        for code in vehicle.classes:
            label = W.option(code, language, country)
            assert label.startswith(f"{code} (")
            assert len(label) <= QUICK_REPLY_MAX_TITLE


def test_the_same_licence_letter_means_something_else_in_each_country():
    assert W.option("A", "es", "ES") == "A (cualquier moto)"
    assert W.option("A", "es", "MX") == "A (carro)"
    assert W.option("A", "en", "MX") == "A (car)"


# --- Re-asks and plans ----------------------------------------------------------------------


def test_the_insurance_reask_never_says_we_did_not_understand():
    step = Step(id="insured_for_rider", kind="reask", reask_reason="insurance_explicit")
    text = fallback_text(step, _state())
    assert text.startswith("Solo para confirmar")
    assert "no lo he entendido" not in text


@pytest.mark.parametrize("gate", ["age", "right_to_work", "vehicle", "licence", "insurance"])
def test_plan_questions_use_mexican_wording_in_mexico(gate):
    step = Step(id=f"plan_to_fix.{gate}", kind="plan", facts={"min_age": 18})
    assert fallback_text(step, _state(country="MX")).startswith("Va. ¿")
    assert fallback_text(step, _state()).startswith("Vale. ¿")


# --- Read-back ------------------------------------------------------------------------------


def _readback(state: CandidateState) -> str:
    return format_readback(readback_facts(state), state)


def test_a_run_of_days_with_the_same_shifts_is_said_as_a_range():
    both = ["lunch", "dinner"]
    week = {day: both for day in ("mon", "tue", "wed", "thu", "fri")} | {"sun": ["lunch"]}
    assert format_grid(week, "es", "ES") == "lunes a viernes comida y cena, domingo comida"
    assert format_grid(week, "en", "ES") == "Monday to Friday lunch and dinner, Sunday lunch"
    pair = {"sat": both, "sun": both}
    assert format_grid(pair, "es", "ES") == "sábado comida y cena, domingo comida y cena"
    assert format_grid({"mon": both, "tue": both, "thu": both}, "es", "ES").count(",") == 2


def test_the_readback_names_the_delivery_apps_not_their_ids(settings):
    state = _state()
    state.fields.experience_years = 2
    state.fields.experience_platforms = list(settings.experience_platforms)
    text = format_readback(readback_facts(state), state)
    assert "Just Eat" in text
    assert "_" not in text


def test_the_readback_says_store_vehicle_only_when_a_store_can_lend_one(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True, right_to_work="yes",
             location_text="28010")  # fmt: skip
    stores = chat.state.fields.stores_in_reach
    assert stores
    chat.state.fields.own_vehicle = False
    lending = [d.model_copy(update={"vehicle_supplied": True}) for d in stores]
    chat.state.fields.stores_in_reach = [
        d.model_copy(update={"vehicle_supplied": False}) for d in stores
    ]
    assert "Vehículo de la tienda" not in _readback(chat.state)
    chat.state.fields.stores_in_reach = lending
    assert "Vehículo de la tienda" in _readback(chat.state)


def test_the_readback_labels_come_from_the_messages_file():
    state = _state("en", "MX")
    state.fields.postcode = "03100"
    state.fields.own_vehicle = True
    state.fields.vehicle_type = "car"
    state.fields.licence_class = "A"
    state.fields.experience_years = 1
    assert _readback(state).splitlines() == [
        "• Lucía Ferrer Gil",
        "• Postcode 03100",
        "• Car, A (car)",
        "• Experience: 1 year",
    ]


# --- The silence nudge ----------------------------------------------------------------------


def test_the_nudge_asks_the_pending_question_again():
    step = Step(id="own_vehicle", kind="reask")
    text = nudge_text("nudge.silence", _state(), step)
    assert text == "Seguimos cuando quieras, Lucía. ¿Tienes vehículo propio para repartir?"


def test_a_nudge_with_nothing_to_repeat_asks_nothing():
    """A "sí" to it would be read as the answer to the last question we sent."""
    for language in ("es", "en"):
        assert "?" not in nudge_text("nudge.silence", _state(language))


def test_the_pending_question_is_the_last_one_sent(settings):
    chat = Chat(settings)
    for answer in (
        ex(full_name="Lucía Ferrer Gil"),
        ex(age_18_plus=True),
        ex(right_to_work="yes"),
        ex(location_text="28010"),
        ex(store_choice="all"),
        ex(own_vehicle=True, vehicle_type="moped"),
        ex(licence_class="AM"),
        ex(insured_for_rider="not_sure"),
    ):
        pending = pending_step(chat.state, settings, chat.today)
        assert pending is not None
        assert pending.id == chat.asks
        chat.say(answer)
    # The explicit insurance re-ask counts as used once sent, but it's still what we're waiting on.
    assert chat.step.reask_reason == "insurance_explicit"
    pending = pending_step(chat.state, settings, chat.today)
    assert pending is not None
    assert (pending.id, pending.reask_reason) == ("insured_for_rider", "insurance_explicit")
    assert chat.state.progress.insurance_reasked  # looking changed nothing


def test_no_pending_question_when_it_is_no_longer_the_next_one(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil")
    chat.state.last_step = "experience"
    assert pending_step(chat.state, settings, chat.today) is None
