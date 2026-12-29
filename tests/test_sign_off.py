"""A recruiter signs off a not eligible draft: confirm or overturn, once, whatever is clicked
(docs/decisions/human-sign-off-on-outcomes.md)."""

from __future__ import annotations

import ast
import asyncio
import html
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any, get_args

import httpx
import pytest
from sqlmodel import Session, select
from starlette.testclient import TestClient

from conftest import ex
from fakes import FakeGateway
from screening import sign_off
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState, PlanAnswer
from screening.agent.wording import rejection_notice
from screening.clock import FixedClock, SystemClock
from screening.conversation import handle_inbound
from screening.db import session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Document, Event, Message, SignOff
from screening.scheduler import run_tick
from screening.sending import (
    LoggedMessage,
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SendStatus,
    SimulatedTemplateSender,
    may_have_gone,
)
from screening.settings import REPO_ROOT, Settings, load_settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import Country, DocumentKind, Language, Reason, Status, VehicleType
from screening.web.app import create_app
from screening.web.labels import NOTICE_LABELS, waiting_label
from test_web import (  # noqa: F401
    ADMIN,
    RECRUITER,
    RECRUITER_PW,
    SECRET,
    cards_in,
    log_in,
    portal_client,
    recruiters,
    table_in,
    token_from,
)

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
PHONE = "whatsapp:+34600000001"
NOTE = "Has a licence, checked by phone"


class FailingSender:
    name = "twilio"

    async def send(self, message: Outbound) -> SendResult:
        return SendResult(status="failed", sent_via=self.name, error="twilio_63016")


class FlakySender(RecordingSender):
    """Fails until told not to, and leaves time for a second click."""

    failing = True

    async def send(self, message: Outbound) -> SendResult:
        await asyncio.sleep(0.05)
        if self.failing:
            return SendResult(status="failed", sent_via=self.name, error="twilio_63016")
        return await super().send(message)


class SlowSender(RecordingSender):
    """Leaves time for a second click while the first send is still going."""

    async def send(self, message: Outbound) -> SendResult:
        await asyncio.sleep(0.05)
        return await super().send(message)


class Desk:
    """The portal with one draft in it, its clock and its senders."""

    def __init__(self, engine, recruiters: list[dict[str, Any]], text: Any = None,  # noqa: F811
                 **overrides: Any) -> None:  # fmt: skip
        self.engine = engine
        self.settings: Settings = load_settings(
            overrides={"text_sender": "recorded", "recruiters": recruiters, **overrides}
        )
        self.clock = FixedClock(T0)
        self.text: Any = text or SlowSender()
        self.templates = SimulatedTemplateSender(self.settings)
        self.senders = Senders(text=self.text, template=self.templates)
        self.app = create_app(self.settings, engine, self.clock, session_secret=SECRET,
                              senders=self.senders)  # fmt: skip
        self.client = portal_client(self.app)
        self.id = self.draft(PHONE)

    def draft(self, phone: str, name: str = "Marco Villegas Cruz", **state: Any) -> int:
        with session_scope(self.engine) as session:
            row, made = store.get_or_create(session, phone, self.settings, self.clock)
            store.record_inbound(session, row, "Sí, todo bien", self.clock, twilio_sid=None)
            made.status = Status.NOT_ELIGIBLE
            made.reason = Reason.NO_LICENCE
            made.reasons = [Reason.NO_LICENCE]
            f = made.fields
            f.full_name, f.age_18_plus, f.right_to_work = name, True, "yes"
            f.postcode, made.progress.commute_answer = "28004", True
            f.own_vehicle, f.vehicle_type, f.licence_held = True, "motorbike", False
            f.insured_for_rider, f.start_date = "yes", date(2027, 1, 20)
            f.keep_me = "no"
            made.progress.plans["licence"] = PlanAnswer(has_plan=False)
            made.progress.outcome_told = True
            made.progress.keep_me_pending = True
            made.progress.opted_out = state.get("opted_out", False)
            made.last_step = "keep_me"
            store.save_state(session, row, made, self.settings, self.clock)
            assert row.id is not None
            return row.id

    def holds(self, kind: DocumentKind) -> None:
        """A photo they sent before their answers changed."""
        with session_scope(self.engine) as session:
            session.add(Document(candidate_id=self.id, kind=kind, stored_name=f"{kind}.jpg",
                                 country="ES", uploaded_at=self.clock.now()))  # fmt: skip

    def candidate_writes(self, text: str = "¿Hola?") -> None:
        with session_scope(self.engine) as session:
            row = store.get_candidate(session, self.id)
            store.record_inbound(session, row, text, self.clock, twilio_sid=None)

    def candidate_changes(self, text: str = "Al final ya lo tengo", **answers: Any) -> None:
        """A real turn: the agent reads a message that gives other answers."""
        self.clock.advance(timedelta(minutes=5))
        asyncio.run(
            handle_inbound(self.engine, phone=PHONE, inbound=Inbound(text=text), twilio_sid=None,
                           gateway=FakeGateway(extractions=[ex(**answers)]),
                           senders=Senders(RecordingSender(), self.templates),
                           settings=self.settings, clock=self.clock)
        )  # fmt: skip

    def page(self) -> str:
        return self.client.get(f"/candidates/{self.id}").text

    def form(self, **values: Any) -> dict[str, Any]:
        """The form as the page shows it now."""
        page = self.page()
        names = "seen_message|seen_answers|shown_notice|shown_try"
        hidden = dict(re.findall(rf'name="({names})" value="([^"]+)"', page))
        assert "seen_message" in hidden
        return {"csrf_token": token_from(page), **hidden, **values}

    def post(self, action: str, form: dict[str, Any]) -> str:
        """Click, follow the redirect, and return the page that comes back."""
        response = self.client.post(f"/candidates/{self.id}/{action}", data=form)
        assert response.status_code == 200
        return html.unescape(response.text)

    def decided(self) -> bool:
        with Session(self.engine) as session:
            return sign_offs.has_decided(session, self.id)

    def decision(self) -> SignOff:
        return self.history()[-1]

    def history(self) -> list[SignOff]:
        with Session(self.engine) as session:
            return sign_offs.history(session, self.id)

    def set_notice(self, notice: str) -> None:
        with session_scope(self.engine) as session:
            made = sign_offs.latest(session, self.id)
            assert made is not None
            assert made.id is not None
            sign_offs.set_notice(session, made.id, notice)

    def waiting(self) -> bool:
        with Session(self.engine) as session:
            return self.id in sign_offs.waiting_among(session, [self.id])

    def outbound(self) -> list[Message]:
        with Session(self.engine) as session:
            return [m for m in store.transcript(session, self.id) if m.direction == "out"]

    def state(self) -> CandidateState:
        with Session(self.engine) as session:
            return store.load_state(session, self.id)

    def events(self, kind: str) -> list[Event]:
        with Session(self.engine) as session:
            return list(session.exec(select(Event).where(Event.kind == kind)).all())


@pytest.fixture
def desk(engine, recruiters) -> Iterator[Desk]:  # noqa: F811
    made = Desk(engine, recruiters)
    with made.client:
        log_in(made.client)
        yield made


