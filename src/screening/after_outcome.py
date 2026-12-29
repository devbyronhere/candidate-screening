"""Someone writes after their outcome: what a recruiter needs to see, and what a rejected candidate
hears back (docs/decisions/human-sign-off-on-outcomes.md). The chat turn calls ``follow_up``.

    rejected and told ──► new message ──► back to To review, "a recruiter will look again", once
                     ├──► a question  ──► back to To review, the contact address, every time
                     └──► STOP, or only "ok", "no" or "thanks" ──► the turn's own reply

The notice promises a second look, so it has to happen whatever they write, not only when an
answer changed. ``screening.stall_retry`` does the same for a message the model couldn't read."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.engine import Engine

from screening.agent.machine import OUTCOME_CHANGED_FLAG, Inbound
from screening.agent.state import CandidateState
from screening.agent.turn import TurnResult
from screening.agent.wording import Wording
from screening.db import session_scope
from screening.settings import Settings
from screening.store import sign_offs
from screening.text import fold

# The answers the outcome rests on, saved with each decision so a later change can be shown.
_ANSWERS = (
    "age_18_plus", "right_to_work", "postcode", "own_vehicle", "vehicle_type", "licence_held",
    "licence_class", "licence_years_held", "insured_for_rider", "start_date",
)  # fmt: skip


def answers_of(state: CandidateState) -> dict[str, Any]:
    fields = state.fields.model_dump(mode="json")
    return {name: fields[name] for name in _ANSWERS}


def follow_up(
    engine: Engine,
    candidate_id: int,
    before: CandidateState,
    inbound: Inbound,
    result: TurnResult,
    settings: Settings,
    *,
    retried: bool,
) -> None:
    """Finish a turn that came after the outcome. Changes ``result`` in place, before it's sent.
    ``retried`` is a message the model couldn't read at first: they're flagged for it already, and
    haven't heard anything about it yet."""
    if result.stalled:
        return
    _keep_first_answers(before, result.state)
    if not before.progress.outcome_told:
        return
    if result.state.progress.opted_out or _nothing_new(inbound, result, settings):
        return
    with session_scope(engine) as session:
        if not sign_offs.heard_no(session, candidate_id):
            return
    _answer_after_notice(result, settings, retried)


def _keep_first_answers(before: CandidateState, state: CandidateState) -> None:
    """A draft has no decision to compare with, so remember what it was drafted on, until there's a
    new outcome that fits their answers. While the chat is open again too: STOP before the new
    outcome leaves a recruiter with the old one."""
    if state.progress.outcome_told and OUTCOME_CHANGED_FLAG not in state.flags:
        state.progress.answers_before_change = None
    elif before.progress.outcome_told and state.progress.answers_before_change is None:
        state.progress.answers_before_change = answers_of(before)


def only_acknowledges(text: str, settings: Settings) -> bool:
    """Whether a message is only "ok", "no", "thanks" and the like, with nothing for a recruiter."""
    said = fold(text)
    if any(c.isdigit() or c == "?" for c in said):
        return False
    return set(re.findall(r"[^\W_]+", said)) <= set(settings.acknowledgement_words)


def _nothing_new(inbound: Inbound, result: TurnResult, settings: Settings) -> bool:
    if result.applied is None or inbound.pin is not None or inbound.media_count:
        return False
    if set(result.applied.learned) - {"keep_me"} or result.questions:
        return False
    # Never by the keep-me answer alone: "no, look again" answers it and asks for more.
    return inbound.button_id is not None or only_acknowledges(inbound.text, settings)


def _answer_after_notice(result: TurnResult, settings: Settings, retried: bool) -> None:
    state = result.state
    lines: list[str] = []
    only_asks = bool(result.questions) and not (result.applied and result.applied.learned)
    if not only_asks and (retried or sign_offs.WROTE_FLAG not in state.flags):
        state.add_flag(sign_offs.WROTE_FLAG)
        lines.append("after_notice.look_again")
    if result.questions:
        state.add_flag(sign_offs.ASKED_FLAG)
        lines.append("after_notice.contact")
    if not lines:
        return  # they've heard it already
    w = Wording.default()
    said = [
        w.text(key, state.language, state.country, contact=settings.rejection_contact_email)
        for key in lines
    ]
    result.text = " ".join([result.opening, *said]).strip()
    result.buttons = []
    # Any question the turn's own reply asked isn't in this one, so a "sí" can't answer it.
    state.last_step = "done"
