"""The Twilio webhook, the real sender and the inbound catch-up, with no network: the app runs
in process through httpx's ASGI transport, and every Twilio API call hits a fake transport.

Covers the webhook decision (signature, ack at once, one turn per MessageSid, taps), the sender
decision (request shapes, the quick-reply fallback) and the WhatsApp boundary (media is counted,
never stored, and deleted from Twilio).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from sqlmodel import Session, SQLModel, select

from conftest import ex, make_settings
from fakes import FakeGateway
from screening.agent.extraction import Extraction
from screening.agent.gateway import CallResult, ExtractRequest
from screening.agent.machine import Inbound
from screening.clock import FixedClock
from screening.conversation import run_stored_turn, store_inbound
from screening.db import session_scope
from screening.inbound import CATCH_UP_JOB, InboundProcessor, catch_up, parse_webhook
from screening.models import Candidate, DueItem, Message, TurnTrace
from screening.scheduler import make_senders, run_tick
from screening.sending import Button, Outbound, RecordingSender, Senders, SimulatedTemplateSender
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import checkpoints
from screening.twilio_api import (
    SIGNATURE_HEADER,
    TwilioClient,
    TwilioCredentials,
    TwilioSender,
    compute_signature,
    signature_valid,
)
from screening.web.app import create_app, twilio_credentials_from_env
from screening.web.webhook import EMPTY_TWIML, WEBHOOK_PATH, Webhook

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)
TOKEN = "test-auth-token"
CREDENTIALS = TwilioCredentials("ACtest", TOKEN)
PHONE = "whatsapp:+34600000021"
SANDBOX = "whatsapp:+14155238886"
BASE = "https://testserver"
URL = BASE + WEBHOOK_PATH
SECRET = "test-session-secret-" + "x" * 32
NAME = "Lucía Ferrer Gil"


# --- Fakes ----------------------------------------------------------------------------------------


@dataclass
class FakeTwilio:
    """A fake Twilio API behind httpx.MockTransport. ``routes`` maps (method, path) to a
    response maker; every request is kept for the request-shape checks."""

    routes: dict[tuple[str, str], Callable[[httpx.Request], httpx.Response]] = field(
        default_factory=dict
    )
    requests: list[httpx.Request] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        maker = self.routes.get((request.method, request.url.path))
        if maker is None:
            return httpx.Response(404, json={"code": 20404})
        return maker(request)

    def client(self, settings: Settings) -> TwilioClient:
        http = httpx.AsyncClient(transport=httpx.MockTransport(self.handle))
        return TwilioClient(CREDENTIALS, settings, http)

    def to(self, method: str, host: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == method and r.url.host == host]


MESSAGES_PATH = "/2010-04-01/Accounts/ACtest/Messages.json"


def sent_ok(sid: str = "SMout1") -> Callable[[httpx.Request], httpx.Response]:
    return lambda _request: httpx.Response(201, json={"sid": sid})


def form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


class BlockingGateway(FakeGateway):
    """Holds every extraction until ``release`` is set, to catch the webhook waiting on a turn."""

    def __init__(self) -> None:
        super().__init__()
        self.release = asyncio.Event()

    async def extract(
        self, request: ExtractRequest, budget_seconds: float
    ) -> CallResult[Extraction]:
        await self.release.wait()
        return await super().extract(request, budget_seconds)


class World:
    """The app with the webhook on, a fake model, a recording sender and a fixed clock."""

    def __init__(self, engine, settings: Settings, gateway: FakeGateway | None = None) -> None:
        self.engine = engine
        self.settings = settings
        self.clock = FixedClock(T0)
        self.gateway = gateway or FakeGateway()
        self.sender = RecordingSender()
        self.twilio = FakeTwilio()
        senders = Senders(text=self.sender, template=SimulatedTemplateSender(settings))
        self.processor = InboundProcessor(engine, settings, self.clock, self.gateway, senders,
                                          self.twilio.client(settings))  # fmt: skip
        self.app = create_app(settings, engine, self.clock, session_secret=SECRET,
                              whatsapp=Webhook(TOKEN, self.processor))  # fmt: skip

    def http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=BASE)

    async def post(
        self, data: dict[str, str], signature: str | None = None, *, drain: bool = True
    ) -> httpx.Response:
        sign = compute_signature(TOKEN, URL, data) if signature is None else signature
        async with self.http() as client:
            response = await client.post(WEBHOOK_PATH, data=data,
                                         headers={SIGNATURE_HEADER: sign})  # fmt: skip
        if drain:
            await self.processor.drain()
        return response

    def messages(self, direction: str | None = None) -> list[Message]:
        with Session(self.engine) as session:
            rows = session.exec(select(Message).order_by(Message.id)).all()  # pyright: ignore[reportArgumentType]  # SQLModel column typing
        return [m for m in rows if direction is None or m.direction == direction]


def inbound(sid: str = "SM1", body: str = "hola", **extra: str) -> dict[str, str]:
    return {"MessageSid": sid, "AccountSid": "ACtest", "From": PHONE, "To": SANDBOX,
            "Body": body, "NumMedia": "0", **extra}  # fmt: skip


@pytest.fixture
def world(engine, settings) -> World:
    return World(engine, settings)


# --- The signature --------------------------------------------------------------------------------


def test_signature_matches_twilios_documented_example():
    # The example from Twilio's webhook security docs and its own library's tests.
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    params = {"CallSid": "CA1234567890ABCDE", "Caller": "+14158675309", "Digits": "1234",
              "From": "+14158675309", "To": "+18005551212"}  # fmt: skip
    assert compute_signature("12345", url, params) == "RSOYDt4T1cUTdK1PDd93/VVr8B8="
    assert signature_valid("12345", url, params, "RSOYDt4T1cUTdK1PDd93/VVr8B8=")
    assert not signature_valid("12345", url, params | {"Digits": "9999"},
                               "RSOYDt4T1cUTdK1PDd93/VVr8B8=")  # fmt: skip
    assert not signature_valid("wrong", url, params, "RSOYDt4T1cUTdK1PDd93/VVr8B8=")
    assert not signature_valid("12345", url, params, None)


def test_signature_accepts_the_url_with_or_without_the_default_port():
    params = {"Body": "hola"}
    signed_with_port = compute_signature(TOKEN, "https://example.com:443/twilio/whatsapp", params)
    assert signature_valid(TOKEN, "https://example.com/twilio/whatsapp", params, signed_with_port)
    signed_without = compute_signature(TOKEN, "https://example.com/twilio/whatsapp", params)
    assert signature_valid(TOKEN, "https://example.com:443/twilio/whatsapp", params, signed_without)
    assert not signature_valid(TOKEN, "https://example.com:8443/twilio/whatsapp", params,
                               signed_without)  # fmt: skip


# --- The webhook ----------------------------------------------------------------------------------


async def test_a_bad_signature_gets_403_stores_nothing_and_logs_no_body(world: World, caplog):
    data = inbound(body="mi secreto")
    bad = await world.post(data, signature="not-the-signature")
    missing = await world.post(data, signature="")
    assert bad.status_code == missing.status_code == 403
    assert world.messages() == []
    assert world.sender.sent == []
    assert "signature" in caplog.text
    assert "mi secreto" not in caplog.text
    assert "+34600000021" not in caplog.text


async def test_a_signed_message_is_acked_with_empty_twiml_and_answered(world: World):
    response = await world.post(inbound())
    assert response.status_code == 200
    assert response.text == EMPTY_TWIML
    assert response.headers["content-type"].startswith("application/xml")
    assert [m.body for m in world.messages("in")] == ["hola"]
    assert [m.to for m in world.sender.sent] == [PHONE]
    assert len(world.messages("out")) == 1


async def test_a_message_to_another_number_warns_that_replies_will_fail(world: World, caplog):
    await world.post(inbound(To="whatsapp:+17372508034"))
    assert "twilio_whatsapp_from" in caplog.text
    assert "+34600000021" not in caplog.text


async def test_the_webhook_needs_no_portal_login_and_no_csrf_token(world: World):
    # No session cookie and no CSRF token: the signature alone lets it in.
    response = await world.post(inbound())
    assert response.status_code == 200


async def test_a_retried_message_sid_runs_one_turn(world: World):
    first = await world.post(inbound("SM7"))
    retry = await world.post(inbound("SM7"))
    assert first.status_code == retry.status_code == 200
    assert len(world.messages("in")) == 1
    assert len(world.gateway.extract_requests) == 1
    assert len(world.sender.sent) == 1


async def test_the_webhook_answers_before_the_turn_finishes(engine, settings):
    world = World(engine, settings, gateway=BlockingGateway())
    gateway = world.gateway
    assert isinstance(gateway, BlockingGateway)
    response = await asyncio.wait_for(world.post(inbound(), drain=False), timeout=5)
    assert response.status_code == 200
    assert len(world.messages("in")) == 1  # stored before the answer
    assert world.sender.sent == []  # the turn is still waiting on the model
    gateway.release.set()
    await world.processor.drain()
    assert len(world.sender.sent) == 1


async def test_a_tapped_button_payload_reaches_the_agent(world: World):
    await world.post(inbound("SM1", "hola"))
    world.gateway.extractions.append(ex(full_name=NAME))
    await world.post(inbound("SM2", NAME))
    # Now at "are you 18 or over?": the tap carries the option id; the model reads nothing.
    await world.post(inbound("SM3", "Sí", ButtonPayload="yes", ButtonText="Sí"))
    assert world.messages("in")[-1].button_id == "yes"
    with Session(world.engine) as session:
        state = store.load_state(session, world.messages("in")[-1].candidate_id)
    assert state.fields.age_18_plus is True


async def test_a_location_pin_becomes_a_postcode_and_its_coordinates_are_dropped(world: World):
    await world.post(inbound("SM1", "", Latitude="40.4187", Longitude="-3.7076"), drain=False)
    message = world.messages("in")[0]
    assert (message.latitude, message.longitude) == (40.4187, -3.7076)  # the turn needs them
    await world.processor.drain()
    message = world.messages("in")[0]
    assert (message.latitude, message.longitude) == (None, None)
    assert store.shown(message) == "[location pin]"
    with Session(world.engine) as session:
        assert store.load_state(session, message.candidate_id).fields.postcode


@pytest.mark.parametrize(
    ("content_type", "es", "en"),
    [
        ("audio/ogg", "Solo puedo leer texto", "I can only read text"),
        ("image/jpeg", "no mandes documentos por aquí", "please don't send documents here"),
        ("application/pdf", "enlace seguro", "secure link"),
        ("image/webp", "Solo puedo leer texto", "I can only read text"),
        (None, "Si era un documento", "If it was a document"),
    ],
)
@pytest.mark.parametrize("language", ["es", "en"])
async def test_a_photo_or_voice_note_always_gets_a_reply(
    world: World, content_type, es, en, language
):
    await world.post(inbound("SM1", "hola" if language == "es" else "hello there"))
    world.gateway.extractions.append(ex(full_name=NAME, language=language))
    await world.post(inbound("SM2", f"Soy {NAME}" if language == "es" else f"I'm {NAME}"))
    kind = {"MediaContentType0": content_type} if content_type else {}
    for n in range(4):  # as often as they send one: it's never a failed try
        await world.post(inbound(f"SMmedia{n}", "", NumMedia="1", MediaUrl0="https://x/ME1",
                                 **kind))  # fmt: skip
        reply = world.sender.sent[-1].text
        assert (es if language == "es" else en) in reply
        # And the question is asked again. (The fake's Spanish reply fails the check in English.)
        assert reply.endswith("[age_18_plus]" if language == "es" else "Are you 18 or older?")
    assert len(world.sender.sent) == 6
    with Session(world.engine) as session:
        state = store.load_state(session, world.messages("in")[0].candidate_id)
    assert state.progress.attempts == {}
    assert "https://x/ME1" not in json.dumps([m.model_dump(mode="json") for m in world.messages()])


async def test_media_is_counted_never_stored_and_deleted_from_twilio(world: World):
    media_path = "/2010-04-01/Accounts/ACtest/Messages/SM5/Media"
    world.twilio.routes[("GET", media_path + ".json")] = lambda _r: httpx.Response(
        200, json={"media_list": [{"sid": "ME1"}]}
    )
    world.twilio.routes[("DELETE", media_path + "/ME1.json")] = lambda _r: httpx.Response(204)
    media_url = "https://api.twilio.com/2010-04-01/Accounts/ACtest/Messages/SM5/Media/ME1"
    await world.post(inbound("SM5", "", NumMedia="1", MediaUrl0=media_url,
                             MediaContentType0="image/jpeg"))  # fmt: skip
    message = world.messages("in")[0]
    assert message.media_count == 1
    assert media_url not in json.dumps(message.model_dump(mode="json"))
    deleted = [r.url.path for r in world.twilio.requests if r.method == "DELETE"]
    assert deleted == [media_path + "/ME1.json"]


async def test_a_post_that_is_not_a_whatsapp_message_is_acked_and_ignored(world: World):
    status_callback = {"MessageSid": "SM9", "MessageStatus": "delivered", "To": PHONE}
    response = await world.post(status_callback)
    assert response.status_code == 200
    assert world.messages() == []


async def test_the_webhook_answers_503_when_twilio_is_not_configured(engine, settings):
    app = create_app(settings, engine, FixedClock(T0), session_secret=SECRET)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=BASE) as client:
        response = await client.post(WEBHOOK_PATH, data=inbound())
    assert response.status_code == 503


def test_parse_webhook_reads_taps_pins_and_media_counts_only():
    parsed = parse_webhook(inbound(ButtonPayload="yes", Latitude="19.4", Longitude="-99.1",
                                   NumMedia="2", MediaUrl0="https://x"))  # fmt: skip
    assert parsed is not None
    assert parsed.inbound == Inbound(text="hola", button_id="yes", pin=(19.4, -99.1),
                                     media_count=2, media_kind="other")  # fmt: skip
    junk = parse_webhook(inbound(Latitude="north", NumMedia="lots"))
    assert junk is not None
    assert (junk.inbound.pin, junk.inbound.media_count) == (None, 0)


# --- Turns on a stored message --------------------------------------------------------------------


async def test_a_stored_turn_runs_once_and_sees_only_what_came_before(engine, settings):
    clock = FixedClock(T0)
    gateway = FakeGateway()
    senders = Senders(text=RecordingSender(), template=SimulatedTemplateSender(settings))
    kwargs: dict[str, Any] = {"gateway": gateway, "senders": senders, "settings": settings,
                              "clock": clock}  # fmt: skip
    first = store_inbound(engine, phone=PHONE, inbound=Inbound(text="hola"), twilio_sid="SM1",
                          settings=settings, clock=clock)  # fmt: skip
    clock.advance(timedelta(seconds=5))
    second = store_inbound(engine, phone=PHONE, inbound=Inbound(text="otra"), twilio_sid="SM2",
                           settings=settings, clock=clock)  # fmt: skip
    assert first is not None
    assert second is not None

    assert await run_stored_turn(engine, first, **kwargs) is not None
    assert await run_stored_turn(engine, first, **kwargs) is None  # already answered
    assert await run_stored_turn(engine, second, **kwargs) is not None

    first_history = [h["text"] for h in gateway.extract_requests[0].history]
    second_history = [h["text"] for h in gateway.extract_requests[1].history]
    assert "otra" not in first_history  # a later message waits for its own turn
    assert second_history[0] == "hola"  # the earlier message and its reply are history
    assert len(second_history) == 2
    with Session(engine) as session:
        assert len(session.exec(select(TurnTrace)).all()) == 2


# --- The sender -----------------------------------------------------------------------------------


def sender_with(fake: FakeTwilio, **overrides: Any) -> TwilioSender:
    settings = make_settings(text_sender="twilio", send_min_interval_seconds=0, **overrides)
    return TwilioSender(fake.client(settings), settings)


async def test_text_send_posts_from_to_and_body_with_basic_auth():
    fake = FakeTwilio({("POST", MESSAGES_PATH): sent_ok("SMabc")})
    result = await sender_with(fake).send(Outbound(to=PHONE, text="¿Cómo te llamas?"))
    assert (result.status, result.sent_via, result.provider_id) == ("sent", "twilio", "SMabc")
    [request] = fake.requests
    assert str(request.url) == "https://api.twilio.com" + MESSAGES_PATH
    assert form(request) == {"From": SANDBOX, "To": PHONE, "Body": "¿Cómo te llamas?"}
    assert request.headers["authorization"].startswith("Basic ")


async def test_buttons_go_as_a_quick_reply_whose_content_is_deleted_after_the_send():
    """The final read-back has buttons and the candidate's name in it."""
    fake = FakeTwilio({
        ("POST", "/v1/Content"): lambda _r: httpx.Response(201, json={"sid": "HX1"}),
        ("POST", MESSAGES_PATH): sent_ok(),
        ("DELETE", "/v1/Content/HX1"): lambda _r: httpx.Response(204),
    })  # fmt: skip
    sender = sender_with(fake, quick_reply_keep_seconds=0)
    message = Outbound(to=PHONE, text="¿Tienes 18 años o más?",
                       buttons=(Button("yes", "Sí"), Button("no", "No")))  # fmt: skip
    assert (await sender.send(message)).status == "sent"
    await asyncio.sleep(0.05)
    assert [(r.method, r.url.path) for r in fake.requests] == [
        ("POST", "/v1/Content"), ("POST", MESSAGES_PATH), ("DELETE", "/v1/Content/HX1"),
    ]  # fmt: skip

    [create] = fake.to("POST", "content.twilio.com")
    body = json.loads(create.content)
    assert body["types"]["twilio/quick-reply"] == {
        "body": "¿Tienes 18 años o más?",
        "actions": [{"title": "Sí", "id": "yes"}, {"title": "No", "id": "no"}],
    }
    assert body["types"]["twilio/text"] == {"body": "¿Tienes 18 años o más?"}
    sends = [form(r) for r in fake.to("POST", "api.twilio.com")]
    assert sends == [{"From": SANDBOX, "To": PHONE, "ContentSid": "HX1"}]