def open_desk(engine, recruiters, **kwargs: Any) -> Desk:  # noqa: F811
    made = Desk(engine, recruiters, **kwargs)
    log_in(made.client)
    return made


# Who may decide


@pytest.mark.parametrize("action", ["confirm", "overturn"])
def test_no_decision_without_a_login(desk, action):
    form = desk.form(new_status="qualified", note=NOTE)
    stranger = portal_client(desk.app)
    assert stranger.post(f"/candidates/{desk.id}/{action}", data=form).status_code == 401
    assert stranger.get("/review", follow_redirects=False).headers["location"] == "/login"
    assert not desk.decided()


@pytest.mark.parametrize("action", ["confirm", "overturn"])
def test_no_decision_without_the_csrf_token(desk, action):
    form = desk.form(new_status="qualified", note=NOTE)
    del form["csrf_token"]
    assert desk.client.post(f"/candidates/{desk.id}/{action}", data=form).status_code == 403
    assert not desk.decided()


# Confirm


def test_confirm_sends_exactly_what_the_page_showed_and_says_who_decided(desk):
    page = desk.page()
    shown = re.search(r'<blockquote class="preview"[^>]*>(.*?)</blockquote>', page, re.DOTALL)
    assert shown
    assert "Goes as a normal WhatsApp message" in page
    assert "open until 14 Jan 2027, 11:00 CET" in page
    after = desk.post("confirm", desk.form())
    assert [m.text for m in desk.text.sent] == [html.unescape(shown.group(1))]
    assert desk.templates.sent == []
    made = desk.decision()
    assert (made.decision, made.decided_by, made.decided_at) == ("confirmed", ADMIN, T0)
    assert (made.reason, made.new_status, made.notice) == (
        "no_licence", "not_eligible", "recorded")  # fmt: skip
    assert "Not eligible, confirmed" in after
    assert "Ana Admin, 13 Jan 2027, 11:00 CET" in after
    assert "Confirm and send" not in after


def test_after_the_window_the_notice_is_a_labelled_simulated_template(desk):
    desk.clock.advance(timedelta(hours=25))
    page = desk.page()
    assert "Simulated template" in page
    assert "about $0.02" in page
    after = desk.post("confirm", desk.form())
    assert desk.text.sent == []
    [sent] = desk.templates.sent
    assert (sent.template, sent.category) == ("rejection_notice_licence", "utility")
    [message] = desk.outbound()
    assert (message.status, message.template, message.cost_usd) == (
        "simulated", "rejection_notice_licence", 0.02)  # fmt: skip
    assert "Simulated: Rejection notice licence" in after


def test_a_window_that_closes_while_the_page_is_open_shows_the_new_route_first(desk):
    form = desk.form()
    desk.clock.advance(timedelta(hours=25))
    page = desk.post("confirm", form)
    assert "The message, or how it goes out, changed" in page
    assert not desk.decided()
    assert desk.text.sent == desk.templates.sent == []
    desk.post("confirm", desk.form())
    assert len(desk.templates.sent) == 1


def test_nothing_goes_to_someone_who_said_stop(desk):
    desk.id = desk.draft("whatsapp:+34600000002", opted_out=True)
    page = desk.page()
    assert "They asked us to stop, so the app can't send them this message." in page
    assert "Confirm and send" not in page
    after = desk.post("confirm", desk.form())
    assert desk.outbound() == []
    assert desk.decision().notice == "opted_out"
    assert "Not told: they said STOP" in after


def test_with_notices_off_the_decision_is_saved_and_nothing_goes(engine, recruiters):  # noqa: F811
    desk = open_desk(engine, recruiters, send_rejection_notices=False)
    assert "switched off" in desk.page()
    desk.post("confirm", desk.form())
    assert desk.outbound() == []
    assert desk.decision().notice == "off"


def test_a_failed_send_keeps_the_decision_and_shows(engine, recruiters):  # noqa: F811
    desk = open_desk(engine, recruiters, text=FailingSender())
    form = desk.form()
    after = desk.post("confirm", form)
    made = desk.decision()
    assert (made.decision, made.notice) == ("confirmed", "failed")
    assert "The message failed, so they haven't been told" in after
    assert [m.status for m in desk.outbound()] == ["failed"]
    desk.post("confirm", form)
    assert len(desk.outbound()) == 1


# A send that was cut off: it may have arrived


class DroppedSender(RecordingSender):
    """The connection drops while we wait for Twilio's answer, until told not to."""

    dropping = True

    async def send(self, message: Outbound) -> SendResult:
        result = await super().send(message)
        if self.dropping:
            raise httpx.ReadTimeout("no answer")
        return result


class FakeLog:
    """Twilio's own list of what it took from us. ``status`` None means it never got the notice."""

    def __init__(self, sender: RecordingSender) -> None:
        self.sender = sender
        self.status: str | None = None
        self.text: str | None = None  # another text than ours
        self.age = timedelta(0)
        self.asked = 0
        self.down = False

    async def sent_to(self, to: str) -> list[LoggedMessage]:
        self.asked += 1
        if self.down:
            raise httpx.ConnectError("down")
        if self.status is None:
            return []
        body = self.text or self.sender.sent[0].text
        # Whole seconds, like Twilio's, so it can look older than the send that made it.
        created = (SystemClock().now() - self.age).replace(microsecond=0)
        return [LoggedMessage(body, self.status, created)]


@pytest.fixture
def cut_off(engine, recruiters) -> Iterator[Desk]:  # noqa: F811
    """Confirmed, and the connection dropped halfway. The next send works."""
    desk = Desk(engine, recruiters, text=DroppedSender())
    desk.senders.log = FakeLog(desk.text)
    with desk.client:
        log_in(desk.client)
        desk.post("confirm", desk.form())
        assert desk.decision().notice == "sending"
        desk.text.dropping = False
        yield desk


def check(desk: Desk) -> str:
    """Press Send again: the page that opens."""
    response = desk.client.get(f"/candidates/{desk.id}/send-again")
    assert response.status_code == 200
    return html.unescape(response.text)


def check_form(desk: Desk) -> dict[str, Any]:
    page = check(desk)
    names = "seen_message|seen_answers|shown_notice|shown_try|checked"
    return {"csrf_token": token_from(page),
            **dict(re.findall(rf'name="({names})" value="([^"]+)"', page))}  # fmt: skip


def test_not_known_says_why_to_check_first(cut_off):
    page = html.unescape(cut_off.page())
    assert "We don't know if this message arrived, because the send was cut off halfway." in page
    assert "so they aren't rejected twice" in page
    assert "Not known if it arrived" in page  # in the transcript too, never "Not sent"
    assert ">Not sent<" not in page
    row = cut_off.client.get("/review").text
    assert "May not have been told" in row
    assert 'count-badge">1<' in row


def test_marking_a_cut_off_notice_as_told_takes_it_off_to_review(cut_off):
    assert cut_off.waiting()
    page = cut_off.page()
    [shown] = re.findall(r'name="shown_try" value="([^"]+)"', page)
    cut_off.post("contacted", {"csrf_token": token_from(page), "shown_try": shown})
    assert cut_off.decision().notice == "contacted"
    assert not cut_off.waiting()


