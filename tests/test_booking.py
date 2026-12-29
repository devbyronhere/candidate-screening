"""Booking the recruiter call: which times are offered, how an answer is read, who gets a time two
people want, the one reminder, and the optional questions after it
(docs/decisions/journey-order-booking-and-reprompts.md)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from argon2 import PasswordHasher
from sqlmodel import Session, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.booking import booked_call, call_times, pick_offer, slot_id
from screening.agent.extraction import CallAnswer, CallMeaning
from screening.agent.machine import Inbound
from screening.agent.nudges import plan_nudges, stage
from screening.agent.optional import read_hours, read_yes_no
from screening.agent.state import CandidateState, HoursRange
from screening.agent.summary import summary_text
from screening.agent.wording import format_slot, nudge_text
from screening.call_desk import DatabaseCallDesk
from screening.clock import FixedClock
from screening.conversation import InboundResult, handle_inbound
from screening.db import session_scope
from screening.models import Booking, Candidate, DueItem
from screening.scheduler import run_tick
from screening.sending import RecordingSender, Senders, SimulatedTemplateSender
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import Country, MediaKind, Status
from screening.web.app import create_app
from test_turn import _at_the_read_back
from test_web import SECRET, log_in, portal_client

# A Wednesday, 11:00 in Madrid and 04:00 in Mexico City.
T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
ANA, LUIS = "whatsapp:+34600000021", "whatsapp:+34600000022"
MARIO = "whatsapp:+525500000021"
MADRID = ZoneInfo("Europe/Madrid")


class Chat:
    """A few verified candidates, a real database and a fake model."""

    def __init__(self, engine, settings: Settings) -> None:
        self.engine = engine
        self.settings = settings
        self.clock = FixedClock(T0)
        self.text = RecordingSender()
        self.templates = SimulatedTemplateSender(settings)
        self.senders = Senders(text=self.text, template=self.templates)
        self._sid = 0

    def verified(self, phone: str = ANA, **fields) -> int:
        """Their photos are in, but they haven't been offered a time yet."""
        with session_scope(self.engine) as session:
            row, state = store.get_or_create(session, phone, self.settings, self.clock)
            for name, value in ({"full_name": "Ana Ruiz", "own_vehicle": True,
                                 "vehicle_type": "motorbike"} | fields).items():  # fmt: skip
                setattr(state.fields, name, value)
            state.status = Status.VERIFIED
            state.progress.outcome_told = True
            state.last_step = "upload"
            row.last_inbound_at = self.clock.now()
            store.save_state(session, row, state, self.settings, self.clock)
            assert row.id is not None
            return row.id

    async def says(
        self,
        text: str,
        phone: str = ANA,
        button_id: str | None = None,
        file: MediaKind | None = None,
        **extracted,
    ) -> InboundResult:
        self._sid += 1
        self.clock.advance(timedelta(minutes=1))
        inbound = Inbound(text=text, button_id=button_id, media_count=1 if file else 0,
                          media_kind=file)  # fmt: skip
        result = await handle_inbound(
            self.engine, phone=phone, inbound=inbound, twilio_sid=f"SM{self._sid}",
            gateway=FakeGateway(extractions=[ex(**extracted)], replies=[None]),
            senders=self.senders, settings=self.settings, clock=self.clock,
        )  # fmt: skip
        assert result is not None
        return result

    async def tick(self) -> list[tuple[str, str]]:
        outcomes = await run_tick(self.engine, self.settings, self.clock, self.senders)
        return [(o.kind, o.outcome) for o in outcomes]

    def state(self, phone: str = ANA) -> CandidateState:
        with Session(self.engine) as session:
            row = session.exec(select(Candidate).where(Candidate.phone == phone)).one()
            return CandidateState.model_validate(row.state)

    def summary(self) -> str:
        with Session(self.engine) as session:
            stored = store.get_summary(session, 1)
            assert stored is not None
            return stored.text

    def bookings(self) -> list[Booking]:
        with Session(self.engine) as session:
            return list(session.exec(select(Booking)).all())

    def reminders(self) -> list[DueItem]:
        with Session(self.engine) as session:
            rows = session.exec(select(DueItem).where(DueItem.kind == due.CALL_REMINDER)).all()
            return [r for r in rows if r.done_at is None]

    async def offered(self, phone: str = ANA) -> list[str]:
        """Write in, and get the free times."""
        self.verified(phone)
        result = await self.says("hola", phone)
        assert result.step_id == "booking"
        return self.state(phone).progress.call_slots_offered


@pytest.fixture
def chat(engine, settings) -> Chat:
    return Chat(engine, settings)


# --- Which times -------------------------------------------------------------------------------


def _hours(times: list[datetime]) -> set[str]:
    return {f"{t:%H:%M}" for t in times}


@pytest.mark.parametrize("country", ["ES", "MX"])
def test_times_are_working_hours_where_the_candidate_is(settings, country: Country):
    times = call_times(country, T0, settings)
    assert min(_hours(times)) == "10:00"
    assert max(_hours(times)) == "17:30"  # the last call is over by 18:00
    assert {t.weekday() for t in times} == {0, 1, 2, 3, 4}
    assert {str(t.tzinfo) for t in times} == {settings.country_timezones[country]}
    assert all(t - T0 >= timedelta(minutes=settings.call_min_notice_minutes) for t in times)


def test_todays_times_need_notice_and_a_friday_evening_offers_monday(settings):
    assert slot_id(call_times("ES", T0, settings)[0]) == "2027-01-13T1200"
    friday = datetime(2027, 1, 15, 17, 0, tzinfo=UTC)
    assert slot_id(call_times("ES", friday, settings)[0]) == "2027-01-18T1000"


