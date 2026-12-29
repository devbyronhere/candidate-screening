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
from screening.agent.extraction import CallAnswer
from screening.agent.machine import Inbound
from screening.conversation import handle_inbound
from screening.db import session_scope
from screening.models import Booking
from screening.scheduler import run_tick
from screening.sending import RecordingSender
from screening.store import bookings, due, uploads
from screening.store import candidates as store
from screening.upload_token import UPLOAD_PATH
from screening.web.labels import local_time
from test_sign_off import NOTE, PHONE, Desk, log_in
from test_uploads import BASE, LINK_RE, photo, refused, send
from test_web import portal_client, recruiters  # noqa: F401


class Journey(Desk):
    """The portal, the chat and the upload page over one database."""

    def says(self, text: str, **extracted: Any) -> str:
        """The candidate writes. Returns what WhatsApp was handed, link included."""
        self.clock.advance(timedelta(minutes=5))
        result = asyncio.run(
            handle_inbound(self.engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=None,
                           gateway=FakeGateway(extractions=[ex(**extracted)], replies=[None]),
                           senders=self.senders, settings=self.settings, clock=self.clock)
        )  # fmt: skip
        assert result is not None
        return result.reply

    def tick(self) -> list[tuple[str, str]]:
        ran = asyncio.run(run_tick(self.engine, self.settings, self.clock, self.senders))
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
    with session_scope(journey.engine) as session:
        store.get_candidate(session, journey.id).is_sample = True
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
    assert journey.everything_sent() == 0
    assert {m.status for m in journey.outbound()} == {"sample"}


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