class PeekingSender(RecordingSender):
    """Looks at the portal in the middle of its own send."""

    def __init__(self) -> None:
        super().__init__()
        self.desk: Any = None
        self.failing = False
        self.seen: list[tuple[bool, str]] = []

    async def send(self, message: Outbound) -> SendResult:
        page = await asyncio.to_thread(self.desk.page)
        self.seen.append((self.desk.waiting(), page))
        if self.failing:
            raise httpx.ReadTimeout("no answer")
        return await super().send(message)


def test_a_send_still_in_progress_is_not_in_to_review(engine, recruiters):  # noqa: F811
    sender = PeekingSender()
    desk = sender.desk = Desk(engine, recruiters, text=sender)
    with desk.client:
        log_in(desk.client)
        sender.failing = True
        desk.post("confirm", desk.form())
        assert desk.waiting()  # now it has stopped
        sender.failing = False
        desk.post("retry-notice", check_form(desk))
        assert not desk.waiting()
    assert len(sender.seen) == 2
    for waiting, page in sender.seen:
        assert not waiting
        assert "Sending now" in page
        assert "/send-again" not in page
        assert "cut off" not in page


def test_a_restart_halfway_is_not_known_too(desk):
    desk.post("confirm", desk.form())
    desk.set_notice("sending")
    assert "We don't know if this message arrived" in html.unescape(desk.page())
    assert "/send-again" in desk.page()
    # No WhatsApp account is connected, so the page says who can look, where and for what.
    page = check(desk)
    assert "Ask whoever has your company's Twilio login" in page
    assert re.search(r"for \+34600000001 around \d\d \w+ \d{4}, \d\d:\d\d", page)


@pytest.mark.parametrize(
    ("error", "maybe"),
    [("ReadTimeout", True), ("RemoteProtocolError", True), ("twilio_503", True),
     ("ConnectError", False), ("ConnectTimeout", False), ("twilio_63016", False),
     ("twilio_400", False)],
)  # fmt: skip
def test_which_failed_sends_may_have_gone(error, maybe):
    assert may_have_gone(SendResult(status="failed", sent_via="twilio", error=error)) is maybe


def test_send_again_opens_a_check_and_sends_nothing(cut_off):
    cut_off.senders.log.down = True
    page = check(cut_off)
    assert "We don't know if the first message arrived" in page
    assert "they'd be rejected twice" in page
    cut_off.senders.log.down = False
    page = check(cut_off)
    assert "it has no record of the message, so it never went out" in page
    assert "They'll get exactly this" in page
    assert "Yes, I checked and it didn't arrive. Send it" in page
    assert ">Cancel</a>" in page
    assert len(cut_off.text.sent) == 1
    assert cut_off.decision().notice == "sending"


def test_yes_it_did_not_arrive_sends_it_once_and_records_who(cut_off):
    form = check_form(cut_off)
    url = f"/candidates/{cut_off.id}/retry-notice"
    assert _click_together([(cut_off.client, url, form)] * 4) == [200] * 4
    assert len(cut_off.text.sent) == 2
    assert cut_off.decision().notice == "recorded"
    [event] = cut_off.events("notice_retried")
    assert (event.actor, event.detail["was"], event.detail["arrival"]) == (
        ADMIN, "sending", "not_there")  # fmt: skip
    assert "Sent again" in cut_off.page()
    assert not cut_off.waiting()


def test_without_the_check_it_opens_the_check_instead(cut_off):
    form = check_form(cut_off)
    del form["checked"]
    assert "Send it again?" in cut_off.post("retry-notice", form)
    assert len(cut_off.text.sent) == 1


@pytest.mark.parametrize(
    ("status", "says", "can_send"),
    [
        ("delivered", "it was delivered", False),
        ("read", "it was delivered", False),
        ("sent", "isn't confirmed as delivered yet", False),
        ("queued", "isn't confirmed as delivered yet", False),
        ("undelivered", "it couldn't be delivered", True),
        ("failed", "it couldn't be delivered", True),
        (None, "it has no record of the message", True),
    ],
)
def test_the_check_shows_what_twilio_says(cut_off, status, says, can_send):
    form = check_form(cut_off)
    cut_off.senders.log.status = status
    page = check(cut_off)
    assert says in page
    assert ("Send it</button>" in page) is can_send
    assert ">It arrived</button>" in page
    # Twilio is asked again on the click, so an older page can't reject them twice.
    after = cut_off.post("retry-notice", form)
    assert len(cut_off.text.sent) == (2 if can_send else 1)
    assert ("Don't send it again" in after) is not can_send


def test_no_clear_answer_says_who_can_look(cut_off):
    log = cut_off.senders.log
    log.status, log.text = "delivered", "Some other message"
    assert "we couldn't get a clear answer from it" in check(cut_off)
    log.age = timedelta(hours=2)  # from before this send, so it isn't ours
    assert "it has no record of the message" in check(cut_off)
    log.down = True
    page = check(cut_off)
    assert "Ask whoever has your company's Twilio login" in page
    # A person can still have looked by hand.
    cut_off.post("retry-notice", check_form(cut_off))
    assert len(cut_off.text.sent) == 2


def test_it_arrived_counts_as_sent_and_leaves_to_review(cut_off):
    after = cut_off.post("arrived", check_form(cut_off))
    assert cut_off.decision().notice == "sent"
    assert "Found it arrived" in after
    assert "Ana Admin" in after
    assert cut_off.events("notice_arrived")[0].actor == ADMIN
    assert len(cut_off.text.sent) == 1
    assert not cut_off.waiting()


def test_a_second_send_that_is_cut_off_needs_a_new_check(cut_off):
    form = check_form(cut_off)
    cut_off.text.dropping = True
    cut_off.post("retry-notice", form)
    assert cut_off.decision().notice == "sending"
    assert "cut off too" in cut_off.page()
    cut_off.post("retry-notice", form)  # the same page again
    assert len(cut_off.text.sent) == 2
    assert cut_off.waiting()


def test_a_cut_off_notice_is_refused_like_a_failed_one(cut_off):
    form = check_form(cut_off)
    cut_off.candidate_writes("¿Por qué?")
    assert "They wrote after you opened this page" in cut_off.post("retry-notice", form)
    with session_scope(cut_off.engine) as session:
        state = store.load_state(session, cut_off.id)
        state.progress.opted_out = True
        row = store.get_candidate(session, cut_off.id)
        store.save_state(session, row, state, cut_off.settings, cut_off.clock)
    page = check(cut_off)
    assert "They asked us to stop, so the app can't send them this message." in page
    assert "Send it</button>" not in page
    cut_off.candidate_changes(licence_held=True, licence_class="A2")
    assert "/send-again" not in cut_off.page()  # a new decision is due first
    assert "no longer applies" in cut_off.post("retry-notice", form)
    assert "no longer applies" in cut_off.post("arrived", form)
    assert len(cut_off.text.sent) == 1


