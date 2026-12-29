"""A nationality that isn't citizenship where the job is. "Soy mexicano" in a chat about Spain says
they need a permit, and the model reads it as citizen
(docs/decisions/right-to-work-and-age.md)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.documents import required_documents
from screening.agent.machine import TO_CHECK_FLAG, Inbound
from screening.agent.nationality import claimed_nationality
from screening.agent.state import CandidateState
from screening.agent.turn import run_turn
from screening.clock import FixedClock
from screening.vocab import Country, Language, Status

CLOCK = FixedClock(datetime(2027, 1, 13, 10, 0, tzinfo=UTC))
CITIZEN: dict[str, Any] = {"right_to_work": "yes", "right_to_work_basis": "citizen"}
PERMIT: dict[str, Any] = {"right_to_work": "yes", "right_to_work_basis": "permit"}


def _state(country: Country = "ES", language: Language = "es", **fields) -> CandidateState:
    phone = "+34600000001" if country == "ES" else "+525500000001"
    state = CandidateState(
        phone=phone, country=country, language=language, last_step="right_to_work"
    )
    state.fields.full_name, state.fields.age_18_plus = "Alex Prueba Ruiz", True
    for name, value in fields.items():
        setattr(state.fields, name, value)
    return state


def _qualified(settings, **fields) -> CandidateState:
    """Told they qualify, with every answer in."""
    state = _state(**fields)
    f = state.fields
    f.postcode, f.stores_chosen = "28010", "all"
    f.own_vehicle, f.vehicle_type = True, "car"
    f.licence_held, f.licence_class, f.licence_years_held = True, "B", 5
    f.insured_for_rider, f.availability, f.preferred_schedule = "yes", "full_time", "evening"
    f.shift_grid, f.start_date = {"mon": ["dinner"]}, CLOCK.now().date()
    f.experience_years, f.experience_platforms = 1, ["glovo"]
    for what in ("store_choice", "shift_grid", "start_date", "readback"):
        state.confirm(what)
    state.status, state.last_step = Status.QUALIFIED, "upload"
    state.progress.outcome_told = True
    return state


async def _says(state, text: str, settings, uploaded=(), held=frozenset(), **read):
    gateway = FakeGateway(extractions=[ex(**read)])
    return await run_turn(
        state, Inbound(text=text), [], gateway, settings, CLOCK, uploaded=uploaded, held=held
    )


# --- which messages rest only on the other nationality -------------------------------------------


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("ES", "soy mexicano"),
        ("ES", "Soy MEXICANA pero vivo en Madrid"),
        ("ES", "Yes, I'm Mexican"),
        ("ES", "soy mexicano con papeles"),
        ("ES", "soy de México"),
        ("ES", "soy mexicano y hablo español"),
        ("ES", "hablo inglés y español, soy mexicano"),
        ("ES", "soy mexicano, tengo residencia española"),
        ("ES", "soy mexicano y mi mujer es española"),
        ("ES", "mi madre tiene nacionalidad española y yo soy mexicano"),
        ("ES", "no soy español, soy mexicano"),
        ("ES", "I'm not a Spanish citizen, I'm Mexican"),
        ("ES", "soy mexicano, estoy tramitando la nacionalidad española"),
        ("ES", "tengo doble nacionalidad, mexicana y argentina"),
        ("MX", "soy español"),
        ("MX", "I'm Spanish"),
        ("MX", "soy italiana"),
        ("MX", "soy español y hablo español"),
        ("ES", "hablo español y soy mexicana"),
        # Nor is someone else's, or what they cook.
        ("ES", "soy hija de mexicano y española"),
        ("ES", "soy mexicana, trabajé en cocina española y mexicana"),
        ("ES", "soy mexicano, my parents are Mexican and Spanish"),
    ],
)
def test_the_other_nationality_alone_is_not_citizenship(settings, country, text):
    assert claimed_nationality(text, country, settings) == "other"


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("ES", "soy española"),
        ("ES", "tengo nacionalidad española"),
        ("ES", "Soy mexicano y español"),
        ("ES", "soy mexicano y español y quiero trabajar"),
        ("ES", "soy mexicana, también española"),
        ("ES", "soy mexicano con pasaporte español"),
        ("ES", "I'm Mexican and Spanish"),
        ("ES", "I'm Mexican but I have Spanish nationality"),
        ("ES", "tengo doble nacionalidad"),
        ("ES", "soy mexicano, tengo doble nacionalidad"),
        ("ES", "soy mexicano-española"),
        ("ES", "soy italiano"),
        ("ES", "soy mexicano e italiano"),
        ("ES", "I'm a Romanian citizen"),
        ("ES", "sí"),
        ("MX", "soy mexicano"),
        ("MX", "soy español y mexicano"),
        ("MX", "soy mexicana, viví en España con mi novio español"),
        # Both named, in either order, with no "soy".
        ("ES", "Española y mexicana"),
        ("ES", "mexicana y española"),
        ("ES", "Spanish and Mexican"),
        ("ES", "tengo la mexicana y la española"),
        ("ES", "tengo las dos, la española y la mexicana"),
        ("ES", "I have Spanish and Mexican passports"),
        ("ES", "soy mexicana y ciudadana de la UE"),
        ("ES", "soy mexicano nacionalizado español"),
        ("MX", "Española y mexicana"),
        ("MX", "mexicana y española"),
        ("MX", "Mexican and Spanish"),
        # A language isn't a nationality.
        ("MX", "hablo español"),
        ("MX", "tengo INE y hablo español"),
        ("MX", "sí, hablo inglés, francés y español"),
        ("MX", "hablo muy bien el español"),
        ("MX", "yes, I speak Spanish and English"),
        ("MX", "sí, español e inglés"),
        ("MX", "sí, ¿podemos seguir en español?"),
        ("MX", "yes, my Spanish is good"),
        ("MX", "yes, I'm a native Spanish speaker"),
        ("MX", "sí, mi idioma es el español"),
    ],
)
def test_citizenship_where_the_job_is_still_counts(settings, country, text):
    assert claimed_nationality(text, country, settings) != "other"


# The citizenship that counts belongs to someone else, or they don't have it (any more, or yet).
NOT_THEIRS = [
    ("ES", "Soy mexicano, casado con una ciudadana española"),
    ("ES", "soy mexicano casado con una española"),
    ("ES", "soy mexicano, mi mujer, ciudadana española"),
    ("ES", "soy mexicana, hija de ciudadano español"),
    ("ES", "soy mexicana y ella tiene nacionalidad española"),
    ("ES", "soy mexicano, tengo esposa española"),
    ("ES", "soy mexicano, tengo tarjeta de familiar de ciudadano de la UE"),
    ("ES", "soy mexicano, casado con una chica con doble nacionalidad"),
    ("ES", "I'm Mexican, married to a Spanish citizen"),
    ("ES", "I'm Mexican and I have a Spanish wife"),
    ("ES", "I'm Mexican, my husband has Spanish nationality"),
    ("ES", "soy mexicano y la española la tiene mi mujer"),
    ("MX", "soy español, casado con una ciudadana mexicana"),
    ("MX", "soy española, hija de ciudadano mexicano"),
    ("MX", "I'm Spanish, married to a Mexican citizen"),
    ("ES", "soy mexicano, me falta la nacionalidad española"),
    ("ES", "soy mexicano, en dos años tendré la nacionalidad española"),
    ("ES", "soy mexicano y puedo pedir la nacionalidad española"),
    ("ES", "soy mexicano, la nacionalidad española no la tengo"),
    ("ES", "soy mexicano, la nacionalidad española, todavía no"),
    ("ES", "soy mexicano, tengo la nacionalidad española pendiente"),
    ("ES", "soy mexicano, tengo la nacionalidad española, en trámite"),
    ("ES", "soy mexicano, tengo solicitada la nacionalidad española"),
    ("ES", "soy mexicano, perdí la nacionalidad española"),
    ("ES", "soy mexicano, me falta la doble nacionalidad"),
    ("ES", "I'm Mexican, I will get Spanish citizenship next year"),
    ("MX", "soy español, me falta la nacionalidad mexicana"),
    ("MX", "soy español, he solicitado la nacionalidad mexicana"),
    ("MX", "I'm Spanish, waiting for Mexican citizenship"),
]


@pytest.mark.parametrize(("country", "text"), NOT_THEIRS)
def test_a_citizenship_that_is_not_theirs_does_not_count(settings, country, text):
    assert claimed_nationality(text, country, settings) == "other"


@pytest.mark.parametrize(("country", "text"), NOT_THEIRS)
async def test_nor_does_it_verify_them_on_the_licence_photo(settings, country, text):
    held = frozenset({"licence"})
    state = _qualified(settings, **CITIZEN)
    if country == "MX":
        state.country, state.phone = "MX", "+525500000001"
        state.fields.postcode, state.fields.licence_class = "06700", "A"
    result = await _says(state, text, settings, ("licence",), held, **CITIZEN)
    assert result.state.status is not Status.VERIFIED
    assert result.step is not None
    assert result.step.id == "right_to_work"


@pytest.mark.parametrize(
    ("country", "first", "text"),
    [
        ("ES", "soy mexicano", "sí, estoy casado con una ciudadana española"),
        ("ES", "soy mexicano", "sí, tarjeta de familiar de ciudadano de la UE"),
        ("ES", "soy mexicano", "sí, mi mujer es española"),
        ("ES", "soy mexicano", "me falta la nacionalidad española"),
        ("ES", "soy mexicano", "la española la estoy esperando"),
        ("ES", "I'm Mexican", "yes, my wife is a Spanish citizen"),
        ("ES", "I'm Mexican", "yes, I applied for Spanish citizenship"),
        ("MX", "soy español", "sí, estoy casado con una ciudadana mexicana"),
        ("MX", "soy español", "me falta la nacionalidad mexicana"),
    ],
)
async def test_nor_does_it_settle_our_second_question(settings, country, first, text):
    asked = await _says(_state(country), first, settings, **CITIZEN)
    yes = await _says(asked.state, text, settings, **CITIZEN)
    assert yes.state.fields.right_to_work_basis is None
    assert "work_permit" in required_documents(yes.state, settings)


@pytest.mark.parametrize(
    ("country", "text"),
    [
        ("ES", "soy mexicano y tengo la nacionalidad española"),
        ("ES", "soy mexicano, casado, y tengo nacionalidad española"),
        ("ES", "estoy casado con una mexicana y soy español"),
        ("ES", "soy mexicano, tengo la nacionalidad española desde 2010"),
        ("ES", "soy mexicano, tengo la nacionalidad española por mi madre"),
        ("ES", "tengo doble nacionalidad, mexicana y española"),
        ("ES", "I'm Mexican with a Spanish passport"),
        ("ES", "soy mexicano con doble nacionalidad española"),
        ("ES", "Mexicana, y también tengo la española"),
        ("MX", "soy español y tengo la nacionalidad mexicana"),
        ("MX", "I'm Spanish and I'm a Mexican citizen"),
    ],
)
def test_their_own_second_citizenship_still_counts(settings, country, text):
    assert claimed_nationality(text, country, settings) == "here"


def test_the_words_are_a_setting():
    settings = make_settings(nationality_words={"ES": ["x"], "EU": ["y"], "MX": ["azteca"]})
    assert claimed_nationality("soy azteca", "ES", settings) == "other"
    assert claimed_nationality("soy mexicano", "ES", settings) is None


# --- at the question ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("country", "language", "text", "says"),
    [
        ("ES", "es", "soy mexicano", "en España"),
        ("ES", "en", "Yes, I'm Mexican", "in Spain"),
        ("MX", "es", "soy español", "en México"),
        ("MX", "en", "I'm Spanish", "in Mexico"),
    ],
)
async def test_we_ask_again_and_never_say_we_did_not_understand(
    settings, country, language, text, says
):
    result = await _says(_state(country, language), text, settings, **CITIZEN)
    f = result.state.fields
    assert (f.right_to_work, f.right_to_work_basis) == (None, None)
    assert result.step is not None
    assert result.step.id == "right_to_work"
    assert says in result.text
    assert result.text.startswith(("Gracias por decírmelo.", "Thanks for telling me."))
    assert "entend" not in result.text
    assert "understand" not in result.text
    assert result.text.count("?") == 1
    assert len(result.text) <= settings.reply_max_chars


async def test_their_answer_to_that_counts(settings):
    asked = await _says(_state(), "soy mexicano", settings, **CITIZEN)
    permit = await _says(asked.state, "tengo permiso", settings, **PERMIT)
    assert "work_permit" in required_documents(permit.state, settings)
    both = await _says(asked.state, "también soy española", settings, **CITIZEN)
    assert both.state.fields.right_to_work_basis == "citizen"
    assert "work_permit" not in required_documents(both.state, settings)


async def test_a_bare_yes_to_that_still_needs_the_permit_photo(settings):
    """ "Sí" doesn't say which of the two they have, and they've told us they're Mexican."""
    asked = await _says(_state(), "soy mexicano", settings, **CITIZEN)
    yes = await _says(asked.state, "sí", settings, right_to_work="yes")
    assert yes.state.fields.right_to_work == "yes"
    assert "work_permit" in required_documents(yes.state, settings)


