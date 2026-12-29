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
from screening.agent.nudges import may_have_said_stop
from screening.agent.reach import refresh_reach
from screening.agent.state import CandidateState
from screening.conversation import handle_inbound, store_inbound
from screening.db import session_scope
from screening.models import Booking
from screening.scheduler import make_senders, run_tick
from screening.sending import Outbound, RecordingSender, SendResult
from screening.store import bookings, due, uploads
from screening.store import candidates as store
from screening.store.outcome_changes import held_gates
from screening.upload_token import UPLOAD_PATH
from screening.vocab import DocumentKind, Status
from screening.web.labels import local_time
from test_samples import Phone
from test_sign_off import NOTE, PHONE, T0, Desk, log_in
from test_uploads import BASE, LINK_RE, photo, refused, send
from test_web import cards_in, portal_client, recruiters, table_in  # noqa: F401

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
        html = journey.client.get(path).text
        assert table_in(html).count(asked) == 1  # the first time they asked
        assert sum(asked in more.get("Flags", "") for _, more in cards_in(html)) == 1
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


# --- Answers against the documents we hold ------------------------------------------------------


def undecided(journey: Journey, basis: str = "permit", country: str = "ES") -> None:
    """Qualified by their answers alone, with the upload link sent and no recruiter involved."""
    with session_scope(journey.engine) as session:
        row = store.get_candidate(session, journey.id)
        state = CandidateState.model_validate(row.state)
        state.country = "ES" if country == "ES" else "MX"
        for name, value in {
            "right_to_work": "yes", "right_to_work_basis": basis, "licence_held": True,
            "licence_class": "A1", "licence_years_held": 3.0, "availability": "full_time",
            "preferred_schedule": "flexible", "shift_grid": {"mon": ["dinner"]},
            "start_date": TODAY, "experience_years": 1.0, "experience_platforms": [],
            "postcode": "28004" if country == "ES" else "06700",
        }.items():  # fmt: skip
            setattr(state.fields, name, value)
        refresh_reach(state, journey.settings)
        state.fields.stores_chosen = "all"
        state.progress.plans, state.progress.keep_me_pending = {}, False
        state.progress.confirmed = ["readback", "shift_grid", "start_date", "store_choice"]
        finalise_outcome(state, journey.settings, TODAY)
        assert state.status is Status.QUALIFIED
        state.last_step, state.flags = "upload", []
        store.save_state(session, row, state, journey.settings, journey.clock)


def send_photo(journey: Journey, kind: DocumentKind) -> str:
    path = journey.get_link()
    with portal_client(journey.app) as browser:
        assert send(browser, path, photo(), kind).status_code == 303
    return path


@pytest.mark.parametrize(
    ("country", "text", "place", "kind", "basis"),
    [
        ("ES", "Ahora vivo en México y tengo la A2", "México", "licence", "permit"),
        ("ES", "Me he mudado a Monterrey", "Monterrey", "licence", "permit"),
        ("MX", "Ahora vivo en España y tengo la A2", "España", "work_permit", "permit"),
        ("MX", "Me mudé a Barcelona", "Barcelona", "work_permit", "permit"),
    ],
)
def test_someone_with_one_photo_in_stays_where_it_was_sent_for(
    journey, country, text, place, kind, basis
):
    undecided(journey, basis, country)
    send_photo(journey, kind)
    before = journey.state()
    assert (before.status, before.country) == ("qualified", country)
    reply = journey.says(text, location_text=place, licence_class="A2")
    after = journey.state()
    assert (after.status, after.country, after.fields) == ("qualified", country, before.fields)
    assert after.flags == ["named_other_country"]
    assert "Un reclutador lo" in reply
    assert journey.booking() is None
    assert not journey.waiting()  # nobody has decided on them, so a flag only


