"""The conversation as a state machine in code (docs/decisions/agent-architecture-state-machine.md).

Two pure-ish functions run every turn:

- ``apply_extraction`` folds what the model read into the state, validating every value in code.
  The model never decides what is accepted.
- ``next_step`` walks the journey in order and returns the first thing still needed. Order is a
  guide, not a script: if a message answered three questions, the next step skips all three.

Step order follows the scenario files (evals/scenarios/), which are the source of truth.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from screening.agent import gates
from screening.agent.dates import resolve_date
from screening.agent.extraction import Extraction
from screening.agent.geo import Gazetteer, LocationLookup
from screening.agent.reach import in_area, nearest_store, refresh_reach, uses_own_vehicle
from screening.agent.state import CandidateState, PlanAnswer
from screening.agent.steps import (
    AVAILABILITY,
    CONFIRM_STEPS,
    FIELD_OF_STEP,
    SCHEDULE,
    STORE_CHOICE,
    YES_NO,
    Step,
)
from screening.settings import Settings
from screening.vocab import WEEKDAYS, Status, VehicleType

_NAME_WORD = re.compile(r"^[^\W\d_]{2,}(?:[-'][^\W\d_]+)*$", re.UNICODE)
_MAX_EXPERIENCE_YEARS = 60  # A sanity bound on input, not a tunable choice.
_MAX_LICENCE_YEARS = 70


@dataclass
class Inbound:
    """What arrived from the candidate, as the agent sees it."""

    text: str = ""
    button_id: str | None = None
    pin: tuple[float, float] | None = None
    media_count: int = 0


@dataclass
class Applied:
    """What changed this turn, for the reply call and the trace."""

    learned: list[str] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)
    language_changed: bool = False
    country_changed: bool = False


# --- Applying the extraction ----------------------------------------------------------------------


def apply_extraction(
    state: CandidateState,
    ex: Extraction,
    inbound: Inbound,
    settings: Settings,
    today: date,
) -> Applied:
    """Fold one message into the state. Values are checked here, never trusted from the model."""
    applied = Applied()
    f, p = state.fields, state.progress
    asked = state.last_step

    if ex.opt_out:
        p.opted_out = True
        return applied
    if ex.language is not None and ex.language != state.language:
        state.language = ex.language
        applied.language_changed = True

    _apply_location(state, ex, inbound, settings, applied)
    _apply_button(state, inbound, asked, applied, settings)
    ex = with_tapped_answer(ex, inbound.button_id, asked)

    if ex.full_name is not None:
        _set_if_valid(state, applied, "full_name", _clean_name(ex.full_name), "one_word_or_junk")
    if ex.age_18_plus is not None:
        _set(state, applied, "age_18_plus", ex.age_18_plus)
    if ex.right_to_work is not None:
        _set(state, applied, "right_to_work", ex.right_to_work)
    if ex.right_to_work_basis is not None:
        f.right_to_work_basis = ex.right_to_work_basis

    if asked in ("store_choice", "store_choice_numbers") and inbound.button_id is None:
        _apply_store_choice(state, ex, applied)

    vehicle_before = (f.own_vehicle, f.vehicle_type)
    if ex.vehicle_type is not None:
        _set(state, applied, "vehicle_type", ex.vehicle_type)
        p.clarify_options = None
        if f.own_vehicle is None:
            _set(state, applied, "own_vehicle", True)
    elif ex.vehicle_options and asked in ("own_vehicle", "vehicle_type"):
        options = [v for v in dict.fromkeys(ex.vehicle_options)]
        if len(options) >= 2:
            p.clarify_options = list(options)
    if ex.own_vehicle is not None:
        _set(state, applied, "own_vehicle", ex.own_vehicle)
        if ex.own_vehicle is False and ex.vehicle_type is None:
            f.vehicle_type = None
    if (f.own_vehicle, f.vehicle_type) != vehicle_before:
        refresh_reach(state, settings)

    if ex.licence_class is not None:
        _set(state, applied, "licence_class", ex.licence_class)
        _set(state, applied, "licence_held", True)
    elif ex.licence_held is not None:
        _set(state, applied, "licence_held", ex.licence_held)
        if ex.licence_held is False:
            f.licence_class = None
    if ex.licence_years_held is not None:
        years = ex.licence_years_held
        _set_if_valid(
            state,
            applied,
            "licence_years_held",
            years if 0 <= years <= _MAX_LICENCE_YEARS else None,
            "out_of_range",
        )
    if ex.insured_for_rider is not None:
        _set(state, applied, "insured_for_rider", ex.insured_for_rider)
    if ex.availability is not None:
        _set(state, applied, "availability", ex.availability)
    if ex.preferred_schedule is not None:
        _set(state, applied, "preferred_schedule", ex.preferred_schedule)
    if ex.shift_grid is not None:
        grid = _clean_grid(ex.shift_grid.model_dump(), settings)
        if _set_if_valid(state, applied, "shift_grid", grid, "no_days_or_shifts"):
            state.unconfirm("shift_grid")
    if ex.start_date_text is not None and asked not in _PLAN_STEPS:
        _apply_start_date(state, ex.start_date_text, today, applied)
    if ex.experience_years is not None:
        years = ex.experience_years
        valid = years if 0 <= years <= _MAX_EXPERIENCE_YEARS else None
        _set_if_valid(state, applied, "experience_years", valid, "out_of_range")
    if ex.experience_platforms is not None:
        known = set(settings.experience_platforms)
        platforms = [pl if pl in known else "other" for pl in ex.experience_platforms]
        f.experience_platforms = list(dict.fromkeys(platforms))
    if asked == "experience" and f.experience_years is None and f.experience_platforms == []:
        # "None" or "never": no platforms and no years means no experience.
        _set(state, applied, "experience_years", 0.0)

    if asked is not None and asked.startswith("plan_to_fix."):
        _apply_plan(state, asked.removeprefix("plan_to_fix."), ex, today)
    if asked == "commute_offer" and ex.confirmation is not None and inbound.button_id is None:
        _apply_commute(state, ex.confirmation == "yes", settings)
    if asked == "keep_me":
        answer = ex.keep_me or ex.confirmation
        if answer is not None:
            f.keep_me = answer
    if asked in CONFIRM_STEPS and inbound.button_id is None:
        _apply_confirmation(state, asked, ex.confirmation, applied)

    if ex.preferred_name:
        state.memory.preferred_name = ex.preferred_name.strip()[:60]
    if ex.contact_time:
        state.memory.contact_time = ex.contact_time.strip()[:60]
    for note in ex.notes:
        if note.strip():
            state.memory.notes.append(note.strip()[:300])
    for question in ex.questions:
        if question.strip():
            state.memory.deferred_questions.append(question.strip()[:300])

    _count_attempt(state, asked, applied, settings)
    return applied


_PLAN_STEPS = {
    f"plan_to_fix.{g}" for g in ("age", "right_to_work", "vehicle", "licence", "insurance")
}


def _set(state: CandidateState, applied: Applied, name: str, value: object) -> None:
    if getattr(state.fields, name) != value:
        setattr(state.fields, name, value)
        applied.learned.append(name)
    applied.rejected.pop(name, None)


def _set_if_valid(
    state: CandidateState, applied: Applied, name: str, value: object, reason: str
) -> bool:
    if value is None:
        applied.rejected[name] = reason
        return False
    _set(state, applied, name, value)
    return True


def _clean_name(raw: str) -> str | None:
    words = raw.split()
    if len(words) < 2 or not all(_NAME_WORD.match(w) for w in words):
        return None
    return " ".join(words)[:120]


def _clean_grid(raw: dict[str, list[str] | None], settings: Settings) -> dict | None:
    slots = set(settings.shift_slots)
    grid = {}
    for day in WEEKDAYS:
        chosen = [s for s in (raw.get(day) or []) if s in slots]
        if chosen:
            grid[day] = sorted(set(chosen), key=settings.shift_slots.index)
    return grid or None


def _apply_location(
    state: CandidateState, ex: Extraction, inbound: Inbound, settings: Settings, applied: Applied
) -> None:
    gazetteer = Gazetteer.default()
    lookup: LocationLookup | None = None
    if inbound.pin is not None and settings.location_pin_allowed:
        lookup = LocationLookup(gazetteer.nearest(*inbound.pin))
    elif ex.location_text:
        lookup = gazetteer.lookup(ex.location_text, state.country)
    if lookup is None:
        return
    if lookup.place is None:
        state.progress.location_unresolved = "ambiguous" if lookup.ambiguous else "unknown"
        applied.rejected["postcode"] = state.progress.location_unresolved
        return
    state.progress.location_unresolved = None
    if lookup.place.country != state.country:
        # What they say wins over the guess from the phone number.
        state.country = lookup.place.country
        applied.country_changed = True
    if state.fields.postcode != lookup.place.postcode:
        state.fields.stores_chosen = None
        state.fields.commute_to = None
        state.progress.commute_answer = None
        state.progress.store_choice_mode = None
        state.unconfirm("store_choice")
    _set(state, applied, "postcode", lookup.place.postcode)
    refresh_reach(state, settings)


def _apply_button(
    state: CandidateState,
    inbound: Inbound,
    asked: str | None,
    applied: Applied,
    settings: Settings,
) -> None:
    """A tapped button is read by code, not the model."""
    button = inbound.button_id
    if button is None or asked is None:
        return
    if asked == "store_choice":
        if button == "store_all":
            state.progress.store_choice_mode = "all"
            _set(state, applied, "stores_chosen", "all")
        elif button == "store_choose":
            state.progress.store_choice_mode = "choose"
    elif asked == "commute_offer" and button in YES_NO:
        _apply_commute(state, button == "yes", settings)
    elif asked in CONFIRM_STEPS and button in YES_NO:
        _apply_confirmation(state, asked, button, applied)


# Steps whose button ids are the answer itself, by the extraction field they fill. Store
# choice, the commute offer and the confirm steps have their own handling in _apply_button.
_TAP_FIELDS = {
    "age_18_plus": "age_18_plus",
    "own_vehicle": "own_vehicle",
    "vehicle_type": "vehicle_type",
    "insured_for_rider": "insured_for_rider",
    "availability": "availability",
    "preferred_schedule": "preferred_schedule",
    "keep_me": "keep_me",
}
_BOOLEAN_TAPS = {"yes": True, "no": False}


def with_tapped_answer(ex: Extraction, button: str | None, asked: str | None) -> Extraction:
    """A tapped button answers the step that offered it, whether or not text came with it.

    Code reads the tap, so it wins over whatever the model read from the label. An id that
    isn't a valid answer for the step (a stale button from an earlier message) is ignored.
    """
    if button is None or asked is None:
        return ex
    update: dict[str, object]
    if asked == "licence_class":
        update = (
            {"licence_held": False, "licence_class": None}
            if button == "none"
            else {"licence_held": True, "licence_class": button}
        )
    elif asked in _TAP_FIELDS:
        name = _TAP_FIELDS[asked]
        is_bool = name in ("age_18_plus", "own_vehicle")
        value = _BOOLEAN_TAPS.get(button) if is_bool else button
        if value is None:
            return ex
        update = {name: value}
    else:
        return ex
    try:
        return Extraction.model_validate({**ex.model_dump(), **update})
    except ValidationError:
        return ex


def _apply_store_choice(state: CandidateState, ex: Extraction, applied: Applied) -> None:
    listed = state.fields.stores_in_reach
    if ex.store_numbers:
        chosen = [listed[n - 1].store_id for n in ex.store_numbers if 1 <= n <= len(listed)]
        if chosen and len(chosen) == len(set(ex.store_numbers)):
            state.progress.store_choice_mode = "choose"
            _set(state, applied, "stores_chosen", list(dict.fromkeys(chosen)))
            state.unconfirm("store_choice")
            return
        applied.rejected["stores_chosen"] = "unknown_store_number"
        return
    if ex.store_choice == "all":
        state.progress.store_choice_mode = "all"
        _set(state, applied, "stores_chosen", "all")
    elif ex.store_choice == "choose":
        state.progress.store_choice_mode = "choose"


def _apply_commute(state: CandidateState, yes: bool, settings: Settings) -> None:
    state.progress.commute_answer = yes
    if yes:
        nearest = nearest_store(state, settings)
        state.fields.commute_to = nearest
        if nearest is not None:
            state.add_flag(f"commute_distance:{nearest.store_id}:{nearest.km}")


def _apply_start_date(state: CandidateState, text: str, today: date, applied: Applied) -> None:
    resolved = resolve_date(text, today)
    if resolved is None:
        applied.rejected["start_date"] = "not_a_date"
        return
    if resolved.value < today:
        applied.rejected["start_date"] = "in_the_past"
        return
    if state.fields.start_date != resolved.value:
        state.unconfirm("start_date")
    state.progress.start_date_relative = resolved.relative
    _set(state, applied, "start_date", resolved.value)


def _apply_plan(state: CandidateState, gate: str, ex: Extraction, today: date) -> None:
    answer = state.progress.plans.get(gate) or PlanAnswer()  # type: ignore[call-overload]
    if ex.plan_ready_by_text:
        resolved = resolve_date(ex.plan_ready_by_text, today)
        if resolved is not None and resolved.value >= today:
            answer.ready_by = resolved.value
            answer.has_plan = True
    if ex.plan_has_plan is not None and answer.has_plan is None:
        answer.has_plan = ex.plan_has_plan
    if answer.has_plan is None and ex.confirmation is not None:
        answer.has_plan = ex.confirmation == "yes"
    state.progress.plans[gate] = answer  # type: ignore[index]


def _apply_confirmation(
    state: CandidateState, asked: str, answer: str | None, applied: Applied
) -> None:
    what = CONFIRM_STEPS[asked]
    changed = [name for name in applied.learned if name not in ("own_vehicle",)]
    if answer == "yes" and not (what == "readback" and changed):
        state.confirm(what)
    elif answer == "no":
        state.unconfirm(what)
        if what == "shift_grid" and "shift_grid" not in applied.learned:
            state.fields.shift_grid = None
        elif what == "start_date" and "start_date" not in applied.learned:
            state.fields.start_date = None
        elif what == "store_choice" and "stores_chosen" not in applied.learned:
            state.fields.stores_chosen = None


def _count_attempt(
    state: CandidateState, asked: str | None, applied: Applied, settings: Settings
) -> None:
    """A failed try is a question we asked that still has no usable answer."""
    if asked is None or state.progress.clarify_options:
        return
    key = _attempt_key(state, asked)
    if key is None or _answered(state, asked, applied):
        return
    p = state.progress
    p.attempts[key] = p.attempts.get(key, 0) + 1
    if p.attempts[key] == 1:
        state.add_flag(f"reasked:{key}")
    if p.attempts[key] >= settings.max_field_attempts and key not in p.gave_up:
        p.gave_up.append(key)
        state.add_flag(f"failed_twice:{key}")


def _attempt_key(state: CandidateState, asked: str) -> str | None:
    if asked in FIELD_OF_STEP:
        return FIELD_OF_STEP[asked]
    if asked in CONFIRM_STEPS or asked.startswith("plan_to_fix.") or asked == "commute_offer":
        return asked
    if asked == "keep_me":
        return "keep_me"
    return None


def _answered(state: CandidateState, asked: str, applied: Applied) -> bool:
    f, p = state.fields, state.progress
    if asked in FIELD_OF_STEP:
        name = FIELD_OF_STEP[asked]
        if asked == "store_choice":
            return f.stores_chosen is not None or p.store_choice_mode == "choose"
        if asked == "licence_class":
            return f.licence_class is not None or f.licence_held is False
        if asked == "own_vehicle":
            return f.own_vehicle is not None
        return getattr(f, name) is not None
    if asked in CONFIRM_STEPS:
        what = CONFIRM_STEPS[asked]
        # A "no" that cleared the value, or a correction, is an answer too: the step comes back
        # on its own with the new value. Only a reply that did neither is a failed try.
        return (
            state.is_confirmed(what)
            or _confirm_target_missing(state, what)
            or bool(applied.learned)
        )
    if asked.startswith("plan_to_fix."):
        plan = p.plans.get(asked.removeprefix("plan_to_fix."))  # type: ignore[call-overload]
        return plan is not None and plan.has_plan is not None
    if asked == "commute_offer":
        return p.commute_answer is not None
    if asked == "keep_me":
        return f.keep_me is not None
    return True


def _confirm_target_missing(state: CandidateState, what: str) -> bool:
    f = state.fields
    return {
        "shift_grid": f.shift_grid is None,
        "start_date": f.start_date is None,
        "store_choice": f.stores_chosen is None,
        "readback": False,
    }[what]


# --- Choosing the next step -----------------------------------------------------------------------


def next_step(state: CandidateState, settings: Settings, today: date) -> Step:
    """The first thing still needed, in journey order."""
    f, p = state.fields, state.progress
    if p.opted_out:
        return Step(id="done", kind="waiting")
    if p.outcome_told:
        return _after_outcome(state)

    results = gates.evaluate(state, settings, today)

    def missing(name: str) -> bool:
        return getattr(f, name) is None and name not in p.gave_up

    def unconfirmed(step_id: str) -> bool:
        return not state.is_confirmed(CONFIRM_STEPS[step_id]) and step_id not in p.gave_up

    def plan_step() -> Step | None:
        for gate_name, result in results.items():
            if not result.needs_plan:
                continue
            key = f"plan_to_fix.{gate_name}"
            plan = p.plans.get(gate_name)
            if (plan is None or plan.has_plan is None) and key not in p.gave_up:
                facts = {"reason": result.reason, "min_age": _min_age(state, settings)}
                return _ask(state, key, kind="plan", facts=facts)
        return None

    # Plan-to-fix comes straight after a gate fails, so nobody answers ten more questions first.
    if (step := plan_step()) is not None:
        return step

    if missing("full_name"):
        return _ask(state, "full_name")
    if missing("age_18_plus"):
        return _ask(
            state, "age_18_plus", options=YES_NO, facts={"min_age": _min_age(state, settings)}
        )
    if missing("right_to_work"):
        return _ask(state, "right_to_work", facts={"country": state.country})

    if missing("postcode"):
        facts = {"country": state.country, "unresolved": p.location_unresolved}
        return _ask(state, "location", facts=facts)
    if f.postcode is not None:
        nearest = nearest_store(state, settings)
        if (
            not in_area(state, settings)
            and p.commute_answer is None
            and "commute_offer" not in p.gave_up
            and settings.offer_commute_when_none_nearby
            and nearest is not None
        ):
            return _ask(
                state,
                "commute_offer",
                kind="confirm",
                options=YES_NO,
                facts={"nearest": nearest.model_dump()},
            )
        if f.stores_in_reach and f.stores_chosen is None and "stores_chosen" not in p.gave_up:
            stores = [d.model_dump() for d in f.stores_in_reach]
            if p.store_choice_mode == "choose":
                return _ask(
                    state, "store_choice_numbers", field="stores_chosen", facts={"stores": stores}
                )
            return _ask(
                state,
                "store_choice",
                field="stores_chosen",
                options=STORE_CHOICE,
                facts={"stores": stores},
            )
        if isinstance(f.stores_chosen, list) and unconfirmed("store_choice_confirm"):
            return _confirm(state, "store_choice_confirm", {"chosen": f.stores_chosen})

    if missing("own_vehicle"):
        return _ask(state, "own_vehicle", options=YES_NO)
    if f.own_vehicle and missing("vehicle_type"):
        if p.clarify_options:
            return _ask(state, "vehicle_type", kind="clarify", options=list(p.clarify_options))
        return _ask(state, "vehicle_type", options=_vehicle_options(settings))

    vehicle = gates.effective_vehicle(state, settings)
    if vehicle is not None and not settings.licence_rules[state.country][vehicle].none_needed:
        if f.licence_held is not False and missing("licence_class"):
            options = _licence_options(state, settings, vehicle)
            return _ask(state, "licence_class", options=options, facts={"vehicle": vehicle})
        if gates.needs_licence_years(state, settings) and "licence_years_held" not in p.gave_up:
            return _ask(state, "licence_years_held")

    if gates.insurance_applies(state, settings):
        if missing("insured_for_rider"):
            return _ask(state, "insured_for_rider", options=["yes", "no", "not_sure"])
        if gates.insurance_reask_due(state, settings):
            return _ask(
                state,
                "insured_for_rider",
                kind="reask",
                options=["yes", "no"],
                reask_reason="insurance_explicit",
            )

    if missing("availability"):
        return _ask(state, "availability", options=AVAILABILITY)
    if missing("preferred_schedule"):
        return _ask(state, "preferred_schedule", options=SCHEDULE)
    if missing("shift_grid"):
        return _ask(state, "shift_grid", facts={"slots": list(settings.shift_slots)})
    if f.shift_grid is not None and unconfirmed("shift_grid_confirm"):
        return _confirm(state, "shift_grid_confirm", {"grid": f.shift_grid})

    if missing("start_date"):
        return _ask(state, "start_date")
    if f.start_date is not None and p.start_date_relative and unconfirmed("start_date_confirm"):
        return _confirm(state, "start_date_confirm", {"start_date": f.start_date.isoformat()})

    if missing("experience_years"):
        return _ask(state, "experience")

    if unconfirmed("confirm"):
        return _confirm(state, "confirm", {"readback": readback_facts(state)})

    return _outcome_step(state, settings, today)


def _after_outcome(state: CandidateState) -> Step:
    if state.status in (Status.QUALIFIED, Status.VERIFIED):
        # Booking, optional questions and the keep-me question follow the upload (journey order);
        # until the upload page exists we wait here, resending the link if they write.
        return Step(id="upload", kind="waiting", upload_link=True)
    if state.fields.keep_me is None and "keep_me" not in state.progress.gave_up:
        return Step(id="keep_me", kind="ask", options=YES_NO)
    return Step(id="done", kind="waiting")


def _outcome_step(state: CandidateState, settings: Settings, today: date) -> Step:
    outcome = gates.decide_outcome(state, settings, today)
    facts = {
        "status": outcome.status.value,
        "reason": outcome.reason.value if outcome.reason else None,
        "ready_by": outcome.ready_by.isoformat() if outcome.ready_by else None,
    }
    if outcome.status == Status.QUALIFIED:
        return Step(
            id="upload", kind="outcome", outcome=outcome.status, facts=facts, upload_link=True
        )
    return Step(
        id="keep_me",
        kind="outcome",
        outcome=outcome.status,
        outcome_reason=outcome.reason,
        options=YES_NO,
        facts=facts,
    )


def finalise_outcome(state: CandidateState, settings: Settings, today: date) -> None:
    """Record the outcome once it is told. Not eligible stays a draft for a recruiter."""
    outcome = gates.decide_outcome(state, settings, today)
    state.status = outcome.status
    state.reason = outcome.reason
    state.reasons = outcome.reasons
    state.ready_by = outcome.ready_by
    state.progress.outcome_told = True
    for name in ("full_name", "postcode", "start_date", "experience_years"):
        if name in state.progress.gave_up:
            state.add_flag(f"incomplete:{name}")
    if state.fields.right_to_work == "not_sure":
        state.add_flag("right_to_work_not_sure")
    if state.fields.insured_for_rider == "not_sure" and gates.insurance_applies(state, settings):
        state.add_flag("insurance_not_sure")


def mark_asked(state: CandidateState, step: Step) -> None:
    """Record that a step was sent, so the next message is read against it."""
    if step.id == "insured_for_rider" and step.reask_reason == "insurance_explicit":
        state.progress.insurance_reasked = True
        state.add_flag("reasked:insured_for_rider")
    state.last_step = step.id


def _ask(
    state: CandidateState,
    step_id: str,
    *,
    kind: str = "ask",
    field: str | None = None,
    options: list[str] | None = None,
    facts: dict | None = None,
    reask_reason: str | None = None,
) -> Step:
    name = field or FIELD_OF_STEP.get(step_id, step_id)
    tries = state.progress.attempts.get(name, 0)
    if kind == "ask" and tries > 0:
        kind = "reask"
    return Step(
        id=step_id,
        kind=kind,  # type: ignore[arg-type]
        field=name,
        options=options or [],
        facts=facts or {},
        reask_reason=reask_reason,
    )


def _confirm(state: CandidateState, step_id: str, facts: dict) -> Step:
    # After an unclear answer, the same step asks what to change instead.
    kind = "reask" if state.progress.attempts.get(step_id, 0) > 0 else "confirm"
    return Step(id=step_id, kind=kind, field=CONFIRM_STEPS[step_id], options=YES_NO, facts=facts)


def _min_age(state: CandidateState, settings: Settings) -> int:
    return settings.min_age[state.country]


def _vehicle_options(settings: Settings) -> list[str]:
    vehicles: list[VehicleType] = ["moped", "motorbike", "car"]
    if settings.bicycles_allowed:
        vehicles.extend(["bicycle", "e_bike"])
    return list(vehicles)


def _licence_options(state: CandidateState, settings: Settings, vehicle: VehicleType) -> list[str]:
    rule = settings.licence_rules[state.country][vehicle]
    options = list(rule.classes)
    if rule.b_with_years is not None and "B" not in options:
        options.append("B")
    return [*options, "none"]


def readback_facts(state: CandidateState) -> dict:
    """The answers the read-back repeats, as ids. The reply call words them."""
    f = state.fields
    chosen = f.stores_chosen
    if isinstance(chosen, list):
        names = [d.name for d in f.stores_in_reach if d.store_id in chosen]
    elif chosen == "all":
        names = [d.name for d in f.stores_in_reach]
    else:
        names = [f.commute_to.name] if f.commute_to else []
    return {
        "full_name": f.full_name,
        "postcode": f.postcode,
        "stores": names,
        "vehicle": f.vehicle_type if f.own_vehicle else "store_vehicle",
        "licence_class": f.licence_class,
        "availability": f.availability,
        "preferred_schedule": f.preferred_schedule,
        "shift_grid": f.shift_grid,
        "start_date": f.start_date.isoformat() if f.start_date else None,
        "experience_years": f.experience_years,
        "experience_platforms": f.experience_platforms,
    }


__all__ = [
    "Applied",
    "Inbound",
    "apply_extraction",
    "finalise_outcome",
    "mark_asked",
    "next_step",
    "readback_facts",
    "uses_own_vehicle",
]
