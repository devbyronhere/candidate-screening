"""What a message means for the recruiter call: Claude reads it, code decides
(docs/decisions/journey-order-booking-and-reprompts.md).

The model is faked at its worst here. Each phrase is tried with every row the model could name,
and the only rows it may book are the ones the words agree with. Whether the real model names the
right one is for the live phrases (evals/booking_phrases.yaml)."""

from __future__ import annotations

from datetime import date

import pytest

from conftest import ex, make_settings
from screening.agent.call_reply import CallReply, call_context, read_call_reply
from screening.agent.extraction import CallAnswer, CallMeaning
from screening.agent.gateway import ExtractRequest
from screening.agent.state import CandidateState
from screening.llm.prompts import extract_user_message

SETTINGS = make_settings()
TODAY = date(2027, 1, 13)  # a Wednesday
_TIMES = {"13": ("1200", "1330", "1430", "1600", "1730"),
          "14": ("1000", "1200", "1400", "1530", "1730")}  # fmt: skip
TEN = [f"2027-01-{day}T{at}" for day, times in _TIMES.items() for at in times]
# The first days of a month, when a day of the month is also a row.
NEW_YEAR = date(2027, 1, 4)  # a Monday
EARLY = [s.replace("-13T", "-04T").replace("-14T", "-05T") for s in TEN]


def about_the_call(offered: list[str], **progress) -> CandidateState:
    state = CandidateState(phone="+34600000021", country="ES", language="es")
    state.progress.call_slots_offered = offered
    for name, value in progress.items():
        setattr(state.progress, name, value)
    return state


def read(
    text: str,
    means: CallMeaning | None = None,
    row: int | None = None,
    *,
    state: CandidateState | None = None,
    asked: str = "booking",
    today: date = TODAY,
) -> CallReply | None:
    answer = CallAnswer(means=means, row=row) if means else None
    state = state or about_the_call(TEN)
    return read_call_reply(state, text, ex(booking=answer), asked, today, SETTINGS)


def bookable(text: str, offered: list[str], today: date) -> set[int]:
    """The rows it could book, whatever row the model names."""
    rows = set()
    for row in range(-1, len(offered) + 3):
        reply = read(text, "pick", row, state=about_the_call(offered), today=today)
        assert reply is not None
        if reply.slot is not None:
            rows.add(offered.index(reply.slot) + 1)
        else:
            assert reply.means == "unclear"
    return rows


def _table(groups: dict[tuple[int, ...], str]) -> list[tuple[str, set[int]]]:
    return [
        (said.strip(), set(rows))
        for rows, phrases in groups.items()
        for said in phrases.replace("\n", "|").split("|")
        if said.strip()
    ]


