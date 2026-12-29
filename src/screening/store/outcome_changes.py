"""An answer that changes after the outcome: what it can't undo by itself, and the log of what it
did (docs/decisions/outcomes-and-statuses.md)."""

from __future__ import annotations

from sqlmodel import Session

from screening.agent.state import GATES, CandidateState, Gate, ToldOutcome
from screening.clock import Clock
from screening.models import Candidate
from screening.store import sign_offs, uploads
from screening.store.candidates import log_event
from screening.vocab import DocumentKind, Status

# What each document proves.
_PROVES: dict[DocumentKind, Gate] = {
    "licence": "licence",
    "dgt_proof": "licence",
    "work_permit": "right_to_work",
    "insurance": "insurance",
    "registration": "vehicle",
}


def held_gates(session: Session, row: Candidate) -> frozenset[Gate]:
    """The gates we hold a document or a recruiter's decision for. When an answer after the outcome
    changes one of these, the status stays and a recruiter sees a flag. Any other is worked out
    again.

    Each document on file holds the gate it proves. Every gate is held once a recruiter has decided,
    and once they're verified: their documents are in and they may have a call booked."""
    assert row.id is not None
    if row.status == Status.VERIFIED or sign_offs.has_decided(session, row.id):
        return frozenset(GATES)
    on_file = uploads.uploaded_kinds(session, row.id, row.country)
    return frozenset(gate for kind, gate in _PROVES.items() if kind in on_file)


def _as_told(outcome: ToldOutcome) -> ToldOutcome:
    """They only ever hear that they're qualified, and never the word verified."""
    if outcome.status is Status.VERIFIED:
        return outcome.model_copy(update={"status": Status.QUALIFIED})
    return outcome


def log_changed_outcome(
    session: Session, row: Candidate, before: CandidateState, after: CandidateState, clock: Clock
) -> None:
    """A new outcome after an answer they changed, with the status they had and the one they have
    now. ``save_state`` logs each status move, but the one in between is only "in progress". The
    same outcome again is no change: a slip put right, or the stores asked again. Nor is verified
    after qualified, which is about documents. STOP before the new outcome keeps the last one, which
    is logged as ``outcome_kept``."""
    told = before.progress.outcome_told
    was = before.outcome() if told else before.progress.outcome_before_change
    if was is None or not after.progress.outcome_told:
        return
    now = after.outcome()
    reason = now.reason.value if now.reason else None
    if _as_told(now) != _as_told(was):
        detail = {"from": was.status.value, "to": now.status.value, "reason": reason}
        log_event(session, clock, "agent", "outcome_changed", row.id, detail)
    elif not told and after.progress.opted_out and not before.progress.opted_out:
        detail = {"status": now.status.value, "reason": reason}
        log_event(session, clock, "agent", "outcome_kept", row.id, detail)
