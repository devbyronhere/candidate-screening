"""The demo web chat: the page, and that a web chat and a WhatsApp candidate can never get each
other's messages."""

from __future__ import annotations

import ast
import asyncio
import itertools
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from sqlmodel import Session, select
from starlette.testclient import TestClient

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.machine import Inbound
from screening.clock import FixedClock
from screening.conversation import InboundResult, handle_inbound
from screening.db import session_scope
from screening.inbound import InboundProcessor, parse_webhook
from screening.models import Candidate, Document, Message
from screening.scheduler import make_senders, run_tick
from screening.sending import (
    Outbound,
    RecordingSender,
    Senders,
    SendResult,
    SimulatedTemplateSender,
    WebChatSender,
)
from screening.settings import REPO_ROOT, Settings
from screening.store import candidates as store
from screening.vocab import Status
from screening.web.app import create_app
from screening.web.app import main as app_main
from screening.web.webhook import Webhook
from test_samples import press_confirm
from test_scheduler import World
from test_turn import _at_the_read_back
from test_twilio import FakeTwilio
from test_uploads import photo
from test_uploads import send as upload
from test_web import ADMIN, ADMIN_PW, SECRET, log_in, portal_client, token_from

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
BASE = "https://testserver"
PHONE = "whatsapp:+34600000013"
NAME = "Lucía Ferrer Gil"


# --- The page -----------------------------------------------------------------------------------


@pytest.fixture
def chat_settings(tmp_path) -> Settings:
    return make_settings(
        public_base_url=BASE,
        uploads_dir=str(tmp_path / "uploads"),
        web_chats_per_day=3,
        recruiters=[{"username": ADMIN, "name": "Ana", "admin": True,
                     "password_hash": PasswordHasher().hash(ADMIN_PW)}],
    )  # fmt: skip


class Site:
    """The app with the web chat on, a fake model, and the browser of someone logged in."""

    def __init__(self, engine, settings: Settings) -> None:
        self.engine = engine
        self.settings = settings
        self.clock = FixedClock(T0)
        self.gateway = FakeGateway()
        self.whatsapp = RecordingSender()
        self.senders = Senders(self.whatsapp, SimulatedTemplateSender(settings))
        self.processor = InboundProcessor(engine, settings, self.clock, self.gateway, self.senders)
        self.app: FastAPI = create_app(settings, engine, self.clock, session_secret=SECRET,
                                       web_chat=self.processor, senders=self.senders)  # fmt: skip
        self.browser: TestClient = portal_client(self.app)
        self.token = ""
        self._keys = itertools.count(1)

    def start(self, country: str = "ES") -> str:
        """Start a candidate and return the address of their chat."""
        response = self.browser.post("/chat", data={"country": country, "csrf_token": self.token},
                                     follow_redirects=False)  # fmt: skip
        assert response.status_code == 303, response.text
        return response.headers["location"]

    def post(self, chat: str, key: str | None = None, **fields: str) -> Any:
        data = {"message_key": key or f"{next(self._keys):032x}", **fields}
        response = self.browser.post(f"{chat}/messages", data=data,
                                     headers={"X-CSRF-Token": self.token})  # fmt: skip
        assert self.browser.portal is not None
        self.browser.portal.call(self.processor.drain)
        return response

    def say(self, chat: str, text: str = "", button: str = "", **extracted: Any) -> str:
        """One message or tap, answered. Returns the page as the next look at it has it."""
        self.gateway.extractions.append(ex(**extracted))
        response = self.post(chat, text=text, button=button)
        assert response.status_code == 200, response.text
        return self.look(chat)

    def look(self, chat: str) -> str:
        response = self.browser.get(f"{chat}/messages")
        assert response.status_code == 200
        return response.text

    def candidate(self, chat: str) -> Candidate:
        with Session(self.engine) as session:
            row = store.find_web_chat(session, chat.removeprefix("/chat/"))
        assert row is not None
        return row

    def messages(self, chat: str, direction: str = "in") -> list[Message]:
        row = self.candidate(chat)
        assert row.id is not None
        with Session(self.engine) as session:
            return [m for m in store.transcript(session, row.id) if m.direction == direction]


@pytest.fixture
def site(engine, chat_settings) -> Iterator[Site]:
    site = Site(engine, chat_settings)
    with site.browser:
        site.token = log_in(site.browser)
        yield site


