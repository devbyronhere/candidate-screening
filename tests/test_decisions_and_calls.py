"""Where a recruiter's decision meets the upload page and the call: someone moved to qualified
carries on, someone turned down stops, and made-up candidates and people who said STOP hear nothing
(docs/decisions/human-sign-off-on-outcomes.md,
docs/decisions/journey-order-booking-and-reprompts.md)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlmodel import Session

from conftest import ex
from fakes import FakeGateway
from screening.agent.documents import required_documents
from screening.agent.extraction import CallAnswer
from screening.agent.machine import Inbound, finalise_outcome, next_step
from screening.agent.state import CandidateState
from screening.conversation import handle_inbound, store_inbound
from screening.db import session_scope
from screening.models import Booking
from screening.scheduler import make_senders, run_tick
from screening.sending import Outbound, RecordingSender, SendResult
from screening.store import bookings, due, uploads
from screening.store import candidates as store
from screening.upload_token import UPLOAD_PATH
from screening.vocab import Status
from screening.web.labels import local_time
from test_samples import Phone
from test_sign_off import NOTE, PHONE, T0, Desk, log_in
from test_uploads import BASE, LINK_RE, photo, refused, send
from test_web import portal_client, recruiters  # noqa: F401

TODAY = T0.date()


class Journey(Desk):
    """The portal, the chat and the upload page over one database."""

    def says(self, text: str, **extracted: Any) -> str:
        """The candidate writes. Returns what WhatsApp was handed, link included."""
        return self.writes(text, FakeGateway(extractions=[ex(**extracted)], replies=[None]))

    def writes(self, text: str, gateway: FakeGateway) -> str:
        self.clock.advance(timedelta(minutes=5))
        result = asyncio.run(
            handle_inbound(self.engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=None,
                           gateway=gateway, senders=self.senders, settings=self.settings,
                           clock=self.clock)
        )  # fmt: skip
        assert result is not None
        return result.reply

    def tick(self, gateway: FakeGateway | None = None) -> list[tuple[str, str]]:
        ran = asyncio.run(run_tick(self.engine, self.settings, self.clock, self.senders, gateway))
        return [(o.kind, o.outcome) for o in ran]

    def move_to_qualified(self) -> None:
        self.post("overturn", self.form(new_status="qualified", note=NOTE))

    def get_link(self) -> str:
        match = LINK_RE.search(self.says("Hola, ¿qué hago ahora?"))
        assert match
        return UPLOAD_PATH + match.group(1)

    def upload_everything(self, path: str) -> None:
        with Session(self.engine) as session:
            opened = uploads.open_upload(
                session, path.removeprefix(UPLOAD_PATH), self.settings, self.clock
            )
        assert opened is not None
        with portal_client(self.app) as browser:
            for kind in opened.required:
                assert send(browser, path, photo(), kind).status_code == 303

    def up_to_the_times(self) -> str:
        """Moved to qualified, link, photos, and the free times are on their screen."""
        self.move_to_qualified()
        path = self.get_link()
        self.upload_everything(path)
        assert self.state().status == "verified"
        return path

    def booking(self) -> Booking | None:
        with Session(self.engine) as session:
            return bookings.booking_for(session, self.id)

    def waiting_since(self) -> datetime:
        with Session(self.engine) as session:
            return store.get_candidate(session, self.id).waiting_since

    def everything_sent(self) -> int:
        return len(self.text.sent) + len(self.templates.sent)

    def turn_down(self) -> None:
        """They no longer have insurance, and a recruiter confirms it."""
        self.says("Ya no tengo seguro", insured_for_rider="no")
        assert self.waiting()
        self.post("confirm", self.form())
        assert self.state().status == "not_eligible"
        assert self.decision().notice == "recorded"


@pytest.fixture
def journey(engine, recruiters, tmp_path: Path) -> Iterator[Journey]:  # noqa: F811
    made = Journey(engine, recruiters, RecordingSender(), public_base_url=BASE,
                   uploads_dir=str(tmp_path / "uploads"))  # fmt: skip
    with made.client:
        log_in(made.client)
        yield made


def test_someone_moved_to_qualified_carries_on_once_they_write(journey):
    journey.move_to_qualified()
    journey.clock.advance(timedelta(hours=1, minutes=30))
    assert journey.tick() == []
    assert journey.everything_sent() == 0  # the recruiter contacts them, as the page says

    journey.upload_everything(journey.get_link())
    assert journey.state().status == "verified"
    assert "llamada" in journey.text.sent[-1].text
    journey.says("2")
    assert journey.booking() is not None
    page = journey.page()
    assert "Call booked" in page
    assert "Draft overturned" in page
    assert not journey.waiting()


def test_a_changed_answer_after_booking_shows_the_review_and_the_call_together(journey):
    journey.up_to_the_times()
    journey.says("2")
    journey.says("Ya no tengo seguro", insured_for_rider="no")
    assert journey.state().status == "verified"  # a recruiter decides, not the chat
    assert journey.waiting()
    page = journey.page()
    assert "Changed their answers" in page
    assert "Call booked" in page
    assert "They stay <strong>verified</strong>" in page
    # Verified is already past qualified, so that isn't somewhere to move them.
    assert 'value="not_now"' in page
    assert 'value="qualified"' not in page
    row = journey.client.get("/").text
    assert "To review</span>" in row
    booked = journey.booking()
    assert booked is not None
    assert f"<td>{local_time(booked.starts_at, 'ES', journey.settings)}</td>" in row


def test_no_reminder_for_a_call_once_a_recruiter_has_turned_them_down(journey):
    journey.up_to_the_times()
    journey.says("2")
    booked = journey.booking()
    assert booked is not None
    journey.turn_down()
    before = journey.everything_sent()
    journey.clock.advance(booked.starts_at - journey.clock.now() - timedelta(minutes=30))
    assert ("call_reminder", "not_wanted") in journey.tick()
    assert journey.everything_sent() == before
    # The call stays in the calendar for the recruiter to take out.
    assert journey.booking() is not None
    for text, answer in (  # nobody arranges another
        ("No puedo a esa hora", CallAnswer(means="cant_make_it", row=None)),
        ("Que no puedo a esa hora", CallAnswer(means="cant_make_it", row=None)),
        ("Mejor la 4", CallAnswer(means="pick", row=4)),
        ("Ah no, sí puedo", CallAnswer(means="can_make_it", row=None)),
    ):
        reply = journey.says(text, booking=answer)
        assert "otra hora" not in reply
        assert "Mantenemos tu llamada" not in reply
        assert "call_change_wanted" not in journey.state().flags


def test_the_times_we_offered_book_nothing_after_a_rejection(journey):
    journey.up_to_the_times()
    journey.turn_down()
    for text in ("2", "la 3"):
        journey.says(text, booking=CallAnswer(means="pick", row=int(text[-1])))
    assert journey.booking() is None
    assert journey.state().status == "not_eligible"


def test_a_rejection_closes_the_upload_link_and_stops_what_was_queued(journey):
    journey.move_to_qualified()
    path = journey.get_link()
    journey.turn_down()
    with portal_client(journey.app) as browser:
        assert refused(browser, path)
    with session_scope(journey.engine) as session:  # a last photo that got in just before
        due.add_uploads_done(session, journey.id, journey.clock.now())
    before = journey.everything_sent()
    assert journey.tick() == [("uploads_done", "not_wanted")]
    journey.clock.advance(timedelta(days=4))
    assert {outcome for _, outcome in journey.tick()} <= {"not_wanted", "stale"}
    assert journey.everything_sent() == before
    assert journey.state().status == "not_eligible"


def test_the_last_photo_keeps_their_place_in_to_review(journey):
    journey.move_to_qualified()
    path = journey.get_link()
    journey.says("Ya no tengo seguro", insured_for_rider="no")
    since = journey.waiting_since()
    journey.clock.advance(timedelta(hours=2))
    journey.upload_everything(path)
    assert journey.state().status == "verified"
    assert journey.waiting()
    assert journey.waiting_since() == since


def test_a_made_up_candidate_is_never_sent_a_link_times_or_a_reminder(journey):
    """With a Twilio account connected, which fails the test if anything calls it."""
    with session_scope(journey.engine) as session:
        store.get_candidate(session, journey.id).is_sample = True
    twilio = Phone(is_sample=True)
    live = journey.settings.model_copy(update={"text_sender": "twilio"})
    journey.senders.text = make_senders(live, twilio.client(live)).text
    journey.move_to_qualified()
    journey.get_link()
    journey.clock.advance(timedelta(hours=1, minutes=30))
    assert ("nudge", "sent") in journey.tick()
    journey.clock.advance(timedelta(hours=26))
    assert ("nudge", "sent") in journey.tick()  # the upload template
    path = journey.get_link()
    journey.upload_everything(path)
    journey.says("2")
    booked = journey.booking()
    assert booked is not None
    journey.clock.advance(booked.starts_at - journey.clock.now() - timedelta(minutes=30))
    assert ("call_reminder", "sent") in journey.tick()
    assert (twilio.requests, journey.templates.sent) == ([], [])
    assert {m.status for m in journey.outbound()} == {"sample"}


def stops(journey: Journey) -> int:
    """STOP is stored and its turn hasn't run, as after a crash. Returns what had been sent."""
    journey.clock.advance(timedelta(minutes=1))
    store_inbound(journey.engine, phone=PHONE, inbound=Inbound(text="STOP"), twilio_sid=None,
                  settings=journey.settings, clock=journey.clock)  # fmt: skip
    return journey.everything_sent()