PICKS = {
    (1,): """la primera | the first one | hoy a las 12 | sí, la 1 | si 1 | 1 si | 1. | 1st | 1ra
        1era | primero | hola primero gracias | primera | la 1 a las 12""",
    (2,): """hola 2 | quiero 2 | 2 please | la segunda opción | segunda | second | 2nd | 2ª | 2da
        la 2da por favor | a la 1:30 | 1:30 | 13:30 | el miercoles a la 1:30 | a la una y media
        2. mié 13 ene, 13:30 | 2. 13:30 | 13 ene 13:30 | opción 2, 13:30 | la 2 13:30
        la 2 a las 13:30 | la 2, la de las 13:30""",
    (3,): """3 | la 3 | opción 3 | la 3 por favor | La número 3 | 3️⃣ | ③ | #3 | 3) | 3! | 👍 3
        tres | la tres | el tres | la número tres | three | number three | hoy 3 | 14:30 | 2:30
        miércoles 14:30 | 2:30 pm | half past two | las dos y media | puede ser la 3 | el 3
        la 3 si puede ser | la 3 está bien | la 3 me viene bien | me viene bien la 3
        me va bien la 3 | me queda bien la 3 | la 3 me funciona | me late la 3 | la 3 porfis
        va, la 3 | sale, la 3 | órale la 3 | agéndame la 3 | apúntame a la 3 | resérvame la 3
        3rd one | 3ra | la 3ra | 3 gracias | I can do 3 | bueno, la 3 sí puedo
        La 3, gracias. ¿Cuánto pagan? | La 3. ¿Son 20 horas a la semana?""",
    (4,): """a las cuatro | a las cuatro de la tarde | ¿Puede ser a las 4? | no, la 4 | mejor la 4
        la 4 mejor | perdón, la 4 | quería decir la 4 | la de las 4 | 4 pm | 16h | 16 h | 16hs
        las 16 | the 4pm one | at 4 | 4 please | 4 works for me | 4 is good | number 4 please
        #4 please | option 4 | I'll go with 4 | let's do 4pm | today at 4 | today 4 | is 4 ok?
        ¿Sigue libre la 4? | ¿la 4? | a las 4? | can we do 4pm? | what about 4? | qué tal la 4?
        me apuntas a la 4? | la cuarta opción | la 4ta | I can take 4 | 4 en punto | 16:00h
        16:00 h | 16:00hs | 4, 16:00 | 4 (16:00) | la cuarta, a las 4""",
    (5,): "hoy 17:30 | can I have 5? | la de las 5:30 de hoy | dame 5 | 5ta",
    (6,): """la primera de mañana | la primera del jueves | the first one tomorrow | a las diez
        jueves a las diez | mañana a las 10 | mañana a las 10:00 | mañana a las 10:00 hrs
        a las 10:00h | mañana por la mañana a las 10 | mañana a las 10 de la mañana
        jueves 14 a las 10 | el 14 a las 10 | Thursday 14th 10am | la de las 10 del jueves
        a las 10 am | the 10 o'clock | 10 o'clock on thursday | thursday at 10? | at 10
        hoy no, mañana a las 10 | el día 14 a las 10 | jue 14 ene, 10:00 | 6. jue 14 ene, 10:00
        las 10 de mañana | jueves 14 de enero a las 10:00 (hora de Madrid)""",
    (7,): """jueves a mediodía | jueves 12 | let's do thursday at 12 | noon thursday
        la segunda de mañana | la 7 a las 12""",
    (9,): "a las 3 y media | 3:30 | 15:30 | el jueves a las 3 y media | nueve | la 9",
    (10,): """la última | the last one | jueves 17:30 | mañana 17:30 | las 17:30 de mañana
        la última del jueves | esta no, la de mañana a las 5 y media""",
    # Two rows named. Which one they settled on is the model's to say.
    (3, 4): "la 3 no, la 4 | no la 3 sino la 4 | la 3, no, espera, la 4",
    # Nothing on the list, or more than one row of it.
    (): """a las 4 y media | 17:30 | 17h30 | a las 5:30 | 12 de la mañana | a las 12 | 12:00
        jueves 14 | 14 | el 14 | 14 de enero | hoy a las 10 | hoy 10 | jueves 10 | Thursday 10
        ¿puede ser más tarde? | ¿puede ser otro día? | ¿puede ser el viernes a las 10?
        ¿puedo a las 11? | ¿puedo a las 10 o a las 12 del jueves? | tengo 25 años | ok | vale | sí
        yes | 4 de febrero | 3 de la tarde | las 3 de la tarde | 4 y cuarto | 4 menos cuarto
        quarter past 10 | quarter to 4 | a las 6 | tomorrow 10 | tomorrow morning | a la una
        jueves | el jueves | hoy | mañana | por la mañana | esta tarde | pasado mañana a las 10
        viernes 10 | lunes 3 | el 3 de enero | dia 3 | a las 3 | a las 10 y 30 | jueves a las 17
        a las 10 de la noche | 10 pm | a las 5 de la mañana | a las 12 de la noche
        6. jue 14 ene, 12:00 | 7. jue 14 ene, 10:00 | la 3 a las 10 | la 3 de mañana | 1/2 | 0 | 15
        +34 612 34 56 78 | 612 345 678 | esa | that one | la 12 | the eleventh""",
}  # fmt: skip


@pytest.mark.parametrize(("said", "rows"), _table(PICKS))
def test_a_pick_books_only_a_row_the_words_agree_with(said, rows):
    assert bookable(said, TEN, TODAY) == rows


