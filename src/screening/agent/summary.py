"""The recruiter summary, built by code from stored values (docs/design.md, "At the end").

It has: status and reason, every field, flags, unanswered questions, the ready-by date and the
keep-me answer. Built by code rather than the model, so it can't invent or drop anything, and
it costs nothing to regenerate after every turn.
"""

from __future__ import annotations

from typing import Any

from screening.agent.rules import work_permit_upload_required
from screening.agent.state import CandidateState
from screening.settings import Settings

_FIELD_ORDER = (
    "full_name", "age_18_plus", "right_to_work", "right_to_work_basis", "postcode",
    "stores_chosen", "commute_to", "own_vehicle", "vehicle_type", "licence_held",
    "licence_class", "licence_years_held", "insured_for_rider", "availability",
    "preferred_schedule", "shift_grid", "start_date", "experience_years",
    "experience_platforms", "keep_me",
)  # fmt: skip


def summary_data(state: CandidateState, settings: Settings) -> dict[str, Any]:
    f = state.fields
    fields = f.model_dump(mode="json")
    stores = [d.model_dump(mode="json") for d in f.stores_in_reach]
    return {
        "status": state.status.value,
        "reason": state.reason.value if state.reason else None,
        "reasons": [r.value for r in state.reasons],
        "ready_by": state.ready_by.isoformat() if state.ready_by else None,
        "country": state.country,
        "language": state.language,
        "fields": {name: fields[name] for name in _FIELD_ORDER},
        "stores_in_reach": stores,
        "work_permit_upload_required": work_permit_upload_required(state, settings),
        "flags": list(state.flags),
        "questions_for_recruiter": list(state.memory.deferred_questions),
        "notes": list(state.memory.notes),
        "open_memory": [
            {"id": i.id, "interpretation": i.interpretation, "time_frame": i.time_frame}
            for i in state.memory.items
            if i.status == "open"
        ],
    }


def summary_text(state: CandidateState, settings: Settings) -> str:
    """A short plain-English summary for the portal and the export."""
    d = summary_data(state, settings)
    f = d["fields"]
    lines = [f"{f['full_name'] or 'Name not given'} ({d['country']}, {d['language']})"]
    status = d["status"].replace("_", " ")
    if d["reason"]:
        status += f", {d['reason'].replace('_', ' ')}"
    if d["ready_by"]:
        status += f", ready by {d['ready_by']}"
    lines.append(f"Status: {status}")
    if f["vehicle_type"] or f["own_vehicle"] is False:
        vehicle = f["vehicle_type"] if f["own_vehicle"] else "no own vehicle"
        licence = f", licence {f['licence_class']}" if f["licence_class"] else ""
        lines.append(f"Vehicle: {vehicle}{licence}")
    if f["postcode"]:
        chosen = f["stores_chosen"]
        stores = "all in reach" if chosen == "all" else ", ".join(chosen or []) or "none chosen"
        lines.append(f"Area: {f['postcode']}, stores: {stores}")
    if f["availability"]:
        lines.append(f"Availability: {f['availability']}, {f['preferred_schedule'] or '?'}")
    if f["start_date"]:
        lines.append(f"Start: {f['start_date']}")
    if f["experience_years"] is not None:
        apps = ", ".join(f["experience_platforms"] or [])
        lines.append(
            f"Experience: {f['experience_years']:g} years" + (f" ({apps})" if apps else "")
        )
    if d["flags"]:
        lines.append(f"Flags: {', '.join(d['flags'])}")
    if d["questions_for_recruiter"]:
        lines.append(f"Questions: {'; '.join(d['questions_for_recruiter'])}")
    if f["keep_me"]:
        lines.append(f"Keep for future openings: {f['keep_me']}")
    return "\n".join(lines)