def test_times_stay_at_ten_when_the_clocks_change(settings):
    """Spain moves its clocks on 28 March 2027, so the same local hour is another UTC one."""
    times = call_times("ES", datetime(2027, 3, 25, 9, tzinfo=UTC), settings)
    tens = [t.astimezone(UTC).hour for t in times if f"{t:%H:%M}" == "10:00"]
    assert tens[:2] == [9, 8]  # Friday, then Monday


def test_the_offer_is_short_and_spread_over_two_days(settings):
    offer = pick_offer(call_times("ES", T0, settings), settings)
    assert len(offer) == settings.call_slots_offered == 10
    assert [t.day for t in offer] == [13] * 5 + [14] * 5
    assert offer == sorted(set(offer))
    assert [f"{t:%H:%M}" for t in offer[5:]] == ["10:00", "12:00", "14:00", "15:30", "17:30"]


# --- In the chat -------------------------------------------------------------------------------
# What each message means is in test_call_reply.py. Here the fake model's reading goes in as
# ``booking``, and what matters is what comes of it.


def call(means: CallMeaning, row: int | None = None) -> CallAnswer:
    return CallAnswer(means=means, row=row)


async def test_a_typed_time_books_the_call_and_plans_one_reminder(chat: Chat):
    slots = await chat.offered()
    message = chat.text.sent[-1]
    assert message.buttons == ()
    rows = message.text.splitlines()[1:]
    assert [row.partition(". ")[0] for row in rows] == [str(n + 1) for n in range(len(slots))]

    result = await chat.says(rows[2].partition(". ")[2])
    assert "¡Hecho!" in result.reply
    assert "hora de Madrid" in result.reply
    assert result.step_id == "optional.vehicle_in_own_name"
    (booking,) = chat.bookings()
    assert slot_id(booking.starts_at.astimezone(MADRID)) == slots[2]
    (reminder,) = chat.reminders()
    assert booking.starts_at - reminder.due_at == timedelta(hours=1)


async def test_a_typed_number_books_too(chat: Chat):
    slots = await chat.offered()
    await chat.says("la 7")
    assert chat.state().progress.call_slot == slots[6]


async def test_two_times_left_are_still_numbered_text(engine):
    """Few enough to fit on buttons, but a slot isn't an option with wording of its own."""
    chat = Chat(engine, make_settings(call_slots_offered=2))
    slots = await chat.offered()
    assert len(slots) == 2
    assert chat.text.sent[-1].buttons == ()
    await chat.says("la segunda", booking=call("pick", 2))
    assert chat.state().progress.call_slot == slots[1]


async def test_two_people_can_never_have_the_same_time(chat: Chat):
    """Both saw it free. The first to answer gets it, the second gets a new list without it."""
    slots = await chat.offered(ANA)
    assert await chat.offered(LUIS) == slots
    await chat.says("1", ANA)
    result = await chat.says("1", LUIS)
    assert "ya no está libre" in result.reply
    assert [b.candidate_id for b in chat.bookings()] == [1]
    state = chat.state(LUIS)
    assert slots[0] not in state.progress.call_slots_offered
    assert not state.progress.attempts.get("booking")  # not their fault
    await chat.says("1", LUIS)
    assert len({b.starts_at for b in chat.bookings()}) == 2


async def test_a_race_for_one_time_has_one_winner(chat: Chat):
    ids = [chat.verified(f"whatsapp:+3460000003{n}") for n in range(6)]
    start = call_times("ES", T0, chat.settings)[4]
    desks = [DatabaseCallDesk(chat.engine, i, chat.settings, chat.clock) for i in ids]
    won = await asyncio.gather(*(asyncio.to_thread(d.claim, "ES", start) for d in desks))
    assert sorted(won) == [False] * 5 + [True]
    assert len(chat.bookings()) == 1
    assert len(chat.reminders()) == 1


def test_claiming_again_changes_nothing_and_another_time_moves_the_call(chat: Chat):
    desk = DatabaseCallDesk(chat.engine, chat.verified(), chat.settings, chat.clock)
    first, second = call_times("ES", T0, chat.settings)[4:6]
    assert desk.claim("ES", first)
    assert desk.claim("ES", first)  # a turn that was cut off runs again
    assert len(chat.reminders()) == 1
    assert desk.claim("ES", second)
    assert [b.starts_at for b in chat.bookings()] == [second]
    assert [r.payload["starts_at"] for r in chat.reminders()] == [
        second.astimezone(UTC).isoformat()
    ]
    assert first in desk.free("ES")


def test_each_country_has_its_own_calendar(chat: Chat):
    spain = DatabaseCallDesk(chat.engine, chat.verified(ANA), chat.settings, chat.clock)
    mexico = DatabaseCallDesk(chat.engine, chat.verified(LUIS), chat.settings, chat.clock)
    shared = set(call_times("ES", T0, chat.settings)) & set(call_times("MX", T0, chat.settings))
    start = min(shared)
    assert spain.claim("ES", start)
    assert mexico.claim("MX", start)


@pytest.mark.parametrize(
    "slot", ["2027-01-13T0300", "2027-01-16T1000", "2027-01-12T1000", "2028-01-13T1000",
             "2027-01-14T1007", "rubbish", ""],
)  # fmt: skip
async def test_a_made_up_or_old_button_books_nothing(chat: Chat, slot):
    await chat.offered()
    await chat.says("x", button_id=f"booking:{slot}")
    assert chat.bookings() == []
    assert chat.state().last_step == "booking"


