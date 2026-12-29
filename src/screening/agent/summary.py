"""The recruiter summary, built by code from stored values (docs/design.md, "At the end").

It has: status and reason, every field, flags, unanswered questions, the ready-by date and the
keep-me answer. Built by code rather than the model, so it can't invent or drop anything, and
it costs nothing to regenerate after every turn.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from screening.agent.booking import BookedCall
from screening.agent.machine import CHANGE_FLAG, OTHER_COUNTRY_FLAG
from screening.agent.rules import work_permit_upload_required
from screening.agent.state import CandidateState, HoursRange
from screening.agent.wording import Wording, format_experience, format_slot
from screening.settings import Settings

_FIELD_ORDER = (
    "full_name", "age_18_plus", "right_to_work", "right_to_work_basis", "postcode",
    "stores_chosen", "commute_to", "own_vehicle", "vehicle_type", "licence_held",
    "licence_class", "licence_years_held", "insured_for_rider", "availability",
    "preferred_schedule", "shift_grid", "start_date", "experience_years",
    "experience_platforms", "vehicle_in_own_name", "hours_per_week", "keep_me",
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


def summary_text(state: CandidateState, settings: Settings, call: BookedCall | None = None) -> str:
    """A short plain-English summary for the portal and the export, with no stored ids in it. The
    portal lists the flags itself, so only the ones to act on are here, as sentences. ``call`` is
    the booked call, from the bookings."""
    f, country = state.fields, state.country
    w = Wording.default()

    def option(option_id: str) -> str:
        return w.option(option_id, "en", country)

    where = w.label("countries", country, "en", country)
    speaks = {"es": "Spanish", "en": "English"}[state.language]
    lines = [f"{f.full_name or 'Name not given'} ({where}, speaks {speaks})"]
    status = _plain(state.status)
    if state.reason:
        status += f", {_plain(state.reason)}"
    if state.ready_by:
        status += f", ready by {_day(state.ready_by)}"
    lines.append(f"Status: {status}")
    if call is not None:
        cant = ", but they can't make it" if CHANGE_FLAG in state.flags else ""
        lines.append(f"Call: {format_slot(call.slot, 'en', call.country)}{cant}")
    if f.vehicle_type or f.own_vehicle is False:
        vehicle = option(f.vehicle_type) if f.vehicle_type else "None of their own"
        if f.vehicle_type and f.own_vehicle is False:
            vehicle += ", not one they can deliver with"
        licence = f", licence {option(f.licence_class)}" if f.licence_class else ""
        lines.append(f"Vehicle: {vehicle}{licence}")
    if f.postcode:
        lines.append(f"Area: {f.postcode}, stores: {_stores(state, settings)}")
    if f.availability:
        schedule = option(f.preferred_schedule) if f.preferred_schedule else "no time of day given"
        lines.append(f"Availability: {option(f.availability)}, {schedule.lower()}")
    if f.hours_per_week:
        lines.append(f"Hours: {_hours(f.hours_per_week, grid_hours(state, settings))}")
    if f.start_date:
        lines.append(f"Start: {_day(f.start_date)}")
    if f.experience_years is not None:
        apps = ", ".join(
            w.label("platforms", p, "en", country) for p in f.experience_platforms or []
        )
        worked = (
            format_experience(f.experience_years, "en", country) if f.experience_years else "None"
        )
        lines.append(f"Experience: {worked}" + (f" ({apps})" if apps else ""))
    lines += _to_do(state)
    if state.memory.deferred_questions:
        lines.append(f"Questions: {'; '.join(state.memory.deferred_questions)}")
    if f.keep_me:
        lines.append(f"Keep for future openings: {f.keep_me}")
    return "\n".join(lines)


def grid_hours(state: CandidateState, settings: Settings) -> float | None:
    """The hours a week the shifts they ticked come to."""
    grid = state.fields.shift_grid
    if not grid:
        return None
    return sum(len(slots) for slots in grid.values()) * settings.shift_length_hours


def _hours(wanted: HoursRange, grid: float | None) -> str:
    """ "wants 12 to 20 a week, the shifts they picked come to about 17.5"."""
    low, high = wanted.min, wanted.max
    if low is None:
        text = "wants as many as possible"
    elif high is None:
        text = f"wants {low:g} or more a week"
    else:
        text = f"wants {low:g} a week" if low == high else f"wants {low:g} to {high:g} a week"
    return text + (f", the shifts they picked come to about {grid:g}" if grid else "")


# What a recruiter calls each answer that can be missing. A new field falls back to its own name.
_ANSWERS = {
    "full_name": "full name", "age_18_plus": "whether they're 18 or over",
    "right_to_work": "right to work", "postcode": "where they live",
    "stores_chosen": "which stores they want", "own_vehicle": "whether they have a vehicle",
    "vehicle_type": "which vehicle they have", "licence_class": "licence",
    "licence_years_held": "how long they've had their licence",
    "insured_for_rider": "whether their insurance covers deliveries",
    "availability": "availability", "preferred_schedule": "time of day they prefer",
    "shift_grid": "days and shifts", "start_date": "start date", "experience_years": "experience",
    "commute_to": "whether they'd travel to the nearest store",
}  # fmt: skip
_ACT_ON = {
    "right_to_work_not_sure": "They aren't sure they have the right to work. Check it with them.",
    "insurance_not_sure": "They aren't sure their insurance covers deliveries. Check the policy.",
    "answers_changed_after_outcome": "What they say now doesn't match a document we hold or a "
    "decision already made. Check which is right.",
    "failed_twice:booking": "They didn't pick a call time. Write to them to arrange it.",
    "no_offered_time_fits": "None of the call times we offered suit them. Write to them to find "
    "one.",
    "no_free_call_time": "There was no free call time to offer. Write to them to arrange the call.",
    "call_change_wanted": "They can't make the call at the time booked. Write to them to find "
    "another. The booking stays until you do.",
    "uploads_done_failed": "Their photos are in, but we didn't send the next message. "
    "Read the chat, then write to them to arrange the call.",
    "may_have_changed_an_answer": "Something they wrote after their outcome may change an answer. "
    "Read the chat.",
    "message_not_read": "We couldn't read one of their messages, and it may ask us to stop. Read "
    "the chat before you write to them.",
    "message_blocked": "One of our messages was held back. Write to them.",
    "system_stalled": "We couldn't answer their last message. Write to them.",
}  # fmt: skip


def _to_do(state: CandidateState) -> list[str]:
    missing = [f.partition(":")[2] for f in state.flags if f.startswith("incomplete:")]
    lines = []
    if missing:
        names = ", ".join(_ANSWERS.get(name, _plain(name)) for name in missing)
        lines.append(f"Still missing, ask on the call: {names}")
    if state.fields.commute_to:
        store = state.fields.commute_to
        lines.append(f"Long commute: they'd travel {store.km:g} km to {store.name}")
    if OTHER_COUNTRY_FLAG in state.flags:
        lines.append(
            "After their outcome, they named the other country: "
            f'"{state.progress.other_country_said}". Nothing was changed. '
            "Check where they'll work."
        )
    return lines + [text for flag, text in _ACT_ON.items() if flag in state.flags]


def _stores(state: CandidateState, settings: Settings) -> str:
    chosen = state.fields.stores_chosen
    if chosen == "all":
        return "all in reach"
    names = {store.id: store.name for store in settings.stores}
    return ", ".join(names.get(store, store) for store in chosen or []) or "none chosen"


def _day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _plain(stored: str) -> str:
    return stored.replace("_", " ")
