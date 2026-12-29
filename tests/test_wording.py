"""The pre-written wording: what goes out when the model fails, and the parts code always writes
(docs/decisions/reply-checks-and-allowed-facts.md, docs/design.md)."""

from __future__ import annotations

from datetime import date

import pytest

from conftest import Chat, ex, make_settings
from screening.agent.checks import check_outcome_before_signoff
from screening.agent.gates import CAN_BE_FIXED
from screening.agent.machine import next_step, pending_step, readback_facts
from screening.agent.reply import Reply
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.agent.wording import (
    Wording,
    fallback_text,
    format_experience,
    format_grid,
    format_readback,
    nudge_text,
    question_text,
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
    return Step(
        id="keep_me", kind="outcome", outcome=status, facts=facts | {"retention_months": 12}
    )


# --- Outcomes -------------------------------------------------------------------------------


def test_not_now_says_what_is_missing_and_the_ready_by_date():
    step = _outcome(Status.NOT_NOW, reason="no_licence", ready_by="2027-03-02")
    text = fallback_text(step, _state())
    assert "hace falta un carnet de conducir" in text
    assert "2 de marzo" in text
    assert "¿Guardamos tus datos" in text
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


@pytest.mark.parametrize(("language", "country"), LOCALES)
@pytest.mark.parametrize("ready_by", [None, "2028-09-22"])
@pytest.mark.parametrize("status", [Status.NOT_NOW, Status.NOT_ELIGIBLE])
def test_an_outcome_asks_for_the_agreed_consent_and_fits(
    settings, status, ready_by, language, country
):
    """How long, what for, that STOP works, and that this application isn't affected."""
    for reason in Reason:
        step = _outcome(status, reason=reason.value, ready_by=ready_by, today="2027-01-13")
        text = fallback_text(step, _state(language, country, "Guadalupe Ferrer Gil"))
        assert "12 meses" in text or "12 months" in text
        assert "STOP" in text
        assert ("No afecta a esta solicitud" if language == "es" else "doesn't affect") in text
        assert text.count("?") == 1
        assert len(text) <= settings.reply_max_chars


@pytest.mark.parametrize(("language", "country"), LOCALES)
@pytest.mark.parametrize("vehicle", ["moped", "motorbike", "car"])
def test_the_tip_states_the_need_and_a_next_step_and_never_a_decision(
    settings, vehicle, language, country
):
    classes = list(settings.licence_rules[country][vehicle].classes)
    for reason in CAN_BE_FIXED:
        step = _outcome(Status.NOT_ELIGIBLE, reason=reason.value,
                        tip={"vehicle": vehicle, "classes": classes})  # fmt: skip
        text = fallback_text(step, _state(language, country, "Guadalupe Ferrer Gil"))
        assert ("Para este puesto hace falta" if language == "es" else "This job needs") in text
        assert ("escríbenos" if language == "es" else "message us") in text
        assert "{" not in text
        assert text.count("?") == 1  # the consent question
        assert len(text) <= settings.reply_max_chars_by_step["outcome_with_tip"]
        reply = Reply(text=text, asks=["keep_me"], language=language, acknowledges=[])
        assert check_outcome_before_signoff(reply, step) is None


def test_how_long_we_keep_details_is_a_setting():
    chat = Chat(make_settings(retention_months=6))
    chat.say(own_vehicle=False)
    chat.say(plan_has_plan=False)
    chat.state.progress.outcome_told = True
    step = next_step(chat.state, chat.settings, chat.today)
    assert step.id == "keep_me"
    assert "hasta 6 meses" in fallback_text(step, chat.state)


def test_stop_is_confirmed_and_never_for_now(settings):
    chat = Chat(settings)
    step = chat.say(opt_out=True)
    assert fallback_text(step, chat.state).startswith("Hecho, no te escribiremos más")


@pytest.mark.parametrize(("language", "said"), [("es", "1 de marzo de 2028"),
                                                ("en", "1 March 2028")])  # fmt: skip
def test_a_date_in_another_year_says_the_year(language, said):
    facts = {"reason": "under_age", "ready_by": "2028-03-01", "today": "2027-01-13"}
    assert said in fallback_text(_outcome(Status.NOT_NOW, **facts), _state(language))
    this_year = facts | {"ready_by": "2027-03-01"}
    assert "2027" not in fallback_text(_outcome(Status.NOT_NOW, **this_year), _state(language))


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
    text = fallback_text(Step(id="full_name", kind="reask"), _state(last_step="full_name"),
                         code_opening="not_understood",
                         example_date=date(2027, 1, 27))  # fmt: skip
    assert (
        text
        == "Perdona, no he entendido tu última respuesta. ¿Cómo te llamas? Nombre y apellidos, "
        'por favor. Por ejemplo: "Ana García López".'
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
    mexico, spain = fallback_text(step, _state(country="MX")), fallback_text(step, _state())
    assert mexico.startswith("Va. ")
    assert spain.startswith("Vale. ")
    if gate == "licence":
        assert "esta licencia" in mexico
        assert "este carnet" in spain


@pytest.mark.parametrize(
    ("country", "vehicle", "licence", "said"),
    [
        ("ES", "motorbike", "B", "A1 (moto 125cc), A2 (moto media) o A (cualquier moto)"),
        ("MX", "motorbike", "A", "A1 (moto) o A2 (moto y carro)"),
        ("ES", "car", "AM", "este carnet: B (coche)."),
    ],
)
def test_the_licence_plan_question_says_which_licence(settings, country, vehicle, licence, said):
    chat = Chat(settings, country=country)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True, right_to_work="yes",
             location_text="28010" if country == "ES" else "03100", own_vehicle=True,
             vehicle_type=vehicle, licence_held=True, licence_class=licence,
             licence_years_held=1)  # fmt: skip
    assert chat.asks == "plan_to_fix.licence"
    assert said in fallback_text(chat.step, chat.state)


@pytest.mark.parametrize(("language", "country"), LOCALES)
def test_a_bicycle_rider_hears_why_it_is_not_enough(settings, language, country):
    chat = Chat(settings, country=country, language=language)
    chat.say(own_vehicle=True, vehicle_type="bicycle")
    assert chat.asks == "plan_to_fix.vehicle"
    text = fallback_text(chat.step, chat.state)
    assert ("bici" if language == "es" else "bicycle") in text
    assert text.count("?") == 1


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


@pytest.mark.parametrize(
    ("years", "spanish", "english"),
    [
        (0.5, "6 meses", "6 months"),
        (1 / 12, "1 mes", "1 month"),
        (1 / 3, "4 meses", "4 months"),
        (1, "1 año", "1 year"),
        (1.3333, "1.3 años", "1.3 years"),
        (2, "2 años", "2 years"),
    ],
)
def test_experience_is_said_the_way_people_say_it(years, spanish, english):
    assert format_experience(years, "es", "ES") == spanish
    assert format_experience(years, "en", "ES") == english


@pytest.mark.parametrize(("language", "said"), [("es", "1 de febrero"), ("en", "1 February")])
def test_the_readback_says_the_start_date(language, said):
    state = _state(language)
    assert said not in _readback(state)
    state.fields.start_date = date(2027, 2, 1)
    assert said in _readback(state)


def test_the_readback_never_shows_a_code_word():
    state = _state()
    state.fields.experience_years = 2
    state.fields.experience_platforms = ["glovo", "other"]
    state.fields.availability = "full_time"
    state.fields.preferred_schedule = "flexible"
    text = _readback(state)
    assert "2 años (Glovo, otra app)" in text
    assert "Jornada completa, Horario flexible" in text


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


@pytest.mark.parametrize(
    ("language", "name", "asks_again", "nothing_to_ask"),
    [
        ("es", "Lucía Ferrer Gil", "¡Sigamos, Lucía! ¿Tienes vehículo propio para repartir?",
         "¡Sigamos, Lucía! Te quedan pocas preguntas para terminar tu solicitud."),
        ("es", None, "¡Sigamos! ¿Tienes vehículo propio para repartir?",
         "¡Sigamos! Te quedan pocas preguntas para terminar tu solicitud."),
        ("en", "Lucía Ferrer Gil",
         "Let's carry on, Lucía! Do you have your own vehicle for deliveries?",
         "Let's carry on, Lucía! Just a few questions left to finish your application."),
        ("en", None, "Let's carry on! Do you have your own vehicle for deliveries?",
         "Let's carry on! Just a few questions left to finish your application."),
    ],
)  # fmt: skip
def test_the_nudge_asks_the_pending_question_again(language, name, asks_again, nothing_to_ask):
    step = Step(id="own_vehicle", kind="reask")
    assert nudge_text("nudge.silence", _state(language, name=name), step) == asks_again
    assert nudge_text("nudge.silence", _state(language, name=name)) == nothing_to_ask


NUDGES = ["nudge.silence", "nudge.before_close", "template.resume_application"]


@pytest.mark.parametrize("key", NUDGES)
@pytest.mark.parametrize("language", ["es", "en"])
def test_a_nudge_asks_the_pending_question_or_nothing(key, language):
    """A "sí" to a bare "reply to carry on" would be read as the answer to the last question."""
    pending = Step(id="age_18_plus", kind="ask", facts={"min_age": 18})
    asked = nudge_text(key, _state(language), pending)
    assert asked.endswith("¿Tienes 18 años o más?" if language == "es" else "Are you 18 or older?")
    assert asked.count("?") == 1
    nothing = nudge_text(key, _state(language))
    assert "?" not in nothing
    assert "{" not in nothing


def test_the_right_to_work_question_names_citizenship_first():
    """A citizen could truthfully say no to "do you have a work permit?"."""
    step = Step(id="right_to_work", kind="ask")
    assert "nacionalidad española" in fallback_text(step, _state())
    assert "nacionalidad mexicana" in fallback_text(step, _state(country="MX"))
    assert "Are you Mexican" in fallback_text(step, _state("en", "MX"))
    assert "Swiss citizen" in fallback_text(step, _state("en", "ES"))


def test_spain_never_offers_scooter_for_a_moped():
    assert W.option("moped", "es", "ES") == "Ciclomotor (50cc)"
    for text in (question_text(Step(id="vehicle_type", kind="ask"), _state()),
                 W.label("reasons", "bicycle_only", "es", "ES")):  # fmt: skip
        assert "scooter" not in text.lower()


def test_a_no_to_the_readback_asks_what_to_change():
    step = Step(id="confirm", kind="reask", reask_reason="what_to_change")
    text = fallback_text(step, _state())
    assert text == "Vale, lo corrijo. ¿Qué dato está mal y cuál es el correcto?"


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
