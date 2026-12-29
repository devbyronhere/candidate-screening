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
from screening.agent.booking import (
    booked_call,
    call_times,
    none_fit,
    pick_offer,
    read_slot,
    slot_id,
)
from screening.agent.machine import Inbound
from screening.agent.nudges import plan_nudges, stage
from screening.agent.optional import read_hours, read_yes_no, wants_another_time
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
from screening.store import due
from screening.vocab import Country, MediaKind, Status
from screening.web.app import create_app
from test_turn import _at_the_read_back
from test_web import SECRET, log_in, portal_client

# A Wednesday, 11:00 in Madrid and 04:00 in Mexico City.
T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
TODAY = date(2027, 1, 13)
ANA, LUIS = "whatsapp:+34600000021", "whatsapp:+34600000022"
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


# --- Reading the answer ------------------------------------------------------------------------

OFFERED = ["2027-01-13T1200", "2027-01-13T1730", "2027-01-14T1000", "2027-01-14T1200",
           "2027-01-14T1730"]  # fmt: skip


@pytest.mark.parametrize(
    ("said", "slot"),
    [
        ("3", OFFERED[2]),
        ("La 3 por favor", OFFERED[2]),
        ("the first one", OFFERED[0]),
        ("I'll take the second one", OFFERED[1]),
        ("the 2nd one please", OFFERED[1]),
        ("la segunda", OFFERED[1]),
        ("El tercero, gracias", OFFERED[2]),
        ("la 4ª", OFFERED[3]),
        ("the tenth", None),  # only five were offered
        ("the first or the second", None),
        ("un segundo", None),
        ("one second", None),
        ("dame 5 minutos", None),
        ("tengo 2 preguntas", None),
        ("First, how long is it?", None),
        ("las 3", None),  # a time, not a row
        ("jue 14 ene, 10:00", OFFERED[2]),  # the row's own words
        ("3. jue 14 ene, 10:00", OFFERED[2]),
        ("Thu 14 Jan, 12:00", OFFERED[3]),
        ("mañana a las 10", OFFERED[2]),
        ("jueves a las 5 y media", OFFERED[4]),
        ("el jueves a las 17:30", OFFERED[4]),
        ("tomorrow at 12", OFFERED[3]),
        ("a las 10", OFFERED[2]),  # only one day has a 10:00
        ("a las 12", None),  # both days do
        ("jueves", None),
        ("a las 11", None),
        ("9", None),
        ("2 o 3", None),
        ("la 3 no puedo", None),
        ("I can't do 3", None),
        ("ninguna", None),
        ("el viernes a las 10", None),
        ("hola", None),
    ],
)
def test_an_answer_is_read_or_asked_again_but_never_guessed(said, slot):
    assert read_slot(said, OFFERED, TODAY) == slot


# Ten rows, so every small number is also a row, and the afternoon has a time for "4" and "2".
FULL_LIST = [
    "2027-01-13T1200", "2027-01-13T1330", "2027-01-13T1430", "2027-01-13T1600", "2027-01-13T1730",
    "2027-01-14T1000", "2027-01-14T1030", "2027-01-14T1100", "2027-01-14T1530", "2027-01-14T1700",
]  # fmt: skip


