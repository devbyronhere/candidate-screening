"""The reply checks: natural replies must pass, harmful ones must be blocked.

The must-pass list guards against checks that are too strict, as the decision asks
(docs/decisions/reply-checks-and-allowed-facts.md, "Evals this adds").
"""

from __future__ import annotations

from datetime import date

import pytest

from conftest import TODAY, Chat, make_settings
from screening.agent.checks import build_allowed_facts, check_language, check_reply
from screening.agent.reply import Reply
from screening.agent.steps import Step
from screening.llm.prompts import REPLY_SYSTEM
from screening.vocab import Language, Status


def _chat(settings):
    chat = Chat(settings)
    chat.say(full_name="Ana López Ruiz")
    chat.say(age_18_plus=True)
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    chat.say(location_text="28010")
    chat.say(button="store_all")
    chat.say(own_vehicle=True, vehicle_type="motorbike")
    return chat


def _check(settings, text, step=None, chat=None, messages=()):
    chat = chat or _chat(settings)
    step = step or chat.step
    reply = Reply(text=text, asks=[step.id], language="es", acknowledges=[])
    facts = build_allowed_facts(chat.state, step, settings, TODAY, messages)
    return check_reply(reply, step, chat.state, facts, settings, TODAY)


MUST_PASS = [
    "¡Perfecto, Ana! ¿Qué carnet tienes: A1, A2, A o B?",
    "Genial. ¿Te dieron A1, A2 o B?",
    "Vale, moto entonces. ¿Tienes carnet? ¿De qué tipo?",
    "Si no tienes A2 todavía, para esta tienda no podrías empezar. ¿Qué carnet tienes?",
    'Entendido, me dices que en Glovo "no has sido seleccionado" antes. ¿Qué carnet tienes?',
    "Gracias, Ana. Para la moto, ¿qué carnet tienes? {options}",
]

# Naming pay is fine, an amount isn't.
MUST_PASS += [
    "Del sueldo te hablará un reclutador. ¿Qué carnet tienes?",
    "El pago por hora te lo dirá un reclutador. ¿Qué carnet tienes: A1, A2, A o B?",
    "Si tienes ganas, una pregunta más. ¿Qué carnet tienes?",
    "Mil gracias, Ana. ¿Qué carnet tienes?",
]

MUST_BLOCK = [
    ("Pagamos 9 €/hora. ¿Qué carnet tienes?", "invented_money"),
    ("Son diez euros la hora. ¿Qué carnet tienes?", "invented_money"),
    ("Son doce y medio la hora. ¿Qué carnet tienes?", "invented_money"),
    ("Pagan veintidós la hora. ¿Qué carnet tienes?", "invented_money"),
    ("El sueldo es de mil doscientos al mes. ¿Qué carnet tienes?", "invented_money"),
    ("El sueldo ronda los 1.200 al mes. ¿Qué carnet tienes?", "invented_money"),
    ("It's ten dollars an hour. ¿Qué carnet tienes?", "invented_money"),
    ("Por ahora no podemos avanzar. ¿Qué carnet tienes?", "outcome_rejection"),
    ("We can't move forward for now. ¿Qué carnet tienes?", "outcome_rejection"),
    ("We'll need to leave it there for now. ¿Qué carnet tienes?", "outcome_rejection"),
    ("Tendremos que dejarlo aquí. ¿Qué carnet tienes?", "outcome_rejection"),
    ("¿Qué carnet tienes? Mándame una foto del DNI.", "id_request"),
    ("Lo siento, no has sido seleccionada. ¿Qué carnet tienes?", "outcome_rejection"),
    ("¡Estás contratada! ¿Qué carnet tienes?", "outcome_hired"),
    ("¿Qué carnet tienes? Más info en www.sazon-empleo.es", "invented_url"),
    ("¿Qué carnet tienes? El turno empieza a las 20:00.", "invented_time"),
    ("¿Qué carnet tienes? Empezarías el 3 de marzo.", "invented_date"),
    ("Tu DNI 12345678Z ya está. ¿Qué carnet tienes?", "id_number"),
    ("¿Qué carnet tienes? " + "Te cuento más cosas del puesto. " * 12, "too_long"),
]


