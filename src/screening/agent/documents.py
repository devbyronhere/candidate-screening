"""Which documents a qualified candidate uploads before their call
(docs/decisions/licence-upload-before-recruiter.md)."""

from __future__ import annotations

from collections.abc import Collection

from screening.agent.gates import effective_vehicle
from screening.agent.reach import uses_own_vehicle
from screening.agent.rules import work_permit_upload_required
from screening.agent.state import CandidateState
from screening.settings import Settings
from screening.vocab import DocumentKind


def required_documents(state: CandidateState, settings: Settings) -> list[DocumentKind]:
    """In the order the upload page shows them."""
    vehicle = effective_vehicle(state, settings)
    needs_licence = (
        vehicle is None or not settings.licence_rules[state.country][vehicle].none_needed
    )
    own = uses_own_vehicle(state, settings)
    wanted: list[tuple[DocumentKind, bool]] = [
        ("licence", settings.require_licence_upload and needs_licence),
        ("work_permit", bool(work_permit_upload_required(state, settings))),
        ("insurance", settings.require_insurance_upload and own),
        ("registration", settings.require_registration_upload and own),
        ("dgt_proof", settings.require_dgt_proof_upload and state.country == "ES"),
    ]
    return [kind for kind, on in wanted if on]


def missing_documents(
    state: CandidateState, uploaded: Collection[str], settings: Settings
) -> list[DocumentKind]:
    return [kind for kind in required_documents(state, settings) if kind not in uploaded]