def test_a_message_that_comes_in_while_twilio_is_asked_stops_the_send(cut_off):
    """It could be a STOP."""
    form = check_form(cut_off)
    ask = cut_off.senders.log.sent_to

    async def slow(to: str) -> list[LoggedMessage]:
        cut_off.candidate_writes("STOP")
        return await ask(to)

    cut_off.senders.log.sent_to = slow
    assert "They wrote after you opened this page" in cut_off.post("retry-notice", form)
    assert len(cut_off.text.sent) == 1


def test_the_check_is_only_for_a_notice_that_was_cut_off(desk):
    url = f"/candidates/{desk.id}/send-again"
    assert desk.client.get(url, follow_redirects=False).status_code == 303
    desk.post("confirm", desk.form())
    desk.set_notice("failed")
    assert desk.client.get(url, follow_redirects=False).status_code == 303
    # A clear failure didn't arrive, so nobody can say it did.
    desk.post("arrived", desk.form())
    assert desk.decision().notice == "failed"
    assert desk.client.get("/candidates/9999/send-again").status_code == 404
    stranger = portal_client(desk.app)
    assert stranger.get(url, follow_redirects=False).headers["location"].startswith("/login")


def test_marking_it_arrived_needs_a_login_and_the_csrf_token(cut_off):
    form = check_form(cut_off)
    url = f"/candidates/{cut_off.id}/arrived"
    assert portal_client(cut_off.app).post(url, data=form).status_code == 401
    del form["csrf_token"]
    assert cut_off.client.post(url, data=form).status_code == 403
    assert cut_off.decision().notice == "sending"


# A notice that failed


@pytest.fixture
def failed(engine, recruiters) -> Iterator[Desk]:  # noqa: F811
    """Confirmed, and the notice failed. The next send works."""
    desk = Desk(engine, recruiters, text=FlakySender())
    with desk.client:
        log_in(desk.client)
        desk.post("confirm", desk.form())
        assert desk.decision().notice == "failed"
        desk.text.failing = False
        yield desk


def test_try_again_shows_the_text_sends_it_and_records_who(failed):
    failed.clock.advance(timedelta(hours=1))
    page = failed.page()
    shown = re.search(r'<blockquote class="preview"[^>]*>(.*?)</blockquote>', page, re.DOTALL)
    assert shown
    assert "Goes as a normal WhatsApp message" in page
    before = failed.decision()
    after = failed.post("retry-notice", failed.form())
    assert [m.text for m in failed.text.sent] == [html.unescape(shown.group(1))]
    made = failed.decision()
    assert made.notice == "recorded"
    assert (made.decision, made.decided_by, made.decided_at, made.round) == (
        before.decision, before.decided_by, before.decided_at, 1)  # fmt: skip
    assert "Ana Admin, 13 Jan 2027, 12:00 CET. Message recorded, not sent" in after
    [event] = failed.events("notice_retried")
    assert event.actor == ADMIN
    assert "/retry-notice" not in after


def test_a_retry_after_the_window_is_a_labelled_simulated_template(failed):
    form = failed.form()
    failed.clock.advance(timedelta(hours=25))
    # The page still said a normal message, so they look again first.
    assert "The message, or how it goes out, changed" in failed.post("retry-notice", form)
    assert "Simulated template" in failed.page()
    failed.post("retry-notice", failed.form())
    assert failed.text.sent == []
    assert len(failed.templates.sent) == 1
    assert failed.decision().notice == "simulated"


def test_a_retry_that_fails_too_can_be_tried_again_but_never_by_the_same_click(failed):
    failed.text.failing = True
    form = failed.form()
    url = f"/candidates/{failed.id}/retry-notice"
    assert _click_together([(failed.client, url, form)] * 4) == [200] * 4
    assert len(failed.events("notice_retried")) == 1
    assert "11:00 CET, failed</dd>" in failed.page()
    assert failed.waiting()
    failed.text.failing = False
    failed.post("retry-notice", failed.form())
    assert failed.decision().notice == "recorded"


def test_a_double_click_on_try_again_sends_one_message(failed):
    url = f"/candidates/{failed.id}/retry-notice"
    assert _click_together([(failed.client, url, failed.form())] * 4) == [200] * 4
    assert len(failed.text.sent) == 1


def test_two_recruiters_trying_again_send_one_message(failed):
    other = TestClient(failed.app, base_url="https://testserver")
    other.portal = failed.client.portal
    log_in(other, RECRUITER, RECRUITER_PW)
    form = failed.form()
    token = token_from(other.get(f"/candidates/{failed.id}").text)
    url = f"/candidates/{failed.id}/retry-notice"
    _click_together([(failed.client, url, form), (other, url, form | {"csrf_token": token})])
    assert len(failed.text.sent) == 1
    [event] = failed.events("notice_retried")
    late, late_token = (other, token) if event.actor == ADMIN else (failed.client, None)
    page = late.post(url, data=form | ({"csrf_token": late_token} if late_token else {})).text
    assert "This message was already dealt with" in page


def test_the_database_lets_only_one_retry_through(failed):
    """Should two copies of the app ever run, the lock is not shared but the row is."""
    made = failed.decision()
    with session_scope(failed.engine) as session:
        assert sign_offs.claim_notice(session, made.id, "failed", "sending")
        assert not sign_offs.claim_notice(session, made.id, "failed", "sending")


def test_no_retry_once_they_wrote_after_the_page_was_opened(failed):
    form = failed.form()
    failed.candidate_writes("¿Por qué?")
    assert "They wrote after you opened this page" in failed.post("retry-notice", form)
    assert failed.text.sent == []
    assert failed.decision().notice == "failed"


def test_no_retry_to_someone_who_said_stop(failed):
    form = failed.form()
    failed.candidate_writes("STOP")
    with session_scope(failed.engine) as session:
        state = store.load_state(session, failed.id)
        state.progress.opted_out = True
        row = store.get_candidate(session, failed.id)
        store.save_state(session, row, state, failed.settings, failed.clock)
    before = len(failed.outbound())
    page = failed.page()
    assert "They asked us to stop, so the app can't send them this message." in page
    assert ">Try again</button>" not in page
    failed.post("retry-notice", form)
    # Even with everything else on the form up to date.
    with Session(failed.engine) as session:
        row = store.get_candidate(session, failed.id)
        seen = sign_off.seen_now(session, row)
        untold = sign_off.open_retry(session, row, failed.settings, failed.clock)
    assert untold is not None
    failed.post("retry-notice", form | {
        "seen_message": seen.message_id, "seen_answers": seen.answers,
        "shown_try": untold.token, "shown_notice": untold.notice.fingerprint})  # fmt: skip
    assert len(failed.outbound()) == before
    assert failed.decision().notice == "failed"
    assert failed.waiting()  # until a recruiter tells them another way


def test_no_retry_with_notices_switched_off(failed, recruiters):  # noqa: F811
    form = failed.form()
    off = load_settings(overrides={"text_sender": "recorded", "recruiters": recruiters,
                                   "send_rejection_notices": False})  # fmt: skip
    app = create_app(off, failed.engine, failed.clock, session_secret=SECRET,
                     senders=failed.senders)  # fmt: skip
    client = portal_client(app)
    log_in(client)
    page = client.get(f"/candidates/{failed.id}").text
    assert "switched off" in page
    assert ">Try again</button>" not in page
    client.post(f"/candidates/{failed.id}/retry-notice",
                data=form | {"csrf_token": token_from(page)})  # fmt: skip
    assert failed.text.sent == []
    assert failed.decision().notice == "failed"


