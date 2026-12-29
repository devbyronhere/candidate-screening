"""Someone writes after their outcome: what a recruiter needs to see, and what a rejected candidate
hears back (docs/decisions/human-sign-off-on-outcomes.md). The chat turn calls ``follow_up``.

    rejected and told ──► new message ──► back to To review, "a recruiter will look again", once
                     ├──► a question  ──► back to To review, the contact address, every time
                     └──► STOP, "ok", "thanks", an answer to keep-me ──► the turn's own reply

The notice promises a second look, so it has to happen whatever they write, not only when an
answer changed."""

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
) -> None:
    """Finish a turn that came after the outcome. Changes ``result`` in place, before it's sent."""
    if result.stalled or not before.progress.outcome_told:
        return
    _keep_first_answers(before, result.state)
    if result.state.progress.opted_out or _nothing_new(before, inbound, result, settings):
        return
    with session_scope(engine) as session:
        if not sign_offs.heard_no(session, candidate_id):
            return
    _answer_after_notice(inbound, result, settings)


def _keep_first_answers(before: CandidateState, state: CandidateState) -> None:
    """A draft has no decision to compare with, so remember what it was drafted on."""
    changed = OUTCOME_CHANGED_FLAG in state.flags
    if not changed:
        state.progress.answers_before_change = None
    elif state.progress.answers_before_change is None:
        state.progress.answers_before_change = answers_of(before)


def _nothing_new(
    before: CandidateState, inbound: Inbound, result: TurnResult, settings: Settings
) -> bool:
    if result.applied is None or inbound.pin is not None or inbound.media_count:
        return False
    if set(result.applied.learned) - {"keep_me"} or result.questions:
        return False
    answered_keep_me = before.last_step == "keep_me" and not result.state.progress.keep_me_pending
    if inbound.button_id is not None or answered_keep_me:
        return True
    said = fold(inbound.text)
    if any(c.isdigit() or c == "?" for c in said):
        return False
    return set(re.findall(r"[^\W_]+", said)) <= set(settings.acknowledgement_words)


def _answer_after_notice(inbound: Inbound, result: TurnResult, settings: Settings) -> None:
    state = result.state
    lines: list[str] = []
    only_asks = bool(result.questions) and not (result.applied and result.applied.learned)
    if not only_asks and sign_offs.WROTE_FLAG not in state.flags:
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