def test_a_stop_nobody_answered_yet_silences_the_message_after_the_last_photo(journey):
    journey.move_to_qualified()
    path = journey.get_link()
    before = stops(journey)
    journey.upload_everything(path)
    journey.tick()
    assert journey.state().status == "verified"  # the photos count
    assert journey.everything_sent() == before


def test_a_stop_nobody_answered_yet_silences_the_nudges(journey):
    journey.up_to_the_times()
    before = stops(journey)
    for _ in range(60):
        journey.clock.advance(timedelta(hours=1))
        journey.tick()
    assert journey.everything_sent() == before


def test_a_stop_nobody_answered_yet_silences_the_reminder(journey):
    journey.up_to_the_times()
    journey.says("2")
    booked = journey.booking()
    assert booked is not None
    before = stops(journey)
    journey.clock.advance(booked.starts_at - journey.clock.now() - timedelta(minutes=30))
    assert ("call_reminder", "not_wanted") in journey.tick()
    assert journey.everything_sent() == before


@pytest.mark.parametrize("wrote_again", [True, False])
def test_no_reminder_while_one_of_their_messages_is_unread(journey, wrote_again):
    """Claude couldn't read it, and it may ask us to stop."""
    journey.up_to_the_times()
    journey.says("10")  # the last one, so the retries are over long before it
    booked = journey.booking()
    assert booked is not None
    journey.writes("Mira, ya tengo trabajo, no me escribáis más", FakeGateway(extractions=[None]))
    for _ in range(4):  # until the retries run out
        journey.clock.advance(timedelta(minutes=20))
        journey.tick(FakeGateway(extractions=[None]))
    if wrote_again:  # read this time, and the earlier one still isn't
        journey.writes("¿Hola?", FakeGateway(extractions=[ex(), None], replies=[None]))
        assert journey.state().progress.unread_tries
    before = journey.everything_sent()
    journey.clock.advance(booked.starts_at - journey.clock.now() - timedelta(minutes=30))
    assert ("call_reminder", "unread_message") in journey.tick()
    assert journey.everything_sent() == before