@pytest.mark.parametrize(
    ("said", "slot"),
    [
        # Another time, or no exact one
        ("jueves a las 10 y cuarto", None),
        ("a las 10 y cuarto", None),
        ("quarter past 10", None),
        ("half past 2", None),
        ("half past 10 on Thursday", None),
        ("después de las 4", None),
        ("a partir de las 4", None),
        ("antes de las 11", None),
        ("sobre las 4", None),
        ("after 4", None),
        ("around 4 pm", None),
        ("entre las 10 y las 11", None),
        ("a las 10 de la noche", None),
        ("10 pm", None),
        ("a las 5 de la mañana", None),
        ("a las 12 de la noche", None),
        ("a las 4 o a las 5", None),
        ("el jueves a las 10 trabajo", None),
        # A question about a time
        ("¿El jueves a las 10 es hora de Madrid?", None),
        ("a las 4 es hora de Madrid?", None),
        ("Is Thursday at 10 Madrid time?", None),
        ("¿La 3 es hoy?", None),
        ("¿La llamada dura 5 minutos?", None),
        # Really that time
        ("4 de la tarde", FULL_LIST[3]),
        ("a las 4", FULL_LIST[3]),
        ("las 4", FULL_LIST[3]),
        ("4pm", FULL_LIST[3]),
        ("hoy a las 4:00 pm", FULL_LIST[3]),
        ("10 y media", FULL_LIST[6]),
        ("jueves a las 10 y media", FULL_LIST[6]),
        ("a las 10 de la mañana", FULL_LIST[5]),
        ("thursday at 10 am please", FULL_LIST[5]),
        ("jueves 14 de enero a las 10:00 (hora de Madrid)", FULL_LIST[5]),
        ("jue 14 ene, 10:00", FULL_LIST[5]),
        ("mejor el jueves a las 11", FULL_LIST[7]),
        # Asking for one is picking it
        ("¿Puede ser el jueves a las 10?", FULL_LIST[5]),
        ("¿puede ser la 3?", FULL_LIST[2]),
        ("Can I have the second one?", FULL_LIST[1]),
        ("could we do Thursday at 10?", FULL_LIST[5]),
    ],
)
def test_a_time_books_only_that_time_and_a_question_books_nothing(said, slot):
    assert read_slot(said, FULL_LIST, TODAY) == slot


def test_a_weekday_and_an_hour_pick_that_day(settings):
    offered = ["2027-01-18T1000", "2027-01-19T1000", "2027-01-19T1200"]  # Monday, Tuesday
    assert read_slot("martes a las 10", offered, TODAY) == offered[1]
    assert read_slot("Tuesday at 10", offered, TODAY) == offered[1]


# --- In the chat -------------------------------------------------------------------------------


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
    await chat.says("la segunda")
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
    again = await chat.says("cualquier día por la tarde")
    assert again.step_id == "booking"
    assert again.step_kind == "reask"
    after = await chat.says("ya te digo, cuando sea")
    assert "un reclutador te escribirá" in after.reply
    state = chat.state()
    assert "failed_twice:booking" in state.flags
    assert "didn't pick a call time" in summary_text(state, chat.settings)


async def test_an_answer_an_hour_later_is_told_we_didnt_understand_but_a_hello_isnt(chat: Chat):
    await chat.offered()
    chat.clock.advance(timedelta(hours=3))
    hello = await chat.says("Hola, ya estoy aquí")
    assert hello.step_kind == "ask"
    assert "no lo he entendido" not in hello.reply
    assert not chat.state().progress.attempts.get("booking")
    chat.clock.advance(timedelta(hours=3))
    unclear = await chat.says("por la tarde")
    assert unclear.step_kind == "reask"
    assert "no lo he entendido" in unclear.reply
    assert chat.state().progress.attempts["booking"] == 1


@pytest.mark.parametrize(
    "said",
    ["Ninguna me viene bien", "ninguna", "No puedo ninguna de esas", "no me van bien esas horas",
     "None of those work for me", "I can't do any of those", "those times don't suit me"],
)  # fmt: skip
async def test_none_of_the_times_fit_is_a_clear_answer(chat: Chat, said):
    await chat.offered()
    result = await chat.says(said)
    assert "no lo he entendido" not in result.reply
    assert "un reclutador te escribirá" in result.reply
    assert result.step_id == "optional.vehicle_in_own_name"
    assert chat.state().flags == ["no_offered_time_fits"]
    assert "None of the call times we offered" in chat.summary()
    assert chat.bookings() == []


def test_what_is_not_a_no_to_every_time():
    for said in (
        "ninguna preferencia",
        "¿ninguna el viernes?",
        "la 3",
        "I don't have any questions",
    ):
        assert not none_fit(said), said


