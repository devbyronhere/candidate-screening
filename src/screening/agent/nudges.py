"""When to nudge a silent candidate, worked out from their last message and the settings.

Pure functions, no database (docs/decisions/journey-order-booking-and-reprompts.md):

    last message ─► window opens ─────────── 24 h ───────────► window closes
                     │ +60 min: free nudge      -2 h: last free  │ +1 h: one paid template
                     └──────────── in_window_nudges ─────────────┘└ outside_window_nudges ┘

A new message from the candidate opens a new window, so the plan is thrown away and made again.
Whether a nudge is still wanted is checked again when it falls due, because the candidate may
have finished or opted out in between.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from screening.agent.state import CandidateState
from screening.agent.steps import OPTIONAL_STEPS
from screening.settings import Settings
from screening.vocab import UTILITY, Status

Phase = Literal["in_window", "outside_window"]


@dataclass(frozen=True)
class PlannedNudge:
    rule_id: str
    phase: Phase
    due_at: datetime
    template: str | None = None
    category: str | None = None


def window_closes_at(last_inbound_at: datetime, settings: Settings) -> datetime:
    return last_inbound_at + timedelta(hours=settings.whatsapp_window_hours)


def window_open(last_inbound_at: datetime | None, now: datetime, settings: Settings) -> bool:
    return last_inbound_at is not None and now < window_closes_at(last_inbound_at, settings)


def stage(state: CandidateState) -> str | None:
    """Which stage of the journey the candidate stopped at, for ``reprompt_enabled_by_stage``.
    None is never chased: they're done, or it isn't their turn."""
    if state.progress.opted_out:
        return None
    if state.status is Status.IN_PROGRESS:
        return "required_questions"
    if state.status is Status.QUALIFIED and state.progress.upload_link_sent:
        return "uploads"  # with no link to use, there's nothing to chase them for
    if state.status is Status.VERIFIED and state.last_step == "booking":
        # With no times to offer, a recruiter writes, so it isn't their turn.
        return "booking" if state.progress.call_slots_offered else None
    if state.status is Status.VERIFIED and state.last_step in OPTIONAL_STEPS:
        return "optional_questions"
    return None


def may_have_said_stop(state: CandidateState) -> bool:
    """A message of theirs is unread, or we've just given up on one, so nothing goes unprompted."""
    return bool(state.progress.unread_tries) or state.progress.wait_for_them


def plan_nudges(
    state: CandidateState,
    last_inbound_at: datetime,
    settings: Settings,
    replied_at: datetime | None = None,
) -> list[PlannedNudge]:
    """Every nudge to send if the candidate says nothing more, in time order.

    A message can reach us hours late (the catch-up job). A silence nudge that would already be
    due when we reply is counted from ``replied_at`` instead, or it would land right behind the
    reply.

    None while a message of theirs is unread, or right after giving up on one: it may have asked us
    to stop (docs/decisions/logging-security-privacy.md)."""
    if may_have_said_stop(state):
        return []
    current = stage(state)
    rules = settings.reprompt_enabled_by_stage.get(current) if current else None
    if rules is None:
        return []
    closes = window_closes_at(last_inbound_at, settings)
    planned: list[PlannedNudge] = []
    if rules.in_window:
        for rule in settings.in_window_nudges:
            if rule.after_silence_minutes is not None:
                silence = timedelta(minutes=rule.after_silence_minutes)
                due = last_inbound_at + silence
                if replied_at is not None and due <= replied_at:
                    due = replied_at + silence
            else:
                assert rule.before_close_minutes is not None
                due = closes - timedelta(minutes=rule.before_close_minutes)
            if max(last_inbound_at, replied_at or last_inbound_at) < due < closes:
                planned.append(PlannedNudge(rule.id, "in_window", due))
        if current == "optional_questions":  # once is enough for something they can skip
            planned = sorted(planned, key=lambda n: n.due_at)[:1]
    if rules.outside_window and current == "uploads":
        for hours in settings.upload_reminder_hours:
            due = last_inbound_at + timedelta(hours=hours)
            planned.append(
                PlannedNudge(f"upload_{hours:g}h", "outside_window", due, "upload_reminder",
                             UTILITY)
            )  # fmt: skip
    elif rules.outside_window:
        for rule in settings.outside_window_nudges:
            due = closes + timedelta(minutes=rule.after_close_minutes)
            template = "book_call" if current == "booking" else rule.template
            planned.append(PlannedNudge(rule.id, "outside_window", due, template, rule.category))
    return sorted(planned, key=lambda n: n.due_at)


def still_wanted(state: CandidateState, phase: Phase, settings: Settings) -> bool:
    """Checked again when a nudge falls due: the candidate may have moved on meanwhile."""
    current = stage(state)
    rules = settings.reprompt_enabled_by_stage.get(current) if current else None
    if rules is None:
        return False
    return rules.in_window if phase == "in_window" else rules.outside_window


def returning_after_silence(
    last_inbound_at: datetime | None, now: datetime, settings: Settings
) -> bool:
    """True when the candidate comes back after long enough to need a one-line recap."""
    if last_inbound_at is None:
        return False
    return now - last_inbound_at >= timedelta(minutes=settings.recap_after_silence_minutes)