def test_a_chat_goes_the_whole_way_from_hello_to_a_booked_call(site: Site):
    chat = site.start()
    assert "Demo chat, standing in for WhatsApp" in site.browser.get(chat).text
    page = site.say(chat, "hola")
    assert "[full_name]" in page
    site.say(chat, NAME, full_name=NAME)
    row = site.candidate(chat)
    assert (row.full_name, row.channel) == (NAME, "web")

    link = _qualify(site, chat)
    assert "[secure link]" not in site.look(chat)

    # The photo goes in on the upload page, and the call times turn up in the chat by themselves.
    form = site.browser.get(link.group(1)).text
    assert "No envíes documentos por el chat." in form
    assert "WhatsApp" not in form
    assert upload(site.browser, link.group(1), photo()).status_code == 303
    done = site.browser.get(link.group(1)).text
    assert f'href="{chat}">Volver al chat</a>' in done
    assert "WhatsApp" not in done
    page = site.look(chat)
    assert "data-button" not in page  # they type the number of a time
    assert "¡Gracias! Ahora reservamos tu llamada" in page
    assert link.group(0) in page  # still a link, as it would be on WhatsApp
    site.say(chat, "1")
    row = site.candidate(chat)
    assert row.status == "verified"
    card = site.browser.get(f"/candidates/{row.id}").text
    assert "Call booked" in card
    assert "[secure link]" in card  # recruiters still don't see the link itself
    assert site.whatsapp.sent == []


def _qualify(site: Site, chat: str) -> re.Match[str]:
    """On to the read-back, then a yes: they qualify, and the upload link comes, ready to click."""
    with session_scope(site.engine) as session:
        row = store.find_web_chat(session, chat.removeprefix("/chat/"))
        assert row is not None
        state = _at_the_read_back(site.settings)
        state.phone = row.phone
        state.fields.right_to_work_basis = "citizen"
        store.save_state(session, row, state, site.settings, site.clock)
    site.gateway.replies.append(None)
    page = site.say(chat, "sí", confirmation="yes")
    link = re.search(rf'<a href="{BASE}(/u/[\w-]+)" target="_blank" rel="noopener', page)
    assert link, page
    return link


def test_a_photo_holds_a_web_candidate_to_the_country_it_was_sent_for(site: Site):
    """They can pick a country at the start and change it later, but not once we hold a photo."""
    chat = site.start()
    link = _qualify(site, chat)
    assert upload(site.browser, link.group(1), photo()).status_code == 303
    row = site.candidate(chat)
    with Session(site.engine) as session:
        assert session.exec(select(Document.country)).all() == ["ES"]
    site.say(chat, "Ahora vivo en México", location_text="México")
    state = _state(site, chat)
    assert (state.country, site.candidate(chat).country) == ("ES", "ES")
    assert "named_other_country" in state.flags
    assert "named the other country" in site.browser.get(f"/candidates/{row.id}").text


def test_a_photo_sends_no_call_times_while_a_web_message_is_unread(site: Site):
    chat = site.start()
    link = _qualify(site, chat)
    site.gateway.extractions.append(None)
    site.post(chat, text="una cosa más")
    said = len(site.messages(chat, "out"))
    assert upload(site.browser, link.group(1), photo()).status_code == 303
    assert len(site.messages(chat, "out")) == said
    assert "uploads_done_failed" in _state(site, chat).flags


def test_a_tap_sends_the_button_and_its_label(site: Site):
    chat = site.start()
    site.say(chat, "hola")
    page = site.say(chat, NAME, full_name=NAME)
    buttons = re.findall(r'data-button="([^"]+)">([^<]+)<', page)
    assert buttons
    [yes] = [b for b in buttons if b[0].endswith(":yes")]
    page = site.say(chat, button=yes[0])
    tap = site.messages(chat)[-1]
    assert (tap.button_id, tap.body) == yes
    assert f'data-button="{yes[0]}"' not in page  # answered, so it's gone
    assert site.post(chat, button="age:made_up").status_code == 422
    assert len(site.messages(chat)) == 3


def test_two_chats_are_kept_apart(site: Site):
    one, other = site.start(), site.start("MX")
    assert one != other
    site.say(one, "soy la primera")
    site.say(other, "soy el segundo")
    assert "soy la primera" in site.look(one)
    assert "soy el segundo" not in site.look(one)
    assert "soy la primera" not in site.look(other)
    assert site.candidate(one).id != site.candidate(other).id
    # The same message key in two chats is two messages.
    for chat in (one, other):
        site.post(chat, key="a" * 32, text="igual")
        assert site.messages(chat)[-1].body == "igual"


