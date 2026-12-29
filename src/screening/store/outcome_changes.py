"""An answer that changes after the outcome: what it can't undo by itself, and the log of what it
did (docs/decisions/outcomes-and-statuses.md)."""

from __future__ import annotations

from sqlmodel import Session

from screening.agent.state import GATES, CandidateState, Gate
from screening.clock import Clock
from screening.models import Candidate
from screening.store.candidates import log_event
from screening.store.decided import has_decided
from screening.vocab import Status


def held_gates(session: Session, row: Candidate) -> frozenset[Gate]:
    """The gates we hold a document or a recruiter's decision for. When an answer after the outcome
    changes one of these, the status stays and a recruiter sees a flag. Any other is worked out
    again.

    Every gate is held once a recruiter has decided. Uploads plug in here too: return the gates the
    documents on file prove (a licence photo is "licence", a residence card "right_to_work"). Until
    then the one sign of a document is the verified status, which means the required ones are
    in."""
    assert row.id is not None
    held = row.status == Status.VERIFIED or has_decided(session, row.id)
    return frozenset(GATES) if held else frozenset()


def log_changed_outcome(
    session: Session, row: Candidate, before: CandidateState, after: CandidateState, clock: Clock
) -> None:
    """A new outcome after an answer they changed, with the status they had and the one they have
    now. ``save_state`` logs each status move, but the one in between is only "in progress"."""
    told = before.progress.outcome_told
    was = before.status if told else before.progress.status_before_change
    if was is None or not after.progress.outcome_told:
        return
    if told and (before.status, before.reasons, before.ready_by) == (
        after.status, after.reasons, after.ready_by,
    ):  # fmt: skip
        return
    detail = {"from": was.value, "to": after.status.value,
              "reason": after.reason.value if after.reason else None}  # fmt: skip
    log_event(session, clock, "agent", "outcome_changed", row.id, detail)
