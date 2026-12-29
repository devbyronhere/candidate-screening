"""Gates and outcomes: pure functions of the state. The model never sets a status.

Each gate is pending (not enough answers yet), passed or failed. A fixable fail gets one
plan-to-fix question; its answer sorts the outcome into not now (with a ready-by date) or not
eligible (docs/decisions/screening-questions.md, docs/decisions/outcomes-and-statuses.md).

Rules the decisions left open, settled here as labelled assumptions (logged in
docs/open-questions.md):
- **Several gates fail:** not eligible beats not now; the main reason is the first failed gate
  in journey order; every reason is kept; the ready-by date is the latest one given.
- **No vehicle and bicycle only** are not now even without a plan (the outcomes table).
- **A plan-to-fix answer we couldn't read** counts as not now with no date, never not eligible,
  since a rejection needs a clear "no plan".
- **A gate still pending at the end** (they never gave a clear answer) counts as not passed, so
  the outcome is a not eligible draft a recruiter signs off, flagged ``incomplete:<field>``
  (docs/decisions/outcomes-and-statuses.md). A missing answer that isn't a gate is only flagged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from screening.agent.reach import in_area, uses_own_vehicle
from screening.agent.rules import licence_covers, needs_years_held, vehicle_allowed
from screening.agent.state import GATES, CandidateState, Gate
from screening.settings import Settings
from screening.vocab import Reason, Status, VehicleType

GateStatus = Literal["pending", "pass", "fail"]

# Fails that are not now whatever the plan answer (outcomes table).
ALWAYS_NOT_NOW: frozenset[Reason] = frozenset({Reason.NO_VEHICLE, Reason.BICYCLE_ONLY})
# Fails that never get a plan-to-fix question.
NO_PLAN_QUESTION: frozenset[Reason] = frozenset({Reason.OUTSIDE_AREA, Reason.START_DATE_TOO_FAR})
# Something they can go and get. When it's the only thing missing, the not eligible draft says what
# the job needs (docs/decisions/human-sign-off-on-outcomes.md). A missing vehicle is always a not
# now today, which already says so, and is here in case that rule changes.
CAN_BE_FIXED: frozenset[Reason] = frozenset(
    {Reason.NO_LICENCE, Reason.LICENCE_MISMATCH, Reason.NOT_INSURED, Reason.NO_VEHICLE,
     Reason.BICYCLE_ONLY}
)  # fmt: skip


@dataclass(frozen=True)
class GateResult:
    gate: Gate
    status: GateStatus
    reason: Reason | None = None
    ready_by: date | None = None

    @property
    def needs_plan(self) -> bool:
        return self.status == "fail" and self.reason not in NO_PLAN_QUESTION


def effective_vehicle(state: CandidateState, settings: Settings) -> VehicleType | None:
    """The vehicle the licence must cover: their own, or the store's if they use one."""
    f = state.fields
    if f.own_vehicle is None:
        return None
    if f.own_vehicle and f.vehicle_type is None:
        return None
    if uses_own_vehicle(state, settings):
        return f.vehicle_type
    return settings.supplied_vehicle_type


def _supplied_in_reach(state: CandidateState) -> bool:
    return any(d.vehicle_supplied for d in state.fields.stores_in_reach)