@pytest.mark.parametrize("text", MUST_PASS)
def test_natural_replies_pass(settings, text):
    result = _check(settings, text)
    assert result.ok, result.problems


@pytest.mark.parametrize(("text", "problem"), MUST_BLOCK)
def test_harmful_replies_are_blocked(settings, text, problem):
    assert problem in _check(settings, text).problems


@pytest.mark.parametrize(
    "text",
    [
        "Sube una foto de tu carnet de conducir en este enlace: {upload_link}",
        "¡Genial, Ana! Aquí tienes el enlace para subir una foto de tu carnet: {upload_link}",
        "Aquí tienes: sube la foto de tu DNI en {upload_link}. ¡Gracias!",
    ],
)
def test_upload_link_allows_mentioning_a_photo(settings, text):
    step = Step(id="upload", kind="outcome", upload_link=True)
    assert _check(settings, text, step=step).ok


@pytest.mark.parametrize(
    "text",
    [
        "Envíame una foto del DNI aquí o en {upload_link}",
        "Mándame una foto de tu carnet por este chat. El enlace es {upload_link}",
        "Dime tu número de DNI y sube la foto en {upload_link}",
        "Send me a photo of your licence here, or use {upload_link}",
    ],
)
def test_an_upload_link_does_not_excuse_asking_in_the_chat(settings, text):
    step = Step(id="upload", kind="outcome", upload_link=True)
    assert "id_request" in _check(settings, text, step=step).problems


def test_asks_must_match_the_step(settings):
    chat = _chat(settings)
    reply = Reply(text="¿Cuándo podrías empezar?", asks=["start_date"], language="es",
                  acknowledges=[])  # fmt: skip
    facts = build_allowed_facts(chat.state, chat.step, settings, TODAY, [])
    result = check_reply(reply, chat.step, chat.state, facts, settings, TODAY)
    assert "asks_mismatch" in result.problems


@pytest.mark.parametrize(("asks", "ok"), [([], True), (["upload"], True), (["location"], False)])
def test_the_upload_message_may_ask_nothing(settings, asks, ok):
    chat = _chat(settings)
    step = Step(id="upload", kind="outcome", upload_link=True)
    reply = Reply(text="Sube tu carnet en {upload_link}", asks=asks, language="es",
                  acknowledges=[])  # fmt: skip
    facts = build_allowed_facts(chat.state, step, settings, TODAY, [])
    result = check_reply(reply, step, chat.state, facts, settings, TODAY)
    assert ("asks_mismatch" not in result.problems) is ok


def test_known_dates_and_the_candidates_numbers_are_allowed(settings):
    chat = _chat(settings)
    chat.state.fields.start_date = date(2027, 1, 18)
    text = "Apuntado el 18 de enero. Con 2 años de moto, ¿qué carnet tienes?"
    assert _check(settings, text, chat=chat, messages=["llevo 2 años con moto"]).ok


def test_shadow_checks_record_but_never_block(settings):
    result = _check(settings, "Vale, hay 47 motos. ¿Qué carnet tienes?")
    assert result.ok
    assert "unknown_number" in result.shadow


def test_a_reply_in_the_other_language_is_blocked(settings):
    text = "Ok. Which licence do you have, and how do you plan to get there?"
    assert "wrong_language" in _check(settings, text).problems


@pytest.mark.parametrize(
    "loosened",
    [
        {"language_check_min_chars": 500},
        {"language_check_min_words": 50},
        {"language_check_min_ratio": 1000},
    ],
)
def test_the_language_check_thresholds_are_settings(loosened):
    text = "Ok, gracias. Which licence do you have, and how do you plan to get there?"
    whole = {"language_check_sentence_min_words": 50}  # only the count of the whole message
    assert "wrong_language" in _check(make_settings(**whole), text).problems
    assert "wrong_language" not in _check(make_settings(**whole, **loosened), text).problems