async def test_a_refused_quick_reply_falls_back_to_text_with_the_labels():
    fake = FakeTwilio({
        ("POST", "/v1/Content"): lambda _r: httpx.Response(400, json={"code": 21656}),
        ("POST", MESSAGES_PATH): sent_ok(),
    })  # fmt: skip
    sender = sender_with(fake)
    message = Outbound(to=PHONE, text="¿Tienes moto?",
                       buttons=(Button("yes", "Sí"), Button("no", "No")))  # fmt: skip
    first = await sender.send(message)
    second = await sender.send(message)
    assert first.status == second.status == "sent"
    assert sender.quick_replies_refused
    assert len(fake.to("POST", "content.twilio.com")) == 1  # not retried for every message
    bodies = [form(r)["Body"] for r in fake.to("POST", "api.twilio.com")]
    assert bodies == ["¿Tienes moto?\n\nSí / No"] * 2


CALL_TIMES = Outbound(
    to=PHONE, text="¿Qué hora?\n1. jue 14 ene, 10:00\n2. jue 14 ene, 12:00",
    list_button="Ver horas",
    buttons=(Button("booking:2027-01-14T1000", "jue 14 ene, 10:00"),
             Button("booking:2027-01-14T1200", "jue 14 ene, 12:00")),
)  # fmt: skip