def evaluate(state: CandidateState, settings: Settings, today: date) -> dict[Gate, GateResult]:
    f, p = state.fields, state.progress
    results: dict[Gate, GateResult] = {}

    if f.age_18_plus is None:
        results["age"] = GateResult("age", "pending")
    elif f.age_18_plus:
        results["age"] = GateResult("age", "pass")
    else:
        results["age"] = GateResult("age", "fail", Reason.UNDER_AGE)

    if f.right_to_work is None:
        results["right_to_work"] = GateResult("right_to_work", "pending")
    elif f.right_to_work == "no":
        results["right_to_work"] = GateResult("right_to_work", "fail", Reason.NO_RIGHT_TO_WORK)
    else:
        results["right_to_work"] = GateResult("right_to_work", "pass")

    if f.postcode is None:
        results["area"] = GateResult("area", "pending")
    elif in_area(state, settings) or p.commute_answer:
        results["area"] = GateResult("area", "pass")
    elif p.commute_answer is False or not settings.offer_commute_when_none_nearby:
        results["area"] = GateResult("area", "fail", Reason.OUTSIDE_AREA)
    else:
        results["area"] = GateResult("area", "pending")

    if f.own_vehicle is None or (f.own_vehicle and f.vehicle_type is None):
        results["vehicle"] = GateResult("vehicle", "pending")
    elif uses_own_vehicle(state, settings) or _supplied_in_reach(state):
        results["vehicle"] = GateResult("vehicle", "pass")
    elif f.vehicle_type is not None and not vehicle_allowed(f.vehicle_type, settings):
        results["vehicle"] = GateResult("vehicle", "fail", Reason.BICYCLE_ONLY)
    else:
        results["vehicle"] = GateResult("vehicle", "fail", Reason.NO_VEHICLE)

    vehicle = effective_vehicle(state, settings)
    if vehicle is None:
        results["licence"] = GateResult("licence", "pending")
    elif settings.licence_rules[state.country][vehicle].none_needed:
        results["licence"] = GateResult("licence", "pass")
    elif f.licence_held is False:
        results["licence"] = GateResult("licence", "fail", Reason.NO_LICENCE)
    elif f.licence_class is None:
        results["licence"] = GateResult("licence", "pending")
    else:
        covers = licence_covers(
            state.country, vehicle, f.licence_class, f.licence_years_held, settings
        )
        if covers is None:
            results["licence"] = GateResult("licence", "pending")
        elif covers:
            results["licence"] = GateResult("licence", "pass")
        else:
            results["licence"] = GateResult("licence", "fail", Reason.LICENCE_MISMATCH)

    if not insurance_applies(state, settings):
        results["insurance"] = GateResult("insurance", "pass")
    elif f.insured_for_rider is None or insurance_reask_due(state, settings):
        results["insurance"] = GateResult("insurance", "pending")
    elif f.insured_for_rider == "no":
        results["insurance"] = GateResult("insurance", "fail", Reason.NOT_INSURED)
    else:
        results["insurance"] = GateResult("insurance", "pass")

    if f.start_date is None:
        results["start_date"] = GateResult("start_date", "pending")
    elif f.start_date > today + timedelta(days=settings.start_date_max_days):
        ready_by = f.start_date - timedelta(days=settings.start_date_max_days)
        results["start_date"] = GateResult(
            "start_date", "fail", Reason.START_DATE_TOO_FAR, ready_by=ready_by
        )
    else:
        results["start_date"] = GateResult("start_date", "pass")

    return {g: results[g] for g in GATES}


def insurance_applies(state: CandidateState, settings: Settings) -> bool:
    """Only own-vehicle riders are asked; a store vehicle carries the store's insurance."""
    f = state.fields
    return uses_own_vehicle(state, settings) and f.vehicle_type not in ("bicycle", "e_bike")


def insurance_reask_due(state: CandidateState, settings: Settings) -> bool:
    return (
        settings.insurance_reask_enabled
        and state.fields.insured_for_rider in ("no", "not_sure")
        and not state.progress.insurance_reasked
    )


def needs_licence_years(state: CandidateState, settings: Settings) -> bool:
    vehicle = effective_vehicle(state, settings)
    f = state.fields
    return (
        vehicle is not None
        and f.licence_years_held is None
        and needs_years_held(state.country, vehicle, f.licence_class, settings)
    )


@dataclass(frozen=True)
class Outcome:
    status: Status
    reason: Reason | None
    reasons: list[Reason]
    ready_by: date | None


def decide_outcome(
    state: CandidateState, settings: Settings, today: date, *, so_far: bool = False
) -> Outcome:
    """The outcome once the read-back is confirmed. Not eligible is only ever a draft that a
    recruiter confirms (docs/decisions/human-sign-off-on-outcomes.md). ``so_far`` is the same
    rules mid-chat: gates not answered yet don't count, and with no fail it's in progress."""
    results = evaluate(state, settings, today).values()
    fails = [r for r in results if r.status == "fail"]
    pending = any(r.status == "pending" for r in results) and not so_far
    if so_far and not fails:
        return Outcome(Status.IN_PROGRESS, None, [], None)
    if not fails and not pending:
        return Outcome(Status.QUALIFIED, None, [], None)
    not_eligible: list[Reason] = []
    not_now: list[Reason] = []
    ready_dates: list[date] = []
    for result in fails:
        assert result.reason is not None
        plan = state.progress.plans.get(result.gate)
        if result.ready_by is not None:
            ready_dates.append(result.ready_by)
        if plan is not None and plan.ready_by is not None:
            ready_dates.append(plan.ready_by)
        definite_no = plan is not None and plan.has_plan is False
        if result.needs_plan and definite_no and result.reason not in ALWAYS_NOT_NOW:
            not_eligible.append(result.reason)
        else:
            not_now.append(result.reason)
    if pending:
        not_eligible.append(Reason.INCOMPLETE_ANSWERS)
    reasons = not_eligible + not_now
    if not_eligible:
        return Outcome(Status.NOT_ELIGIBLE, not_eligible[0], reasons, None)
    return Outcome(Status.NOT_NOW, not_now[0], reasons, max(ready_dates) if ready_dates else None)
