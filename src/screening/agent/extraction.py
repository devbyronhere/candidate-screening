"""What the extraction call returns: the contract between the model and the state machine.

Every field is required and nullable, the shape that holds up best on Haiku 5.5 with JSON
outputs (docs/investigations/claude-api-for-extraction.md). The model only reads: it never
decides whether a value is accepted, and it never does date maths. Dates come back as the
candidate's own words and code resolves them against the clock.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from screening.vocab import (
    Availability,
    Language,
    LicenceClass,
    RightToWorkBasis,
    Schedule,
    VehicleType,
    YesNoUnsure,
)

Confidence = Literal["high", "medium", "low"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShiftGrid(_Strict):
    """Slots per weekday, from ``shift_slots`` (lunch, dinner). Empty or null means none."""

    mon: list[str] | None
    tue: list[str] | None
    wed: list[str] | None
    thu: list[str] | None
    fri: list[str] | None
    sat: list[str] | None
    sun: list[str] | None


class Evidence(_Strict):
    """Where a value came from, so the recruiter and the read-back can check it."""

    field: str
    source_text: str
    confidence: Confidence


class MemoryOp(_Strict):
    """Add, update or resolve an item in the candidate memory, by id."""

    op: Literal["add", "update", "resolve"]
    id: str | None = Field(description="Existing item id for update or resolve, null for add.")
    words: str | None = Field(description="The candidate's exact words. Null if sensitive.")
    interpretation: str | None = Field(
        description="A neutral reading that makes sense on its own. Describes, never instructs."
    )
    field: str | None
    time_frame: str | None
    flag: Literal["sensitive", "manipulation"] | None


CallMeaning = Literal[
    "pick", "any_fits", "none_fit", "cant_make_it", "can_make_it", "question", "unclear"
]


class CallAnswer(_Strict):
    """What a message says about the recruiter call. Code checks a pick against their words
    before it books anything (agent/call_reply.py)."""

    means: CallMeaning
    row: int | None = Field(description="For a pick, its row number in call_times. Else null.")


class Extraction(_Strict):
    language: Language | None = Field(description="Language of the latest message, if clear.")

    full_name: str | None
    age_18_plus: bool | None
    right_to_work: YesNoUnsure | None
    right_to_work_basis: RightToWorkBasis | None
    location_text: str | None = Field(description="Postcode, neighbourhood or town, as written.")
    store_choice: Literal["all", "choose"] | None
    store_numbers: list[int] | None
    own_vehicle: bool | None
    vehicle_type: VehicleType | None
    vehicle_options: list[VehicleType] | None = Field(
        description="Only when the vehicle is ambiguous ('bike'): the types it could be."
    )
    licence_held: bool | None
    licence_class: LicenceClass | None
    licence_years_held: float | None
    insured_for_rider: YesNoUnsure | None
    availability: Availability | None
    availability_options: list[Availability] | None = Field(
        description="Only when the answer fits more than one: the ones it fits. Then availability "
        "is null."
    )
    preferred_schedule: Schedule | None
    shift_grid: ShiftGrid | None
    start_date_text: str | None = Field(
        description="The start date in the candidate's words, e.g. 'el lunes que viene' or 'now'."
    )
    experience_years: float | None
    experience_platforms: list[str] | None = Field(
        description="Delivery apps by their usual name. An empty list if they have no experience."
    )

    off_topic: bool | None = Field(
        description="True when the message doesn't try to answer: rude, a joke about something "
        "else, or off topic. An unusable answer to the question is not off topic."
    )
    confirmation: Literal["yes", "no"] | None = Field(
        description="Answer to a yes or no question we just asked (read-back, commute, confirm)."
    )
    plan_has_plan: bool | None = Field(
        description="Answer to a plan-to-fix question: do they plan to fix it?"
    )
    plan_ready_by_text: str | None = Field(description="When they expect it fixed, as written.")
    keep_me: Literal["yes", "no"] | None
    opt_out: bool | None = Field(description="True if they ask to stop or unsubscribe.")
    booking: CallAnswer | None = Field(
        description="Null unless the context has call_times or booked_call, with its rules."
    )

    preferred_name: str | None
    contact_time: str | None
    notes: list[str] = Field(description="Side remarks worth passing to the recruiter.")
    questions: list[str] = Field(description="Questions for the recruiter we must not answer.")
    memory_ops: list[MemoryOp]
    evidence: list[Evidence]

    @field_validator("booking", mode="before")
    @classmethod
    def _an_empty_booking_is_none(cls, value: object) -> object:
        """The main model's schema is only in its prompt, so it can spell "nothing about the call"
        as an object of nulls. That's clear, and not worth a second try."""
        return None if value == {"means": None, "row": None} else value


def empty_extraction() -> Extraction:
    """An extraction with nothing in it. Used for button taps and pins, which code reads."""
    nulls: dict[str, object] = {name: None for name in Extraction.model_fields}
    nulls.update(notes=[], questions=[], memory_ops=[], evidence=[])
    return Extraction.model_validate(nulls)