def test_no_retry_once_a_newer_decision_replaced_it(failed):
    form = failed.form()
    failed.candidate_changes(licence_held=True, licence_class="A2")
    # Their answers come first: no retry while a new decision is due.
    assert "/retry-notice" not in failed.page()
    row = failed.client.get("/review").text
    assert "Not told" in row
    assert "Changed their answers" in row
    assert "no longer applies" in failed.post("retry-notice", form)
    failed.post("overturn", failed.form(new_status="qualified", note=NOTE))
    assert not failed.waiting()
    assert "no longer applies" in failed.post("retry-notice", form)
    assert "no longer applies" in failed.post("contacted", form)
    assert failed.text.sent == []


def test_keeping_the_decision_still_leaves_them_untold(failed):
    """Keeping it isn't a new decision, so the notice is still owed, without the old reason."""
    failed.candidate_changes(licence_held=True, licence_class="A2")
    failed.post("keep", failed.form(note="Not valid until March"))
    assert failed.waiting()
    assert "The reason isn't in this message" in html.unescape(failed.page())
    failed.post("retry-notice", failed.form())
    assert "carnet de moto" not in failed.text.sent[-1].text
    assert [d.notice for d in failed.history()] == ["recorded", "none"]
    assert not failed.waiting()


def test_a_failed_notice_stays_in_to_review_until_it_is_sent(failed):
    row = failed.client.get("/review").text
    assert "Not told" in row
    assert "Marco Villegas Cruz" in row
    assert 'count-badge">1<' in row
    failed.post("retry-notice", failed.form())
    assert "Nothing to review" in failed.client.get("/review").text


def test_or_until_a_recruiter_says_they_told_them(failed):
    before = len(failed.outbound())
    after = failed.post("contacted", failed.form())
    assert "Told by a recruiter" in after
    assert "Ana Admin, 13 Jan 2027, 11:00 CET" in after
    assert len(failed.outbound()) == before
    assert failed.text.sent == []
    [event] = failed.events("notice_contacted")
    assert event.actor == ADMIN
    assert not failed.waiting()


def test_nothing_retries_a_failed_notice_on_its_own(failed):
    for _ in range(40):
        failed.clock.advance(timedelta(hours=6))
        asyncio.run(
            run_tick(failed.engine, failed.settings, failed.clock, failed.senders, FakeGateway())
        )
    assert failed.decision().notice == "failed"
    assert failed.events("notice_retried") == []


@pytest.mark.parametrize("action", ["retry-notice", "contacted"])
def test_settling_a_failed_notice_needs_a_login_and_the_csrf_token(failed, action):
    form = failed.form()
    url = f"/candidates/{failed.id}/{action}"
    assert portal_client(failed.app).post(url, data=form).status_code == 401
    del form["csrf_token"]
    assert failed.client.post(url, data=form).status_code == 403
    assert failed.client.post("/candidates/9999/contacted", data=failed.form()).status_code == 404
    assert failed.decision().notice == "failed"


def test_an_ok_to_the_notice_is_not_consent_to_keep_their_details(desk):
    """Our last message before the notice asked whether to keep their details."""
    desk.post("confirm", desk.form())
    assert desk.state().last_step == "done"
    assert desk.state().fields.keep_me == "no"


# Once only


def _click_together(clicks: list[tuple[TestClient, str, dict[str, Any]]]) -> list[int]:
    with ThreadPoolExecutor(len(clicks)) as pool:
        posts = [pool.submit(client.post, url, data=form) for client, url, form in clicks]
        return [p.result().status_code for p in posts]


def test_a_double_click_makes_one_decision_and_one_message(desk):
    form = desk.form()
    url = f"/candidates/{desk.id}/confirm"
    assert _click_together([(desk.client, url, form)] * 4) == [200] * 4
    assert len(desk.text.sent) == len(desk.outbound()) == 1
    assert len(desk.events("draft_confirmed")) == 1
    # Their own second click isn't an error.
    assert "already decided" not in desk.post("confirm", form)


def test_two_recruiters_at_once_make_one_decision(desk):
    other = TestClient(desk.app, base_url="https://testserver")
    other.portal = desk.client.portal  # one event loop, as in the running app
    log_in(other, RECRUITER, RECRUITER_PW)
    page = other.get(f"/candidates/{desk.id}").text
    theirs = desk.form(new_status="qualified", note=NOTE) | {"csrf_token": token_from(page)}
    codes = _click_together([
        (desk.client, f"/candidates/{desk.id}/confirm", desk.form()),
        (other, f"/candidates/{desk.id}/overturn", theirs),
    ])  # fmt: skip
    assert codes == [200, 200]
    made = desk.decision()
    assert len(desk.events("draft_confirmed")) + len(desk.events("draft_overturned")) == 1
    confirmed = made.decision == "confirmed"
    assert made.decided_by == (ADMIN if confirmed else RECRUITER)
    assert len(desk.text.sent) == (1 if confirmed else 0)
    assert desk.state().status == (Status.NOT_ELIGIBLE if confirmed else Status.QUALIFIED)


def test_the_second_recruiter_is_told_who_decided(desk):
    form = desk.form()
    other = portal_client(desk.app)
    log_in(other, RECRUITER, RECRUITER_PW)
    token = token_from(other.get(f"/candidates/{desk.id}").text)
    desk.post("overturn", {**form, "new_status": "not_now", "note": NOTE})
    page = other.post(f"/candidates/{desk.id}/confirm", data=form | {"csrf_token": token}).text
    assert "This one was already decided" in page
    assert "Ana Admin" in page
    assert desk.outbound() == []


def test_the_database_refuses_a_second_decision_in_a_round(desk):
    """Should two copies of the app ever run, the lock is not shared but the row is."""
    desk.post("confirm", desk.form())
    with session_scope(desk.engine) as session:
        again = SignOff(candidate_id=desk.id, round=1, decision="overturned", decided_by=RECRUITER,
                        decided_at=T0, old_status="not_eligible", new_status="qualified",
                        answers={}, notice="none")  # fmt: skip
        assert sign_offs.add(session, again) is False
    assert desk.decision().decision == "confirmed"


# The candidate writes in between


@pytest.mark.parametrize("action", ["confirm", "overturn"])
def test_a_message_after_the_page_was_opened_has_to_be_read_first(desk, action):
    form = desk.form(new_status="qualified", note=NOTE)
    desk.candidate_writes("Al final sí que tengo carnet")
    page = desk.post(action, form)
    assert "They wrote after you opened this page" in page
    assert "Al final sí que tengo carnet" in page
    assert not desk.decided()
    assert desk.outbound() == []