@pytest.mark.parametrize("then", ["turned-down", "moved-back-to-qualified"])
def test_someone_a_recruiter_decided_on_stays_in_their_country(journey, then):
    journey.up_to_the_times()
    journey.says("2")
    journey.turn_down()
    before = journey.state()
    journey.says("Ahora vivo en México", location_text="México")
    if then == "moved-back-to-qualified":
        journey.move_to_qualified()
        journey.says("Ahora vivo en México", location_text="México")
    after = journey.state()
    assert (after.country, after.fields) == ("ES", before.fields)
    assert "named_other_country" in after.flags
    assert journey.waiting()
    booked = journey.booking()
    assert booked is not None
    assert booked.country == "ES"


def reopened(journey: Journey) -> None:
    """The licence photo is in, and an address near other stores opened the chat again."""
    undecided(journey)
    send_photo(journey, "licence")
    journey.says("Ahora vivo en 28045", location_text="28045")
    state = journey.state()
    assert (state.status, state.flags) == ("in_progress", [])


@pytest.mark.parametrize(
    ("text", "place"),
    [
        ("Ahora vivo en Monterrey", "Monterrey"),
        ("Vivo en Monterrey, ¿vale?", "Monterrey"),
        ("Ahora vivo en México, ¿no?", "México"),  # could be telling us or asking
    ],
)
def test_the_photo_keeps_them_in_their_country_while_the_chat_is_open_again(journey, text, place):
    reopened(journey)
    before = journey.state()
    reply = journey.says(text, location_text=place)
    after = journey.state()
    assert (after.country, after.fields) == ("ES", before.fields)
    assert after.flags == ["named_other_country"]
    assert "Un reclutador lo" in reply
    assert after.last_step == before.last_step


def test_only_asking_about_the_other_country_moves_nobody_while_the_chat_is_open_again(journey):
    """The model filled the place in, though they only asked."""
    reopened(journey)
    before = journey.state()
    journey.says("¿Puedo trabajar en México?", location_text="México")
    after = journey.state()
    assert (after.country, after.fields) == ("ES", before.fields)
    assert "named_other_country" not in after.flags
    assert after.last_step == before.last_step == "store_choice"


def test_a_photo_counts_only_for_the_country_it_was_sent_for(journey):
    undecided(journey, basis="citizen")
    path = send_photo(journey, "licence")  # everything a citizen needs, so they're verified
    assert journey.state().status == "verified"
    undecided(journey, basis="citizen", country="MX")  # moved before photos held them in place
    with Session(journey.engine) as session:
        assert uploads.uploaded_kinds(session, journey.id, "ES") == {"licence"}
        assert uploads.uploaded_kinds(session, journey.id, "MX") == set()
        assert held_gates(session, store.get_candidate(session, journey.id)) == frozenset()
    new_path = send_photo(journey, "licence")  # so they're asked for the Mexican one
    assert new_path != path
    assert journey.state().status == "verified"
    with Session(journey.engine) as session:
        assert uploads.uploaded_kinds(session, journey.id, "MX") == {"licence"}


def test_no_licence_against_the_photo_we_hold_is_flagged_with_the_chat_open_again(journey):
    reopened(journey)
    journey.says("Al final no tengo carnet", licence_held=False)
    assert "answers_changed_after_outcome" in journey.state().flags
    journey.says("Perdona, sí que lo tengo, el A1", licence_class="A1")
    assert "answers_changed_after_outcome" not in journey.state().flags  # put right
    journey.says("No, no tengo carnet", licence_held=False)
    journey.says("no", plan_has_plan=False, confirmation="no")
    journey.says("todas", store_choice="all")
    assert journey.state().status == "not_eligible"
    assert "answers_changed_after_outcome" in journey.state().flags
    assert "Changed their answers" in journey.page()


def test_stop_keeps_the_flag_about_the_photo(journey):
    reopened(journey)
    journey.says("Al final no tengo carnet", licence_held=False)
    journey.says("STOP")
    assert journey.state().status == "qualified"
    assert "answers_changed_after_outcome" in journey.state().flags


# --- The last photo, with a message nobody could read ---------------------------------------------

UNREAD = "Mejor dejadlo, no quiero que me mandéis nada"