async def test_two_answers_we_cant_match_leave_it_to_a_recruiter(chat: Chat):
    await chat.offered()
    again = await chat.says("cualquier día por la tarde", booking=call("unclear"))
    assert again.step_id == "booking"
    assert again.step_kind == "reask"
    after = await chat.says("la 3 de mañana", booking=call("pick", 3))  # row 3 is today
    assert "un reclutador te escribirá" in after.reply
    state = chat.state()
    assert "failed_twice:booking" in state.flags
    assert "didn't pick a call time" in summary_text(state, chat.settings)


async def test_an_answer_an_hour_later_is_told_we_didnt_understand_but_a_hello_isnt(chat: Chat):
    await chat.offered()
    chat.clock.advance(timedelta(hours=3))
    hello = await chat.says("Hola, ya estoy aquí")
    assert hello.step_kind == "ask"
    assert "no he entendido" not in hello.reply
    assert not chat.state().progress.attempts.get("booking")
    chat.clock.advance(timedelta(hours=3))
    unclear = await chat.says("por la tarde", booking=call("unclear"))
    assert unclear.step_kind == "reask"
    assert "no he entendido tu última respuesta" in unclear.reply
    assert unclear.reply.endswith('\nPor ejemplo: "1" o "la primera".')
    assert chat.state().progress.attempts["booking"] == 1


@pytest.mark.parametrize("country", ["ES", "MX"])
@pytest.mark.parametrize("language", ["es", "en"])
async def test_asking_for_a_time_again_fits_the_limit_for_lists(chat: Chat, country, language):
    await chat.offered()
    with session_scope(chat.engine) as session:
        row = store.get_candidate(session, 1)
        state = CandidateState.model_validate(row.state)
        state.country, state.language = country, language
        store.save_state(session, row, state, chat.settings, chat.clock)
    unclear = await chat.says("mmm", booking=call("unclear"), language=language)
    assert unclear.step_id == "booking"
    assert len(unclear.reply) <= chat.settings.reply_max_chars_by_step["booking"]


async def test_not_knowing_yet_or_thanks_is_never_called_unclear(chat: Chat):
    await chat.offered()
    unsure = await chat.says("no sé todavía", booking=call("unclear"))
    assert unsure.reply.startswith("No pasa nada. ¿Qué hora")
    await chat.offered(LUIS)
    thanks = await chat.says("gracias", LUIS, booking=call("unclear"))
    assert thanks.reply.startswith("¿Qué hora")


async def test_news_about_another_answer_is_not_a_failed_try_at_the_times(chat: Chat):
    """They changed an answer while the list was open. The status stays, a recruiter sees it, and
    saying we didn't understand would be wrong."""
    chat.verified(insured_for_rider="yes")
    await chat.says("hola")
    news = await chat.says("ya no tengo seguro", insured_for_rider="no")
    assert news.step_id == "booking"
    assert "no he entendido" not in news.reply
    state = chat.state()
    assert not state.progress.attempts.get("booking")
    assert state.status is Status.VERIFIED
    assert "answers_changed_after_outcome" in state.flags


async def test_a_place_only_the_other_country_has_never_interrupts_an_open_list(chat: Chat):
    """Before the outcome we'd ask which country they want. Now a recruiter gets a flag, and the
    times they saw still count."""
    offered = await chat.offered()
    moved = await chat.says("Ahora vivo en Monterrey", location_text="Monterrey")
    assert moved.step_id == "booking"
    state = chat.state()
    assert (state.country, state.status) == ("ES", Status.VERIFIED)
    assert state.flags == ["named_other_country"]
    assert not state.progress.attempts.get("booking")
    assert "no he entendido" not in moved.reply
    await chat.says("1")
    assert chat.state().progress.call_slot == offered[0]


async def test_none_of_the_times_fit_is_a_clear_answer(chat: Chat):
    await chat.offered()
    result = await chat.says("trabajo a esas horas", booking=call("none_fit"))
    assert "no he entendido" not in result.reply
    assert "un reclutador te escribirá" in result.reply
    assert result.step_id == "optional.vehicle_in_own_name"
    assert chat.state().flags == ["no_offered_time_fits"]
    assert "None of the call times we offered" in chat.summary()
    assert chat.bookings() == []


async def test_any_time_is_fine_books_the_first_free_one_and_says_which(chat: Chat):
    slots = await chat.offered(ANA)
    await chat.offered(LUIS)
    await chat.says("1", LUIS)  # gone since Ana saw the list
    result = await chat.says("me da igual, cualquiera", booking=call("any_fits"))
    booked = chat.state(ANA).progress.call_slot
    assert booked == "2027-01-13T1300"
    assert booked not in slots  # sooner than the next one on their list
    assert "¡Hecho! Tu llamada con un reclutador es el miércoles 13 de enero a las 13:00" in (
        result.reply
    )


async def test_a_question_about_a_time_never_books_it(chat: Chat):
    await chat.offered()
    for said, reading in (
        ("¿El jueves a las 10 es hora de Madrid?", call("question")),
        ("¿El jueves a las 10 es hora de Madrid?", None),
    ):
        result = await chat.says(said, questions=["¿es hora de Madrid?"], booking=reading)
        assert result.step_id == "booking"
    assert chat.bookings() == []
    assert not chat.state().progress.attempts.get("booking")


async def test_a_pick_with_a_question_books_it_and_answers_the_question(chat: Chat):
    slots = await chat.offered()
    result = await chat.says("La 3, gracias. ¿Cuánto pagan?", questions=["¿Cuánto pagan?"],
                             booking=call("pick", 3))  # fmt: skip
    assert chat.state().progress.call_slot == slots[2]
    assert "Eso te lo dirá un reclutador." in result.reply
    assert "¡Hecho! Tu llamada" in result.reply
    assert "¿Cuánto pagan?" in chat.summary()