async def test_call_times_go_as_a_list_whose_content_is_deleted_after_the_send():
    fake = FakeTwilio({
        ("POST", "/v1/Content"): lambda _r: httpx.Response(201, json={"sid": "HX2"}),
        ("POST", MESSAGES_PATH): sent_ok(),
        ("DELETE", "/v1/Content/HX2"): lambda _r: httpx.Response(204),
    })  # fmt: skip
    sender = sender_with(fake, quick_reply_keep_seconds=0)
    assert (await sender.send(CALL_TIMES)).status == "sent"
    await asyncio.sleep(0.05)
    [create] = fake.to("POST", "content.twilio.com")
    assert json.loads(create.content)["types"]["twilio/list-picker"] == {
        "body": CALL_TIMES.text,
        "button": "Ver horas",
        "items": [
            {"item": "jue 14 ene, 10:00", "id": "booking:2027-01-14T1000"},
            {"item": "jue 14 ene, 12:00", "id": "booking:2027-01-14T1200"},
        ],
    }
    assert fake.requests[-1].method == "DELETE"


@pytest.mark.parametrize("interactive", [True, False])
async def test_a_list_falls_back_to_its_numbered_text_with_nothing_added(interactive):
    fake = FakeTwilio({
        ("POST", "/v1/Content"): lambda _r: httpx.Response(400, json={"code": 21656}),
        ("POST", MESSAGES_PATH): sent_ok(),
    })  # fmt: skip
    sender = sender_with(fake, interactive_messages_enabled=interactive)
    assert (await sender.send(CALL_TIMES)).status == "sent"
    [sent] = fake.to("POST", "api.twilio.com")
    assert form(sent)["Body"] == CALL_TIMES.text
    assert not sender.quick_replies_refused  # Yes and No buttons may still work