LONGER_YES = [
    ("ES", "soy mexicano", "Sí, tengo"),
    ("ES", "soy mexicano", "sí la tengo"),
    ("ES", "soy mexicano", "sí, claro que sí"),
    ("ES", "soy mexicano", "sí, soy ciudadano"),
    ("ES", "soy mexicano", "sí, la tarjeta española"),
    ("ES", "soy mexicano", "sí, hablo español"),
    ("ES", "I'm Mexican", "yes, both"),
    ("MX", "soy español", "Sí, tengo"),
    ("MX", "I'm Spanish", "yes, I have it"),
]


@pytest.mark.parametrize(("country", "first", "text"), LONGER_YES)
async def test_a_longer_yes_read_as_citizen_still_needs_the_permit_photo(
    settings, country, first, text
):
    """The chat so far has "soy mexicano" in it, so the model can read any yes as citizen."""
    asked = await _says(_state(country), first, settings, **CITIZEN)
    yes = await _says(asked.state, text, settings, **CITIZEN)
    f = yes.state.fields
    assert (f.right_to_work, f.right_to_work_basis) == ("yes", None)
    assert "work_permit" in required_documents(yes.state, settings)


@pytest.mark.parametrize(
    ("country", "first", "text"),
    [
        ("ES", "soy mexicano", "sí, la española"),
        ("ES", "soy mexicano", "Española"),
        ("ES", "soy mexicano", "sí, soy ciudadano español"),
        ("ES", "soy mexicano", "italiana"),
        ("ES", "soy mexicano", "tengo doble nacionalidad"),
        ("ES", "I'm Mexican", "yes, Spanish"),
        ("MX", "soy español", "sí, la mexicana"),
        ("MX", "I'm Spanish", "Mexican too"),
    ],
)
async def test_naming_a_citizenship_that_counts_settles_it(settings, country, first, text):
    asked = await _says(_state(country), first, settings, **CITIZEN)
    both = await _says(asked.state, text, settings, **CITIZEN)
    assert both.state.fields.right_to_work_basis == "citizen"
    assert "work_permit" not in required_documents(both.state, settings)


