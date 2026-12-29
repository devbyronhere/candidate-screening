"""The common answers list: what it reads, and what it leaves to the model."""

from __future__ import annotations

import pytest

from conftest import TODAY, Chat, ex
from screening.agent.common_answers import CommonAnswers
from screening.agent.machine import Inbound, apply_extraction
from screening.llm.prompts import EXTRACT_SYSTEM
from screening.vocab import Country, Language

LIST = CommonAnswers.default()


@pytest.mark.parametrize(
    ("step", "text", "meaning"),
    [
        ("experience", "Ninguna", "none"),
        ("experience", "nada", "none"),
        ("experience", "None", "none"),
        ("experience", "cero", "none"),
        ("experience", "0", "none"),
        ("experience", "un poco", "some"),
        ("start_date", "Cuando sea jaja", "now"),
        ("start_date", "cuando queráis", "now"),
        ("start_date", "Cuando ustedes quieran!!", "now"),
        ("start_date", "whenever lol 😂", "now"),
        ("start_date", "ASAP", "now"),
        ("start_date", "yaaaa", "now"),
        ("start_date", "lo antes posible, gracias", "now"),
        ("preferred_schedule", "me da igual", "flexible"),
        ("preferred_schedule", "any", "flexible"),
        ("preferred_schedule", "lo que sea", "flexible"),
        ("store_choice", "me da igual", "store_all"),
        ("licence_class", "la A1", "A1"),
        ("licence_class", "I don’t have one", "none"),
        ("own_vehicle", "siiii", "yes"),
        ("work_country", "en México", "MX"),
    ],
)
def test_a_listed_answer_is_read_by_code(step, text, meaning):
    assert LIST.meaning(step, text) == meaning


@pytest.mark.parametrize(
    ("step", "text"),
    [
        ("experience", "No, tengo dos años"),
        ("experience", "No, tengo experiencia"),  # the comma turns it round
        ("vehicle_type", "bike"),
        ("vehicle_type", "scooter"),
        ("availability", "me da igual"),
        ("shift_grid", "any"),
        ("keep_me", "ok"),
        ("start_date", "mañana"),
        ("start_date", "ahorita"),
        ("store_choice", "sí"),
        ("plan_to_fix.licence", "de momento no"),
        ("plan_to_fix.age", "no"),
        ("start_date", "¿ya?"),  # a question to us
        ("start_date", "jaja"),
        ("full_name", "no"),
    ],
)
def test_anything_that_could_mean_two_things_is_left_to_the_model(step, text):
    assert LIST.meaning(step, text) is None


def test_a_phrase_with_two_meanings_for_a_question_does_not_load():
    said = {"es": ["ya"]}
    with pytest.raises(ValueError, match="two things"):
        CommonAnswers({"right_to_work": {"yes": said, "no": said}})
    with pytest.raises(ValueError, match="can't mean"):
        CommonAnswers({"start_date": {"later": said}})


def test_the_extraction_prompt_has_every_phrase():
    for step, _, said in LIST.examples():
        for phrase in said:
            assert f"- {step}: " in EXTRACT_SYSTEM
            assert f'"{phrase}"' in EXTRACT_SYSTEM


@pytest.mark.parametrize(
    ("country", "language", "text"),
    [("ES", "es", "Cuando sea"), ("MX", "es", "Cuando quieran"), ("ES", "en", "whenever lol")],
)
def test_the_list_beats_the_model_for_the_question_just_asked(
    settings, country: Country, language: Language, text
):
    chat = Chat(settings, country=country, language=language)
    chat.state.last_step = "start_date"
    wrong = ex(off_topic=True, preferred_schedule="morning", notes=["Joked about the date"])
    apply_extraction(chat.state, wrong, Inbound(text=text), settings, TODAY)
    assert chat.state.fields.start_date == TODAY
    assert chat.state.fields.preferred_schedule is None
    assert chat.state.memory.notes == ["Joked about the date"]
    assert chat.state.flags == []


@pytest.mark.parametrize(
    "inbound",
    [Inbound(text="ya", before_question=True), Inbound(text="ya", media_count=1)],
    ids=["sent-before-the-question", "beside-a-file"],
)
def test_the_list_is_only_for_an_answer_to_the_question(settings, inbound):
    chat = Chat(settings)
    chat.state.last_step = "start_date"
    apply_extraction(chat.state, ex(), inbound, settings, TODAY)
    assert chat.state.fields.start_date is None


def test_whenever_inside_a_longer_message_is_now_too(settings):
    chat = Chat(settings)
    chat.state.last_step = "availability"
    said = ex(availability="part_time", start_date_text="cuando sea")
    inbound = Inbound(text="Media jornada, y empiezo cuando sea")
    apply_extraction(chat.state, said, inbound, settings, TODAY)
    assert chat.state.fields.start_date == TODAY