def test_a_tapped_list_row_brings_its_id():
    parsed = parse_webhook(inbound(body="jue 14 ene, 10:00", ListId="booking:2027-01-14T1000"))
    assert parsed is not None
    assert parsed.inbound.button_id == "booking:2027-01-14T1000"


async def test_buttons_are_sent_as_text_when_interactive_messages_are_off():
    fake = FakeTwilio({("POST", MESSAGES_PATH): sent_ok()})
    sender = sender_with(fake, interactive_messages_enabled=False)
    await sender.send(Outbound(to=PHONE, text="¿Tienes moto?", buttons=(Button("yes", "Sí"),)))
    assert fake.to("POST", "content.twilio.com") == []
    assert form(fake.requests[0])["Body"] == "¿Tienes moto?\n\nSí"


async def test_a_twilio_error_is_a_failed_send_with_its_code_only():
    fake = FakeTwilio({("POST", MESSAGES_PATH): lambda _r: httpx.Response(
        400, json={"code": 63016, "message": "outside the window"})})  # fmt: skip
    result = await sender_with(fake).send(Outbound(to=PHONE, text="hola"))
    assert (result.status, result.error) == ("failed", "twilio_63016")


async def test_sends_are_spaced_by_the_minimum_interval(monkeypatch):
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("screening.twilio_api.asyncio.sleep", fake_sleep)
    fake = FakeTwilio({("POST", MESSAGES_PATH): sent_ok()})
    settings = make_settings(text_sender="twilio", send_min_interval_seconds=3)
    sender = TwilioSender(fake.client(settings), settings)
    await sender.send(Outbound(to=PHONE, text="uno"))
    await sender.send(Outbound(to=PHONE, text="dos"))
    assert len(waits) == 1
    assert 0 < waits[0] <= 3