@pytest.mark.parametrize(("country", "text"), [("ES", "soy mexicano"), ("MX", "soy español")])
async def test_a_yes_with_no_basis_is_asked_again_too(settings, country, text):
    result = await _says(_state(country), text, settings, right_to_work="yes")
    assert result.state.fields.right_to_work is None
    assert result.step is not None
    assert result.step.id == "right_to_work"
    assert result.text.startswith("Gracias por decírmelo.")


async def test_a_surname_is_not_a_nationality(settings):
    state = _state("MX")
    state.fields.full_name = "Luis Alemán Pérez"
    text = "Soy ciudadano, me llamo Luis Alemán Pérez"
    result = await _says(state, text, settings, **CITIZEN)
    assert result.state.fields.right_to_work_basis == "citizen"


async def test_never_readable_ends_with_a_recruiter_and_never_verified(settings):
    first = await _says(_state(), "soy mexicano", settings, **CITIZEN)
    second = await _says(first.state, "que soy mexicano", settings, **CITIZEN)
    assert "failed_twice:right_to_work" in second.state.flags
    assert second.text.startswith("No pasa nada, un reclutador te lo preguntará.")
    told = _qualified(settings)  # the rest of the chat, all answered
    told.status, told.progress.outcome_told = Status.IN_PROGRESS, False
    told.flags, told.progress.gave_up = [*second.state.flags], [*second.state.progress.gave_up]
    told.progress.other_nationality_said = second.state.progress.other_nationality_said
    told.last_step = "confirm"
    end = await _says(told, "gracias", settings, uploaded=("licence",))
    assert end.state.status is Status.NOT_ELIGIBLE  # a draft for a recruiter
    assert "failed_twice:right_to_work" in end.state.flags
    assert "work_permit" in required_documents(end.state, settings)