@pytest.mark.parametrize("key", ["nope", "%2B34600000013", "a" * 26])
def test_an_address_that_is_no_web_chat_shows_nothing(site: Site, key: str):
    with session_scope(site.engine) as session:
        store.get_or_create(session, PHONE, site.settings, site.clock)
    for path in (f"/chat/{key}", f"/chat/{key}/messages"):
        assert site.browser.get(path).status_code == 404
    assert site.post(f"/chat/{key}", text="hola").status_code == 404


def test_a_double_click_or_a_resend_is_one_message(site: Site):
    chat = site.start()
    for _ in range(3):
        assert site.post(chat, key="b" * 32, text="hola").status_code == 200
    assert [m.body for m in site.messages(chat)] == ["hola"]
    assert len(site.messages(chat, "out")) == 1


def test_everything_typed_is_escaped(site: Site):
    chat = site.start()
    page = site.say(chat, '<script>alert("x")</script><img src=x onerror=alert(1)>')
    assert "<script>" not in page
    assert "<img" not in page
    assert "&lt;script&gt;" in page


def test_an_id_number_never_reaches_the_chat_history(site: Site):
    chat = site.start()
    page = site.say(chat, "mi DNI es 12345678Z")
    assert "12345678Z" not in page
    assert "12345678Z" not in site.messages(chat)[0].body


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", ""), ("GET", "/{key}"), ("GET", "/{key}/messages"),
     ("POST", "/{key}/messages")],
)  # fmt: skip
def test_the_chat_needs_a_login(site: Site, method: str, path: str):
    chat = site.start()
    site.say(chat, "hola")
    with portal_client(site.app) as stranger:
        address = "/chat" + path.format(key=chat.removeprefix("/chat/"))
        response = stranger.request(method, address, follow_redirects=False)
    assert response.status_code in (303, 401)
    assert "hola" not in response.text


def test_a_post_without_the_csrf_token_is_refused(site: Site):
    chat = site.start()
    data = {"text": "hola", "message_key": "c" * 32}
    assert site.browser.post(f"{chat}/messages", data=data).status_code == 403
    assert site.browser.post("/chat", data={"country": "ES"}).status_code == 403
    assert site.messages(chat) == []


def test_too_long_empty_or_malformed_messages_are_refused(site: Site):
    chat = site.start()
    limit = site.settings.web_chat_message_max_chars
    assert site.post(chat, text="a" * (limit + 1)).status_code == 413
    assert site.post(chat, text="a" * site.settings.max_request_body_bytes).status_code == 413
    assert site.post(chat, text="   ").status_code == 422
    assert site.post(chat, key="short", text="hola").status_code == 422
    assert site.messages(chat) == []
    assert site.post(chat, text="a" * limit).status_code == 200


def test_only_so_many_chats_start_in_a_day(site: Site):
    chats = [site.start() for _ in range(site.settings.web_chats_per_day)]
    data = {"country": "ES", "csrf_token": site.token}
    refused = site.browser.post("/chat", data=data)
    assert refused.status_code == 429
    assert "3 new chats in 24 hours" in refused.text
    assert "[full_name]" in site.say(chats[0], "hola")  # the ones already started go on
    site.clock.advance(timedelta(days=1, minutes=1))
    site.start()


def test_starting_needs_a_country_we_hire_in(site: Site):
    data = {"country": "FR", "csrf_token": site.token}
    assert site.browser.post("/chat", data=data).status_code == 422
    with Session(site.engine) as session:
        assert session.exec(select(Candidate)).all() == []


def test_the_address_is_random_letters_and_hashed_like_a_phone(site: Site):
    row = site.candidate(site.start())
    assert re.fullmatch(r"web:[a-z]{26}", row.phone)
    assert row.phone_hash == store.hash_phone(row.phone)
    # Twilio can't deliver a message that claims to come from one.
    assert parse_webhook({"MessageSid": "SM1", "From": row.phone, "Body": "hola"}) is None


def test_the_country_they_picked_is_settled_and_can_still_change(site: Site):
    chat = site.start("MX")
    site.say(chat, "hola")
    state = _state(site, chat)
    assert (state.country, state.language, state.progress.country_settled) == ("MX", "es", True)
    site.say(chat, NAME, full_name=NAME)
    site.say(chat, "sí", age_18_plus=True)
    site.say(chat, "sí", right_to_work="yes")
    # A postcode that's only in Spain: they've told us the country, so we don't ask which one.
    site.say(chat, "28010", location_text="28010")
    assert _state(site, chat).progress.location_unresolved != "which_country"
    site.say(chat, "Quiero trabajar en España", location_text="España")
    assert _state(site, chat).country == "ES"