def test_a_message_that_may_have_changed_an_answer_goes_back_to_whoever_decided(journey):
    journey.move_to_qualified()
    journey.says("¿Cuánto pagan, no?", off_topic=False, questions=["¿Cuánto pagan?"])
    assert not journey.waiting()
    journey.says("Al final no tengo seguro, ¿verdad?", insured_for_rider="no")
    assert journey.state().status == "qualified"
    assert journey.waiting()
    assert "May have changed an answer, check the chat" in journey.page()
    journey.post("keep", journey.form(note=NOTE))
    assert not journey.waiting()


def test_naming_the_other_country_goes_back_to_whoever_decided(journey):
    journey.up_to_the_times()
    assert not journey.waiting()
    reply = journey.says("Ahora vivo en México", location_text="México")
    assert "Un reclutador lo mirará" in reply
    assert (journey.state().country, journey.state().status) == ("ES", "verified")
    assert journey.waiting()
    assert "Named the other country, check the chat" in journey.page()
    journey.post("keep", journey.form(note=NOTE))
    assert not journey.waiting()


@pytest.mark.parametrize(
    ("text", "opt_out"),
    [("STOP", None), ("Ya tengo trabajo, no me escribáis más", True)],
    ids=["read-by-code", "read-by-claude"],
)
def test_the_list_and_the_page_show_who_asked_us_to_stop(journey, text, opt_out):
    other = journey.draft("whatsapp:+34600000002")
    label = "Asked us to stop"
    assert label not in journey.page() + journey.client.get("/").text
    journey.says(text, opt_out=opt_out)
    asked = f"{label}, {local_time(journey.clock.now(), 'ES', journey.settings).split(',')[0]}"
    journey.clock.advance(timedelta(days=2))
    store_inbound(journey.engine, phone=PHONE, inbound=Inbound(text="STOP"), twilio_sid=None,
                  settings=journey.settings, clock=journey.clock)  # fmt: skip
    for path in ("/", "/candidates/table"):
        assert journey.client.get(path).text.count(asked) == 1  # the first time they asked
    page = journey.page()
    assert asked in page
    assert "The app won't message them again" in page
    assert "They asked us to stop, so the app can't send them this message." in page
    assert "Confirm and send" not in page
    journey.id = other
    assert label not in journey.page()
    assert "Confirm and send" in journey.page()