EARLY_PICKS = {
    # A number beside a month, or a bare "el 5" when the 5th is coming up, is never the row.
    (): """el 5 de enero | January 5th | el 5 | el 6 de enero | el 6 | the 5th | 5 de enero
        el 4 de enero | Jan 5 | 5/1 | día 5 | el día 5 | martes 5 | 6 January at 10""",
    (5,): "la 5 | 5 | 5 por favor | the 5th one | la quinta | el lunes a las 17:30 | 4 ene, 17:30",
    (6,): """la primera de mañana | la 6 | 5 de enero a las 10 | January 5th at 10
        el 5 a las 10 | martes 5 a las 10 | the first one tomorrow""",
    (7,): "la segunda de mañana | mañana a las 12 | 5/1 12:00",
}


@pytest.mark.parametrize(("said", "rows"), _table(EARLY_PICKS))
def test_a_date_is_never_taken_for_a_row(said, rows):
    assert bookable(said, EARLY, NEW_YEAR) == rows


@pytest.mark.parametrize(
    ("said", "row"),
    [("3", 3), ("10", 10), ("La 3", 3), ("la número 3", 3), ("option 3", 3), ("#3", 3), ("3.", 3),
     ("3️⃣", 3), ("jue 14 ene, 10:00", 6), ("6. jue 14 ene, 10:00", 6), ("Thu 14 Jan, 10:00", 6)],
)  # fmt: skip
def test_the_certain_answers_win_over_the_model(said, row):
    for means in ("none_fit", "question", "unclear", None):
        assert read(said, means) == CallReply("pick", TEN[row - 1])
    assert read(said, "pick", 1) == CallReply("pick", TEN[row - 1])


@pytest.mark.parametrize("said", ["la 3 por favor", "el 3", "¿la 3?", "11", "0", "la 3 no", "3 4"])
def test_anything_less_certain_needs_the_model(said):
    assert read(said) is None
    assert read(said, "question") == CallReply("question")


@pytest.mark.parametrize(
    "said",
    ["I don't mind, any of them works", "I'm not fussy, any time is fine", "cualquiera",
     "ninguna me viene mal", "me da igual", "la que sea", "whatever's soonest", "lo antes posible",
     "la primera que tengáis"],
)  # fmt: skip
def test_any_time_is_fine(said):
    assert read(said, "any_fits") == CallReply("any_fits")


@pytest.mark.parametrize(
    "said",
    ["cualquiera menos la 3", "any afternoon", "cualquiera del jueves", "a partir de las 4",
     "cualquier día por la tarde", "any of them after 4", "mañana me da igual"],
)  # fmt: skip
def test_any_of_some_of_them_is_not_any_time(said):
    assert read(said, "any_fits") == CallReply("unclear")


NONE_FIT = ["I can't do those", "I can't make those times", "no times work for me", "ninguna",
            "nada me viene bien", "trabajo a esas horas", "no puedo a esas horas, trabajo",
            "None of those work for me", "no me acomoda ninguna"]  # fmt: skip


@pytest.mark.parametrize("said", NONE_FIT)
def test_none_of_them_fit(said):
    assert read(said, "none_fit") == CallReply("none_fit")
    assert read(said, "cant_make_it") == CallReply("none_fit")  # no call to miss yet


def test_none_of_the_morning_ones_never_books_a_morning_one():
    said = "None of the morning ones, 4 is fine"
    assert bookable(said, TEN, TODAY) == set()  # it asks again


CANT = ["No puedo a esa hora, tengo que trabajar", "I can't make it, I have to work",
        "no me viene bien", "quiero cancelar", "¿puedo cambiarla?", "no voy a poder",
        "I won't be able to make it", "mejor la 4"]  # fmt: skip
BOOKED = {"call_slot": TEN[5]}


@pytest.mark.parametrize("said", CANT)
@pytest.mark.parametrize(
    "asked", ["optional.vehicle_in_own_name", "optional.hours_per_week", "keep_me", "done"]
)
def test_they_cant_make_the_booked_call_whatever_we_asked_last(said, asked):
    state = about_the_call(TEN, **BOOKED)
    assert read(said, "cant_make_it", state=state, asked=asked) == CallReply("cant_make_it")