def test_a_message_the_agent_could_not_read_yet_holds_the_decision(desk):
    """It's waiting for a retry, and could be a STOP."""
    with session_scope(desk.engine) as session:
        due.add_stall_retry(session, desk.id, message_id=1, attempt=1, stalled_at=T0, due_at=T0)
    assert "hasn't been able to read their last message" in desk.post("confirm", desk.form())
    assert not desk.decided()


async def test_a_decision_waits_for_the_turn_that_is_running(engine, recruiters):  # noqa: F811
    """The turn saves the state it read at its start, so it would undo an overturn. And it may
    change the answers the page showed, so the recruiter looks again."""
    desk = Desk(engine, recruiters)
    started = asyncio.Event()

    class SlowGateway(FakeGateway):
        async def extract(self, request, budget_seconds):
            started.set()
            await asyncio.sleep(0.05)
            return await super().extract(request, budget_seconds)

    turn = asyncio.create_task(
        handle_inbound(engine, phone=PHONE, inbound=Inbound(text="No"), twilio_sid=None,
                       gateway=SlowGateway(), senders=desk.senders, settings=desk.settings,
                       clock=desk.clock)
    )  # fmt: skip
    await started.wait()

    async def overturn() -> sign_off.Result:
        with session_scope(engine) as session:
            seen = sign_off.seen_now(session, store.get_candidate(session, desk.id))
        return await sign_off.overturn(
            engine, desk.id, recruiter=ADMIN, seen=seen, new_status=Status.QUALIFIED,
            note=NOTE, settings=desk.settings, clock=desk.clock,
        )  # fmt: skip

    assert await overturn() == "answers_updated"
    assert turn.done()
    assert await overturn() == "done"
    assert desk.state().status is Status.QUALIFIED


def test_a_message_after_the_decision_is_pointed_out(desk):
    desk.post("confirm", desk.form())
    assert "They've written since" not in desk.page()
    desk.clock.advance(timedelta(minutes=5))
    desk.candidate_writes("¿Por qué?")
    assert "They've written since" in desk.page()


# Overturn


@pytest.mark.parametrize(
    ("status", "label", "reason"),
    [("qualified", "Qualified", None), ("not_now", "Not now", "no_licence")],
)
def test_overturn_moves_them_and_sends_nothing(desk, status, label, reason):
    after = desk.post("overturn", desk.form(new_status=status, note=f"  {NOTE} "))
    made = desk.decision()
    assert (made.decision, made.new_status, made.note) == ("overturned", status, NOTE)
    assert (made.reason, made.notice) == ("no_licence", "none")
    with Session(desk.engine) as session:
        row = store.get_candidate(session, desk.id)
        summary = store.get_summary(session, desk.id)
    assert (row.status, row.reason) == (status, reason)
    assert summary is not None
    assert f"Status: {label.lower()}" in summary.text
    assert desk.outbound() == []
    assert NOTE in after
    assert f"<dd>{label}</dd>" in after
    [change] = [e for e in desk.events("status_changed") if e.detail["to"] == status]
    assert change.actor == ADMIN
    assert NOTE not in str([e.detail for e in desk.events("draft_overturned")])


@pytest.mark.parametrize(
    ("status", "note"),
    [("qualified", "  "), ("verified", NOTE), ("not_eligible", NOTE), ("", NOTE),
     ("qualified", "x" * (SIGN_OFF_NOTE_MAX_LENGTH + 1))],
)  # fmt: skip
def test_overturn_needs_a_status_it_can_go_to_and_a_reason(desk, status, note):
    page = desk.post("overturn", desk.form(new_status=status, note=note))
    assert "Fill in the reason" in page
    assert not desk.decided()
    assert desk.state().status is Status.NOT_ELIGIBLE


# Who can be decided on


@pytest.mark.parametrize("status", [s for s in Status if s is not Status.NOT_ELIGIBLE])
def test_only_a_draft_can_be_signed_off(desk, status):
    form = desk.form(new_status="qualified", note=NOTE)
    with session_scope(desk.engine) as session:
        row = store.get_candidate(session, desk.id)
        state = store.load_state(session, desk.id)
        state.status = status
        store.save_state(session, row, state, desk.settings, desk.clock)
    assert "Confirm and send" not in desk.page()
    for action in ("confirm", "overturn"):
        assert "isn't waiting for a review" in desk.post(action, form)
    assert not desk.decided()
    assert desk.outbound() == []


def test_an_unknown_candidate_is_404(desk):
    form = desk.form(new_status="qualified", note=NOTE)
    for action in ("confirm", "overturn"):
        assert desk.client.post(f"/candidates/9999/{action}", data=form).status_code == 404


def test_a_made_up_problem_in_the_link_shows_nothing(desk):
    page = desk.client.get(f"/candidates/{desk.id}?problem=<b>hello</b>").text
    assert "hello" not in page


# The To review list


def test_to_review_lists_the_longest_wait_first_and_marks_the_overdue(desk):
    desk.clock.advance(timedelta(hours=23))
    desk.draft("whatsapp:+34600000002", name="Nadia Prueba Sol")
    desk.clock.advance(timedelta(hours=2))
    html = desk.client.get("/review").text
    page = table_in(html)
    first, second = page.index("Marco Villegas Cruz"), page.index("Nadia Prueba Sol")
    assert first < second
    assert "1 day 1 h" in page[first:second]
    assert "Overdue" in page[first:second]
    assert "2 h" in page[second:]
    assert "Overdue" not in page[second:]
    assert 'count-badge">2<' in page
    assert 'count-badge">2<' in desk.client.get("/").text
    # The phone cards: the same people in the same order, and overdue shows without opening one.
    (marco, marco_more), (nadia, nadia_more) = cards_in(html)
    assert "Marco Villegas Cruz" in marco
    assert "Not eligible</span>" in marco
    assert "Overdue" in marco
    assert "1 day 1 h" in marco_more["Waiting"]
    assert "Nadia Prueba Sol" in nadia
    assert "Overdue" not in nadia
    assert nadia_more["Waiting"] == "2 h"
    assert nadia_more["Reason"] == "No licence"


def test_a_draft_s_card_on_the_main_list_says_to_review(desk):
    ((face, _),) = cards_in(desk.client.get("/").text)
    assert "To review</span>" in face


def test_a_later_message_does_not_restart_the_wait(desk):
    desk.clock.advance(timedelta(hours=25))
    desk.candidate_writes()
    with session_scope(desk.engine) as session:
        row = store.get_candidate(session, desk.id)
        store.save_state(session, row, desk.state(), desk.settings, desk.clock)
    assert "Overdue" in desk.client.get("/review").text


def test_contradicting_a_document_does_not_restart_an_undecided_draft_s_wait(desk):
    desk.holds("insurance")
    desk.clock.advance(timedelta(hours=25))
    desk.candidate_changes("Ya no tengo seguro", insured_for_rider="no")
    assert "Overdue" in desk.client.get("/review").text


def test_a_decided_draft_leaves_the_list(desk):
    assert ">To review</span>" in desk.client.get("/").text
    desk.post("confirm", desk.form())
    assert "Nothing to review" in desk.client.get("/review").text
    front = desk.client.get("/").text
    assert 'count-badge">0<' in front
    assert ">To review</span>" not in front


