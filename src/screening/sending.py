"""Every outbound message goes through one sender interface
(docs/decisions/sender-interface-and-simulated-templates.md).

    inside the 24 h window ──► text sender   TwilioSender (``text_sender: twilio``), or
                                             RecordingSender in tests and evals
    after it, a template   ──► SimulatedTemplateSender while ``simulated_templates`` is on

    a web chat candidate       ──► WebChatSender instead of the text sender, never Twilio
    a made-up sample candidate ──► nobody, whichever was picked. ``send_safely`` stops there

``Senders.pick`` is the one place that chooses, from the channel stored on the candidate. Inside
or outside the window is decided from our own clock, not Twilio's, so a test clock jump routes a
nudge to the simulated sender exactly as a real day would.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal, Protocol

from screening.settings import Settings
from screening.vocab import WEB_CHAT

log = logging.getLogger(__name__)

# How a web chat's address starts, so it can't be taken for a phone number.
WEB_ADDRESS_PREFIX = "web:"

# How our templates write a placeholder. Nothing we send has a reason to look like this.
_UNFILLED_RE = re.compile(r"\{[a-z_]{1,40}\}")


def has_gap(text: str) -> bool:
    """Whether a message still has a placeholder nothing filled in."""
    return _UNFILLED_RE.search(text) is not None


# "unknown": the connection dropped halfway, so it may have gone. Only a sign-off tells it apart
# from "failed", since only a rejection is worth a person checking.
SendStatus = Literal["sent", "simulated", "recorded", "sample", "failed", "unknown"]

# The status and ``sent_via`` of a message to a made-up candidate: stored, never sent.
SAMPLE: Literal["sample"] = "sample"


@dataclass(frozen=True)
class Button:
    """One quick-reply button: the id comes back as Twilio's ``ButtonPayload`` when tapped."""

    id: str
    label: str


@dataclass(frozen=True)
class Outbound:
    to: str
    text: str
    template: str | None = None  # set for a template message
    category: str | None = None  # Meta's template category, e.g. utility
    # Quick replies, built by code from the step's options. A sender that can't show them
    # sends the labels in the text instead (interactive-messages-with-text-fallback.md).
    buttons: tuple[Button, ...] = ()


@dataclass(frozen=True)
class SendResult:
    status: SendStatus
    sent_via: str
    cost_usd: float | None = None
    provider_id: str | None = None
    error: str | None = None


# Errors from before a request left us, by type name.
_NEVER_LEFT = frozenset({"ConnectError", "ConnectTimeout", "PoolTimeout"})
_SERVER_ERROR_RE = re.compile(r"twilio_5\d\d")  # its own error codes have five digits


def may_have_gone(result: SendResult) -> bool:
    """Whether a failed send could still have reached the candidate. Twilio refusing it is a clear
    no, and so is never connecting. A connection that dropped while we waited for the answer, or a
    server error, isn't: Twilio may have taken the message."""
    error = result.error or ""
    if result.status != "failed" or error in _NEVER_LEFT:
        return False
    return not error.startswith("twilio_") or _SERVER_ERROR_RE.fullmatch(error) is not None


@dataclass(frozen=True)
class LoggedMessage:
    """A message we sent, as the provider's own log has it."""

    body: str
    status: str
    created_at: datetime


class MessageLog(Protocol):
    """The provider's record of what it took from us, which outlives a send that was cut off."""

    async def sent_to(self, to: str) -> list[LoggedMessage]: ...


class Sender(Protocol):
    name: str

    async def send(self, message: Outbound) -> SendResult: ...


@dataclass
class RecordingSender:
    """Keeps every message in memory and pretends it went. Used until Twilio is wired in, in
    tests and in scripted evals. Its sends show in the transcript as ``recorded``."""

    name: str = "recorded"
    sent: list[Outbound] = field(default_factory=list)

    async def send(self, message: Outbound) -> SendResult:
        self.sent.append(message)
        return SendResult(status="recorded", sent_via=self.name)


class WebChatSender:
    """Free text to a candidate on the web chat page. The page reads the stored transcript, and
    every message is stored right after its send, so there's nothing more to do here."""

    name = "web"

    async def send(self, message: Outbound) -> SendResult:
        return SendResult(status="sent", sent_via=self.name)


@dataclass
class SimulatedTemplateSender:
    """Logs a template with its category and price instead of sending it, since no
    real template sender is built."""

    settings: Settings
    name: str = "simulated_template"
    sent: list[Outbound] = field(default_factory=list)

    async def send(self, message: Outbound) -> SendResult:
        if message.template is None or message.category is None:
            raise ValueError("SimulatedTemplateSender only sends templates")
        self.sent.append(message)
        cost = self.settings.template_cost_usd[message.category]
        return SendResult(status="simulated", sent_via=self.name, cost_usd=cost)


@dataclass(frozen=True)
class Delivery:
    """What ``send_safely`` did: the text that really went out, and the sender's result."""

    text: str
    result: SendResult
    blocked: bool = False  # the message had an unfilled placeholder, so ``safe_text`` went
    buttons: tuple[Button, ...] = ()


async def send_safely(
    sender: Sender, message: Outbound, *, is_sample: bool, safe_text: str
) -> Delivery:
    """The one way out to a candidate.

    ``is_sample`` is the candidate's own mark: a made-up number could belong to someone, so for
    them no sender is called at all.

    A message that still has an unfilled placeholder is a bug, and must never be seen: the
    pre-written ``safe_text`` goes instead, without its buttons. A send error becomes a failed
    result, so one bad send never stops a turn or a tick. The error is kept as its type name
    only, never the message text."""
    blocked = _UNFILLED_RE.search(message.text)
    if blocked:
        log.error("a message had an unfilled placeholder, safe wording sent: %s", blocked.group())
        message = replace(message, text=safe_text, buttons=())
    if is_sample:
        result = SendResult(status=SAMPLE, sent_via=SAMPLE)
        return Delivery(message.text, result, blocked is not None, message.buttons)
    try:
        result = await sender.send(message)
    except Exception as exc:
        result = SendResult(status="failed", sent_via=sender.name, error=type(exc).__name__)
    return Delivery(message.text, result, blocked is not None, message.buttons)


@dataclass
class Senders:
    """The senders the app runs with, and the rule for picking one."""

    text: Sender
    template: Sender
    log: MessageLog | None = None  # None when no WhatsApp account is connected
    web: Sender = field(default_factory=WebChatSender)

    def pick(self, message: Outbound, window_open: bool, channel: str) -> Sender | None:
        """``channel`` is the candidate's own, as stored. None means the message can't go: free
        text after the window has closed."""
        if message.to.startswith(WEB_ADDRESS_PREFIX) != (channel == WEB_CHAT):
            raise ValueError("the address belongs to the other channel")
        if message.template is not None:
            return self.template  # simulated on both channels, as no real one is built
        if not window_open:
            return None
        return self.web if channel == WEB_CHAT else self.text