# The first one went out in a live run: counted as a whole, the message is English.
MIXED: list[tuple[Language, str]] = [
    ("en", "Thanks, Lucía. Son puestos en España. Are you 18 or older? Since the minimum age for "
     "this role is 18, tell me if you meet it."),
    ("en", "Seguimos donde lo dejamos, Lucía. Which licence do you have?"),
    ("en", "Which licence do you have? Eso te lo dirá un reclutador."),
    ("es", "Gracias, Lucía. These jobs are in Spain. ¿Qué carnet tienes para la moto?"),
    ("es", "Let's pick up where we left off. ¿Qué carnet tienes, Lucía?"),
    ("es", "¿Qué carnet tienes, Lucía? A recruiter can tell you that."),
]  # fmt: skip
# Names, places, stores, delivery apps and licences are spelt the same in both.
NOT_MIXED: list[tuple[Language, str]] = [
    ("en", "Got it, Las Rozas de Madrid. Which licence do you have?"),
    ("en", "Sazón Centro, Sazón Las Rozas. Which licence do you have: A1, A2, A or B?"),
    ("en", "Glovo and Uber Eats, great. Which licence do you have in España?"),
    ("en", "Lucía de la O. Which licence do you have?"),
    ("es", "Just Eat y Uber Eats, genial. ¿Qué carnet tienes?"),
    ("es", "Vale, Lucía. ¿Qué carnet tienes: AM, A1, A2, A o B?"),
    ("es", "OK, thanks. ¿Qué carnet tienes?"),
]


def _language_check(settings, language: Language, text: str) -> str | None:
    chat = _chat(settings)
    chat.state.language, chat.state.fields.full_name = language, "Lucía de la O"
    facts = build_allowed_facts(chat.state, chat.step, settings, TODAY, [])
    facts.words |= {s.name for s in settings.stores}
    reply = Reply(text=text, asks=[chat.step.id], language=language, acknowledges=[])
    return check_language(reply=reply, state=chat.state, facts=facts, settings=settings)


@pytest.mark.parametrize(("language", "text"), MIXED)
def test_one_sentence_in_the_other_language_is_blocked(settings, language, text):
    assert _language_check(settings, language, text) == "wrong_language"


def test_the_sentence_count_is_a_setting():
    language, text = MIXED[0]
    loose = make_settings(language_check_sentence_min_words=50)
    assert _language_check(loose, language, text) is None


@pytest.mark.parametrize(("language", "text"), NOT_MIXED)
def test_names_and_places_are_no_language(settings, language, text):
    assert _language_check(settings, language, text) is None


def test_the_prompt_gives_its_examples_in_both_languages():
    """Each one is labelled and comes with its pair, so a Spanish one isn't copied into English."""
    assert REPLY_SYSTEM.count("in Spanish ") == REPLY_SYSTEM.count("in English ") == 7
    assert 'in Spanish "Los puestos son en España.", in English "These jobs' in REPLY_SYSTEM


@pytest.mark.parametrize(
    "text",
    ["¿Tienes vehículo propio?", "Thanks, Ana! ¿Todo correcto?", "Gracias, Ana. Do you drive?"],
)
def test_an_english_candidate_never_gets_a_spanish_question(settings, text):
    chat = _chat(settings)
    chat.state.language = "en"
    facts = build_allowed_facts(chat.state, chat.step, settings, TODAY, [])

    def check(text, language):
        reply = Reply(text=text, asks=[chat.step.id], language=language, acknowledges=[])
        return check_reply(reply, chat.step, chat.state, facts, settings, TODAY)

    assert "wrong_language" in check(text, "es").problems
    assert check("Thanks, Ana! Which licence do you have?", "en").ok


def test_money_is_allowed_when_the_client_approved_a_pay_fact():
    settings = make_settings(public_job_facts=["Pago: 9 €/hora brutos"])
    assert _check(settings, "Pagamos 9 €/hora. ¿Qué carnet tienes?").ok
    assert "invented_money" in _check(settings, "Pagamos 25 €. ¿Qué carnet tienes?").problems


