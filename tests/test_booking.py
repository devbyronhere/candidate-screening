"""Booking the recruiter call: which times are offered, how an answer is read, who gets a time two
people want, the one reminder, and the optional questions after it
(docs/decisions/journey-order-booking-and-reprompts.md)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlmodel import Session, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.booking import call_times, pick_offer, read_slot, slot_id
from screening.agent.machine import Inbound
from screening.agent.nudges import plan_nudges, stage
from screening.agent.optional import read_hours, read_yes_no
from screening.agent.state import CandidateState, HoursRange
from screening.agent.summary import summary_text
from screening.agent.wording import format_slot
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
from screening.vocab import Country, Status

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
        self, text: str, phone: str = ANA, button_id: str | None = None, **extracted
    ) -> InboundResult:
        self._sid += 1
        self.clock.advance(timedelta(minutes=1))
        result = await handle_inbound(
            self.engine, phone=phone, inbound=Inbound(text=text, button_id=button_id),
            twilio_sid=f"SM{self._sid}",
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


async def test_a_question_instead_of_a_time_isnt_a_failed_try(chat: Chat):
    await chat.offered()
    result = await chat.says("¿cuánto dura?", questions=["¿cuánto dura la llamada?"])
    assert result.step_id == "booking"
    assert not chat.state().progress.attempts.get("booking")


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
    state.progress.call_slot = "2027-01-14T1000"
    text = summary_text(state, settings)
    assert "Call: Thursday 14 January at 10:00 (Madrid time)" in text
    assert "Hours: wants 12 to 20 a week, the shifts they picked come to about 14" in text
