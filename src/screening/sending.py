"""Every outbound message goes through one sender interface
(docs/decisions/sender-interface-and-simulated-templates.md).

    inside the 24 h window ──► text sender   TwilioSender (``text_sender: twilio``), or
                                             RecordingSender in tests and evals
    after it, a template   ──► SimulatedTemplateSender while ``simulated_templates`` is on

    a made-up sample candidate ──► nobody, whichever was picked. ``send_safely`` stops there

Which one is used is decided from our own clock, not Twilio's, so a test clock jump routes a
nudge to the simulated sender exactly as a real day would.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol

from screening.settings import Settings

log = logging.getLogger(__name__)

# How our templates write a placeholder. Nothing we send has a reason to look like this.
_UNFILLED_RE = re.compile(r"\{[a-z_]{1,40}\}")

SendStatus = Literal["sent", "simulated", "recorded", "sample", "failed"]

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


@dataclass
class SimulatedTemplateSender:
    """Logs a template with its category and price instead of sending it. The sandbox only
    allows Twilio's own templates, so ours can't really go out."""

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
        return Delivery(message.text, result, blocked=blocked is not None)
    try:
        result = await sender.send(message)
    except Exception as exc:
        result = SendResult(status="failed", sent_via=sender.name, error=type(exc).__name__)
    return Delivery(message.text, result, blocked=blocked is not None)


@dataclass
class Senders:
    """The senders the app runs with, and the rule for picking one."""

    text: Sender
    template: Sender

    def pick(self, message: Outbound, window_open: bool) -> Sender | None:
        """None means the message can't go: free text after the window has closed."""
        if message.template is not None:
            return self.template
        return self.text if window_open else None