async def test_the_twilio_sender_refuses_templates():
    sender = sender_with(FakeTwilio())
    with pytest.raises(ValueError, match="templates"):
        await sender.send(Outbound(to=PHONE, text="t", template="nudge", category="utility"))


# --- Picking the sender ---------------------------------------------------------------------------


def test_test_settings_use_the_recording_sender(settings):
    assert settings.text_sender == "recorded"
    assert isinstance(make_senders(settings).text, RecordingSender)


def test_the_twilio_sender_needs_an_account():
    settings = make_settings(text_sender="twilio")
    with pytest.raises(RuntimeError, match="Twilio account"):
        make_senders(settings)
    assert isinstance(make_senders(settings, allow_recording=True).text, RecordingSender)
    client = FakeTwilio().client(settings)
    assert isinstance(make_senders(settings, client).text, TwilioSender)


def test_twilio_credentials_come_from_env_both_or_neither(monkeypatch, caplog):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    assert twilio_credentials_from_env() is None  # a portal-only run, and it says so
    assert "webhook is off" in caplog.text
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    with pytest.raises(RuntimeError, match="TWILIO_AUTH_TOKEN"):
        twilio_credentials_from_env()
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    credentials = twilio_credentials_from_env()
    assert credentials == CREDENTIALS
    assert TOKEN not in repr(credentials)