# --- later in the chat ----------------------------------------------------------------------------


async def test_a_saved_permit_stays(settings):
    state = _state(**PERMIT)
    state.last_step = "location"
    result = await _says(state, "soy mexicano", settings, **CITIZEN)
    assert result.state.fields.right_to_work_basis == "permit"
    assert result.step is not None
    assert result.step.id == "location"


async def test_a_saved_yes_is_asked_again_and_costs_no_try_on_the_other_question(settings):
    state = _state(right_to_work="yes")
    state.last_step = "location"
    result = await _says(state, "soy mexicano", settings, **CITIZEN)
    assert result.step is not None
    assert result.step.id == "right_to_work"
    assert result.text.startswith("Gracias por decírmelo.")
    assert result.state.progress.attempts == {}


async def test_a_saved_no_stays_a_no(settings):
    state = _state(right_to_work="no")
    state.last_step = "plan_to_fix.right_to_work"
    result = await _says(state, "soy mexicano", settings, **CITIZEN)
    assert result.state.fields.right_to_work == "no"


# --- the path to verified -------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["soy mexicano", "soy mexicano con papeles"])
async def test_the_licence_photo_alone_never_verifies_a_permit_holder(settings, text):
    state = _qualified(settings, **PERMIT)
    assert required_documents(state, settings) == ["licence", "work_permit"]
    result = await _says(state, text, settings, ("licence",), frozenset({"licence"}), **CITIZEN)
    assert result.state.status is Status.QUALIFIED
    assert required_documents(result.state, settings) == ["licence", "work_permit"]


