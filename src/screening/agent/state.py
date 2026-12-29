"""The candidate's state as the agent sees it: plain Pydantic objects, no database.

``store/`` loads and saves this; the agent only ever receives and returns it.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from screening.agent.geo import StoreDistance
from screening.vocab import (
    Availability,
    Country,
    Language,
    LicenceClass,
    Reason,
    RightToWorkBasis,
    Schedule,
    Status,
    VehicleType,
    Weekday,
    YesNoUnsure,
)

Gate = Literal["age", "right_to_work", "area", "vehicle", "licence", "insurance", "start_date"]
GATES: tuple[Gate, ...] = (
    "age",
    "right_to_work",
    "area",
    "vehicle",
    "licence",
    "insurance",
    "start_date",
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class HoursRange(_Model):
    """Hours a week they'd like. One number is both ends; no maximum is "as many as possible"."""

    min: float | None = None
    max: float | None = None


class Fields(_Model):
    """Screening answers as language-neutral ids. None means not known yet."""

    full_name: str | None = None
    age_18_plus: bool | None = None
    right_to_work: YesNoUnsure | None = None
    right_to_work_basis: RightToWorkBasis | None = None
    postcode: str | None = None
    stores_in_reach: list[StoreDistance] = Field(default_factory=list)
    stores_chosen: Literal["all"] | list[str] | None = None
    commute_to: StoreDistance | None = None
    own_vehicle: bool | None = None
    vehicle_type: VehicleType | None = None
    licence_held: bool | None = None
    licence_class: LicenceClass | None = None
    licence_years_held: float | None = None
    insured_for_rider: YesNoUnsure | None = None
    availability: Availability | None = None
    preferred_schedule: Schedule | None = None
    shift_grid: dict[Weekday, list[str]] | None = None
    start_date: date | None = None
    experience_years: float | None = None
    experience_platforms: list[str] | None = None
    # Optional, asked after the call is booked.
    vehicle_in_own_name: bool | None = None
    hours_per_week: HoursRange | None = None
    keep_me: Literal["yes", "no"] | None = None


class PlanAnswer(_Model):
    """The answer to one plan-to-fix question."""

    has_plan: bool | None = None
    ready_by: date | None = None


# A message of theirs that Claude hasn't been able to read, for a recruiter to look at.
UNREAD_FLAG = "message_not_read"


class ToldOutcome(_Model):
    """An outcome as the candidate heard it."""

    status: Status
    reason: Reason | None = None
    reasons: list[Reason] = Field(default_factory=list)
    ready_by: date | None = None