def _state(site: Site, chat: str):
    row = site.candidate(chat)
    assert row.id is not None
    with Session(site.engine) as session:
        return store.load_state(session, row.id)


def test_stop_silences_only_that_chat(site: Site):
    quiet, other = site.start(), site.start()
    for chat in (quiet, other):
        site.say(chat, "hola")
    page = site.say(quiet, "STOP")
    assert "asked us to stop" in page
    assert "asked us to stop" not in site.look(other)
    said = len(site.messages(quiet, "out"))
    site.clock.advance(timedelta(hours=23))
    asyncio.run(run_tick(site.engine, site.settings, site.clock, site.senders, site.gateway))
    assert len(site.messages(quiet, "out")) == said
    assert len(site.messages(other, "out")) == 2


def test_nudges_and_simulated_templates_turn_up_by_themselves(site: Site):
    chat = site.start()
    page = site.say(chat, "hola")
    assert "Simulated" not in page
    for hours in (23, 30):
        site.clock.advance(timedelta(hours=hours))
        asyncio.run(run_tick(site.engine, site.settings, site.clock, site.senders, site.gateway))
    page = site.look(chat)
    assert page.count('class="bubble theirs') == 3
    assert page.count("Simulated WhatsApp template") == 1
    assert site.whatsapp.sent == []


def test_a_nudge_brings_its_questions_buttons_and_a_tap_answers_it(site: Site):
    chat = site.start()
    site.say(chat, "hola")
    buttons = re.findall(r'data-button="([^"]+)"', site.say(chat, NAME, full_name=NAME))
    assert buttons == ["age_18_plus:yes", "age_18_plus:no"]
    for hours in (2, 30):  # the free nudge, then the template
        site.clock.advance(timedelta(hours=hours))
        asyncio.run(run_tick(site.engine, site.settings, site.clock, site.senders, site.gateway))
        assert re.findall(r'data-button="([^"]+)"', site.look(chat)) == buttons
    site.say(chat, button=buttons[0])
    assert _state(site, chat).fields.age_18_plus is True


def test_no_buttons_sit_under_a_rejection(site: Site):
    chat = site.start()
    site.say(chat, "hola")
    assert "data-button" in site.say(chat, NAME, full_name=NAME)
    row = site.candidate(chat)
    assert row.id is not None
    with session_scope(site.engine) as session:
        state = store.load_state(session, row.id)
        state.status = Status.NOT_ELIGIBLE
        store.save_state(session, store.get_candidate(session, row.id), state, site.settings,
                         site.clock)  # fmt: skip
    asyncio.run(press_confirm(site.engine, row.id, site.senders, site.settings, site.clock))
    page = site.look(chat)
    assert "no cumples los requisitos" in page
    assert "data-button" not in page


def test_the_message_box_waits_for_the_script(site: Site):
    """Without it, Send would lose the message and put it in the address."""
    page = site.browser.get(site.start()).text
    assert '<form class="chat-composer" hidden>' in page
    assert "<noscript>" in page


@pytest.mark.parametrize("connected", [False, True])
def test_a_dead_upload_link_offers_whatsapp_only_when_its_connected(site: Site, connected: bool):
    site.app.state.webhook = Webhook("token", site.processor) if connected else None
    response = site.browser.get("/u/made-up")
    assert response.status_code == 404
    assert ("wa.me" in response.text) == connected
    assert ("WhatsApp" in response.text) == connected


def test_dots_show_while_the_agent_is_writing(site: Site):
    class Slow(FakeGateway):
        async def extract(self, request, budget_seconds):
            await asyncio.sleep(0.05)
            return await super().extract(request, budget_seconds)

    site.processor.gateway = Slow()
    chat = site.start()
    assert "typing" in site.post(chat, text="hola").text
    assert "typing" not in site.look(chat)


def test_the_portal_says_web_chat_where_the_number_would_be(site: Site):
    chat = site.start()
    site.say(chat, "hola")
    card = site.browser.get(f"/candidates/{site.candidate(chat).id}").text
    assert f'<dt>Phone</dt><dd><a href="{chat}">Web chat</a></dd>' in card
    assert card.count("· Web chat") == 2  # what they wrote, and our answer
    assert "tel:" not in card
    assert 'href="/chat"' in site.browser.get("/").text


