"""A recruiter signs off a not eligible draft: confirm or overturn, once, whatever is clicked
(docs/decisions/human-sign-off-on-outcomes.md)."""

from __future__ import annotations

import asyncio
import html
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlmodel import Session, select
from starlette.testclient import TestClient

from fakes import FakeGateway
from screening import sign_off
from screening.agent.machine import Inbound
from screening.agent.state import CandidateState
from screening.agent.wording import rejection_notice
from screening.clock import FixedClock
from screening.conversation import handle_inbound
from screening.db import session_scope
from screening.models import SIGN_OFF_NOTE_MAX_LENGTH, Event, Message, SignOff
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
)
from screening.settings import Settings, load_settings
from screening.store import candidates as store
from screening.store import due, sign_offs
from screening.vocab import Country, Language, Reason, Status
from screening.web.app import create_app
from screening.web.labels import NOTICE_LABELS, waiting_label
from test_web import (  # noqa: F401
    ADMIN,
    RECRUITER,
    RECRUITER_PW,
    SECRET,
    log_in,
    portal_client,
    recruiters,
    token_from,
)

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
PHONE = "whatsapp:+34600000001"
NOTE = "Has a licence, checked by phone"


class FailingSender:
    name = "twilio"

    async def send(self, message: Outbound) -> SendResult:
        return SendResult(status="failed", sent_via=self.name, error="twilio_63016")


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
        self.text = text or SlowSender()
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
            made.fields.full_name = name
            made.fields.keep_me = "no"
            made.progress.outcome_told = True
            made.progress.keep_me_pending = True
            made.progress.opted_out = state.get("opted_out", False)
            made.last_step = "keep_me"
            store.save_state(session, row, made, self.settings, self.clock)
            assert row.id is not None
            return row.id

    def candidate_writes(self, text: str = "¿Hola?") -> None:
        with session_scope(self.engine) as session:
            row = store.get_candidate(session, self.id)
            store.record_inbound(session, row, text, self.clock, twilio_sid=None)

    def page(self) -> str:
        return self.client.get(f"/candidates/{self.id}").text

    def form(self, **values: Any) -> dict[str, Any]:
        """The form as the page shows it now."""
        page = self.page()
        seen = re.search(r'name="seen_message" value="(\d+)"', page)
        route = re.search(r'name="route" value="(\w+)"', page)
        assert seen
        assert route
        return {"csrf_token": token_from(page), "seen_message": seen.group(1),
                "route": route.group(1), **values}  # fmt: skip

    def post(self, action: str, form: dict[str, Any]) -> str:
        """Click, follow the redirect, and return the page that comes back."""
        response = self.client.post(f"/candidates/{self.id}/{action}", data=form)
        assert response.status_code == 200
        return html.unescape(response.text)

    def decided(self) -> bool:
        with Session(self.engine) as session:
            return sign_offs.get(session, self.id) is not None

    def decision(self) -> SignOff:
        with Session(self.engine) as session:
            made = sign_offs.get(session, self.id)
        assert made is not None
        return made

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
    assert (made.draft_reason, made.new_status, made.notice) == (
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
    assert (sent.template, sent.category) == ("rejection_notice", "utility")
    [message] = desk.outbound()
    assert (message.status, message.template, message.cost_usd) == (
        "simulated", "rejection_notice", 0.02)  # fmt: skip
    assert "Simulated: Rejection notice" in after


def test_a_window_that_closes_while_the_page_is_open_shows_the_new_route_first(desk):
    form = desk.form()
    desk.clock.advance(timedelta(hours=25))
    page = desk.post("confirm", form)
    assert "How the message goes out changed" in page
    assert not desk.decided()
    assert desk.text.sent == desk.templates.sent == []
    desk.post("confirm", desk.form())
    assert len(desk.templates.sent) == 1


def test_nothing_goes_to_someone_who_said_stop(desk):
    desk.id = desk.draft("whatsapp:+34600000002", opted_out=True)
    page = desk.page()
    assert "They said STOP, so nothing will be sent." in page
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


def test_a_send_cut_off_by_a_restart_says_it_is_not_known(desk):
    desk.post("confirm", desk.form())
    with session_scope(desk.engine) as session:
        sign_offs.set_notice(session, desk.id, "sending")
    assert "The send was cut off" in desk.page()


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
    assert "decided this one first" not in desk.post("confirm", form)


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
    assert "Someone else decided this one first" in page
    assert "Ana Admin" in page
    assert desk.outbound() == []


def test_the_database_refuses_a_second_decision(desk):
    """Should two copies of the app ever run, the lock is not shared but the row is."""
    desk.post("confirm", desk.form())
    with session_scope(desk.engine) as session:
        again = SignOff(candidate_id=desk.id, decision="overturned", decided_by=RECRUITER,
                        decided_at=T0, new_status="qualified", notice="none")  # fmt: skip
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
    """The turn saves the state it read at its start, so it would undo an overturn."""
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
    with session_scope(engine) as session:
        seen = sign_offs.last_inbound_id(session, desk.id)
    result = await sign_off.overturn(
        engine, desk.id, recruiter=ADMIN, seen_message=seen, new_status=Status.QUALIFIED,
        note=NOTE, settings=desk.settings, clock=desk.clock,
    )  # fmt: skip
    assert turn.done()
    assert result == "done"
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
    assert (made.draft_reason, made.notice) == ("no_licence", "none")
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
    assert "Pick a status and give a reason" in page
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
    page = desk.client.get("/review").text
    first, second = page.index("Marco Villegas Cruz"), page.index("Nadia Prueba Sol")
    assert first < second
    assert "1 day 1 h" in page[first:second]
    assert "Overdue" in page[first:second]
    assert "2 h" in page[second:]
    assert "Overdue" not in page[second:]
    assert 'count-badge">2<' in page
    assert 'count-badge">2<' in desk.client.get("/").text


def test_a_later_message_does_not_restart_the_wait(desk):
    desk.clock.advance(timedelta(hours=25))
    desk.candidate_writes()
    with session_scope(desk.engine) as session:
        row = store.get_candidate(session, desk.id)
        store.save_state(session, row, desk.state(), desk.settings, desk.clock)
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


# Wording


@pytest.mark.parametrize("name", [None, "Marco Villegas Cruz"])
@pytest.mark.parametrize(
    ("language", "country", "says"),
    [("es", "ES", "ha revisado"), ("es", "MX", "revisó"), ("en", "ES", "at this time"),
     ("en", "MX", "at this time")],
)  # fmt: skip
def test_the_notice_is_short_in_their_language_and_names_a_person_to_write_to(
    settings, language: Language, country: Country, says, name
):
    state = CandidateState(phone=PHONE, country=country, language=language)
    state.fields.full_name = name
    text = rejection_notice(state, settings)
    assert says in text
    assert settings.rejection_contact_email in text
    assert len(text) <= settings.reply_max_chars
    assert "{" not in text
    assert "?" not in text
    assert ("Marco" in text) == (name is not None)


def test_every_notice_outcome_has_words():
    shown_by_the_template = {"failed", "sending"}
    outcomes = {
        "sent",
        "simulated",
        "recorded",
        "sample",
        "failed",
        "sending",
        "off",
        "opted_out",
        "none",
    }
    assert outcomes - shown_by_the_template == set(NOTICE_LABELS)


@pytest.mark.parametrize(
    ("hours", "label"),
    [(0.5, "under 1 h"), (3.9, "3 h"), (24, "1 day"), (49, "2 days 1 h"), (-1, "under 1 h")],
)
def test_waiting_reads_as_words(hours, label):
    assert waiting_label(timedelta(hours=hours)) == label