def test_someone_who_asked_us_to_stop_before_that_was_dated_still_has_the_label(journey):
    journey.id = journey.draft("whatsapp:+34600000002", opted_out=True)
    for page in (journey.client.get("/").text, journey.page()):
        assert "Asked us to stop</span>" in page


def test_a_stop_nobody_answered_yet_silences_the_notice(journey):
    before = stops(journey)
    journey.post("confirm", journey.form())
    assert journey.decision().notice == "opted_out"
    assert journey.everything_sent() == before


def test_a_stop_that_arrives_while_a_nudge_is_being_sent_is_kept(journey, monkeypatch):
    """The nudge that offers the times saves them after the send, and must not save over a STOP."""
    journey.up_to_the_times()
    real = journey.text.send

    async def send_and_hear_stop(message: Outbound) -> SendResult:
        sent = await real(message)
        stops(journey)
        return sent

    monkeypatch.setattr(journey.text, "send", send_and_hear_stop)
    journey.clock.advance(timedelta(hours=1, minutes=30))
    assert ("nudge", "sent") in journey.tick()
    assert "1. " in journey.text.sent[-1].text
    assert journey.state().progress.opted_out


def test_a_document_holds_its_own_answer_and_the_rest_is_worked_out_again(journey):
    """Qualified with only the licence photo in. No insurance opens the chat again. No licence
    contradicts the photo, so a recruiter looks."""
    journey.settings = journey.settings.model_copy(update={"require_insurance_upload": True})
    with session_scope(journey.engine) as session:
        state = store.load_state(session, journey.id)
        state.status, state.reason, state.reasons = Status.QUALIFIED, None, []
        state.fields.licence_held, state.fields.licence_class = True, "A2"
        state.last_step = "upload"
        store.save_state(session, store.get_candidate(session, journey.id), state,
                         journey.settings, journey.clock)  # fmt: skip
    journey.holds("licence")
    path = journey.get_link()
    journey.says("Al final no tengo carnet", licence_held=False)
    assert journey.state().status == "qualified"
    assert "answers_changed_after_outcome" in journey.state().flags
    journey.says("Perdona, sí que lo tengo", licence_held=True, licence_class="A2")
    assert "answers_changed_after_outcome" not in journey.state().flags
    journey.says("Ya no tengo seguro", insured_for_rider="no")
    assert journey.state().status == "in_progress"
    with portal_client(journey.app) as browser:
        assert refused(browser, path)  # not until they qualify again


def test_photos_already_in_still_count_when_they_qualify_again(settings):
    state = CandidateState(phone=PHONE, country="ES", language="es")
    f = state.fields
    f.full_name, f.age_18_plus, f.right_to_work = "Marco Villegas Cruz", True, "yes"
    f.postcode, state.progress.commute_answer = "28004", True
    f.own_vehicle, f.vehicle_type = True, "motorbike"
    f.licence_held, f.licence_class, f.insured_for_rider = True, "A2", "yes"
    f.availability, f.preferred_schedule = "part_time", "evening"
    f.shift_grid, f.start_date, f.experience_years = {"mon": ["dinner"]}, TODAY, 1
    for what in ("shift_grid", "start_date", "readback"):
        state.confirm(what)
    needed = required_documents(state, settings)
    assert needed
    assert next_step(state, settings, TODAY).upload_link
    again = next_step(state, settings, TODAY, needed)
    assert (again.id, again.upload_link) == ("booking", False)
    finalise_outcome(state, settings, TODAY, needed)
    assert state.status is Status.VERIFIED


def test_stop_silences_uploads_booking_reminders_and_the_notice(journey):
    path = journey.up_to_the_times()
    journey.says("2")
    journey.says("Ya no tengo seguro", insured_for_rider="no")
    journey.says("STOP", opt_out=True)
    before = journey.everything_sent()
    journey.post("confirm", journey.form())
    assert journey.decision().notice == "opted_out"
    for _ in range(100):
        journey.clock.advance(timedelta(hours=1))
        journey.tick()
    assert journey.everything_sent() == before
    with portal_client(journey.app) as browser:
        assert refused(browser, path)