# --- The catch-up job -----------------------------------------------------------------------------


def listed(sid: str, body: str, sent: datetime, direction: str = "inbound") -> dict[str, Any]:
    return {"sid": sid, "from": PHONE if direction == "inbound" else SANDBOX,
            "to": SANDBOX if direction == "inbound" else PHONE, "body": body,
            "direction": direction, "num_media": "0",
            "date_sent": sent.strftime("%a, %d %b %Y %H:%M:%S +0000")}  # fmt: skip


async def test_the_first_catch_up_only_sets_the_checkpoint(world: World):
    client = world.twilio.client(world.settings)
    result = await catch_up(world.processor, client, now=T0)
    assert result.first_run
    assert world.twilio.requests == []  # a fresh database never replays older history
    with Session(world.engine) as session:
        assert checkpoints.get(session, CATCH_UP_JOB) == T0


async def test_catch_up_skips_stored_messages_and_answers_missed_ones(world: World):
    with session_scope(world.engine) as session:
        checkpoints.put(session, CATCH_UP_JOB, T0)
    await world.post(inbound("SM1", "hola"))  # arrived through the webhook
    answered = len(world.sender.sent)
    page = {
        "messages": [
            listed("SM3", "sigo aquí", T0 + timedelta(minutes=3)),
            listed("SMout", "respuesta", T0 + timedelta(minutes=2), direction="outbound"),
            listed("SM2", "¿hola?", T0 + timedelta(minutes=2)),
            listed("SM1", "hola", T0 + timedelta(minutes=1)),
        ],
        "next_page_uri": None,
    }
    world.twilio.routes[("GET", MESSAGES_PATH)] = lambda _r: httpx.Response(200, json=page)
    client = world.twilio.client(world.settings)

    result = await catch_up(world.processor, client, now=T0 + timedelta(minutes=5))
    await world.processor.drain()
    assert result.listed == 3  # the outbound one is left out
    assert [m.twilio_sid for m in world.messages("in")] == ["SM1", "SM2", "SM3"]  # oldest first
    assert len(world.sender.sent) == answered + 2

    again = await catch_up(world.processor, client, now=T0 + timedelta(minutes=10))
    await world.processor.drain()
    assert again.stored == []
    assert len(world.sender.sent) == answered + 2

    [query, *_] = [r for r in world.twilio.requests if r.method == "GET"]
    assert query.url.params["To"] == SANDBOX
    overlap = timedelta(minutes=world.settings.inbound_reconcile_overlap_minutes)
    assert query.url.params["DateSent>"] == (T0 - overlap).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _recover(world: World, *messages: dict[str, Any], now: datetime = T0) -> None:
    """Run the catch-up at ``now`` (real time) on what Twilio lists, newest first."""
    with session_scope(world.engine) as session:
        checkpoints.put(session, CATCH_UP_JOB, now - timedelta(days=2))
    page = {"messages": list(messages), "next_page_uri": None}
    world.twilio.routes[("GET", MESSAGES_PATH)] = lambda _r: httpx.Response(200, json=page)
    await catch_up(world.processor, world.twilio.client(world.settings), now=now)
    await world.processor.drain()


def _candidate(world: World) -> Candidate:
    with Session(world.engine) as session:
        return session.exec(select(Candidate)).one()