def test_after_a_decision_the_page_links_to_the_next_draft(desk):
    other = desk.draft("whatsapp:+34600000002", name="Nadia Prueba Sol")
    page = desk.post("confirm", desk.form())
    assert f'<a href="/candidates/{other}">Next to review: Nadia Prueba Sol' in page


# Deciding again


@pytest.fixture
def changed(desk) -> Desk:
    """Confirmed for having no licence, then they say they have one."""
    desk.post("confirm", desk.form())
    desk.text.sent.clear()
    desk.candidate_changes(licence_held=True, licence_class="A2")
    return desk


def test_a_changed_answer_brings_them_back_with_the_old_and_new_value(changed):
    assert changed.state().status is Status.NOT_ELIGIBLE  # the recruiter's, until they say
    changed.clock.advance(timedelta(hours=3))
    row = changed.client.get("/review").text
    assert "Changed their answers" in row
    assert "Licence: none, now A2" in row
    assert "<td>3 h</td>" in row  # since the change, not since the draft
    page = changed.page()
    assert "Licence: none, now A2" in page
    assert "Earlier decisions" in page
    assert "Not eligible, confirmed" in page
    # Nothing in their answers fails now, so there are no grounds for a new rejection.
    assert "Confirm and send" not in page


def test_keeping_the_decision_sends_nothing_and_clears_the_flag(changed):
    sent = len(changed.outbound())
    after = changed.post("keep", changed.form(note="The licence isn't valid yet"))
    made = changed.decision()
    assert (made.round, made.decision, made.new_status) == (2, "kept", "not_eligible")
    assert (made.note, made.notice) == ("The licence isn't valid yet", "none")
    assert "Decision kept: not eligible" in after
    assert "The licence isn't valid yet" in after
    assert "Not eligible, confirmed" in after  # the first one, still in the history
    assert len(changed.outbound()) == sent
    assert "answers_changed_after_outcome" not in changed.state().flags
    assert not changed.waiting()
    assert "isn't valid" not in str([e.detail for e in changed.events("decision_kept")])


def test_moving_them_after_a_change_sends_nothing(changed):
    sent = len(changed.outbound())
    after = changed.post("overturn", changed.form(new_status="qualified", note=NOTE))
    assert [d.decision for d in changed.history()] == ["confirmed", "overturned"]
    assert "Decision changed" in after
    assert changed.state().status is Status.QUALIFIED
    assert changed.state().reasons == []
    assert len(changed.outbound()) == sent
    assert not changed.waiting()


def test_a_new_not_eligible_gives_the_new_reason_and_sends_the_notice(desk):
    desk.post("overturn", desk.form(new_status="qualified", note=NOTE))
    desk.candidate_changes(licence_class="A2", insured_for_rider="no")
    desk.candidate_changes(insured_for_rider="no")  # asked again, still no
    page = desk.page()
    assert "Insurance covers deliveries: yes, now no" in page
    assert "Qualified</label>" not in page  # that's what they are
    before = len(desk.outbound())
    desk.post("confirm", desk.form())
    assert [d.new_status for d in desk.history()] == ["qualified", "not_eligible"]
    assert desk.decision().reason == "not_insured"
    assert desk.state().reasons == [Reason.NOT_INSURED]
    [notice] = desk.outbound()[before:]
    assert "un seguro que cubra los repartos" in notice.body
    assert not desk.waiting()


def test_each_round_has_one_decision_under_a_double_click(changed):
    form = changed.form(note="Not valid yet")
    assert (
        _click_together([(changed.client, f"/candidates/{changed.id}/keep", form)] * 4) == [200] * 4
    )
    assert [d.round for d in changed.history()] == [1, 2]
    # And the first page, still open somewhere, can't decide the next round.
    changed.candidate_changes(licence_held=False)
    changed.candidate_changes(insured_for_rider="no")
    changed.candidate_changes(insured_for_rider="no")
    assert changed.waiting()
    assert "They wrote after you opened this page" in changed.post("keep", form)
    assert len(changed.history()) == 2


def test_two_recruiters_in_the_same_round_make_one_decision(changed):
    other = TestClient(changed.app, base_url="https://testserver")
    other.portal = changed.client.portal
    log_in(other, RECRUITER, RECRUITER_PW)
    token = token_from(other.get(f"/candidates/{changed.id}").text)
    theirs = changed.form(new_status="qualified", note=NOTE) | {"csrf_token": token}
    _click_together([
        (changed.client, f"/candidates/{changed.id}/keep", changed.form(note="Not valid yet")),
        (other, f"/candidates/{changed.id}/overturn", theirs),
    ])  # fmt: skip
    assert len(changed.history()) == 2


@pytest.mark.parametrize("promised", [False, True])
def test_putting_the_answer_back_takes_them_off_the_list_unless_we_promised_a_look(desk, promised):
    desk.post("confirm", desk.form())
    if not promised:
        desk.set_notice("off")  # so they never heard "message us and we'll look again"
    desk.candidate_changes(licence_held=True, licence_class="A2")
    assert desk.waiting()
    desk.candidate_changes("Perdona, no tengo carnet", licence_held=False)
    assert desk.waiting() is promised


def test_a_first_draft_has_no_decision_to_keep(desk):
    assert "isn't waiting" in desk.post("keep", desk.form(note=NOTE))
    assert not desk.decided()


def test_keep_needs_a_reason_a_login_and_the_csrf_token(changed):
    form = changed.form(note=" ")
    assert "Fill in the reason" in changed.post("keep", form)
    url = f"/candidates/{changed.id}/keep"
    assert portal_client(changed.app).post(url, data=form | {"note": NOTE}).status_code == 401
    del form["csrf_token"]
    assert changed.client.post(url, data=form | {"note": NOTE}).status_code == 403
    assert len(changed.history()) == 1


def test_has_decided_is_what_the_agent_asks(desk):
    with Session(desk.engine) as session:
        assert sign_offs.has_decided(session, desk.id) is False
    desk.post("overturn", desk.form(new_status="not_now", note=NOTE))
    with Session(desk.engine) as session:
        assert sign_offs.has_decided(session, desk.id) is True


# Only a recruiter's click sends the notice


def test_no_other_code_can_send_a_rejection_notice():
    """The wording is only read by ``sign_off``, and only the portal's Confirm and Try again
    buttons call what sends it."""
    src = REPO_ROOT / "src" / "screening"
    calls: dict[str, set[str]] = {"rejection_notice": set(), "portal": set()}
    senders: list[str] = []
    for path in src.rglob("*.py"):
        where = path.relative_to(src).as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("sign_off"):
                # Imported by name, a call to it wouldn't show up below.
                assert not {n.name for n in node.names} & {"confirm", "retry_notice", "_send", "*"}
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func)
            if name.endswith("rejection_notice"):
                calls["rejection_notice"].add(where)
            if name.endswith(("sign_off.confirm", "retry_notice")):
                calls["portal"].add(where)
    assert calls == {"rejection_notice": {"sign_off.py"}, "portal": {"web/review.py"}}
    for function in ast.parse((src / "sign_off.py").read_text(encoding="utf-8")).body:
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "_send":
                assert isinstance(function, ast.AsyncFunctionDef)
                senders.append(function.name)
    assert sorted(senders) == ["confirm", "retry_notice"]