@pytest.mark.parametrize("hours", [0, 25], ids=["in-the-window", "after-it"])
@pytest.mark.parametrize("given_up", [True, False], ids=["given-up", "retry-pending"])
def test_the_last_photo_sends_nothing_while_an_opt_out_may_be_unread(journey, given_up, hours):
    undecided(journey, basis="citizen")
    path = journey.get_link()
    journey.writes(UNREAD, FakeGateway(extractions=[None]))
    if given_up:
        for n in range(journey.settings.missed_message_max_tries):
            journey.writes(f"hola {n}", FakeGateway(extractions=[ex(), None], replies=[None]))
        assert journey.state().progress.wait_for_them
    journey.clock.advance(timedelta(hours=hours))
    before = journey.everything_sent()
    journey.upload_everything(path)
    assert journey.state().status == "verified"  # the photos count
    assert "uploads_done_failed" in journey.state().flags
    assert journey.everything_sent() == before
    assert journey.booking() is None


def test_the_last_photo_sends_nothing_once_the_retries_have_run_out(journey):
    undecided(journey, basis="citizen")
    path = journey.get_link()
    journey.writes(UNREAD, FakeGateway(extractions=[None]))
    for _ in journey.settings.stalled_turn_retry_minutes:
        journey.clock.advance(timedelta(minutes=20))
        journey.tick(FakeGateway(extractions=[None]))
    state = journey.state()
    assert "system_stalled" in state.flags
    assert not may_have_said_stop(state)  # so that flag is all there is to go by
    before = journey.everything_sent()
    journey.upload_everything(path)
    assert journey.state().status == "verified"
    assert "uploads_done_failed" in journey.state().flags
    assert journey.everything_sent() == before


@pytest.mark.parametrize("stops", [True, False])
def test_once_that_message_is_read_the_chat_carries_on_or_ends(journey, stops):
    undecided(journey, basis="citizen")
    path = journey.get_link()
    journey.writes(UNREAD, FakeGateway(extractions=[None]))
    journey.upload_everything(path)
    journey.clock.advance(timedelta(minutes=2))
    journey.tick(FakeGateway(extractions=[ex(opt_out=stops)], replies=[None]))
    state = journey.state()
    assert state.progress.opted_out is stops
    assert "uploads_done_failed" not in state.flags  # nobody should write to them, or needs to
    assert (state.last_step == "booking") is not stops


# --- After turning the call times down ----------------------------------------------------------


@pytest.mark.parametrize("means", ["none_fit", "any_fits", "pick", "unclear"])
@pytest.mark.parametrize("answer", ["yes", "no"])
def test_a_plain_yes_or_no_answers_our_question_and_not_the_old_list(journey, means, answer):
    """Whatever the booking reading says, since the whole message is an answer to what we asked."""
    journey.up_to_the_times()
    journey.says("ninguna", booking=CallAnswer(means="none_fit", row=None))
    assert journey.state().last_step == "optional.vehicle_in_own_name"
    wrong: dict[str, Any] = {"booking": CallAnswer(means=means, row=1 if means == "pick" else None)}
    text = "sí" if answer == "yes" else "no"
    journey.says(text, confirmation=answer, **wrong)
    assert journey.state().fields.vehicle_in_own_name is (answer == "yes")
    assert journey.state().last_step == "optional.hours_per_week"
    journey.says("no", confirmation="no", **wrong)  # not hours, and it's never asked twice
    assert journey.state().last_step == "keep_me"
    journey.says("no gracias" if answer == "no" else "claro que sí", keep_me=None, **wrong)
    state = journey.state()
    assert (state.fields.keep_me, state.last_step) == (answer, "done")
    assert not state.progress.keep_me_pending
    assert journey.booking() is None


def test_they_can_still_change_their_mind_about_the_list(journey):
    journey.up_to_the_times()
    journey.says("ninguna", booking=CallAnswer(means="none_fit", row=None))
    journey.says("bueno, la 3 sí puedo", booking=CallAnswer(means="pick", row=3))
    assert journey.booking() is not None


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
