"""Inbound WhatsApp messages from Twilio, after the webhook has checked the signature: parse,
store once per MessageSid, then run the turn in the background
(docs/decisions/twilio-webhook-ack-then-reply.md).

    webhook ─┐                                  ┌─► delete any photos or voice notes from Twilio
    catch-up ├─► store_inbound ─► message id ───┤
    web chat ┘   (a repeat SID stops here)       └─► run_stored_turn (lock, model, reply)

The demo web chat (screening.web.chat) takes the same path, with its own random address and
message ids in place of Twilio's.

The catch-up job lists recent inbound messages from Twilio and feeds any SID we haven't stored
through the same path, so messages that arrived while we were down still get an answer. Its loop
also deletes any photo or voice note the first try left at Twilio.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine, Iterable
from contextlib import AbstractAsyncContextManager, asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.engine import Engine

from screening.agent.gateway import ModelGateway
from screening.agent.machine import Inbound
from screening.agent.nudges import window_open
from screening.clock import Clock, SystemClock
from screening.conversation import run_stored_turn, store_inbound
from screening.db import session_scope
from screening.sending import Senders
from screening.settings import Settings
from screening.store import candidates as store
from screening.store import checkpoints, due
from screening.twilio_api import TwilioClient, TwilioMessage
from screening.vocab import MediaKind

log = logging.getLogger(__name__)

CATCH_UP_JOB = "inbound_catch_up"
WHATSAPP_PREFIX = "whatsapp:"


@dataclass(frozen=True)
class ParsedInbound:
    sid: str
    phone: str
    inbound: Inbound


def parse_webhook(params: dict[str, str]) -> ParsedInbound | None:
    """Read Twilio's inbound fields. None for anything that isn't a WhatsApp message, such as
    a status callback. Media links are never read: only how many there were, and their type."""
    sid = params.get("MessageSid") or params.get("SmsMessageSid")
    phone = params.get("From", "")
    if not sid or not phone.startswith(WHATSAPP_PREFIX):
        return None
    inbound = Inbound(
        text=params.get("Body", ""),
        button_id=params.get("ButtonPayload") or None,
        pin=_pin(params.get("Latitude"), params.get("Longitude")),
        media_count=(media_count := _count(params.get("NumMedia"))),
        media_kind=_media_kind(params.get("MediaContentType0")) if media_count else None,
    )
    return ParsedInbound(sid=sid, phone=phone, inbound=inbound)


def _media_kind(content_type: str | None) -> MediaKind:
    """What kind of file it is, from its type only, so the reply can say the right thing.
    WhatsApp sends one file per message. Its stickers are WebP, which its photos never are.
    Twilio's message list, which the catch-up job reads, gives no type: that's "other"."""
    kind = (content_type or "").lower()
    if kind.startswith("audio/"):
        return "voice"
    if kind.startswith(("image/", "application/")) and kind != "image/webp":
        return "document"
    return "other"


def _pin(lat: str | None, lon: str | None) -> tuple[float, float] | None:
    if not lat or not lon:
        return None
    try:
        return float(lat), float(lon)
    except ValueError:
        return None


def _count(raw: str | None) -> int:
    try:
        return max(int(raw or 0), 0)
    except ValueError:
        return 0


@dataclass
class InboundProcessor:
    """Stores inbound messages and runs their turns in the background. One per app."""

    engine: Engine
    settings: Settings
    clock: Clock
    gateway: ModelGateway
    senders: Senders
    client: TwilioClient | None = None
    _tasks: set[asyncio.Task[None]] = field(default_factory=set)
    _answering: set[int] = field(default_factory=set)  # ids of messages whose turn is running

    def is_answering(self, message_ids: Iterable[int | None]) -> bool:
        """Whether a turn is running for any of these, for the web chat's typing dots."""
        return not self._answering.isdisjoint(message_ids)

    def store(self, parsed: ParsedInbound, sent_at: datetime | None = None) -> int | None:
        """Store the message; None if this SID was stored before (a retry or a duplicate).
        ``sent_at`` is for a message found late, on this processor's clock."""
        return store_inbound(
            self.engine, phone=parsed.phone, inbound=parsed.inbound, twilio_sid=parsed.sid,
            settings=self.settings, clock=self.clock, sent_at=sent_at,
        )  # fmt: skip

    def start(self, message_id: int, parsed: ParsedInbound) -> None:
        """Run the turn, and delete any media, without waiting for either."""
        if self._window_open(message_id):
            self._answering.add(message_id)
            self._spawn(self._turn(message_id))
        else:
            # Found too late to answer: free text can't go any more. The retry path knows what
            # to do with a closed window, it flags the candidate for a recruiter.
            self._queue_retry(message_id, self.clock.now())
        if parsed.inbound.media_count and self.settings.delete_inbound_media:
            self._spawn(self._delete_media(parsed.sid))

    async def delete_leftover_media(self) -> None:
        """Try again for photos and voice notes whose delete failed or never ran."""
        if not self.settings.delete_inbound_media:
            return
        with session_scope(self.engine) as session:
            sids = store.media_to_delete(session)
        for sid in sids:
            await self._delete_media(sid)

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        """A shutdown hook: give running turns ``shutdown_drain_seconds`` to finish, so a reply
        that went out is saved too. One that doesn't make it runs again at the next start."""
        yield
        try:
            async with asyncio.timeout(self.settings.shutdown_drain_seconds):
                await self.drain()
        except TimeoutError:
            log.warning("shut down with turns still running; they run again at the next start")

    async def drain(self) -> None:
        """Wait for every background task, including any they start. For tests and shutdown."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)  # keep a reference, or the task can be collected mid-turn
        task.add_done_callback(self._tasks.discard)

    async def _turn(self, message_id: int) -> None:
        try:
            await run_stored_turn(
                self.engine, message_id, gateway=self.gateway, senders=self.senders,
                settings=self.settings, clock=self.clock,
            )  # fmt: skip
        except Exception as exc:
            # The type and the row id only: an error's text can quote what the candidate wrote.
            log.error("background turn failed for message %s: %s", message_id, type(exc).__name__)
            delays = self.settings.stalled_turn_retry_minutes
            if delays:
                self._queue_retry(message_id, self.clock.now() + timedelta(minutes=delays[0]))
        finally:
            self._answering.discard(message_id)

    def _window_open(self, message_id: int) -> bool:
        with session_scope(self.engine) as session:
            message = store.get_message(session, message_id)
            candidate = store.get_candidate(session, message.candidate_id)
            return window_open(candidate.last_inbound_at, self.clock.now(), self.settings)

    def _queue_retry(self, message_id: int, due_at: datetime) -> None:
        """Leave the message to the scheduler, as if its turn had stalled. ``run_stored_turn``
        queues its own retry when a turn raises, so this only adds one if that failed too."""
        try:
            with session_scope(self.engine) as session:
                candidate_id = store.get_message(session, message_id).candidate_id
                waiting = due.pending_stall_retries(session, candidate_id)
                if store.turn_ran(session, message_id) or any(
                    int(item.payload["message_id"]) == message_id for item in waiting
                ):
                    return
                due.add_stall_retry(session, candidate_id, message_id=message_id, attempt=1,
                                    stalled_at=self.clock.now(), due_at=due_at)  # fmt: skip
        except Exception as exc:
            log.error("no retry queued for message %s: %s", message_id, type(exc).__name__)

    async def _delete_media(self, sid: str) -> None:
        if self.client is None:
            return
        try:
            deleted = await self.client.delete_media(sid)
            with session_scope(self.engine) as session:
                store.mark_media_deleted(session, sid, self.clock)
            log.info("deleted %s media item(s) from an inbound message", deleted)
        except Exception as exc:
            # Still marked as there, so ``delete_leftover_media`` tries again.
            log.error("could not delete inbound media: %s", type(exc).__name__)


# --- The catch-up job ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CatchUpResult:
    listed: int
    stored: list[int]  # ids of messages that were missing and are now stored
    first_run: bool = False


async def catch_up(
    processor: InboundProcessor, client: TwilioClient, *, now: datetime
) -> CatchUpResult:
    """Store and answer any recent inbound message Twilio has that we don't. Idempotent: a SID
    already stored is skipped, so it can run any number of times.

    ``now`` is real time, since Twilio's timestamps are. The very first run only sets the
    checkpoint, so a fresh database never replays a Twilio account's older history.
    """
    settings, engine = processor.settings, processor.engine
    with session_scope(engine) as session:
        last = checkpoints.get(session, CATCH_UP_JOB)
    if last is None:
        with session_scope(engine) as session:
            checkpoints.put(session, CATCH_UP_JOB, now)
        return CatchUpResult(listed=0, stored=[], first_run=True)

    since = last - timedelta(minutes=settings.inbound_reconcile_overlap_minutes)
    listed: list[TwilioMessage] = [
        m async for m in client.list_inbound(settings.twilio_whatsapp_from, since)
    ]
    stored: list[int] = []
    # Twilio's times are real; ours may be a test clock running ahead.
    ahead = processor.clock.now() - now
    # Oldest first, so a candidate's messages are answered in the order they were sent. Twilio
    # lists newest first and dates to the second, so reversing keeps the order within a second.
    for message in sorted(reversed(listed), key=lambda m: m.sent_at or now):
        fields = {
            "MessageSid": message.sid,
            "From": message.from_,
            "Body": message.body,
            "NumMedia": str(message.num_media),
        }
        parsed = parse_webhook(fields)
        if parsed is None:
            continue
        sent_at = message.sent_at + ahead if message.sent_at else None
        message_id = processor.store(parsed, sent_at)  # None for a SID we already have
        if message_id is not None:
            stored.append(message_id)
            processor.start(message_id, parsed)
    with session_scope(engine) as session:
        checkpoints.put(session, CATCH_UP_JOB, now)
    if stored:
        log.info("catch-up stored %s missed inbound message(s)", len(stored))
    return CatchUpResult(listed=len(listed), stored=stored)


def catch_up_lifespan(
    processor: InboundProcessor, client: TwilioClient
) -> Callable[[], AbstractAsyncContextManager[None]]:
    """A start-up and shutdown hook: catch up at once, then every ``inbound_reconcile_minutes``.
    Its own loop rather than a scheduler job: it needs no due rows and no test clock."""
    interval = processor.settings.inbound_reconcile_minutes * 60

    async def loop() -> None:
        while True:
            try:
                await catch_up(processor, client, now=SystemClock().now())
            except Exception as exc:
                log.error("inbound catch-up failed: %s", type(exc).__name__)
            try:
                await processor.delete_leftover_media()
            except Exception as exc:
                log.error("leftover media not checked: %s", type(exc).__name__)
            await asyncio.sleep(interval)

    @asynccontextmanager
    async def lifespan() -> AsyncIterator[None]:
        task = asyncio.create_task(loop())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    return lifespan
