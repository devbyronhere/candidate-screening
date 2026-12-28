"""The checks that run on every message of every eval run, each on messages that should pass and
messages that should fail, plus every pre-written message against all of them."""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from screening.agent.wording import FALLBACKS_PATH
from screening.evals.messages import (
    EVERY_MESSAGE,
    AgentMessage,
    detect_language,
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
        ("a" * 501, {"step_id": "confirm"}, {"length"}),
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
    ],
)
def test_the_id_boundary_tells_asking_from_warning(settings, text, asks):
    assert ("id_boundary" in _problems(settings, text, language=None)) == asks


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
    text = text.replace("{", "").replace("}", "")  # filled by code; the values aren't the point
    kind = "outcome" if key.startswith("outcome.") else None
    found = _problems(settings, text, language=language, country=country, step_kind=kind)
    assert found == set(), text
