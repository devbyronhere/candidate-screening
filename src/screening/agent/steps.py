"""The step code picks for the reply: what to ask, with which options and facts.

``id`` is the ``asks`` value the reply must match (evals/scenarios/README.md lists every id).
Options are built by code, never by the model; the reply call only writes the text around them
(docs/decisions/reply-checks-and-allowed-facts.md).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from screening.vocab import Reason, Status

StepKind = Literal[
    "ask",  # first time asking for something
    "reask",  # the last answer couldn't be used; say what's needed, give an example
    "clarify",  # the answer was ambiguous; offer the choices, never guess on a gate
    "confirm",  # read something back for a yes or no
    "plan",  # a plan-to-fix question after a failed gate
    "outcome",  # tell the outcome (never a rejection before a recruiter signs off)
    "waiting",  # nothing to ask; we're waiting on the candidate (upload) or done
]


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: StepKind
    field: str | None = None
    options: list[str] = Field(default_factory=list)
    facts: dict[str, Any] = Field(default_factory=dict)
    reask_reason: str | None = None
    outcome: Status | None = None
    outcome_reason: Reason | None = None
    upload_link: bool = False
    name_country: bool = False  # this message has to say which country the jobs are in

    @property
    def length_key(self) -> str:
        """Which ``reply_max_chars_by_step`` entry applies."""
        if self.kind == "outcome":
            return "outcome_with_tip" if "tip" in self.facts else "outcome"
        if self.id == "confirm":
            return "confirm"
        if self.id == "store_choice":
            return "store_choice"
        return self.id


# Steps whose answer is a field value, mapped to the field that must be filled.
FIELD_OF_STEP: dict[str, str] = {
    "full_name": "full_name",
    "age_18_plus": "age_18_plus",
    "right_to_work": "right_to_work",
    "location": "postcode",
    "store_choice": "stores_chosen",
    "store_choice_numbers": "stores_chosen",
    "own_vehicle": "own_vehicle",
    "vehicle_type": "vehicle_type",
    "licence_class": "licence_class",
    "licence_years_held": "licence_years_held",
    "insured_for_rider": "insured_for_rider",
    "availability": "availability",
    "preferred_schedule": "preferred_schedule",
    "shift_grid": "shift_grid",
    "start_date": "start_date",
    "experience": "experience_years",
}

# The questions about where they are. The first one to go out names the country we took from their
# number, so a wrong guess gets corrected (docs/decisions/country-from-phone-number.md).
PLACE_STEPS = ("location", "store_choice", "commute_offer")

# Yes or no steps, and what a "yes" confirms.
CONFIRM_STEPS: dict[str, str] = {
    "store_choice_confirm": "store_choice",
    "shift_grid_confirm": "shift_grid",
    "start_date_confirm": "start_date",
    "confirm": "readback",
}

# Asked once each after the call is booked (docs/decisions/journey-order-booking-and-reprompts.md).
OPTIONAL_STEPS = ("optional.vehicle_in_own_name", "optional.hours_per_week")

# Never worded by the model: these messages carry call times, which have to be exactly the ones that
# are free, so there's nothing to gain from a rewrite and a wrong time to lose.
_PRE_WRITTEN_STEPS = frozenset({"booking", *OPTIONAL_STEPS})
_PRE_WRITTEN_VARIANTS = frozenset({"separately", "again", "booked"})


def is_pre_written(step: Step) -> bool:
    return step.id in _PRE_WRITTEN_STEPS or step.facts.get("variant") in _PRE_WRITTEN_VARIANTS


# Fixed choices per step, as option ids. Labels per language live in config/messages.yaml.
YES_NO = ["yes", "no"]
COUNTRIES = ["ES", "MX"]
STORE_CHOICE = ["store_all", "store_choose"]
AVAILABILITY = ["full_time", "part_time", "weekends"]
SCHEDULE = ["morning", "afternoon", "evening", "flexible"]