async def test_a_row_the_model_made_up_or_misread_books_nothing(chat: Chat):
    await chat.offered()
    await chat.says("el 5 de febrero", booking=call("pick", 5))
    assert chat.bookings() == []
    await chat.says("la que dijimos", booking=call("pick", 99))
    assert chat.bookings() == []


LATER = ("sí", "20", "no")  # to the two optional questions, then keep-me


@pytest.mark.parametrize("answered", range(4))
@pytest.mark.parametrize(
    ("said", "reading", "row"),
    [("la 3", None, 3), ("bueno, la 3 sí puedo", call("pick", 3), 3),
     ("al final cualquiera", call("any_fits"), 1)],
)  # fmt: skip
async def test_a_change_of_mind_after_none_of_those_books_the_call(
    chat: Chat, said, reading, row, answered
):
    """Right away, after each later question, and once there's nothing left to ask."""
    slots = await chat.offered()
    await chat.says("ninguna", booking=call("none_fit"))
    for answer in LATER[:answered]:
        await chat.says(answer, confirmation=answer if answer == "no" else None)
    before = chat.state()
    result = await chat.says(said, booking=reading, confirmation="yes")
    if answered == 1 and "cualquiera" in said:  # any call, or any hours a week? So ask
        assert "Responde con su número" in result.reply
        assert chat.bookings() == []
        assert chat.state().fields.hours_per_week is None
        return
    after = chat.state()
    assert after.progress.call_slot == slots[row - 1]
    assert "Tu llamada" in result.reply
    assert after.flags == []
    assert after.progress.optional_done == before.progress.optional_done
    assert after.fields.hours_per_week == before.fields.hours_per_week
    assert after.fields.vehicle_in_own_name == before.fields.vehicle_in_own_name
    assert len(chat.reminders()) == 1
    assert "None of the call times" not in chat.summary()


async def test_a_change_of_mind_we_cant_match_gets_the_list_again(chat: Chat):
    await chat.offered()
    await chat.says("ninguna", booking=call("none_fit"))
    again = await chat.says("bueno, el jueves", booking=call("pick", 6))  # five rows are
    assert again.step_id == "booking"
    assert "Responde con su número" in again.reply
    assert chat.state().flags == []
    assert chat.state().progress.optional_done == []
    await chat.says("6")
    assert len(chat.bookings()) == 1


async def test_a_change_of_mind_too_late_for_that_time_gets_a_new_list(chat: Chat):
    await chat.offered(ANA)
    await chat.offered(LUIS)
    await chat.says("ninguna", ANA, booking=call("none_fit"))
    await chat.says("3", LUIS)
    result = await chat.says("la 3", ANA)
    assert "ya no está libre" in result.reply
    assert [b.candidate_id for b in chat.bookings()] == [2]


async def test_none_of_those_twice_changes_nothing(chat: Chat):
    await chat.offered()
    for _ in range(2):
        result = await chat.says("no puedo, trabajo", confirmation="no", booking=call("none_fit"))
        assert "un reclutador te escribirá" in result.reply
        assert result.step_id == "optional.vehicle_in_own_name"
    assert chat.state().flags == ["no_offered_time_fits"]
    assert chat.state().fields.vehicle_in_own_name is None


async def test_a_list_they_turned_down_keeps_its_times_after_they_name_the_other_country(
    chat: Chat,
):
    """They stay in Spain until a recruiter has looked, so the third row is still a Madrid time."""
    offered = await chat.offered()
    await chat.says("ninguna", booking=call("none_fit"))
    await chat.says("ahora vivo en Ciudad de México", location_text="Ciudad de México")
    await chat.says("la 3", booking=call("pick", 3))
    assert [b.country for b in chat.bookings()] == ["ES"]
    assert chat.state().progress.call_slot == offered[2]


MADE_FOR = {
    "ES": {"right_to_work": "yes", "right_to_work_basis": "citizen", "postcode": "28004",
           "stores_chosen": "all", "licence_held": True, "licence_class": "A1",
           "licence_years_held": 3.0, "insured_for_rider": "yes"},
    "MX": {"right_to_work": "yes", "right_to_work_basis": "citizen", "postcode": "06700",
           "stores_chosen": "all", "licence_held": True, "licence_class": "A1",
           "licence_years_held": 3.0, "insured_for_rider": "yes"},
}  # fmt: skip


@pytest.mark.parametrize("booked", [True, False], ids=["call-booked", "no-call-yet"])
@pytest.mark.parametrize(
    ("phone", "country", "text", "place"),
    [
        (ANA, "ES", "Ahora vivo en México y tengo la A2", "México"),
        (ANA, "ES", "Me he mudado a Monterrey", "Monterrey"),
        (MARIO, "MX", "Ahora vivo en España y tengo la A2", "España"),
        (MARIO, "MX", "Me mudé a Barcelona", "Barcelona"),
    ],
)
async def test_naming_the_other_country_once_verified_changes_nothing(
    chat: Chat, phone: str, country: Country, text: str, place: str, booked: bool
):
    """We hold documents for the country they're in, so a recruiter looks at it."""
    chat.verified(phone, **MADE_FOR[country])
    await chat.says("hola", phone)
    if booked:
        await chat.says("2", phone)
    before, calls = chat.state(phone), chat.bookings()
    assert before.country == country
    assert len(calls) == booked

    result = await chat.says(text, phone, location_text=place, licence_class="A2")
    after = chat.state(phone)
    assert (after.country, after.status) == (country, Status.VERIFIED)
    assert after.fields == before.fields
    assert after.progress.call_slot == before.progress.call_slot
    assert [(b.country, b.starts_at) for b in chat.bookings()] == [
        (b.country, b.starts_at) for b in calls
    ]
    assert after.flags == ["named_other_country"]
    with Session(chat.engine) as session:  # a flag only: To review is for decisions
        assert sign_offs.count_waiting(session) == 0
    assert "Un reclutador lo" in result.reply
    assert result.step_id == before.last_step  # and what we'd asked still needs an answer
    assert f'they named the other country: "{text}"' in chat.summary()


