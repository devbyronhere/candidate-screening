"""A stand-in until recruiters can sign off in the portal: no decision can be made yet, so nobody
has one. The sign-off code brings the real ``has_decided``, with this name and these arguments.
Point ``store/outcome_changes.py`` at that one then, and delete this file."""

from __future__ import annotations

from sqlmodel import Session


def has_decided(session: Session, candidate_id: int) -> bool:
    """Whether a recruiter has ever decided on this candidate."""
    return False