@pytest.mark.parametrize(
    ("said", "means"),
    [("Me ha surgido una duda: ¿cuánto pagan?", None), ("Adelante con la llamada", None),
     ("¿A qué móvil será la llamada?", "question"), ("20 horas pero no puedo el viernes", None),
     ("El otro día hablé con un repartidor", None), ("la 3", None), ("4", "pick")],
)  # fmt: skip
def test_everything_else_after_booking_leaves_the_call_alone(said, means):
    state = about_the_call(TEN, **BOOKED)
    assert read(said, means, 4, state=state, asked="optional.hours_per_week") is None


TURNED_DOWN = {"gave_up": ["booking"]}


@pytest.mark.parametrize(
    ("said", "slot"),
    [("la 3", TEN[2]), ("bueno, la 3 sí puedo", TEN[2]), ("al final la primera", None),
     ("el jueves a las 10 sí", TEN[5]), ("jue 14 ene, 10:00", TEN[5])],
)  # fmt: skip
def test_after_none_of_those_they_can_still_pick(said, slot):
    row = TEN.index(slot) + 1 if slot else 1
    for asked in ("optional.vehicle_in_own_name", "optional.hours_per_week", "keep_me", "done"):
        reply = read(said, "pick", row, state=about_the_call(TEN, **TURNED_DOWN), asked=asked)
        assert reply == CallReply("pick", TEN[row - 1])


@pytest.mark.parametrize("said", ["3", "10", "20 horas", "de 10 a 12", "unas 10 horas"])
def test_after_none_of_those_a_number_of_hours_is_no_pick(said):
    state = about_the_call(TEN, **TURNED_DOWN)
    for row in range(1, 11):
        assert read(said, "pick", row, state=state, asked="optional.hours_per_week") is None


@pytest.mark.parametrize("asked", ["optional.vehicle_in_own_name", "keep_me", "done"])
def test_a_number_is_hours_only_when_we_asked_or_they_say_so(asked):
    state = about_the_call(TEN, **TURNED_DOWN)
    picked = read("actually I can do 3", "pick", 3, state=state, asked=asked)
    assert picked == CallReply("pick", TEN[2])
    for said in ("10 horas", "I can do 10 hours", "unas 10h"):
        assert read(said, "pick", 10, state=state, asked=asked) is None


def test_the_model_gets_the_list_only_when_the_message_can_be_about_it():
    open_list = call_context(about_the_call(TEN), "booking")
    assert open_list is not None
    assert open_list["call_times"][0] == "1, miércoles 13 de enero, 12:00"
    assert open_list["call_times"][9] == "10, jueves 14 de enero, 17:30"
    booked = call_context(about_the_call(TEN, **BOOKED), "keep_me")
    assert booked == {"booked_call": "jueves 14 de enero, 10:00"}
    late = call_context(about_the_call(TEN, **TURNED_DOWN), "keep_me")
    assert late is not None
    assert late["turned_down_before"]
    assert call_context(about_the_call([]), "full_name") is None
    assert call_context(about_the_call(TEN), None) is None  # sent before the list reached them
    assert call_context(about_the_call(TEN, opted_out=True), "booking") is None


def test_the_prompt_says_how_to_read_the_call_only_on_those_turns():
    def prompt(call):
        return extract_user_message(
            ExtractRequest(message="la 3", asked=None, known={}, history=[], today="2027-01-13",
                           country="ES", language="es", call=call)
        )  # fmt: skip

    assert "call_times" not in prompt(None)
    assert "booked_call" not in prompt(None)
    listed = prompt(call_context(about_the_call(TEN), "booking"))
    assert "6, jueves 14 de enero, 10:00" in listed
    assert "none_fit" in listed
    assert "turned these times down" not in listed
    late = prompt(call_context(about_the_call(TEN, **TURNED_DOWN), "keep_me"))
    assert "turned these times down" in late
    assert "cant_make_it" in prompt(call_context(about_the_call(TEN, **BOOKED), "keep_me"))