def test_the_chat_is_off_when_the_app_was_given_none(engine, chat_settings):
    app = create_app(chat_settings, engine, FixedClock(T0), session_secret=SECRET)
    with portal_client(app) as browser:
        log_in(browser)
        assert browser.get("/chat").status_code == 503


@pytest.mark.parametrize("connected", [False, True], ids=["no-twilio-keys", "twilio-keys"])
def test_the_real_app_runs_the_chat_with_or_without_twilio(monkeypatch, tmp_path, connected):
    for name in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"):
        monkeypatch.setenv(name, "test") if connected else monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SESSION_SECRET", SECRET)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    settings = make_settings(database_url=f"sqlite:///{tmp_path / 'app.db'}", text_sender="twilio")
    monkeypatch.setattr("screening.web.app.load_settings", lambda: settings)
    app = app_main()  # not entered, so the scheduler and the catch-up never start
    assert isinstance(app.state.web_chat, InboundProcessor)
    assert (app.state.webhook is not None) == connected
    assert isinstance(app.state.portal.senders.web, WebChatSender)
    assert app.state.portal.senders is app.state.web_chat.senders
    if connected:
        assert app.state.webhook.processor is app.state.web_chat


# --- Which sender -------------------------------------------------------------------------------


class NeverSent:
    """Fails the test when it's asked to send."""

    name = "never"

    async def send(self, message: Outbound) -> SendResult:
        pytest.fail(f"sent on the wrong channel to {message.to}")


class Channel(World):
    """One candidate with the senders the live app runs with. Reaching the other channel's fails."""

    def __init__(self, engine, settings: Settings, channel: str) -> None:
        super().__init__(engine, settings)
        self.channel = channel
        self.twilio = FakeTwilio()
        self.twilio.handle = self.handle
        self.senders = make_senders(settings, self.twilio.client(settings))
        if channel == "whatsapp":
            self.senders.web = NeverSent()
        with session_scope(engine) as session:
            if channel == "web":
                row = store.start_web_chat(session, "ES", settings, self.clock)
            else:
                row, _ = store.get_or_create(session, PHONE, settings, self.clock)
            self.address, self._candidate_id = row.phone, row.id

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.twilio.requests.append(request)
        if self.channel == "web":
            # Not an Exception, which the senders would turn into a failed send.
            pytest.fail(f"Twilio was called for a web chat candidate: {request.url}")
        return httpx.Response(201, json={"sid": "SMout"})

    async def inbound(self, text: str, sid: str | None) -> InboundResult | None:
        return await handle_inbound(
            self.engine, phone=self.address, inbound=Inbound(text=text), twilio_sid=sid,
            gateway=self.gateway, senders=self.senders, settings=self.settings, clock=self.clock,
        )  # fmt: skip

    def new(self, since: int) -> list[Message]:
        """What went out since then, all on the right channel."""
        sent = self.outbound()[since:]
        assert sent
        free = {"web": "web", "whatsapp": "twilio"}[self.channel]
        for m in sent:
            expected = ("simulated", "simulated_template") if m.template else ("sent", free)
            assert (m.status, m.sent_via) == expected
        return sent


@pytest.fixture(params=["web", "whatsapp"])
def world(request, engine, tmp_path) -> Channel:
    settings = make_settings(
        text_sender="twilio", send_min_interval_seconds=0, public_base_url=BASE,
        interactive_messages_enabled=False, uploads_dir=str(tmp_path / "uploads"),
    )  # fmt: skip
    return Channel(engine, settings, request.param)


async def test_replies_nudges_and_templates_stay_on_their_channel(world: Channel):
    await world.start()
    assert len(world.new(0)) == 2
    outcomes = await world.wait(timedelta(days=10))
    assert {o.phase for o in outcomes if o.outcome == "sent"} == {"in_window", "outside_window"}
    world.new(2)


async def test_the_holding_line_retries_and_giving_up_stay_on_their_channel(world: Channel):
    await world.say("hola")
    delays = world.settings.stalled_turn_retry_minutes
    world.gateway.extractions.extend([None] * (len(delays) + 1))
    await world.inbound(NAME, "SM-stall")
    await world.wait(timedelta(minutes=max(delays) + 1))
    assert len(world.new(1)) == 2  # "give me a moment", and "a recruiter will message you"
    world.gateway.extractions.extend([None, ex(full_name=NAME)])
    await world.inbound(NAME, "SM-again")
    await world.wait(timedelta(minutes=delays[0]))
    assert world.new(3)[-1].body.lower().startswith("perdona")