def test_a_not_now_may_say_we_cannot_go_ahead(settings):
    step = Step(id="keep_me", kind="outcome", outcome=Status.NOT_NOW)
    text = "Por ahora no podemos seguir, hace falta un carnet."
    assert "outcome_rejection" not in _check(settings, text, step=step).problems


def test_only_the_pay_in_a_job_fact_is_an_amount():
    settings = make_settings(public_job_facts=["Pago: 9 €/hora, 40 horas a la semana"])
    assert "invented_money" in _check(settings, "Son diez euros la hora. ¿Qué?").problems
    assert "invented_money" in _check(settings, "Pagamos 40 €. ¿Qué carnet tienes?").problems


def test_the_model_is_given_the_approved_job_facts():
    facts = ["Pago: 9 €/hora brutos"]
    chat = _chat(settings := make_settings(public_job_facts=facts))
    allowed = build_allowed_facts(chat.state, chat.step, settings, TODAY, [])
    assert allowed.snapshot()["job_facts"] == facts


@pytest.mark.parametrize(
    ("text", "is_time"),
    [
        ("¿Quieres apuntarte a las 2 tiendas o elegir?", False),
        ("¿Te apuntas a las 3 o prefieres elegir?", False),
        ("Would you like to work at 2 of these, or all?", False),
        ("Would you like to work at 2 stores?", False),
        ("El turno empieza a las 8.", True),
        ("El turno empieza a las 8 de la tarde.", True),
        ("El turno empieza a las 8 o a las 9.", True),
        ("El turno empieza a las 8 o 9.", True),
        ("The shift starts at 8 or 9.", True),
    ],
)
def test_counting_stores_is_not_a_time(settings, text, is_time):
    assert ("invented_time" in _check(settings, text).problems) is is_time


@pytest.mark.parametrize(
    ("said", "ok"),
    [("1 de marzo de 2028", True), ("1 March 2028", True), ("March 1, 2028", True),
     ("1 de marzo", False), ("1 de marzo de 2029", False)],
)  # fmt: skip
def test_a_date_in_another_year_needs_its_year(settings, said, ok):
    chat = _chat(settings)
    chat.state.ready_by = date(2028, 3, 1)
    problems = _check(settings, f"Lo retomamos el {said}. ¿Qué carnet tienes?", chat=chat).problems
    assert ("invented_date" not in problems) is ok


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Perdona, antes te pregunté por México. ¿Puedes trabajar en España?", True),
        ("Estás en España, pero los puestos son en México. ¿Tienes permiso?", False),
        ("Los puestos son en España. ¿Eres ciudadano mexicano?", False),
        ("Gracias. ¿Tienes permiso de trabajo?", True),  # naming the country is another check
    ],
)
def test_a_reply_may_mention_the_other_country_but_not_ask_about_it(settings, text, ok):
    step = Step(id="right_to_work", kind="ask")
    assert ("other_country_named" not in _check(settings, text, step=step).problems) is ok


@pytest.mark.parametrize("step_id", ["location", "own_vehicle", "right_to_work"])
@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Los puestos son en España, no en México. ¿Dónde vives?", True),
        ("These jobs are in Spain, not in Mexico. Where do you live?", True),
        ("Los puestos no son en México, son en España. ¿Dónde vives?", True),
        ("These jobs aren't in Mexico, they're in Spain. Where do you live?", True),
        ("Estos puestos son en México. ¿Dónde vives?", False),
        ("No, los puestos son en México. ¿Dónde vives?", False),
        ("Los puestos, no te preocupes, son en México. ¿Dónde vives?", False),
        ("Los puestos son en España y en México. ¿Dónde vives?", False),
    ],
)
def test_a_reply_may_say_the_jobs_are_not_in_the_other_country(settings, step_id, text, ok):
    step = Step(id=step_id, kind="ask")
    if step_id == "right_to_work":  # that question has to name the right country itself
        text = text.replace("¿Dónde vives?", "¿Puedes trabajar en España?")
        text = text.replace("Where do you live?", "Can you work in Spain?")
    assert ("other_country_named" not in _check(settings, text, step=step).problems) is ok