async def test_a_pin_in_the_other_country_once_verified_changes_nothing(chat: Chat):
    chat.verified(**MADE_FOR["ES"])
    chat.clock.advance(timedelta(minutes=1))
    result = await handle_inbound(
        chat.engine, phone=ANA, inbound=Inbound(pin=(19.4326, -99.1332)), twilio_sid=None,
        gateway=FakeGateway(), senders=chat.senders, settings=chat.settings, clock=chat.clock,
    )  # fmt: skip
    assert result is not None
    assert "Un reclutador lo mirará" in result.reply
    state = chat.state()
    assert (state.country, state.fields.postcode) == ("ES", "28004")
    assert state.flags == ["named_other_country"]


async def test_only_asking_about_the_other_country_once_verified_raises_nothing(chat: Chat):
    chat.verified(**MADE_FOR["ES"])
    result = await chat.says("¿Puedo trabajar en México?", location_text="México",
                             questions=["¿Puedo trabajar en México?"])  # fmt: skip
    assert "Un reclutador lo mirará" not in result.reply
    assert chat.state().country == "ES"
    assert chat.state().flags == []


async def test_a_question_beside_the_other_country_is_answered_too(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    text = "Ahora vivo en México. ¿Sigue en pie la llamada?"
    result = await chat.says(text, location_text="México", questions=["¿Sigue en pie la llamada?"])
    assert "Un reclutador lo mirará" in result.reply
    assert "Eso te lo dirá un reclutador" in result.reply


async def test_a_question_instead_of_a_time_isnt_a_failed_try(chat: Chat):
    await chat.offered()
    result = await chat.says("¿cuánto dura?", questions=["¿cuánto dura la llamada?"])
    assert result.step_id == "booking"
    assert not chat.state().progress.attempts.get("booking")


@pytest.mark.parametrize("stage_of", [Status.VERIFIED, Status.QUALIFIED])
async def test_no_link_is_promised_for_later_once_they_have_been_told_the_outcome(
    engine, stage_of: Status
):
    """An ID number or a photo in the chat, from someone who finished uploading, and from someone
    whose link comes in this same message."""
    chat = Chat(engine, make_settings(public_base_url="https://jobs.example.test"))
    chat.verified(right_to_work_basis="citizen")
    with session_scope(engine) as session:
        row = store.get_candidate(session, 1)
        state = CandidateState.model_validate(row.state)
        state.status = stage_of
        store.save_state(session, row, state, chat.settings, chat.clock)
    for sent in (await chat.says("mi DNI es 00000000T"), await chat.says("", file="document"),
                 await chat.says("", file="other")):  # fmt: skip
        assert "no lo guardamos" in sent.reply or "ni guardamos archivos" in sent.reply
        assert "más adelante" not in sent.reply
        assert "siguiente fase" not in sent.reply
        assert ("/u/" in sent.reply) is (stage_of is Status.QUALIFIED)


async def test_a_call_time_never_becomes_a_start_date(chat: Chat):
    await chat.offered()
    await chat.says("mañana a las 10", start_date_text="mañana", preferred_schedule="morning",
                    booking=call("pick", 6))  # fmt: skip
    fields = chat.state().fields
    assert chat.state().progress.call_slot == "2027-01-14T1000"
    assert (fields.start_date, fields.preferred_schedule) == (None, None)


async def test_with_no_free_time_a_recruiter_arranges_it(engine):
    chat = Chat(engine, make_settings(call_slots_days_ahead=0))
    chat.clock.advance(timedelta(hours=9))  # the day's calls are over
    chat.verified()
    result = await chat.says("hola")
    assert "Un reclutador te escribirá" in result.reply
    assert result.buttons == []
    assert stage(chat.state()) is None  # it isn't their turn, so no nudges
    assert chat.state().flags == ["no_free_call_time"]
    assert "no free call time" in chat.summary()
    chat.clock.advance(timedelta(hours=14))  # the next morning there are times again
    assert "Responde con su número" in (await chat.says("hola")).reply
    assert chat.state().flags == []


async def test_nobody_is_told_we_have_documents_we_never_asked_for(engine):
    settings = make_settings(require_licence_upload=False, call_slots_days_ahead=0)
    chat = Chat(engine, settings)
    chat.clock.advance(timedelta(hours=9))
    chat.verified(right_to_work_basis="citizen")
    assert "documentos" not in (await chat.says("hola")).reply
    for language in ("es", "en"):
        state = chat.state()
        state.language = language
        said = nudge_text("template.book_call", state)
        assert "document" not in said


async def test_with_nothing_to_upload_the_read_back_leads_straight_to_a_call(engine):
    """Every upload off: qualified is verified at once, and the same message offers the times."""
    settings = make_settings(require_licence_upload=False)
    chat = Chat(engine, settings)
    ready = _at_the_read_back(settings)
    ready.fields.right_to_work_basis = "citizen"
    with session_scope(engine) as session:
        row, _ = store.get_or_create(session, ANA, settings, chat.clock)
        store.save_state(session, row, ready, settings, chat.clock)
    told = await chat.says("sí", confirmation="yes")
    assert "Cumples los requisitos" in told.reply
    assert "Responde con su número" in told.reply
    assert chat.state().status is Status.VERIFIED
    await chat.says("2")
    assert len(chat.bookings()) == 1


# --- The reminder ------------------------------------------------------------------------------


async def _booked(chat: Chat, slot: str) -> None:
    slots = await chat.offered()
    await chat.says(str(slots.index(slot) + 1))
    with session_scope(chat.engine) as session:  # only the reminder matters here
        due.replace_nudges(session, 1, [], chat.clock.now())


async def test_the_reminder_is_a_message_while_the_window_is_open(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    before = len(chat.text.sent)
    chat.clock.advance(timedelta(hours=20))
    assert await chat.tick() == []  # 07:01, not yet
    chat.clock.advance(timedelta(hours=2))
    assert await chat.tick() == [("call_reminder", "sent")]
    assert await chat.tick() == []  # once
    assert "a las 10:00" in chat.text.sent[before].text
    assert chat.templates.sent == []
    assert chat.state().last_step == "optional.vehicle_in_own_name"  # asks nothing new


async def test_the_reminder_is_a_template_once_the_window_has_closed(chat: Chat):
    await _booked(chat, "2027-01-14T1730")
    before = len(chat.text.sent)
    chat.clock.advance(timedelta(hours=29, minutes=30))
    assert await chat.tick() == [("call_reminder", "sent")]
    assert len(chat.text.sent) == before
    (template,) = chat.templates.sent
    assert (template.template, template.category) == ("call_reminder", "utility")


async def test_no_reminder_after_stop_or_once_the_call_has_started(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    chat.clock.advance(timedelta(days=2))
    assert await chat.tick() == [("call_reminder", "too_late")]
    assert chat.templates.sent == []


async def test_stop_keeps_the_call_but_sends_nothing_more(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("STOP", opt_out=True)
    before = len(chat.text.sent)
    chat.clock.advance(timedelta(hours=22))
    assert await chat.tick() == [("call_reminder", "not_wanted")]
    assert (len(chat.text.sent), chat.templates.sent) == (before, [])
    assert len(chat.bookings()) == 1


CHANGES = ["No puedo a esa hora, tengo que trabajar", "I can't make it, I have to work",
           "no me viene bien", "quiero cancelar", "¿puedo cambiarla?", "no voy a poder",
           "I won't be able to make it", "mejor la 4"]  # fmt: skip


@pytest.mark.parametrize("said", CHANGES)
async def test_a_change_of_mind_is_flagged_and_never_read_as_an_answer(chat: Chat, said):
    await _booked(chat, "2027-01-14T1000")
    # At the first optional question, the second, the keep-me question, and the end.
    for answer in (None, "sí", "20", "no"):
        if answer:
            await chat.says(answer, confirmation=answer if answer == "no" else None)
        before = chat.state()
        result = await chat.says(said, confirmation="no", questions=["¿?"] if "?" in said else [],
                                 booking=call("cant_make_it"))  # fmt: skip
        after = chat.state()
        assert "un reclutador te escribirá para buscar otra hora" in result.reply
        assert "Tu llamada es el" not in result.reply
        assert "no he entendido" not in result.reply
        assert after.fields == before.fields
        assert after.progress.optional_done == before.progress.optional_done
        assert after.progress.attempts == before.progress.attempts
        assert after.last_step == before.last_step
    assert chat.state().flags == ["call_change_wanted"]
    assert len(chat.bookings()) == 1  # kept until a recruiter changes it
    assert "(Madrid time), but they can't make it" in chat.summary()
    assert "Tu llamada es el" not in (await chat.says("vale")).reply


async def test_a_question_or_an_answer_after_booking_leaves_the_call_as_it_is(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    asked = ["¿A qué móvil será la llamada?"]
    again = await chat.says(asked[0], questions=asked, booking=call("question"))
    assert again.step_id == "optional.vehicle_in_own_name"
    assert "Eso te lo dirá un reclutador" in again.reply
    await chat.says("sí")
    await chat.says("20 horas pero no puedo el viernes")
    state = chat.state()
    assert state.fields.hours_per_week == HoursRange(min=20, max=20)
    assert state.flags == []
    assert len(chat.reminders()) == 1


async def test_a_change_read_as_a_pick_is_flagged_and_never_hours(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("sí")
    result = await chat.says("mejor la 4", booking=call("pick", 4))
    assert "un reclutador te escribirá para buscar otra hora" in result.reply
    assert chat.state().flags == ["call_change_wanted"]
    assert chat.state().fields.hours_per_week is None
    assert chat.state().progress.call_slot == "2027-01-14T1000"


@pytest.mark.parametrize("means", ["pick", "any_fits", "none_fit", "unclear"])
async def test_a_misread_message_about_the_call_saves_no_answer(chat: Chat, means):
    await _booked(chat, "2027-01-14T1000")
    again = await chat.says("no, no puedo a esa hora", confirmation="no", booking=call(means))
    assert again.step_id == "optional.vehicle_in_own_name"
    assert chat.state().fields.vehicle_in_own_name is None
    assert chat.state().progress.optional_done == []
    assert chat.state().flags == []


async def test_plain_answers_are_saved_even_when_the_call_is_misread(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("sí, está a mi nombre", confirmation="yes", booking=call("cant_make_it"))
    await chat.says("4 horas", booking=call("pick", 4))
    await chat.says("no", confirmation="no", booking=call("none_fit"))
    state = chat.state()
    assert state.fields.vehicle_in_own_name is True
    assert state.fields.hours_per_week == HoursRange(min=4, max=4)
    assert state.fields.keep_me == "no"
    assert state.flags == []


@pytest.mark.parametrize("answers", [(), ("sí",), ("sí", "20"), ("sí", "20", "no")])
async def test_they_can_make_it_after_all_so_the_reminder_goes(chat: Chat, answers):
    await _booked(chat, "2027-01-14T1000")
    for answer in answers:
        await chat.says(answer, confirmation=answer if answer == "no" else None)
    await chat.says("no puedo a esa hora", booking=call("cant_make_it"))
    before = chat.state()
    result = await chat.says("ah no, sí puedo", confirmation="yes", booking=call("can_make_it"))
    assert "Mantenemos tu llamada con un reclutador, el jueves 14 de enero a las 10:00" in (
        result.reply
    )
    after = chat.state()
    assert after.flags == []
    assert after.fields == before.fields
    assert after.last_step == before.last_step
    assert "can't make it" not in chat.summary()
    with session_scope(chat.engine) as session:
        due.replace_nudges(session, 1, [], chat.clock.now())
    chat.clock.advance(timedelta(hours=22))
    assert await chat.tick() == [("call_reminder", "sent")]


async def test_taking_it_back_too_late_leaves_it_to_a_recruiter(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("no puedo a esa hora", booking=call("cant_make_it"))
    chat.clock.advance(timedelta(hours=26))
    result = await chat.says("ah no, sí puedo", booking=call("can_make_it"))
    assert "Mantenemos" not in result.reply
    assert chat.state().flags == ["call_change_wanted"]


@pytest.mark.parametrize("already_stopped", [False, True])
async def test_stop_and_cant_make_it_are_both_heard(chat: Chat, already_stopped):
    """The recruiter hears about the call. The candidate isn't told we'll write and we won't, and
    hears one goodbye at most."""
    await _booked(chat, "2027-01-14T1000")
    if already_stopped:
        await chat.says("STOP")
    before = len(chat.text.sent)
    inbound = Inbound(text="no puedo a esa hora. STOP")
    extracted = ex(opt_out=not already_stopped or None, booking=call("cant_make_it"))
    await handle_inbound(chat.engine, phone=ANA, inbound=inbound, twilio_sid="SM-late",
                         gateway=FakeGateway(extractions=[extracted]), senders=chat.senders,
                         settings=chat.settings, clock=chat.clock)  # fmt: skip
    heard = [m.text for m in chat.text.sent[before:]]
    assert len(heard) == (0 if already_stopped else 1)
    assert all("no te escribiremos más" in text and "te escribirá" not in text for text in heard)
    assert chat.state().flags == ["call_change_wanted"]
    assert "but they can't make it" in chat.summary()


async def test_no_reminder_for_a_call_they_said_they_cant_make(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("no puedo a esa hora", booking=call("cant_make_it"))
    chat.clock.advance(timedelta(hours=22))
    assert ("call_reminder", "change_wanted") in await chat.tick()


async def test_once_the_call_has_happened_we_stop_saying_it_is_coming(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    for answer in ("sí", "20", "no"):
        last = await chat.says(answer, confirmation=answer if answer == "no" else None)
    assert "Tu llamada es el jueves 14 de enero a las 10:00" in last.reply
    chat.clock.advance(timedelta(hours=24))
    assert "Tu llamada" not in (await chat.says("gracias")).reply


async def test_the_call_keeps_its_own_time_after_they_name_the_other_country(chat: Chat, settings):
    """Booked for 10:00 in Madrid. Living in Mexico now doesn't make it 10:00 there."""
    await _booked(chat, "2027-01-14T1000")
    await chat.says("ahora vivo en Ciudad de México", location_text="Ciudad de México")
    assert chat.state().country == "ES"
    for answer in ("sí", "20", "no"):
        last = await chat.says(answer, confirmation=answer if answer == "no" else None)
    chat.clock.advance(timedelta(hours=22))
    await chat.tick()
    for text in (last.reply, chat.text.sent[-1].text):
        assert "a las 10:00 (hora de Madrid)" in text
    assert "10:00 (Madrid time)" in chat.summary()
    login = {"username": "ana", "name": "Ana", "admin": True,
             "password_hash": PasswordHasher().hash("ana-test-password")}  # fmt: skip
    app = create_app(make_settings(recruiters=[login]), chat.engine, chat.clock,
                     session_secret=SECRET)  # fmt: skip
    with portal_client(app) as browser:
        log_in(browser, "ana", "ana-test-password")
        for page in ("/", "/candidates/1"):
            assert "14 Jan 2027, 10:00 CET" in browser.get(page).text


def test_a_call_too_soon_for_a_reminder_gets_none(engine):
    chat = Chat(engine, make_settings(call_reminder_minutes_before=600))
    desk = DatabaseCallDesk(engine, chat.verified(), chat.settings, chat.clock)
    assert desk.claim("ES", call_times("ES", T0, chat.settings)[0])
    assert chat.reminders() == []


# --- Chasing a booking -------------------------------------------------------------------------


async def test_a_nudge_offers_the_times_free_by_then(chat: Chat):
    """By the nudge, the first time has gone. "1" has to mean what the nudge said."""
    slots = await chat.offered(ANA)
    await chat.offered(LUIS)
    await chat.says("1", LUIS)
    chat.text.sent.clear()
    while not any(m.to == ANA for m in chat.text.sent):
        chat.clock.advance(timedelta(minutes=30))
        await chat.tick()
    offered = chat.state(ANA).progress.call_slots_offered
    assert slots[0] not in offered
    nudge = next(m for m in chat.text.sent if m.to == ANA)
    assert format_slot(offered[0], "es", "ES", short=True) in nudge.text
    await chat.says("1", ANA)
    assert chat.state(ANA).progress.call_slot == offered[0]


async def test_after_the_window_the_booking_template_goes(chat: Chat):
    await chat.offered()
    for _ in range(4):
        chat.clock.advance(timedelta(hours=12))
        await chat.tick()
    assert [t.template for t in chat.templates.sent] == ["book_call"]


async def test_an_optional_question_is_chased_once_and_never_by_template(chat: Chat):
    await chat.offered()
    await chat.says("5")
    state = chat.state()
    assert stage(state) == "optional_questions"
    plan = plan_nudges(state, chat.clock.now(), chat.settings, chat.clock.now())
    assert [n.phase for n in plan] == ["in_window"]


# --- The optional questions --------------------------------------------------------------------


async def test_the_whole_way_from_the_call_to_done(chat: Chat):
    await chat.offered()
    first = await chat.says("5")
    assert "opcionales" in first.reply
    assert "¿Está la moto a tu nombre?" in first.reply
    second = await chat.says("Sí, está a mi nombre", own_vehicle=False, full_name="Mi Nombre")
    assert second.step_id == "optional.hours_per_week"
    assert "opcional" not in second.reply  # said once
    third = await chat.says("Entre 12 y 20")
    assert third.step_id == "keep_me"
    assert "Aparte" in third.reply
    last = await chat.says("sí", confirmation="yes")
    assert last.step_id == "done"
    assert "Tu llamada es el" in last.reply
    fields = chat.state().fields
    assert fields.vehicle_in_own_name is True
    assert fields.hours_per_week == HoursRange(min=12, max=20)
    assert (fields.keep_me, fields.own_vehicle, fields.full_name) == ("yes", True, "Ana Ruiz")


async def test_optional_means_optional(chat: Chat):
    """Skipping one moves on, and it's never asked again or flagged."""
    await chat.offered()
    await chat.says("5")
    assert (await chat.says("paso")).step_id == "optional.hours_per_week"
    assert (await chat.says("prefiero no decirlo")).step_id == "keep_me"
    state = chat.state()
    assert (state.fields.vehicle_in_own_name, state.fields.hours_per_week) == (None, None)
    assert state.flags == []


async def test_a_question_back_gets_the_optional_question_again(chat: Chat):
    await chat.offered()
    await chat.says("5")
    again = await chat.says("¿Por qué lo preguntáis?", questions=["¿Por qué lo preguntáis?"])
    assert again.step_id == "optional.vehicle_in_own_name"
    await chat.says("no")
    assert chat.state().fields.vehicle_in_own_name is False


async def test_an_unclear_answer_to_the_keep_me_question_is_said_to_be_unclear(chat: Chat):
    await chat.offered()
    for said in ("5", "sí", "20"):
        first = await chat.says(said)
    assert first.reply.startswith("¡Gracias! Aparte")
    second = await chat.says("mmm")
    assert second.step_id == "keep_me"
    assert "no he entendido tu última respuesta" in second.reply
    assert "Aparte" not in second.reply
    assert "¿Guardamos tus datos" in second.reply
    assert (await chat.says("sí", confirmation="yes")).step_id == "done"


async def test_no_recap_in_front_of_the_news_that_the_call_is_booked(chat: Chat):
    """They were quiet for hours because they were uploading, not because they had gone."""
    await chat.offered()
    chat.clock.advance(timedelta(hours=3))
    assert (await chat.says("5")).reply.startswith("¡Hecho!")


async def test_the_questions_can_be_switched_off(engine):
    chat = Chat(engine, make_settings(optional_questions=[]))
    await chat.offered()
    assert (await chat.says("5")).step_id == "keep_me"


@pytest.mark.parametrize(
    ("said", "hours"),
    [
        ("20", HoursRange(min=20, max=20)),
        ("12-20", HoursRange(min=12, max=20)),
        ("de 12 a 20 horas", HoursRange(min=12, max=20)),
        ("mínimo 15", HoursRange(min=15)),
        ("todas las que pueda", HoursRange()),
        ("20h", HoursRange(min=20, max=20)),
        ("unas 20hrs", HoursRange(min=20, max=20)),
        ("12-20h", HoursRange(min=12, max=20)),
        ("de 12 a 20h", HoursRange(min=12, max=20)),
        ("17,5h", HoursRange(min=17.5, max=17.5)),
        ("2000", None),
        ("a las 12", None),  # a time of day
        ("desde las 18:00", None),
        ("4 horas al día", None),
        ("300", None),
        ("no sé", None),
    ],
)
def test_hours_a_week_are_read_by_code(said, hours):
    assert read_hours(said) == hours


def test_yes_and_no():
    assert read_yes_no("¡Sí! a mi nombre") == "yes"
    assert read_yes_no("no, de mi padre") == "no"
    assert read_yes_no("no sé") is None


def test_the_summary_sets_the_hours_next_to_the_shifts(settings):
    state = CandidateState(phone=ANA, country="ES", language="es", status=Status.VERIFIED)
    state.fields.shift_grid = {"mon": ["dinner"], "fri": ["dinner"], "sat": ["lunch", "dinner"]}
    state.fields.hours_per_week = HoursRange(min=12, max=20)
    call = booked_call(datetime(2027, 1, 14, 9, tzinfo=UTC), "ES", settings)
    text = summary_text(state, settings, call)
    assert "Call: Thursday 14 January at 10:00 (Madrid time)" in text
    assert "Hours: wants 12 to 20 a week, the shifts they picked come to about 14" in text