async def test_a_question_about_a_time_never_books_it(chat: Chat):
    await chat.offered()
    asked = ["¿es hora de Madrid?"]
    for said in ("¿El jueves a las 10 es hora de Madrid?", "el jueves a las 10 es hoy"):
        result = await chat.says(said, questions=asked)
        assert result.step_id == "booking"
    assert chat.bookings() == []
    assert not chat.state().progress.attempts.get("booking")
    await chat.says("¿Puede ser el jueves a las 10?", questions=["¿puede ser el jueves a las 10?"])
    assert chat.state().progress.call_slot == "2027-01-14T1000"


async def test_an_old_list_books_nothing_once_they_move_to_the_other_country(chat: Chat):
    """The rows they saw were Madrid times, and "3" would now be a Mexico City one."""
    await chat.offered()
    result = await chat.says("la 3", location_text="Ciudad de México")
    assert chat.bookings() == []
    assert result.step_id == "booking"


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
    await chat.says("mañana a las 10", start_date_text="mañana", preferred_schedule="morning")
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


CHANGES = ["No puedo a esa hora, me ha surgido algo", "mejor el jueves a las 12",
           "¿Puedo cambiar la hora de la llamada?", "Al final no puedo", "I can't make it",
           "Can we do another time?", "no podré el jueves"]  # fmt: skip


@pytest.mark.parametrize("said", CHANGES)
async def test_a_change_of_mind_is_flagged_and_never_read_as_an_answer(chat: Chat, said):
    await _booked(chat, "2027-01-14T1000")
    # At the first optional question, the second, the keep-me question, and the end.
    for answer in (None, "sí", "20", "no"):
        if answer:
            await chat.says(answer, confirmation=answer if answer == "no" else None)
        before = chat.state()
        result = await chat.says(said, confirmation="no", questions=["¿?"] if "?" in said else [])
        after = chat.state()
        assert "un reclutador te escribirá para buscar otra hora" in result.reply
        assert "Tu llamada es el" not in result.reply
        assert "no lo he entendido" not in result.reply
        assert after.fields == before.fields
        assert after.progress.optional_done == before.progress.optional_done
        assert after.progress.attempts == before.progress.attempts
        assert after.last_step == before.last_step
    assert chat.state().flags == ["call_change_wanted"]
    assert len(chat.bookings()) == 1  # kept until a recruiter changes it
    assert "(Madrid time), but they can't make it" in chat.summary()
    assert "Tu llamada es el" not in (await chat.says("vale")).reply


@pytest.mark.parametrize(
    "said", ["no puedo los lunes", "mejor de lunes a viernes", "no puedo trabajar el jueves",
             "a partir de las 18:00", "20 horas, no puedo más", "no, de mi padre"],
)  # fmt: skip
def test_what_is_not_a_change_to_the_call(said):
    assert not wants_another_time(said)


async def test_no_reminder_for_a_call_they_said_they_cant_make(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    await chat.says("no puedo a esa hora")
    chat.clock.advance(timedelta(hours=22))
    assert ("call_reminder", "change_wanted") in await chat.tick()


async def test_once_the_call_has_happened_we_stop_saying_it_is_coming(chat: Chat):
    await _booked(chat, "2027-01-14T1000")
    for answer in ("sí", "20", "no"):
        last = await chat.says(answer, confirmation=answer if answer == "no" else None)
    assert "Tu llamada es el jueves 14 de enero a las 10:00" in last.reply
    chat.clock.advance(timedelta(hours=24))
    assert "Tu llamada" not in (await chat.says("gracias")).reply


async def test_the_call_keeps_its_own_time_after_a_change_of_country(chat: Chat, settings):
    """Booked for 10:00 in Madrid. Living in Mexico now doesn't make it 10:00 there."""
    await _booked(chat, "2027-01-14T1000")
    await chat.says("ahora vivo en Ciudad de México", location_text="Ciudad de México")
    assert chat.state().country == "MX"
    for answer in ("20", "no"):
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
    assert "no lo he entendido" in second.reply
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
