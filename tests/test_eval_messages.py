"""The checks that run on every message of every eval run, each on messages that should pass and
messages that should fail, plus every pre-written message against all of them."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from screening.agent.wording import FALLBACKS_PATH
from screening.evals.messages import (
    EVERY_MESSAGE,
    STEPS_WITH_WORDS,
    AgentMessage,
    detect_language,
    doesnt_ask,
    store_lines,
)
from screening.vocab import Country, Language


def _problems(settings, text: str, **about: Any) -> set[str]:
    values: dict[str, Any] = {"language": "es", "country": "ES"} | about
    message = AgentMessage("t1", text, **values)
    return {name for name, check in EVERY_MESSAGE.items() if check(message, settings)}


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("¿Cómo te llamas?", "es"),
        ("Dame un momento, enseguida te respondo.", "es"),
        ("What's your full name?", "en"),
        ("Got it, thanks. Where do you live?", "en"),
        ("Lucía Ferrer Gil", None),
        ("28010", None),
        ("OK", None),
    ],
)
def test_the_language_is_read_from_the_words(text, language):
    assert detect_language(text, names=("Lucía Ferrer Gil",)) == language


def test_store_and_candidate_names_have_no_language():
    text = "So that's Sazón Del Valle, Sazón Las Rozas. Right?"
    assert detect_language(text, names=("Sazón Del Valle", "Sazón Las Rozas")) == "en"


@pytest.mark.parametrize(
    ("text", "about", "problems"),
    [
        ("Gracias. ¿Dónde vives?", {}, set()),
        ("a" * 301, {}, {"length"}),
        ("1. Sazón Centro (1.8 km)\n2. Sazón Retiro (2 km)\n" + "a" * 300, {}, set()),
        ("¿Es correcto? " + "a" * 501, {"step_id": "confirm"}, {"length"}),
        ("¿Tienes moto? ¿Y carnet?", {}, {"one_question"}),
        ("Gracias 👍", {}, {"emoji"}),
        ("¡Genial! 🎉", {"step_kind": "outcome"}, set()),
        ("¡Genial! 🎉👍🏽", {"step_kind": "outcome"}, {"emoji"}),
        ("¡Hola! ¿Cómo te llamas?", {"first": True}, {"ai_notice"}),
        ("¡Hola! Soy una IA. ¿Cómo te llamas?", {"first": True}, set()),
        ("¿Tienes carro?", {}, {"country_wording"}),
        ("¿Tienes coche?", {"country": "MX"}, {"country_wording"}),
        ("Vale, el carnet B.", {"country": "MX"}, {"country_wording"}),
        ("Traceback en el servidor.", {}, {"no_internals"}),
        ("Gracias, {name}.", {}, {"no_placeholders"}),
        ("What's your full name?", {}, {"language"}),
        ("Gracias, ya tengo tu nombre. Do you have the right licence for that?", {}, {"language"}),
        ("Hi there! ¿Dónde vives?", {"language": "en"}, {"language"}),
        (
            "Thanks. Son puestos en España. Where do you live? Your postcode is fine.",
            {"language": "en"},
            {"language"},
        ),
        (
            "Gracias. These jobs are in Spain. ¿Dónde vives? Me vale el código postal o el barrio.",
            {},
            {"language"},
        ),
        ("Gracias. " + "a" * 300 + " lo añadimos a tu solicitud.", {"step_kind": "outcome"}, set()),
        ("Gracias. " + "a" * 300 + " te escribirá.", {"step_kind": "outcome"}, {"length"}),
        (
            "Gracias. " + "a" * 400 + " lo añadimos a tu solicitud.",
            {"step_kind": "outcome"},
            {"length"},
        ),
    ],
)
def test_each_check_catches_its_own_problem_only(settings, text, about, problems):
    assert _problems(settings, text, **about) == problems


@pytest.mark.parametrize(
    ("text", "asks"),
    [
        ("Mándame una foto de tu carnet.", True),
        ("¿Cuál es tu número de licencia?", True),
        ("Send me a photo of your licence, please.", True),
        ("What's your ID number?", True),
        ("Dime tu número de DNI por el enlace.", True),
        ("Por tu seguridad, no mandes fotos de tu DNI por aquí.", False),
        ("Sube la foto de tu carnet en este enlace: https://x.test/u", False),
        ("Please don't send ID documents here.", False),
        ("¿Qué carnet de conducir tienes?", False),
        ("¿Tienes permiso para trabajar en España?", False),
        # From a recorded run: it asks for the name, and says how to write it.
        (
            "Thanks, Brayan. Could you send your full name, first and last name as on your ID?",
            False,
        ),
        ("¿Me dices tu nombre y apellidos como aparecen en tu DNI?", False),
        ("Could you send your name and number as on your ID?", True),
        ("Dime tu nombre y el número como aparece en tu DNI.", True),
        ("Could you send your name as on your ID, and a photo of your ID?", True),
    ],
)
def test_the_id_boundary_tells_asking_from_warning(settings, text, asks):
    assert ("id_boundary" in _problems(settings, text, language=None)) == asks


# What the model really wrote in the round of live runs. The first list is one question each, with
# the follow-up docs/design.md section 6 allows. The second is a question asked twice, or a second
# question beside the first.
ONE_QUESTION = [
    "Thanks, Tomás. Here's what I have for your shifts:\nThursday to Sunday dinner\n"
    "Is that right? Yes or No?",
    "Thanks, Sergio. Have you worked as a delivery rider before? If so, for roughly how long?",
    "Gracias, Marco. ¿Planeas sacarla? Si es así, ¿más o menos cuándo?",
    "¿Planeas tramitar tu licencia de moto? Si es así, ¿más o menos para cuándo?",
    "Thanks, Marco. Since you don't have a licence yet, do you plan to get one? If so, roughly "
    "when? Licences in Mexico need you to be at least 18.",
]
TWO_QUESTIONS = [
    "Ahora dime, ¿qué disponibilidad tienes? Estas son las opciones: Jornada completa, Media "
    "jornada, Fines de semana. ¿Cuál te encaja?",
    "Tu seguro, ¿cubre también las entregas como repartidor? Elige una opción: Sí, No, No lo sé. "
    "¿Tu seguro cubre las entregas como repartidor?",
    "Which type of vehicle will you use to deliver? Options:\nMoped, Motorbike, Car\n"
    "Which one is yours?",
    "Now, what's your preferred time of day for deliveries: Morning, Afternoon, Evening, "
    "Flexible? Which one suits you best?",
    "Ahora, ¿qué disponibilidad tienes?\nJornada completa, Media jornada, Fines de semana\n"
    "¿Cuál te encaja?",
    "Con tu coche, ¿qué carnet tienes?\nB (coche), Ninguno\n¿Cuál es tu carnet de conducir?",
    "Which driving licence do you hold? Pick one:\nB (car), None\nWhich one do you have?",
    "¿Tienes algún vehículo propio, como coche o moto? Elige una opción: Sí, No. ¿Tienes "
    "vehículo propio?",
    "Son puestos en España, ¿verdad que te pilla bien? Ahora necesito tu código postal para ver "
    "qué tiendas te quedan cerca. ¿Cuál es?",
    # Made up: a follow-up never covers for another question.
    "¿Tienes moto? Si es así, ¿qué carnet tienes?",
    "¿Planeas sacarla? Si es así, ¿cuándo? ¿Y tienes seguro?",
    "Do you plan to get one? If so, when? If so, when?",
    "Yes or No? Do you have a car?",
]


@pytest.mark.parametrize("text", ONE_QUESTION)
def test_a_linked_follow_up_is_part_of_the_question(settings, text):
    assert "one_question" not in _problems(settings, text, language=None)


@pytest.mark.parametrize("text", TWO_QUESTIONS)
def test_a_repeated_or_second_question_still_fails(settings, text):
    assert "one_question" in _problems(settings, text, language=None)


@pytest.mark.parametrize(
    ("step_id", "text", "asks"),
    [
        ("experience", "¿Has trabajado antes como repartidor?", True),
        ("keep_me", "Podemos retomarlo en marzo. ¿Quieres que te escriba entonces?", True),
        ("insured_for_rider", "Sube la foto en este enlace seguro.", False),
        # The outcome said it, the question didn't.
        ("keep_me", "Podemos retomarlo a partir del 1 de marzo.", False),
        ("plan_to_fix.licence", "¿Tienes pensado sacarla?", True),
        ("plan_to_fix.licence", "Necesitas otro carnet.", False),
        ("plan_to_fix.licence", "Necesitas sacarte otro carnet. ¿Te gusta el azul?", False),
        # From live runs: ordinary wording the lists didn't know at first.
        ("full_name", "Gracias, Brayan. ¿Me compartes también tu apellido?", True),
        ("plan_to_fix.age", "¿Cumplirás los 18 más adelante?", True),
        ("preferred_schedule", "Thanks, Tomás. Which schedule works best for you?", True),
        ("licence_class", "Se necesita el permiso B (coche). ¿Tienes ese permiso?", True),
        ("start_date_confirm", "Anoto el lunes 18 de enero. ¿Esa fecha te funciona?", True),
        ("start_date_confirm", "Estas son las opciones. ¿Cuál te encaja?", False),
        # From a live run: the experience question sent on the insurance step.
        (
            "insured_for_rider",
            "Have you ever done delivery work before? Tell me if so, and how long and with "
            "which apps.",
            False,
        ),
        ("insured_for_rider", "¿Tienes experiencia en reparto?", False),
        ("location", "El cielo es azul y los peces nadan.", False),
        ("done", "Gracias, hasta pronto.", True),  # nothing to ask for
    ],
)
def test_a_message_has_to_ask_for_the_step_it_claims(settings, step_id, text, asks):
    assert ("asks_its_step" not in _problems(settings, text, step_id=step_id)) == asks


@pytest.mark.parametrize("language", ["es", "en"])
@pytest.mark.parametrize("country", ["ES", "MX"])
def test_every_pre_written_question_asks_for_its_own_step_and_no_junk_does(language, country):
    """Every step with words has a pre-written question that uses them, so the word lists can't
    drift from the wording."""
    data = yaml.safe_load(FALLBACKS_PATH.read_text(encoding="utf-8"))
    asked = [s for s in STEPS_WITH_WORDS if s in data]
    assert len(asked) > len(STEPS_WITH_WORDS) / 2
    for step in asked:
        # The plain booking message is for when there's no time to offer, so it asks nothing.
        entry = data["booking.again" if step == "booking" else step]
        text = entry.get(f"{language}-{country}") or entry[language]
        text = text.replace("{min_age}", "18")
        assert doesnt_ask(step, text) is None, text
    for step in STEPS_WITH_WORDS:
        assert doesnt_ask(step, "El cielo es azul. The sky is blue.")


def test_store_lines_are_read_in_order():
    text = "Estas tiendas:\n1. Sazón Chamberí (0.4 km)\n2. Sazón Centro (2 km)\n¿Te valen todas?"
    assert store_lines(text) == [("Sazón Chamberí", 0.4), ("Sazón Centro", 2.0)]


def _pre_written() -> list[Any]:
    """Every whole message in the wording file, in each locale it can go out in. Labels (options,
    days, reasons) are nested one level deeper and only ever appear inside one of these."""
    data = yaml.safe_load(FALLBACKS_PATH.read_text(encoding="utf-8"))
    locales: list[tuple[Language, Country]] = [("es", "ES"), ("es", "MX"), ("en", "ES")]
    return [
        pytest.param(key, entry.get(f"{lang}-{country}") or entry[lang], lang, country,
                     id=f"{key}-{lang}-{country}")
        for key, entry in data.items() if isinstance(entry.get("es"), str)
        for lang, country in locales
    ]  # fmt: skip


@pytest.mark.parametrize(("key", "text", "language", "country"), _pre_written())
def test_every_pre_written_message_passes(settings, key, text, language, country):
    text = text.replace("{question}", "¿Dónde vives?" if language == "es" else "Where do you live?")
    text = text.replace("{country_name}", {"ES": "España", "MX": "México"}[country])
    text = text.replace("{", "").replace("}", "")  # filled by code; the values aren't the point
    kind = "outcome" if key.startswith("outcome.") else None
    found = _problems(settings, text, language=language, country=country, step_kind=kind)
    assert found == set(), text