def _due(world: World, kind: str) -> list[DueItem]:
    with Session(world.engine) as session:
        rows = session.exec(select(DueItem).where(DueItem.kind == kind)).all()
    return sorted(rows, key=lambda item: item.due_at)


async def test_a_recovered_message_keeps_the_time_it_was_sent(world: World):
    sent = T0 - timedelta(hours=3)
    await _recover(world, listed("SM1", "hola", sent))
    assert _candidate(world).last_inbound_at == sent
    assert world.messages("in")[0].created_at == sent
    assert len(world.sender.sent) == 1
    # The window closes 24 h after they wrote, not after we found it, and no nudge is due yet.
    assert [item.due_at - sent for item in _due(world, "nudge")] == [
        timedelta(hours=4), timedelta(hours=22), timedelta(hours=25),
    ]  # fmt: skip


async def test_a_message_recovered_after_the_window_goes_to_a_recruiter(world: World):
    await _recover(world, listed("SM1", "hola", T0 - timedelta(hours=30)))
    assert world.sender.sent == []  # WhatsApp would refuse free text
    assert _due(world, "nudge") == []
    senders = world.processor.senders
    await run_tick(world.engine, world.settings, world.clock, senders, world.gateway)
    assert world.sender.sent == []
    assert _candidate(world).flags == ["system_stalled"]


async def test_an_old_recovered_message_never_moves_the_window_back(world: World):
    await world.post(inbound("SM2", "hola"))
    await _recover(world, listed("SM1", "¿hay trabajo?", T0 - timedelta(hours=1)))
    assert _candidate(world).last_inbound_at == T0


async def test_a_recovered_message_is_timed_on_the_test_clock(world: World):
    real_now = T0 - timedelta(hours=25)  # the demo clock runs 25 h ahead
    await _recover(world, listed("SM1", "hola", real_now - timedelta(minutes=2)), now=real_now)
    assert _candidate(world).last_inbound_at == T0 - timedelta(minutes=2)
    assert len(world.sender.sent) == 1


async def test_two_messages_in_the_same_second_keep_their_order(world: World):
    await _recover(world, listed("SM2", "segundo", T0), listed("SM1", "primero", T0))
    assert [m.body for m in world.messages("in")] == ["primero", "segundo"]


async def test_a_turn_that_raises_is_tried_again(world: World, monkeypatch):
    async def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("database is locked")

    with monkeypatch.context() as patch:
        patch.setattr("screening.inbound.run_stored_turn", broken)
        await world.post(inbound())
    assert world.sender.sent == []
    world.clock.advance(timedelta(minutes=world.settings.stalled_turn_retry_minutes[0]))
    senders = world.processor.senders
    await run_tick(world.engine, world.settings, world.clock, senders, world.gateway)
    assert len(world.sender.sent) == 1


async def test_shutdown_waits_for_a_running_turn_but_not_for_ever(engine, settings):
    world = World(engine, settings, gateway=BlockingGateway())
    assert isinstance(world.gateway, BlockingGateway)
    async with world.processor.lifespan():
        await world.post(inbound(), drain=False)
        asyncio.get_running_loop().call_later(0.05, world.gateway.release.set)
    assert len(world.messages("out")) == 1  # sent and saved, so a restart won't send it again

    hurried = make_settings(shutdown_drain_seconds=0.05)
    stuck = World(engine, hurried, gateway=BlockingGateway())
    async with stuck.processor.lifespan():
        await stuck.post(inbound("SM2", "¿sigues ahí?"), drain=False)
    assert len(stuck.messages("out")) == 1  # left for the next start


async def test_media_twilio_failed_to_delete_is_tried_again(world: World):
    media_path = "/2010-04-01/Accounts/ACtest/Messages/SM5/Media"
    healthy = False

    def media(request: httpx.Request) -> httpx.Response:
        if not healthy:
            return httpx.Response(503, json={"code": 20503})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"media_list": [{"sid": "ME1"}]})

    world.twilio.routes[("GET", media_path + ".json")] = media
    world.twilio.routes[("DELETE", media_path + "/ME1.json")] = media
    await world.post(inbound("SM5", "", NumMedia="1", MediaContentType0="image/jpeg"))
    assert world.messages("in")[0].media_deleted_at is None

    healthy = True
    await world.processor.delete_leftover_media()
    assert [r.url.path for r in world.twilio.requests if r.method == "DELETE"] == [
        media_path + "/ME1.json"
    ]
    assert world.messages("in")[0].media_deleted_at == T0

    calls = len(world.twilio.requests)
    await world.processor.delete_leftover_media()  # done, so nothing is asked again
    assert len(world.twilio.requests) == calls


