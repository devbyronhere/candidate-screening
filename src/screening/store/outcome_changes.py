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
    now. ``save_state`` logs each status move, but the one in between is only "in progress". The
    same outcome again is no change: a slip put right, or the stores asked again. STOP before the
    new outcome keeps the last one, which is logged as ``outcome_kept``."""
    told = before.progress.outcome_told
    was = before.outcome() if told else before.progress.outcome_before_change
    if was is None or not after.progress.outcome_told:
        return
    now = after.outcome()
    reason = now.reason.value if now.reason else None
    if now != was:
        detail = {"from": was.status.value, "to": now.status.value, "reason": reason}
        log_event(session, clock, "agent", "outcome_changed", row.id, detail)
    elif not told and after.progress.opted_out and not before.progress.opted_out:
        detail = {"status": now.status.value, "reason": reason}
        log_event(session, clock, "agent", "outcome_kept", row.id, detail)
