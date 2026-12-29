"""Which country they want to work in: what counts as an answer, and that asking can't go round in
circles (docs/decisions/country-from-phone-number.md)."""

from __future__ import annotations

import pytest

from conftest import Chat, ex
from fakes import FakeGateway
from screening.vocab import Country, Status
from test_machine import _finish_work_fit, _qualified, _through_basics
from test_turn import _asked, _turn

NOT_HERE = ex(confirmation="no", location_text="Barcelona")


def _asked_which(settings, country: Country = "MX", place="Barcelona 08020") -> Chat:
    chat = Chat(settings, country=country)
    chat.state = _asked("location", country, "es")
    assert chat.say(location_text=place).id == "work_country"
    return chat


@pytest.mark.parametrize(
    ("country", "text"),
    [("MX", "Trabajé en España antes, ahora vivo aquí"), ("MX", "Mi hermano vive en España"),
     ("MX", "I used to live in Spain, now I live here"), ("ES", "Mi novia es de México"),
     ("ES", "Conozco México muy bien"), ("MX", "España me encanta")],
)  # fmt: skip
def test_a_country_mentioned_in_passing_moves_nobody(settings, country, text):
    chat = _asked_which(settings, country, "Barcelona 08020" if country == "MX" else "Monterrey")
    before = chat.state.fields.model_copy(deep=True)
    assert chat.say(text=text).id == "work_country"  # the model read no place, so ask again
    assert chat.state.country == country
    assert chat.state.fields == before


@pytest.mark.parametrize(
    "text",
    ["Estoy en España", "España", "vivo en España", "Ando en España jaja", "I'm in Spain",
     "I live in Spain", "Quiero trabajar en España", "en España, gracias"],
)  # fmt: skip
def test_the_place_and_nothing_else_is_read_by_code(settings, text):
    chat = _asked_which(settings)
    chat.say(text=text)
    assert chat.state.country == "ES"


def test_when_code_and_the_model_disagree_we_ask_and_wipe_nothing(settings):
    chat = _asked_which(settings)
    before = chat.state.fields.model_copy(deep=True)
    step = chat.say(text="España", location_text="México")
    assert (step.id, chat.state.country) == ("work_country", "MX")
    assert chat.state.fields == before
    assert chat.state.progress.attempts == {"work_country": 1}
    chat.say(button="work_country:ES")
    assert chat.state.country == "ES"


def test_a_place_nobody_knows_leaves_the_question_open(settings):
    chat = _asked_which(settings)
    assert chat.say(text="vivo aquí", location_text="aquí").id == "work_country"
    assert chat.state.progress.attempts == {"work_country": 1}


async def test_after_two_unclear_answers_we_go_with_the_country_we_had(settings):
    state = _asked_which(settings).state
    first = await _turn(state, "asdf", FakeGateway([ex()]), settings)
    assert first.step is not None
    assert first.step.id == "work_country"
    second = await _turn(first.state, "asdf", FakeGateway([ex()]), settings)
    assert second.step is not None
    assert (second.step.id, second.step.name_country) == ("location", True)
    assert second.state.country == "MX"
    assert second.state.progress.country_settled


def _at_the_readback(settings, country: Country = "MX") -> Chat:
    chat = Chat(settings, country=country)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True, right_to_work="yes")
    chat.say(location_text="06700" if country == "MX" else "28010")
    chat.say(button="store_all")
    chat.say(own_vehicle=True, vehicle_type="motorbike", licence_class="A1")
    _finish_work_fit(chat)
    return chat


def test_a_place_in_the_other_country_at_the_readback_asks_which(settings):
    chat = _at_the_readback(settings)
    before = chat.state.fields.model_copy(deep=True)
    assert chat.say(NOT_HERE, text="No, vivo en Barcelona").id == "work_country"
    assert chat.state.fields == before  # nothing is wiped until they say
    assert chat.say(button="work_country:ES").id == "right_to_work"
    assert chat.state.country == "ES"
    assert chat.say(right_to_work="yes").id == "commute_offer"
    chat.say(button="commute_offer:yes")
    chat.say(licence_class="A1")
    assert (chat.step.id, chat.step.kind) == ("confirm", "confirm")  # the new read-back


def test_staying_shows_the_readback_again_and_it_cannot_loop(settings):
    chat = _at_the_readback(settings)
    chat.say(NOT_HERE, text="No, vivo en Barcelona")
    step = chat.say(button="work_country:MX")
    assert (step.id, step.kind) == ("confirm", "confirm")
    seen = []
    for _ in range(6):
        seen.append(chat.say(NOT_HERE, text="No, vivo en Barcelona").id)
    assert seen.count("confirm") <= settings.max_field_attempts
    assert seen[-1] in ("upload", "done")


def test_junk_at_the_country_question_after_the_readback_moves_on(settings):
    chat = _at_the_readback(settings)
    chat.say(text="No, Barcelona", confirmation="no", location_text="Barcelona")
    assert chat.say(text="asdf").id == "work_country"
    assert chat.say(text="asdf").id == "confirm"
    assert (chat.state.country, chat.state.fields.postcode) == ("MX", "06700")


def test_a_place_in_the_other_country_after_the_outcome_asks_which(settings):
    chat = _qualified(settings, "MX")
    moved, text = ex(location_text="Barcelona"), "Ahora vivo en Barcelona"
    assert chat.say(moved, text=text).id == "work_country"
    step = chat.say(button="work_country:MX")
    assert (step.id, chat.state.status) == ("upload", Status.QUALIFIED)
    assert chat.say(moved, text=text).id == "upload"  # told us already, so it isn't asked for ever
    assert chat.state.status == Status.QUALIFIED


def test_naming_the_city_they_live_in_still_moves_them(settings):
    """The model's own reading is never overruled."""
    chat = _through_basics(settings)
    chat.say(text="Vivo en Ciudad de México", location_text="Ciudad de México")
    assert chat.state.country == "MX"