async def test_media_already_gone_from_twilio_counts_as_deleted(world: World):
    await world.post(inbound("SM5", "", NumMedia="1"))  # the fake answers 404 to unknown paths
    assert world.messages("in")[0].media_deleted_at == T0


def _whole_database(engine) -> str:
    """Every value in every table, as text."""
    with engine.connect() as connection:
        return "\n".join(
            str(tuple(row))
            for table in SQLModel.metadata.sorted_tables
            for row in connection.execute(table.select())
        )


async def test_a_typed_id_number_is_never_stored_or_sent_to_the_model(world: World, caplog):
    with session_scope(world.engine) as session:
        checkpoints.put(session, CATCH_UP_JOB, T0)
    await world.post(inbound("SM1", "Soy español, mi DNI es 00000000T"))  # the webhook
    page = {"messages": [listed("SM2", "y el NIE X1234567L", T0 + timedelta(minutes=2))],
            "next_page_uri": None}  # fmt: skip
    world.twilio.routes[("GET", MESSAGES_PATH)] = lambda _r: httpx.Response(200, json=page)
    await catch_up(world.processor, world.twilio.client(world.settings),
                   now=T0 + timedelta(minutes=5))  # the catch-up job  # fmt: skip
    await world.processor.drain()

    assert [m.body for m in world.messages("in")] == [
        "Soy español, mi DNI es [ID number removed]", "y el NIE [ID number removed]",
    ]  # fmt: skip
    assert len(world.gateway.extract_requests) == 2
    seen = f"{world.gateway.extract_requests} {world.gateway.reply_requests}"
    for number in ("00000000", "1234567L"):
        assert number not in _whole_database(world.engine)
        assert number not in seen
        assert number not in caplog.text
    assert all("enlace seguro" in m.body for m in world.messages("out"))


async def test_catch_up_follows_every_page(world: World):
    with session_scope(world.engine) as session:
        checkpoints.put(session, CATCH_UP_JOB, T0)
    pages = iter([
        {"messages": [listed("SM2", "dos", T0 + timedelta(minutes=2))],
         "next_page_uri": MESSAGES_PATH + "?PageToken=PA1"},
        {"messages": [listed("SM1", "uno", T0 + timedelta(minutes=1))], "next_page_uri": None},
    ])  # fmt: skip
    world.twilio.routes[("GET", MESSAGES_PATH)] = lambda _r: httpx.Response(200, json=next(pages))
    result = await catch_up(world.processor, world.twilio.client(world.settings),
                            now=T0 + timedelta(minutes=5))  # fmt: skip
    await world.processor.drain()
    assert result.listed == 2
    assert [m.twilio_sid for m in world.messages("in")] == ["SM1", "SM2"]


async def test_a_turn_that_raises_gets_one_chain_of_retries(world: World, monkeypatch):
    """Both places that can queue a retry run here; only one row may come out of it."""
    runs = 0

    async def broken(*_args: Any, **_kwargs: Any) -> None:
        nonlocal runs
        runs += 1
        raise RuntimeError("database is locked")

    monkeypatch.setattr("screening.conversation.run_turn", broken)
    await world.post(inbound())
    assert len(_due(world, "stall_retry")) == 1
    delays = world.settings.stalled_turn_retry_minutes
    for _ in range(len(delays) + 3):
        world.clock.advance(timedelta(minutes=max(delays)))
        await run_tick(world.engine, world.settings, world.clock, world.processor.senders,
                       world.gateway)  # fmt: skip
    assert runs == 1 + len(delays)
    assert len(world.sender.sent) == 1  # "a recruiter will message you", once
    assert _candidate(world).flags == ["system_stalled"]


async def test_a_yes_found_late_only_answers_the_question_it_was_sent_after(world: World):
    def asked() -> str | None:
        last = world.gateway.extract_requests[-1].asked
        return last["id"] if last else None

    await world.post(inbound("SM1", "hola"))
    world.gateway.extractions.append(ex(full_name=NAME))
    await world.post(inbound("SM2", NAME))  # asked their age
    world.clock.advance(timedelta(minutes=2))
    lost_yes = world.clock.now()  # the webhook missed this one, so they sent it again
    world.clock.advance(timedelta(minutes=2))
    world.gateway.extractions.append(ex(age_18_plus=True))
    await world.post(inbound("SM4", "Sí"))  # asked about the right to work
    world.clock.advance(timedelta(minutes=2))
    await _recover(world, listed("SM3", "Sí", lost_yes), now=world.clock.now())
    assert asked() is None
    # Found late too, but sent after that question: it counts.
    await _recover(world, listed("SM5", "Sí", world.clock.now() - timedelta(minutes=1)),
                   now=world.clock.now())  # fmt: skip
    assert asked() == "right_to_work"