class Progress(_Model):
    """What the conversation has done so far, beyond the field values."""

    attempts: dict[str, int] = Field(default_factory=dict)
    redirects: dict[str, int] = Field(default_factory=dict)  # off-topic replies, per field asked
    gave_up: list[str] = Field(default_factory=list)
    # The part of a name we have so far, joined to the surname when it comes and kept if it never
    # does. Usually one word, as in "Lucía".
    one_word_name: str | None = None
    keep_me_pending: bool = False  # asked, no answer yet: ``keep_me`` is "no", as silence means no
    confirmed: list[str] = Field(default_factory=list)
    refused: dict[str, str] = Field(default_factory=dict)  # the value a "no" turned down, per step
    readback_refused: bool = False  # "no" to the read-back, and not yet what to change
    # The newest stored message when the last question went out. Ids, not times: the test clock can
    # be reset to before the question.
    asked_after_message: int | None = None
    plans: dict[Gate, PlanAnswer] = Field(default_factory=dict)
    insurance_reasked: bool = False
    commute_answer: bool | None = None
    # What a draft was based on, while an answer that changed since is waiting for a recruiter.
    answers_before_change: dict[str, Any] | None = None
    store_choice_mode: Literal["all", "choose"] | None = None
    start_date_relative: bool = False
    clarify_options: list[str] | None = None  # the vehicles an ambiguous answer could mean
    clarify_availability: list[Availability] | None = None  # the same for availability
    # "which_country": the place they named is only in the other country, so we ask which one they
    # want to work in. "other_country": they named another one after telling us.
    location_unresolved: (
        Literal["unknown", "ambiguous", "which_country", "other_country"] | None
    ) = None
    place_elsewhere: str | None = None  # that place in their words, used if they move country
    # What they wrote when they named the other country once verified, for a recruiter to read.
    other_country_said: str | None = None
    country_settled: bool = False  # they've answered which country they want to work in
    previous_country: Country | None = None  # the one we had before they moved
    ask_right_to_work_afresh: bool = False  # moved country, and not asked about the new one yet
    # They named a nationality that needs a permit here, so "yes" alone isn't citizenship.
    other_nationality_said: bool = False
    country_named: bool = False  # said which country the jobs are in, so they could correct it
    outcome_told: bool = False
    # The outcome they had when something they said opened the chat again, until the new one, and
    # whether their answers now say something else.
    outcome_before_change: ToldOutcome | None = None
    answers_differ: bool = False
    has_some_experience: bool = False  # they've delivered before, and haven't said how long
    upload_link_sent: bool = False
    # Call times as in agent/booking.py: the list they last saw, in its order, and the one booked.
    call_slots_offered: list[str] = Field(default_factory=list)
    call_slot: str | None = None
    optional_done: list[str] = Field(default_factory=list)  # asked and answered, or skipped
    opted_out: bool = False
    goodbye_sent: bool = False  # the one reply they get after opting out
    # Every message up to this stored id has been read for an opt-out, or is in ``unread_tries``:
    # the ones no turn could read yet, by stored id, with how many later turns have tried.
    read_up_to: int | None = None
    unread_tries: dict[int, int] = Field(default_factory=dict)
    never_read: list[int] = Field(default_factory=list)  # given up on, for a recruiter to read
    # We've just given up on one. It may have asked us to stop, so nothing goes out unprompted
    # until they write something we can read.
    wait_for_them: bool = False


class MemoryItem(_Model):
    """One entry in the candidate memory (docs/decisions/agent-architecture-state-machine.md)."""

    id: str
    words: str | None = None
    message_id: str | None = None
    asked: str | None = None
    interpretation: str
    field: str | None = None
    time_frame: str | None = None
    status: Literal["open", "resolved"] = "open"
    pinned: bool = False
    flag: Literal["sensitive", "manipulation"] | None = None
    created_at: datetime
    updated_at: datetime

    @property
    def never_drop(self) -> bool:
        return self.pinned or self.flag == "manipulation"


class Memory(_Model):
    """Typed fields that code acts on, plus a growing list for everything else."""

    preferred_name: str | None = None
    contact_time: str | None = None
    deferred_questions: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    items: list[MemoryItem] = Field(default_factory=list)
    next_item_number: int = 1


class CandidateState(_Model):
    """Everything the agent needs about one candidate between turns."""

    phone: str
    country: Country
    language: Language
    status: Status = Status.IN_PROGRESS
    reason: Reason | None = None
    reasons: list[Reason] = Field(default_factory=list)
    ready_by: date | None = None
    flags: list[str] = Field(default_factory=list)
    fields: Fields = Field(default_factory=Fields)
    progress: Progress = Field(default_factory=Progress)
    memory: Memory = Field(default_factory=Memory)
    last_step: str | None = None

    def outcome(self) -> ToldOutcome:
        return ToldOutcome(
            status=self.status, reason=self.reason, reasons=self.reasons, ready_by=self.ready_by
        )

    def set_outcome(self, outcome: ToldOutcome) -> None:
        self.status, self.reason = outcome.status, outcome.reason
        self.reasons, self.ready_by = list(outcome.reasons), outcome.ready_by

    def add_flag(self, flag: str) -> None:
        if flag not in self.flags:
            self.flags.append(flag)

    def set_flag(self, flag: str, on: bool) -> None:
        if on:
            self.add_flag(flag)
        elif flag in self.flags:
            self.flags.remove(flag)

    def is_confirmed(self, what: str) -> bool:
        return what in self.progress.confirmed

    def confirm(self, what: str) -> None:
        if what not in self.progress.confirmed:
            self.progress.confirmed.append(what)

    def unconfirm(self, what: str) -> None:
        if what in self.progress.confirmed:
            self.progress.confirmed.remove(what)