@pytest.mark.parametrize("text", ["Sí, tengo", "sí señor"])
async def test_a_longer_yes_never_verifies_on_the_licence_photo_alone(settings, text):
    state, held = _qualified(settings, **CITIZEN), frozenset({"licence"})
    asked = await _says(state, "soy mexicano", settings, ("licence",), held, **CITIZEN)
    result = await _says(asked.state, text, settings, ("licence",), held, **CITIZEN)
    assert result.state.status is Status.QUALIFIED
    assert required_documents(result.state, settings) == ["licence", "work_permit"]


async def test_a_yes_with_no_basis_never_verifies_on_the_licence_photo_alone(settings):
    state = _qualified(settings, right_to_work="yes")
    result = await _says(state, "soy mexicano", settings, ("licence",), frozenset({"licence"}),
                         right_to_work="yes")  # fmt: skip
    assert result.state.status is Status.IN_PROGRESS
    assert result.step is not None
    assert result.step.id == "right_to_work"


async def test_a_spanish_citizen_is_still_verified_on_the_licence_photo(settings):
    state = _qualified(settings, **PERMIT)
    result = await _says(
        state, "tengo nacionalidad española", settings, ("licence",), frozenset({"licence"}),
        **CITIZEN,
    )  # fmt: skip
    assert result.state.status is Status.VERIFIED


async def test_someone_qualified_as_a_citizen_is_asked_again(settings):
    state = _qualified(settings, **CITIZEN)
    result = await _says(state, "soy mexicano", settings, **CITIZEN)
    assert result.state.status is Status.IN_PROGRESS
    assert result.step is not None
    assert result.step.id == "right_to_work"


async def test_once_verified_nothing_changes_and_a_recruiter_looks(settings):
    state = _qualified(settings, **CITIZEN)
    state.status = Status.VERIFIED
    every_gate = frozenset({"age", "right_to_work", "area", "vehicle", "licence", "insurance",
                            "start_date"})  # fmt: skip
    result = await _says(state, "soy mexicano", settings, ("licence",), every_gate, **CITIZEN)
    assert result.state.status is Status.VERIFIED
    assert result.state.fields.right_to_work == "yes"
    assert TO_CHECK_FLAG in result.state.flags