def test_a_draft_left_alone_is_never_told(desk):
    """Ten days of ticks, and a message from them, send no notice."""
    desk.candidate_changes("¿Hay noticias?")
    for _ in range(40):
        desk.clock.advance(timedelta(hours=6))
        asyncio.run(run_tick(desk.engine, desk.settings, desk.clock, desk.senders, FakeGateway()))
    assert not desk.decided()
    assert desk.waiting()
    texts = [m.body for m in desk.outbound()]
    assert not [t for t in texts if desk.settings.rejection_contact_email in t]


@pytest.mark.parametrize("missing", ["seen_message", "seen_answers", "shown_notice"])
def test_a_confirm_that_never_saw_the_page_is_refused(desk, missing):
    form = desk.form()
    del form[missing]
    url = f"/candidates/{desk.id}/confirm"
    assert desk.client.post(url, data=form).status_code == 422
    assert desk.client.get(url).status_code == 405
    changed_text = desk.form() | {"shown_notice": "message-0000000000000000"}
    assert "Check it below" in desk.post("confirm", changed_text)
    assert not desk.decided()
    assert desk.text.sent == []


# Wording


@pytest.mark.parametrize(
    ("language", "country", "vehicle", "says"),
    [
        ("es", "ES", "motorbike", "un carnet de moto (A1, A2, A o B con 3 años)"),
        ("es", "ES", "moped", "un carnet de ciclomotor (AM, A1, A2, A o B)"),
        ("es", "ES", "car", "un carnet de coche (B)"),
        ("es", "MX", "motorbike", "una licencia para moto (A1 o A2)"),
        ("es", "MX", "moped", "una licencia para motoneta (A1 o A2)"),
        ("en", "ES", "motorbike", "a motorbike licence (A1, A2, A or B held for 3 years)"),
        ("en", "MX", "car", "a car licence (A or A2)"),
    ],
)
def test_a_licence_notice_names_the_classes_for_their_vehicle_and_country(
    settings, language, country, vehicle, says
):
    state = CandidateState(phone=PHONE, country=country, language=language)
    state.fields.own_vehicle, state.fields.vehicle_type = True, vehicle
    assert says in rejection_notice(state, settings, "licence")


def test_a_reason_they_can_fix_is_in_the_notice(desk):
    page = desk.page()
    assert "necesitas un carnet de moto (A1, A2, A o B con 3 años)" in page
    assert "The reason isn't in this message" not in html.unescape(page)


@pytest.mark.parametrize(
    "reasons",
    [[Reason.UNDER_AGE], [Reason.NO_RIGHT_TO_WORK], [Reason.INCOMPLETE_ANSWERS],
     [Reason.NO_LICENCE, Reason.NOT_INSURED],
     [Reason.NOT_INSURED]],  # no longer true: they do have insurance
)  # fmt: skip
def test_any_other_reason_stays_out_and_the_recruiter_is_told(desk, reasons):
    with session_scope(desk.engine) as session:
        row = store.get_candidate(session, desk.id)
        state = store.load_state(session, desk.id)
        f = state.fields
        if reasons == [Reason.UNDER_AGE]:
            f.licence_held, f.licence_class, f.age_18_plus = True, "A", False
        if reasons == [Reason.NO_RIGHT_TO_WORK]:
            f.licence_held, f.licence_class, f.right_to_work = True, "A", "no"
        if reasons == [Reason.INCOMPLETE_ANSWERS]:
            f.licence_held, f.licence_class, f.start_date = True, "A", None
        if len(reasons) == 2:
            f.insured_for_rider, state.progress.insurance_reasked = "no", True
        state.reason, state.reasons = reasons[0], reasons
        store.save_state(session, row, state, desk.settings, desk.clock)
    assert "The reason isn't in this message" in html.unescape(desk.page())
    desk.post("confirm", desk.form())
    [sent] = desk.text.sent
    assert sent.text == rejection_notice(desk.state(), desk.settings)


@pytest.mark.parametrize("fix", [None, "licence", "vehicle", "insurance"])
@pytest.mark.parametrize("vehicle", ["moped", "motorbike"])  # the two longest
@pytest.mark.parametrize("name", [None, "Maximiliano Villegas Cruz"])
@pytest.mark.parametrize(
    ("language", "country", "says"),
    [("es", "ES", "or ahora"), ("es", "MX", "or ahora"), ("en", "ES", "at this time"),
     ("en", "MX", "at this time")],
)  # fmt: skip
def test_the_notice_is_short_in_their_language_and_names_a_person_to_write_to(
    settings, language: Language, country: Country, says, name, vehicle: VehicleType, fix
):
    state = CandidateState(phone=PHONE, country=country, language=language)
    state.fields.full_name = name
    state.fields.own_vehicle, state.fields.vehicle_type = True, vehicle
    text = rejection_notice(state, settings, fix)
    assert says in text
    assert settings.rejection_contact_email in text
    assert ("a second look" if language == "en" else "una segunda revisión") in text
    assert len(text) <= settings.reply_max_chars
    assert "{" not in text
    assert "?" not in text
    assert ("Maximiliano" in text) == (name is not None)


@pytest.mark.parametrize("fix", [None, "licence", "vehicle", "insurance"])
@pytest.mark.parametrize("vehicle", ["moped", "motorbike"])
@pytest.mark.parametrize(("language", "country"), [("es", "ES"), ("es", "MX"), ("en", "ES")])
def test_a_long_name_never_takes_a_notice_over_the_limit(
    settings, language: Language, country: Country, vehicle: VehicleType, fix
):
    state = CandidateState(phone=PHONE, country=country, language=language)
    state.fields.own_vehicle, state.fields.vehicle_type = True, vehicle
    nameless = rejection_notice(state, settings, fix)
    # The first name only, whichever name we have.
    state.memory.preferred_name = "Maximiliano " + "Fernando " * 5 + "Jo"
    text = rejection_notice(state, settings, fix)
    assert "Maximiliano" in text
    assert "Fernando" not in text
    assert len(text) <= settings.reply_max_chars
    # One long word: with the licence reason it doesn't fit, so the notice goes without a name.
    state.memory.preferred_name = "M" * 60
    text = rejection_notice(state, settings, fix)
    assert len(text) <= settings.reply_max_chars
    if fix == "licence":
        assert text == nameless


def test_every_notice_outcome_has_words():
    shown_by_the_template = {"failed", "sending", "blocked"}
    sent = {"sending" if status == "unknown" else status for status in get_args(SendStatus)}
    not_sent = {"off", "opted_out", "blocked", "none", "contacted"}
    assert (sent | not_sent) - shown_by_the_template == set(NOTICE_LABELS)


@pytest.mark.parametrize(
    ("hours", "label"),
    [(0.5, "under 1 h"), (3.9, "3 h"), (24, "1 day"), (49, "2 days 1 h"), (-1, "under 1 h")],
)
def test_waiting_reads_as_words(hours, label):
    assert waiting_label(timedelta(hours=hours)) == label