async def test_a_slow_turns_holding_line_stays_on_its_channel(world: Channel):
    world.settings = world.settings.model_copy(update={"holding_message_after_seconds": 0.01})

    class Slow(FakeGateway):
        async def extract(self, request, budget_seconds):
            await asyncio.sleep(0.1)
            return await super().extract(request, budget_seconds)

    world.gateway = Slow()
    await world.say("hola")
    assert len(world.new(0)) == 2


async def test_upload_reminders_call_times_and_call_reminders_stay_on_their_channel(world: Channel):
    settings, clock = world.settings, world.clock
    with session_scope(world.engine) as session:
        row = store.get_candidate(session, world.candidate_id)
        state = _at_the_read_back(settings)
        state.phone = world.address
        state.fields.right_to_work_basis = "citizen"
        store.save_state(session, row, state, settings, clock)
    world.gateway.replies.append(None)
    reply = await world.say("sí", confirmation="yes")
    link = re.search(rf"{BASE}(/u/[\w-]+)", reply.reply)
    assert link
    before = len(world.outbound())
    await world.wait(timedelta(hours=min(settings.upload_reminder_hours) + 1))
    assert "upload_reminder" in {m.template for m in world.new(before)}

    await world.say("ya voy")  # opens the window again, so the times go as a message
    app = create_app(settings, world.engine, clock, session_secret=SECRET)
    with portal_client(app) as browser:  # no senders, so the tick below carries on
        assert upload(browser, link.group(1), photo()).status_code == 303
    before = len(world.outbound())
    await world.tick()
    [times] = world.new(before)
    assert "10. " in times.body
    await world.say("10")
    before = len(world.outbound())
    outcomes = await world.wait(timedelta(days=5))
    assert ("call_reminder", "sent") in [(o.kind, o.outcome) for o in outcomes]
    world.new(before)


@pytest.mark.parametrize("hours", [1, 30], ids=["window-open", "window-closed"])
async def test_a_rejection_notice_stays_on_its_channel(world: Channel, hours: int):
    await world.say("hola")
    with session_scope(world.engine) as session:
        row = store.get_candidate(session, world.candidate_id)
        state = store.load_state(session, world.candidate_id)
        state.status = Status.NOT_ELIGIBLE
        store.save_state(session, row, state, world.settings, world.clock)
    world.advance(timedelta(hours=hours))
    await press_confirm(world.engine, world.candidate_id, world.senders, world.settings,
                        world.clock)  # fmt: skip
    [notice] = world.new(1)
    assert bool(notice.template) == (hours == 30)


@pytest.mark.parametrize(("to", "channel"), [(PHONE, "web"), ("web:abc", "whatsapp")])
@pytest.mark.parametrize("template", [None, "nudge"])
def test_an_address_and_a_channel_that_disagree_are_refused(settings, to, channel, template):
    senders = Senders(RecordingSender(), SimulatedTemplateSender(settings))
    message = Outbound(to=to, text="hola", template=template, category="utility")
    with pytest.raises(ValueError, match="other channel"):
        senders.pick(message, True, channel)


async def test_the_twilio_sender_refuses_a_web_address_itself(settings):
    twilio = FakeTwilio()
    sender = make_senders(settings.model_copy(update={"text_sender": "twilio"}),
                          twilio.client(settings)).text  # fmt: skip
    with pytest.raises(ValueError, match="web chat"):
        await sender.send(Outbound(to="web:abc", text="hola"))
    assert twilio.requests == []


def test_every_send_asks_pick_which_sender_to_use():
    """No code may choose a sender itself: it's how a new kind of message would go astray."""
    src = REPO_ROOT / "src" / "screening"
    picks = 0
    for path in src.rglob("*.py"):
        where = path.relative_to(src).as_posix()
        if where == "sending.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr in ("text", "template", "web"):
                owner = ast.unparse(node.value)
                allowed = where == "web/review.py" and node.attr == "text"  # reads its name
                assert not owner.endswith("senders") or allowed, f"{where}: {ast.unparse(node)}"
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "senders.pick":
                picks += 1
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "send_safely":
                assert ast.unparse(node.args[0]) == "sender", where
    assert picks == 6


def test_the_page_token_is_the_sessions(site: Site):
    """The script sends the token the page was given, so the two have to match."""
    chat = site.start()
    page = site.browser.get(chat).text
    assert f'data-csrf="{token_from(page)}"' in page
