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
import unicodedata
from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace
from datetime import date
from typing import cast

from pydantic import ValidationError

from screening.agent import asking, gates
from screening.agent.call_reply import BOOKING, CHANGE_FLAG, CallReply, read_call_reply
from screening.agent.common_answers import FILLS, CommonAnswers, asks_to_stop
from screening.agent.dates import ResolvedDate, resolve_date
from screening.agent.documents import missing_documents
from screening.agent.extraction import Extraction, empty_extraction
from screening.agent.geo import Gazetteer, LocationLookup
from screening.agent.nationality import claimed_nationality
from screening.agent.optional import (
    only_side_notes,
    optional_answered,
    read_optional,
    without_lookalikes,
)
from screening.agent.reach import MOTOR_VEHICLES, in_area, nearest_store, refresh_reach
from screening.agent.redaction import was_redacted
from screening.agent.rules import vehicle_allowed
from screening.agent.state import GATES, CandidateState, Gate, PlanAnswer, ToldOutcome
from screening.agent.steps import (
    AVAILABILITY,
    CONFIRM_STEPS,
    COUNTRIES,
    FIELD_OF_STEP,
    OPTIONAL_STEPS,
    PLACE_STEPS,
    SCHEDULE,
    STORE_CHOICE,
    YES_NO,
    Step,
)
from screening.settings import Settings
from screening.text import fold
from screening.vocab import (
    WEEKDAYS,
    Attachment,
    Country,
    MediaKind,
    Reason,
    Status,
    VehicleType,
)

# "López", "O'Brien" with either apostrophe, and the short forms real names have: "Ma.", "P.", "y".
_NAME_WORD = re.compile(r"^[^\W\d_]+(?:[-'\u2019][^\W\d_]+)*\.?$", re.UNICODE)
_SURNAME_PARTICLES = frozenset({"de", "del", "la", "las", "los", "san", "santa"})
_NAME_MAX_LENGTH = 120  # The database column's length.
_MAX_EXPERIENCE_YEARS = 60  # A sanity bound on input, not a tunable choice.
_MAX_LICENCE_YEARS = 70


@dataclass
class Inbound:
    """What arrived from the candidate, as the agent sees it."""

    text: str = ""
    button_id: str | None = None
    pin: tuple[float, float] | None = None
    media_count: int = 0
    media_kind: MediaKind | None = None
    # Sent before our last question reached them, so a bare "sí" can't be an answer to it.
    before_question: bool = False

    @property
    def attachment(self) -> Attachment | None:
        if self.pin is not None:
            return "pin"
        return (self.media_kind or "other") if self.media_count else None

    @property
    def shown(self) -> str:
        return message_shown(self.text, self.attachment)


_ATTACHMENT_SHOWN: dict[str, str] = {
    "pin": "[location pin]",
    "voice": "[voice note]",
    "document": "[photo or document]",
    "other": "[photo, voice note or file]",
}


def message_shown(text: str, attachment: str | None) -> str:
    """A candidate's message as the chat history and transcripts show it. A pin or a file has no
    text of its own, and a blank line reads as if they said nothing."""
    if attachment is None:
        return text
    return f"{text} {_ATTACHMENT_SHOWN[attachment]}".strip()


@dataclass
class Applied:
    """What changed this turn, for the reply call and the trace."""

    learned: list[str] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)
    language_changed: bool = False
    country_changed: bool = False
    clarifying: bool = False  # an ambiguous answer we haven't offered the choices for yet
    refused_readback: bool = False  # "no" to the read-back; we ask what to change next
    needs_detail: bool = False  # a clear answer that only needs a detail ("a bit" of experience)
    # The question whose answer we couldn't use, so asking it again says so. Never set for a clear
    # answer that needs a detail, a question to us or an off-topic message.
    not_understood: str | None = None
    dont_know: str | None = None  # the question they don't know the answer to yet
    # We've just given up on a question, so it stays open and the reply says a recruiter will ask.
    skipped: bool = False
    # The outcome changed for someone who said STOP, so it's saved and nothing is sent.
    silent: bool = False
    call: CallReply | None = None  # what the message means for the recruiter call, if anything
    # They're verified and named the other country, so nothing changed and a recruiter looks at it.
    other_country: bool = False
    # They told us a nationality that needs a permit here, so we ask about the right to work again.
    other_nationality: bool = False

    @property
    def call_change(self) -> bool:
        """They can't make the booked call, so a recruiter finds a new time."""
        return self.call is not None and self.call.means == "cant_make_it"


# --- Applying the extraction ----------------------------------------------------------------------

# Consent, confirmations and gates: a "sí" or "no" settles these, so it has to be an answer to the
# question itself and never to one before it. A plan-to-fix step is a gate too.
_NEEDS_OWN_ANSWER = frozenset(
    {"keep_me", "commute_offer", "age_18_plus", "right_to_work", "own_vehicle", "licence_class",
     "insured_for_rider", "booking", *OPTIONAL_STEPS, *CONFIRM_STEPS}
)  # fmt: skip


def step_answered(state: CandidateState, inbound: Inbound) -> str | None:
    """The question this message can answer: the last one we sent, unless the message (or the
    button they tapped) came from before it."""
    asked = state.last_step
    tapped, _, option = (inbound.button_id or "").rpartition(":")
    if option and tapped and tapped != asked:
        return None
    if asked is None or not inbound.before_question:
        return asked
    held = asked in _NEEDS_OWN_ANSWER or asked.startswith("plan_to_fix.")
    return None if held else asked


def record_opt_out(state: CandidateState) -> None:
    """They asked us to stop. It withdraws consent to keep their details too
    (docs/decisions/talent-pool-keep-me-question.md). If an answer they changed had opened the chat
    again, the last outcome they heard stays, flagged when their answers no longer fit it."""
    p = state.progress
    p.opted_out = True
    p.keep_me_pending = False
    state.fields.keep_me = "no"
    if p.outcome_before_change is not None and not p.outcome_told:
        state.set_outcome(p.outcome_before_change)
        p.outcome_before_change, p.outcome_told = None, True
        if p.answers_differ:  # or it's there already, for a document that says otherwise
            state.add_flag(OUTCOME_CHANGED_FLAG)


def apply_extraction(
    state: CandidateState,
    ex: Extraction,
    inbound: Inbound,
    settings: Settings,
    today: date | Callable[[Country], date],
    held: frozenset[Gate] = frozenset(),
) -> Applied:
    """Fold one message into the state. Values are checked here, never trusted from the model.

    ``today`` can be a function of the country, since the same message can move the candidate to
    the other one, where "mañana" may be a different day.

    ``held`` is the gates we hold a document or a recruiter's decision for. An answer that changes
    one of those after the outcome is flagged, and anything else is worked out again."""
    applied = Applied()
    before = state.model_copy(deep=True) if state.progress.outcome_told else None
    f, p = state.fields, state.progress
    asked = step_answered(state, inbound)
    here = today(state.country) if callable(today) else today
    was_against = _against_what_we_hold(state, held, settings, here)
    call = None
    if inbound.button_id is None or asked == BOOKING:  # a tap answers our question
        call = read_call_reply(state, inbound.text, ex, asked, here, settings)
    # Before anything else, whatever this message is: the opt-out can come from an earlier one
    # nobody had read.
    if ex.opt_out or asks_to_stop(inbound.text):
        applied.call = call
        if applied.call_change:  # even beside a STOP: a recruiter shouldn't ring for nothing
            state.add_flag(CHANGE_FLAG)
        record_opt_out(state)
        return applied
    if inbound.button_id is not None:
        # The step in front of the option ("confirm:yes") has done its job. A tap on an older
        # question says nothing: its label is all the text there is.
        inbound = replace(inbound, button_id=inbound.button_id.rpartition(":")[2])
        if asked is None and state.last_step is not None:
            return applied

    applied.call = call
    if applied.call_change:
        state.add_flag(CHANGE_FLAG)
    if (
        ex.language is not None
        and ex.language != state.language
        and not _says_no_language(inbound.text, ex.full_name)
    ):
        state.language = ex.language
        applied.language_changed = True
    fixed_here = bool(held) or state.status is Status.VERIFIED
    if fixed_here and _names_the_other_country(state, ex, inbound, asked, settings):
        # A document we hold, or a recruiter's decision, is about this country. Anything else in the
        # message ("ahora vivo en México y tengo la A1") is about the other one, so none is taken.
        reading = asking.read(inbound.text) if inbound.text.strip() else "tells"
        if reading == "tells" or (before is None and reading == "unclear"):
            applied.other_country = True
            p.other_country_said = inbound.shown[: settings.memory_note_max_chars]
            state.add_flag(OTHER_COUNTRY_FLAG)
            p.location_unresolved = p.place_elsewhere = None
            ex, asked = only_side_notes(ex), None
            inbound = replace(inbound, pin=None, button_id=None)
        elif before is None:  # "¿puedo trabajar en México?", with the chat open again
            ex = ex.model_copy(update={"location_text": None})
    if asked == BOOKING:
        ex = without_lookalikes(ex)
    elif applied.call is not None:
        # About the call, so it answers nothing: "no puedo a esa hora" isn't a no to our question.
        ex, asked = only_side_notes(ex), None
    elif asked in OPTIONAL_STEPS:
        read = read_optional(state, asked, inbound.text, inbound.button_id, ex)
        # A question back, or a voice note we can't hear, gets the question again.
        if read or not (any(q.strip() for q in ex.questions) or inbound.media_count):
            optional_answered(state, asked)
        ex = only_side_notes(ex) if read else without_lookalikes(ex)

    if before is not None:
        ex = _only_what_they_tell_us(state, ex, inbound)
    ex = _with_common_answer(state, ex, inbound, asked, applied, settings)
    _apply_location(state, ex, inbound, asked, settings, applied)
    if callable(today):
        today = today(state.country)
    _apply_button(state, inbound, asked, applied, settings)
    ex = _without_planned(with_tapped_answer(ex, inbound.button_id, asked), state, asked)

    if ex.full_name is not None:
        said = _joined_name(p.one_word_name, ex.full_name) if asked == "full_name" else ex.full_name
        name = _clean_name(said)
        if name is None and (part := _part_of_name(said)) is not None:
            p.one_word_name = part
        if _set_if_valid(state, applied, "full_name", name, "one_word_or_junk"):
            state.set_flag("incomplete:full_name", False)
    if ex.age_18_plus is not None:
        _set(state, applied, "age_18_plus", ex.age_18_plus)
    ex = _without_other_nationality(state, ex, inbound, asked, applied, settings, held)
    if ex.right_to_work is not None:
        _set(state, applied, "right_to_work", ex.right_to_work)
    if ex.right_to_work_basis is not None:
        f.right_to_work_basis = ex.right_to_work_basis

    if asked in ("store_choice", "store_choice_numbers") and inbound.button_id is None:
        _apply_store_choice(state, ex, applied)

    vehicle_before = (f.own_vehicle, f.vehicle_type)
    had_unusable = _unusable(state, settings)
    if ex.vehicle_type is not None:
        _set(state, applied, "vehicle_type", ex.vehicle_type)
        p.clarify_options = None
        # A bicycle set this to no by itself, so correcting it to a motorbike takes that back.
        if f.own_vehicle is None or (had_unusable and not _unusable(state, settings)):
            _set(state, applied, "own_vehicle", True)
    elif ex.vehicle_options and asked in ("own_vehicle", "vehicle_type"):
        options = [v for v in dict.fromkeys(ex.vehicle_options)]
        if len(options) >= 2:
            # Offering the choices is free. Still ambiguous after that is a failed try.
            applied.clarifying = p.clarify_options is None
            p.clarify_options = list(options)
            if f.own_vehicle is None:
                _set(state, applied, "own_vehicle", True)
    if ex.own_vehicle is not None:
        _set(state, applied, "own_vehicle", ex.own_vehicle)
        if ex.own_vehicle is False and ex.vehicle_type is None and not _unusable(state, settings):
            f.vehicle_type = None
    if _unusable(state, settings) and f.own_vehicle is not False:
        # A bicycle isn't a vehicle they can work with while bicycles are off, so code says no
        # vehicle and keeps the type for the reason (docs/design.md, section 3).
        _set(state, applied, "own_vehicle", False)
    if f.own_vehicle is False:
        p.clarify_options = None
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
        years = _years_or_none(ex.licence_years_held, _MAX_LICENCE_YEARS)
        _set_if_valid(state, applied, "licence_years_held", years, "out_of_range")
    if ex.insured_for_rider is not None:
        _set(state, applied, "insured_for_rider", ex.insured_for_rider)
    _apply_availability(state, ex, asked, applied)
    if ex.preferred_schedule is not None:
        _set(state, applied, "preferred_schedule", ex.preferred_schedule)
    if ex.shift_grid is not None:
        grid = _clean_grid(ex.shift_grid.model_dump(), settings)
        grid_before = f.shift_grid
        if (
            _set_if_valid(state, applied, "shift_grid", grid, "no_days_or_shifts")
            and f.shift_grid != grid_before
        ):
            _reconfirm(state, "shift_grid", asked)
    if ex.start_date_text is not None and asked not in _PLAN_STEPS:
        _apply_start_date(state, ex.start_date_text, today, applied, settings)
    if ex.experience_years is not None:
        years = _years_or_none(ex.experience_years, _MAX_EXPERIENCE_YEARS)
        _set_if_valid(state, applied, "experience_years", years, "out_of_range")
    if ex.experience_platforms is not None:
        platforms = [_platform_id(name, settings) for name in ex.experience_platforms]
        _set(state, applied, "experience_platforms", list(dict.fromkeys(platforms)))
    if asked == "experience" and f.experience_years is None and f.experience_platforms == []:
        # "None" or "never": no platforms and no years means no experience.
        _set(state, applied, "experience_years", 0.0)
    if f.experience_years == 0 and f.experience_platforms is None:
        f.experience_platforms = []
    if asked == "experience" and f.experience_years is None:
        some = CommonAnswers.default().mentions("some_experience", inbound.text)
        applied.needs_detail = applied.needs_detail or some or ex.confirmation == "yes"
        p.has_some_experience = p.has_some_experience or applied.needs_detail

    if asked is not None and asked.startswith("plan_to_fix."):
        gate = cast("Gate", asked.removeprefix("plan_to_fix."))
        _apply_plan(state, gate, ex, today, settings)
    if asked == "commute_offer" and ex.confirmation is not None and inbound.button_id is None:
        _apply_commute(state, ex.confirmation == "yes", settings)
    if asked == "keep_me":
        answer = ex.keep_me or ex.confirmation
        if answer is not None:
            f.keep_me = answer
            p.keep_me_pending = False
    if asked in CONFIRM_STEPS and inbound.button_id is None:
        said_again = {
            "start_date_confirm": ex.start_date_text is not None
            and "start_date" not in applied.rejected,
            "shift_grid_confirm": ex.shift_grid is not None
            and "shift_grid" not in applied.rejected,
        }
        # "OK" to "what's wrong, and what should it say?" is a nod, not a yes to the read-back.
        nod = asked == "confirm" and p.readback_refused and ex.confirmation == "yes"
        _apply_confirmation(state, asked, None if nod else ex.confirmation, applied, settings,
                            brought_back=said_again.get(asked, False))  # fmt: skip

    if ex.preferred_name:
        state.memory.preferred_name = ex.preferred_name.strip()[:60]
    if ex.contact_time:
        state.memory.contact_time = ex.contact_time.strip()[:60]
    for note in ex.notes:
        if note.strip():
            state.memory.notes.append(note.strip()[: settings.memory_note_max_chars])
    for question in ex.questions:
        if question.strip():
            state.memory.deferred_questions.append(
                question.strip()[: settings.memory_note_max_chars]
            )

    if not inbound.media_count:
        # A voice note may well hold the answer. Not being able to read it is our limit, so it's
        # never a failed try: we ask them to type it, as many times as they send one.
        _count_attempt(state, ex, asked, applied, settings, inbound.text)
    if "vehicle_type" in p.gave_up:
        p.clarify_options = None
    if "work_country" in p.gave_up and p.location_unresolved == "which_country":
        # We go with the country we had, and say which one it is when we ask where they live.
        p.location_unresolved, p.country_settled = "other_country", True
        p.country_named = False
    if "availability" in p.gave_up:
        p.clarify_availability = None
    _flag_not_sure(state, settings)
    if before is not None:
        _take_later_plan(state, before, ex, settings, today)
        _rework_outcome(state, before, applied, settings, today, held)
    else:
        # The chat is open again: the new outcome comes later, and a recruiter still has to know
        # that an answer goes against a document we hold.
        against = _against_what_we_hold(state, held, settings, today)
        if against or was_against:
            state.set_flag(OUTCOME_CHANGED_FLAG, bool(against))
    return applied


OUTCOME_CHANGED_FLAG = "answers_changed_after_outcome"


def _against_what_we_hold(
    state: CandidateState, held: frozenset[Gate], settings: Settings, today: date
) -> set[Gate]:
    """The gates we hold something for that their answers now fail."""
    if not held:
        return set()
    now = gates.evaluate(state, settings, today)
    return {g for g in held if now[g].status == "fail"}


def _take_later_plan(
    state: CandidateState, before: CandidateState, ex: Extraction, settings: Settings, today: date
) -> None:
    """ "I'm getting my A1 in March after all", said once the outcome is known. It's about the one
    thing they were missing, so with two missing we can't tell and leave it. A bare yes or no is
    the answer to another question."""
    says_plan = ex.plan_has_plan is not None and ex.confirmation is None and ex.keep_me is None
    if not says_plan and not ex.plan_ready_by_text:
        return
    was = gates.evaluate(before, settings, today)
    missing: list[Gate] = [
        g for g, r in gates.evaluate(state, settings, today).items() if r.needs_plan
    ]
    if len(missing) != 1 or not was[missing[0]].needs_plan:
        return
    gate, plans = missing[0], state.progress.plans
    known = plans.pop(gate, None)
    _apply_plan(state, gate, ex, today, settings)
    if plans[gate].has_plan is None:
        plans.pop(gate)
        if known is not None:
            plans[gate] = known


def _rework_outcome(
    state: CandidateState,
    before: CandidateState,
    applied: Applied,
    settings: Settings,
    today: date,
    held: frozenset[Gate],
) -> None:
    """The latest answer wins, after the outcome too (docs/decisions/outcomes-and-statuses.md).
    A changed gate opens the chat again: ``next_step`` asks what's now missing, plan to fix it
    included, then gives the new outcome. So does an address that needs its stores or its country
    asked again. Where we hold a document or a recruiter has decided, the status stays and a
    recruiter sees a flag."""
    now = gates.decide_outcome(state, settings, today)
    p = state.progress
    told = Status.QUALIFIED if state.status == Status.VERIFIED else state.status
    gates_before = gates.evaluate(before, settings, today)
    gates_now = gates.evaluate(state, settings, today)
    changed: set[Gate] = {g for g in GATES if gates_before[g] != gates_now[g]
               or before.progress.plans.get(g) != p.plans.get(g)}  # fmt: skip
    if (
        Reason.START_DATE_TOO_FAR in state.reasons
        and before.fields.start_date != state.fields.start_date
    ):
        # Too far off when they were told, and maybe near enough by now, so today's reading of the
        # old date can look the same as the new one.
        changed.add("start_date")
    which_country = p.location_unresolved == "which_country"
    lost_stores = (
        before.fields.stores_chosen is not None
        and state.fields.stores_chosen is None
        and bool(state.fields.stores_in_reach)
    )
    if which_country and (p.opted_out or "area" in held):
        p.location_unresolved = p.place_elsewhere = None  # nobody to ask
    # Something we hold already says otherwise, so a second change doesn't undo it either.
    contradicted = bool(changed and _against_what_we_hold(state, held, settings, today))
    if changed & held or contradicted or ("area" in held and (which_country or lost_stores)):
        # The recruiter may have decided against what the answers say, so two answers can work out
        # the same and still matter: no start date, which they let through, and now no insurance.
        was = gates.decide_outcome(before, settings, today)
        back = was != now and (now.status, now.reasons) == (told, state.reasons)
        state.set_flag(OUTCOME_CHANGED_FLAG, not back)
        return
    # Against the outcome they were told, not one worked out again today.
    differs = bool(changed) and (now.status, now.reasons, now.ready_by) != (
        told, state.reasons, state.ready_by,
    )  # fmt: skip
    if differs:
        state.set_flag(OUTCOME_CHANGED_FLAG, False)
        for gate in changed:
            if gates_now[gate].status == "fail" and gates_before[gate].status != "fail":
                _forget_plan(state, gate)
    if p.opted_out:
        if differs:
            finalise_outcome(state, settings, today)
            applied.silent = True
        if lost_stores:
            state.add_flag("incomplete:stores_chosen")
        return
    if not (differs or which_country or lost_stores):
        return
    if lost_stores:
        p.attempts.pop("stores_chosen", None)  # new stores, so a new question
    p.outcome_told, p.answers_differ = False, differs
    p.outcome_before_change = state.outcome()
    state.set_outcome(ToldOutcome(status=Status.IN_PROGRESS))


def _forget_plan(state: CandidateState, gate: Gate) -> None:
    """Lost again after they had it: whatever they planned the first time is out of date."""
    p, key = state.progress, f"plan_to_fix.{gate}"
    p.plans.pop(gate, None)
    p.attempts.pop(key, None)
    if key in p.gave_up:
        p.gave_up.remove(key)


def _unusable(state: CandidateState, settings: Settings) -> bool:
    vehicle = state.fields.vehicle_type
    return vehicle is not None and not vehicle_allowed(vehicle, settings)


def _says_no_language(text: str, full_name: str | None) -> bool:
    """Only a name, or no words at all, like a postcode. The model still guesses a language for
    those, and an English speaker called "Lucía Ferrer Gil" got the next question in Spanish."""
    if not text.strip():
        return False
    only_name = full_name is not None and fold(text).strip(" .,!") == fold(full_name)
    return only_name or not any(c.isalpha() for c in text)


# The fields each plan-to-fix question is about, by step id.
_PLAN_STEPS: dict[str, tuple[str, ...]] = {
    "plan_to_fix.age": ("age_18_plus",),
    "plan_to_fix.right_to_work": ("right_to_work", "right_to_work_basis"),
    "plan_to_fix.vehicle": ("own_vehicle", "vehicle_type", "vehicle_options"),
    "plan_to_fix.licence": ("licence_held", "licence_class", "licence_years_held"),
    "plan_to_fix.insurance": ("insured_for_rider",),
}


def _without_planned(ex: Extraction, state: CandidateState, asked: str | None) -> Extraction:
    """Drop what they plan to have, which isn't what they have now.

    "I'm buying a 125 in February" answers the vehicle plan; it doesn't give them a motorbike
    today. The same goes for a motor vehicle mentioned later by someone who said they have none,
    unless they now say they do."""
    drop: set[str] = set()
    if asked in _PLAN_STEPS and (ex.plan_has_plan or ex.plan_ready_by_text):
        drop.update(_PLAN_STEPS[asked])
    if asked == "plan_to_fix.vehicle" and ex.confirmation == "yes" and not ex.own_vehicle:
        drop.add("vehicle_type")  # "sí, una moto" is what they plan to get
    if (
        state.fields.own_vehicle is False
        and state.fields.vehicle_type is None
        and not ex.own_vehicle
        and ex.vehicle_type in MOTOR_VEHICLES
        and asked not in ("own_vehicle", "vehicle_type")
    ):
        drop.add("vehicle_type")
    return ex.model_copy(update=dict.fromkeys(drop)) if drop else ex


def _with_common_answer(
    state: CandidateState,
    ex: Extraction,
    inbound: Inbound,
    asked: str | None,
    applied: Applied,
    settings: Settings,
) -> Extraction:
    """When the whole message is on the common answers list for the question we just asked, code's
    reading wins (docs/decisions/common-answers-list.md): the model has called "none" unclear, and
    told someone who wrote "whenever" that it isn't a date. Everything else it read into those few
    words goes too, except its notes."""
    if asked is None or inbound.before_question or inbound.attachment or inbound.button_id:
        return ex
    if asked == "confirm" and state.progress.readback_refused:
        return ex  # the list is for the read-back, and this answers "what's wrong with it?"
    meaning = CommonAnswers.default().meaning(asked, inbound.text)
    if meaning is None:
        return ex
    if asked == "work_country" and _names_another_country(state, ex, meaning, settings):
        # Moving country wipes answers, so when the two readings disagree nobody moves and we ask
        # again (docs/decisions/country-from-phone-number.md).
        return ex.model_copy(update={"location_text": None})
    if asked == "experience" and meaning == "none" and state.fields.experience_platforms:
        return ex  # they named an app, so this is about something else
    applied.needs_detail = asked == "experience" and meaning == "some"
    kept = {name: getattr(ex, name) for name in _NOT_ANSWERS}
    return empty_extraction().model_copy(update=kept | FILLS[asked][meaning])


def _names_another_country(
    state: CandidateState, ex: Extraction, country: str, settings: Settings
) -> bool:
    """Whether the place the model read is clearly in a country other than ``country``."""
    if not ex.location_text:
        return False
    lookup = Gazetteer.default().lookup(
        ex.location_text, state.country, fuzzy_cutoff=settings.location_fuzzy_cutoff
    )
    read = lookup.place.country if lookup.place else lookup.country
    if lookup.other_country:
        read = _other(state.country)
    return read is not None and read != country


# What an extraction holds besides answers to our questions.
_NOT_ANSWERS = ("language", "opt_out", "preferred_name", "contact_time", "notes", "questions",
                "memory_ops", "evidence")  # fmt: skip
# Said after the outcome, and it may or may not change an answer. A recruiter reads it.
TO_CHECK_FLAG = "may_have_changed_an_answer"


def _only_what_they_tell_us(state: CandidateState, ex: Extraction, inbound: Inbound) -> Extraction:
    """After the outcome, a question or a what-if changes nothing, even when the model reads an
    answer into it. When the message could be either, nothing changes and a recruiter reads it."""
    reading = asking.read(inbound.text)
    if reading == "tells" or not inbound.text.strip():
        return ex
    if reading == "unclear" and any(
        value not in (None, []) and value != getattr(state.fields, name, None)
        for name, value in ex
        if name not in (*_NOT_ANSWERS, "off_topic", "booking")  # the call is read on its own
    ):
        state.add_flag(TO_CHECK_FLAG)
    return empty_extraction().model_copy(update={n: getattr(ex, n) for n in _NOT_ANSWERS})


def _platform_id(name: str, settings: Settings) -> str:
    """The platform id for a name as the model wrote it: "Uber Eats" and "ubereats" are both
    ``uber_eats``."""
    wanted = _squash(name)
    for platform, names in settings.experience_platforms.items():
        if wanted in {_squash(n) for n in (platform, *names)}:
            return platform
    return "other"


def _squash(text: str) -> str:
    """Letters and digits only, no accents, lower case."""
    decomposed = unicodedata.normalize("NFKD", text).casefold()
    return "".join(c for c in decomposed if c.isalnum())


def _reconfirm(state: CandidateState, what: str, asked: str | None) -> None:
    """A changed value needs saying back. At the final read-back the next read-back does that,
    so it doesn't get a confirm step of its own as well."""
    if asked == "confirm":
        state.confirm(what)
    else:
        state.unconfirm(what)


def _flag_not_sure(state: CandidateState, settings: Settings) -> None:
    """Flag "not sure" as soon as it is the answer we go with, and unflag it if they later find
    out, so a chat that stops halfway still shows it."""
    f = state.fields
    state.set_flag("right_to_work_not_sure", f.right_to_work == "not_sure")
    state.set_flag(
        "insurance_not_sure",
        f.insured_for_rider == "not_sure"
        and gates.insurance_applies(state, settings)
        and not gates.insurance_reask_due(state, settings),
    )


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


def _years_or_none(years: float, most: int) -> float | None:
    return years if 0 <= years <= most else None


def _clean_name(raw: str) -> str | None:
    """First name and surname, or None. An initial or a short form is fine beside them, but
    doesn't count as either: "Juan P." still has no surname."""
    words = raw.split()
    whole = [w for w in words if len(w) >= 2 and not w.endswith(".")]
    if len(whole) < 2 or not all(_NAME_WORD.match(w) for w in words):
        return None
    lowered = [w.lower() for w in words]
    if "y" in lowered:
        # "Ortega y Gasset": a surname or two, not the second half of a sentence.
        after = [w for w in lowered[lowered.index("y") + 1 :] if w not in _SURNAME_PARTICLES]
        if len(after) not in (1, 2):
            return None
    return " ".join(words)[:_NAME_MAX_LENGTH]


def _part_of_name(raw: str) -> str | None:
    """What to keep of an answer that isn't a full name, so a recruiter has something."""
    words = [w for w in raw.split() if _NAME_WORD.match(w)]
    if not any(len(w) >= 2 for w in words):
        return None
    return " ".join(words)[:_NAME_MAX_LENGTH]


def _joined_name(part: str | None, answer: str) -> str:
    """The answer to "and your surname?" is often only the surname. Put the first name we have in
    front, unless they said it again."""
    if part is None or {_squash(w) for w in part.split()} & {_squash(w) for w in answer.split()}:
        return answer
    return f"{part} {answer}"


def _clean_grid(raw: dict[str, list[str] | None], settings: Settings) -> dict | None:
    slots = set(settings.shift_slots)
    grid = {}
    for day in WEEKDAYS:
        chosen = [s for s in (raw.get(day) or []) if s in slots]
        if chosen:
            grid[day] = sorted(set(chosen), key=settings.shift_slots.index)
    return grid or None


def _apply_location(
    state: CandidateState,
    ex: Extraction,
    inbound: Inbound,
    asked: str | None,
    settings: Settings,
    applied: Applied,
) -> None:
    gazetteer, p = Gazetteer.default(), state.progress
    cutoff = settings.location_fuzzy_cutoff
    asked_country = asked == "work_country"
    lookup: LocationLookup | None = None
    if inbound.pin is not None and settings.location_pin_allowed:
        lookup = LocationLookup(gazetteer.nearest(*inbound.pin))
    elif asked_country and (tapped := _COUNTRY_OF_BUTTON.get(inbound.button_id or "")):
        lookup = LocationLookup(None, country=tapped)
    elif ex.location_text:
        lookup = gazetteer.lookup(ex.location_text, state.country, fuzzy_cutoff=cutoff)
        if asked_country and lookup.other_country:
            # "España o México?" "Barcelona." Only one of them has it, so that's an answer.
            named_there = _other(state.country)
            found = gazetteer.lookup(ex.location_text, named_there, fuzzy_cutoff=cutoff)
            lookup = replace(found, country=named_there, other_country=False)
    if lookup is None:
        return
    named = lookup.place.country if lookup.place else lookup.country
    nowhere = lookup.place is None and not (lookup.ambiguous or lookup.other_country)
    if asked_country and named is None and nowhere:
        return  # "vivo aquí" names no country, so the question stays open
    moved = named is not None and named != state.country
    if named is not None and moved:
        _switch_country(state, named, applied)
    if named is not None and asked_country:
        p.country_settled = True
    elsewhere = p.place_elsewhere
    if named is not None and lookup.place is None and elsewhere is not None:
        # They'd named a place we only knew in the other country. If they've moved there, that's
        # where they live, and nobody is asked twice.
        p.place_elsewhere = p.location_unresolved = None
        if moved:
            lookup = gazetteer.lookup(elsewhere, named, fuzzy_cutoff=cutoff)
        if lookup.place is None:
            return
    if lookup.place is None:
        if named is None or state.fields.postcode is None:
            # Naming only the city they already gave a postcode in changes nothing.
            too_wide = lookup.ambiguous or named is not None
            p.location_unresolved = "ambiguous" if too_wide else "unknown"
            if lookup.other_country and not p.country_settled:
                # Ask which country they want to work in. Their answer was clear, so it's no
                # failed try.
                p.location_unresolved = "which_country"
                p.place_elsewhere = (ex.location_text or "")[: settings.memory_note_max_chars]
                applied.clarifying = True
            elif lookup.other_country:
                # They've told us the country, so say which one it is and ask where they live.
                p.location_unresolved = "other_country"
                p.country_named = False
            applied.rejected["postcode"] = p.location_unresolved
        return
    p.location_unresolved = p.place_elsewhere = None
    if state.fields.postcode != lookup.place.postcode:
        state.fields.stores_chosen = None
        state.fields.commute_to = None
        p.commute_answer = None
        p.store_choice_mode = None
        state.unconfirm("store_choice")
    _set(state, applied, "postcode", lookup.place.postcode)
    refresh_reach(state, settings)


_COUNTRY_OF_BUTTON: dict[str, Country] = {"ES": "ES", "MX": "MX"}

# Said once we hold a document or a recruiter has decided. They stay until a recruiter has looked.
OTHER_COUNTRY_FLAG = "named_other_country"


def _names_the_other_country(
    state: CandidateState, ex: Extraction, inbound: Inbound, asked: str | None, settings: Settings
) -> bool:
    """Whether the message has the other country in it: its name or button, a place that's only
    there, or a pin."""
    gazetteer = Gazetteer.default()
    if inbound.pin is not None and settings.location_pin_allowed:
        lookup = LocationLookup(gazetteer.nearest(*inbound.pin))
    elif asked == "work_country" and inbound.button_id in _COUNTRY_OF_BUTTON:
        lookup = LocationLookup(None, country=_COUNTRY_OF_BUTTON[inbound.button_id])
    elif ex.location_text:
        lookup = gazetteer.lookup(
            ex.location_text, state.country, fuzzy_cutoff=settings.location_fuzzy_cutoff
        )
    else:
        return False
    named = lookup.place.country if lookup.place else lookup.country
    return lookup.other_country or named not in (None, state.country)


def _without_other_nationality(
    state: CandidateState,
    ex: Extraction,
    inbound: Inbound,
    asked: str | None,
    applied: Applied,
    settings: Settings,
    held: frozenset[Gate],
) -> Extraction:
    """Drop a yes that rests only on a nationality from the other country: "soy mexicano" in Spain
    (docs/decisions/right-to-work-and-age.md). A permit they've told us about stays, and so does a
    no or a "not sure". A saved yes is asked again, once: after that, only a citizenship they name
    that counts here gets them out of the permit photo (``work_permit_upload_required``)."""
    basis = ex.right_to_work_basis
    if basis == "permit" or (basis is None and ex.right_to_work != "yes"):
        return ex
    f, p = state.fields, state.progress
    claimed = claimed_nationality(
        inbound.text,
        state.country,
        settings,
        names=(ex.full_name, f.full_name),
        answering=p.other_nationality_said and asked == "right_to_work",
    )
    if claimed == "here":
        return ex
    if claimed is None:
        # "Sí, tengo" after they told us the other one. The model reads it as citizen, because of
        # what's in the chat, so the yes counts and what it rests on doesn't.
        unknown = {"right_to_work_basis": None}
        return ex.model_copy(update=unknown) if p.other_nationality_said else ex
    dropped: dict[str, None] = {"right_to_work_basis": None}
    if ex.right_to_work == "yes":
        dropped["right_to_work"] = None
    if f.right_to_work == "yes" and f.right_to_work_basis != "permit":
        if "right_to_work" in held or p.opted_out:
            state.add_flag(TO_CHECK_FLAG)  # nothing to ask them now, so a recruiter looks at it
            return ex.model_copy(update=dropped)
        if not p.other_nationality_said:
            f.right_to_work = f.right_to_work_basis = None
            p.attempts.pop("right_to_work", None)
    p.other_nationality_said = True
    applied.other_nationality = f.right_to_work is None
    return ex.model_copy(update=dropped)


def _other(country: Country) -> Country:
    return "MX" if country == "ES" else "ES"


def _switch_country(state: CandidateState, country: Country, applied: Applied) -> None:
    """What they say wins over the guess from the phone number.

    Answers about the old country go: a postcode there, and the right to work, which was asked
    about the other country ("the right to work in Mexico" says nothing about Spain). So does the
    licence: a Mexican A1 and a Spanish A1 are different licences with the same letters."""
    f, p = state.fields, state.progress
    p.previous_country = state.country
    p.ask_right_to_work_afresh = True
    p.other_nationality_said = False
    p.country_named = False
    state.country = country
    applied.country_changed = True
    f.postcode = None
    f.stores_in_reach = []
    f.stores_chosen = None
    f.commute_to = None
    p.commute_answer = None
    p.store_choice_mode = None
    state.unconfirm("store_choice")
    f.right_to_work = None
    f.right_to_work_basis = None
    f.licence_held = None
    f.licence_class = None
    f.licence_years_held = None
    p.plans.pop("right_to_work", None)
    p.plans.pop("licence", None)
    for key in ("postcode", "stores_chosen", "right_to_work", "plan_to_fix.right_to_work",
                "licence_class", "licence_years_held", "plan_to_fix.licence"):  # fmt: skip
        p.attempts.pop(key, None)
        if key in p.gave_up:
            p.gave_up.remove(key)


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
        _apply_confirmation(state, asked, button, applied, settings)


# Steps whose button ids are the answer itself, each named after the extraction field it fills.
# Store choice, the commute offer and the confirm steps have their own handling in _apply_button.
_TAP_FIELDS = frozenset(
    {
        "age_18_plus",
        "own_vehicle",
        "vehicle_type",
        "insured_for_rider",
        "availability",
        "preferred_schedule",
        "keep_me",
    }
)
_BOOLEAN_TAP_FIELDS = frozenset({"age_18_plus", "own_vehicle"})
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
        # The label says what the licence covers, "B (car)", which isn't the vehicle they have.
        update |= {"own_vehicle": None, "vehicle_type": None, "vehicle_options": None}
    elif asked in _TAP_FIELDS:
        value = _BOOLEAN_TAPS.get(button) if asked in _BOOLEAN_TAP_FIELDS else button
        if value is None:
            return ex
        update = {asked: value}
        if asked == "availability":
            update["availability_options"] = None
    else:
        return ex
    try:
        return Extraction.model_validate({**ex.model_dump(), **update})
    except ValidationError:
        return ex


def _apply_availability(
    state: CandidateState, ex: Extraction, asked: str | None, applied: Applied
) -> None:
    """One answer that fits two options ("part time, only weekends") gets a choice question, never
    a guess (docs/decisions/screening-questions.md). Once we have an answer, only the final
    read-back can open it again: "Saturday and Sunday" said about shifts changes nothing."""
    f, p = state.fields, state.progress
    options = sorted(set(ex.availability_options or []), key=AVAILABILITY.index)
    if len(options) >= 2 and (f.availability is None or asked == "confirm"):
        # Offering the choices is free. Still unclear after that is a failed try.
        if asked == "availability" and p.clarify_availability is None:
            applied.clarifying = True
        p.clarify_availability = options
        _set(state, applied, "availability", None)
    elif ex.availability is not None:
        _set(state, applied, "availability", ex.availability)
        p.clarify_availability = None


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


def _apply_start_date(
    state: CandidateState, text: str, today: date, applied: Applied, settings: Settings
) -> None:
    resolved = resolve_date(text, today, settings)
    if resolved is None and CommonAnswers.default().meaning("start_date", text) == "now":
        resolved = ResolvedDate(today, relative=False)  # "whenever", inside a longer message
    if resolved is None:
        applied.rejected["start_date"] = "not_a_date"
        return
    if resolved.value < today:
        applied.rejected["start_date"] = "in_the_past"
        return
    if state.fields.start_date != resolved.value:
        _reconfirm(state, "start_date", state.last_step)
    state.progress.start_date_relative = resolved.relative
    _set(state, applied, "start_date", resolved.value)


def _apply_plan(
    state: CandidateState, gate: Gate, ex: Extraction, today: date, settings: Settings
) -> None:
    answer = state.progress.plans.get(gate) or PlanAnswer()
    if ex.plan_ready_by_text:
        resolved = resolve_date(ex.plan_ready_by_text, today, settings)
        if resolved is not None and resolved.value >= today:
            answer.ready_by = resolved.value
            answer.has_plan = True
    if ex.plan_has_plan is not None and answer.has_plan is None:
        answer.has_plan = ex.plan_has_plan
    if answer.has_plan is None and ex.confirmation is not None:
        answer.has_plan = ex.confirmation == "yes"
    state.progress.plans[gate] = answer


_CONFIRMED_FIELD = {
    "shift_grid": "shift_grid", "start_date": "start_date", "store_choice": "stores_chosen",
}  # fmt: skip


def _apply_confirmation(
    state: CandidateState,
    asked: str,
    answer: str | None,
    applied: Applied,
    settings: Settings,
    brought_back: bool = False,
) -> None:
    """``brought_back`` is a "no" whose message gave the date or shifts again."""
    p = state.progress
    what = CONFIRM_STEPS[asked]
    changed = [name for name in applied.learned if name not in ("own_vehicle",)]
    if what == "readback":
        # The first "no" is an answer: next we ask what to change. Another one with nothing to
        # change in it is a failed try, which _count_attempt sees.
        applied.refused_readback = answer == "no" and not changed and not p.readback_refused
        p.readback_refused = not changed and (answer == "no" or p.readback_refused)
        if p.location_unresolved == "which_country":
            # What to change is which country they want, so that's asked, then a new read-back.
            applied.refused_readback = p.readback_refused = False
    if answer == "yes" and not (what == "readback" and changed):
        state.confirm(what)
    elif answer == "no":
        state.unconfirm(what)
        name = _CONFIRMED_FIELD.get(what)
        if name is None or name in applied.learned:
            return
        value = str(getattr(state.fields, name))
        if brought_back or p.refused.get(what) == value:
            # They keep giving what we read as this same value, so asking again goes round in
            # circles. After the last try it stays, flagged, and a recruiter checks it.
            failed_try(state, asked, settings)
        p.refused[what] = value
        if asked not in p.gave_up:
            setattr(state.fields, name, None)


def _is_not_an_attempt(
    state: CandidateState, ex: Extraction, key: str, settings: Settings, id_dropped: bool
) -> bool:
    """Whether an unanswered question wasn't even tried, so it mustn't use up a try
    (docs/design.md sections 2 and 4). A question to us never counts: a recruiter answers it and
    we ask again. Off-topic or rude input, or an ID number we took out, gets
    ``max_redirects_per_field`` polite redirects, then counts, so the chat can't go round in
    circles."""
    if any(q.strip() for q in ex.questions):
        return True
    if not ex.off_topic and not id_dropped:
        return False
    redirects = state.progress.redirects
    redirects[key] = redirects.get(key, 0) + 1
    return redirects[key] <= settings.max_redirects_per_field


def _count_attempt(
    state: CandidateState,
    ex: Extraction,
    asked: str | None,
    applied: Applied,
    settings: Settings,
    text: str,
) -> None:
    """A failed try is a question we asked that still has no usable answer."""
    if asked is None or applied.clarifying or applied.country_changed or applied.refused_readback:
        return
    key = _attempt_key(asked)
    if key is None or key in state.progress.gave_up or _answered(state, asked, applied):
        return
    if applied.other_nationality and asked != "right_to_work":
        return  # not about this question, which waits while we ask that one again
    if asked == "keep_me" and applied.learned:
        return  # they corrected something else instead
    if _is_not_an_attempt(state, ex, key, settings, was_redacted(text)):
        return
    failed_try(state, key, settings)
    if not _clear_but_incomplete(state, ex, asked, applied, text):
        no_usable_answer(applied, asked, text)
    applied.skipped = key in state.progress.gave_up and asked not in _NOTHING_LEFT_TO_ASK


def no_usable_answer(applied: Applied, asked: str, text: str) -> None:
    """How to open the question when it's asked again: we didn't understand, or no problem that
    they don't know. Neither for "thanks" once they've heard the outcome, which isn't an answer."""
    common = CommonAnswers.default()
    if common.mentions("dont_know", text):
        applied.dont_know = asked
    elif not (asked in ("keep_me", BOOKING) and common.mentions("thanks", text)):
        applied.not_understood = asked


# Giving up on one of these leaves nothing for a recruiter to ask: a read-back keeps the answer they
# gave, consent stays a no, and the country is named again when we ask where they live.
_NOTHING_LEFT_TO_ASK = frozenset({"keep_me", "work_country", *CONFIRM_STEPS})

# Why code turned an answer down when we did understand it.
_UNDERSTOOD = frozenset({"ambiguous", "other_country", "in_the_past", "no_days_or_shifts",
                         "unknown_store_number"})  # fmt: skip


def _clear_but_incomplete(
    state: CandidateState, ex: Extraction, asked: str, applied: Applied, text: str
) -> bool:
    """A clear answer that only needs a detail: a first name, "bike", a city with no area, "ok" to
    "what's wrong?". Saying we didn't understand would be wrong, and a bit rude."""
    f, p = state.fields, state.progress
    if applied.other_nationality:
        return True
    if applied.needs_detail or applied.rejected.get(FIELD_OF_STEP.get(asked, "")) in _UNDERSTOOD:
        return True
    if asked == "full_name":
        return ex.full_name is not None and p.one_word_name is not None
    if asked == "experience":
        return bool(f.experience_platforms)
    if asked == "licence_class":
        return ex.licence_held is True
    if asked == "vehicle_type":
        return bool(ex.vehicle_options)
    if asked == "availability":
        return bool(ex.availability_options)
    listed = CommonAnswers.default().meaning(asked, text) is not None
    return asked == "confirm" and (listed or ex.confirmation is not None)


def failed_try(state: CandidateState, key: str, settings: Settings) -> None:
    p = state.progress
    p.attempts[key] = p.attempts.get(key, 0) + 1
    if p.attempts[key] == 1:
        state.add_flag(f"reasked:{key}")
    if p.attempts[key] >= settings.max_field_attempts and key not in p.gave_up:
        p.gave_up.append(key)
        state.add_flag(f"failed_twice:{key}")
        if key == "full_name":
            # A first name is better than none: the recruiter gets the rest on the call.
            state.fields.full_name = p.one_word_name
            state.add_flag("incomplete:full_name")


def _attempt_key(asked: str) -> str | None:
    if asked in FIELD_OF_STEP:
        return FIELD_OF_STEP[asked]
    if asked in CONFIRM_STEPS or asked.startswith("plan_to_fix.") or asked == "commute_offer":
        return asked
    return asked if asked in ("keep_me", "work_country") else None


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
        # Ignored: what's left of the step id is always a gate, but its type is a plain str.
        plan = p.plans.get(asked.removeprefix("plan_to_fix."))  # type: ignore[call-overload]
        return plan is not None and plan.has_plan is not None
    if asked == "commute_offer":
        return p.commute_answer is not None
    if asked == "work_country":
        return p.location_unresolved != "which_country"
    if asked == "keep_me":
        return not p.keep_me_pending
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


def next_step(
    state: CandidateState, settings: Settings, today: date, uploaded: Collection[str] = ()
) -> Step:
    """The first thing still needed, in journey order. ``uploaded`` is the documents we hold."""
    f, p = state.fields, state.progress
    if p.opted_out:
        return Step(id="done", kind="waiting", facts={"variant": "opted_out"})
    if p.outcome_told:
        return _after_outcome(state, settings)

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
                facts: dict = {"reason": result.reason, "min_age": _min_age(state, settings)}
                if result.reason == Reason.BICYCLE_ONLY:
                    facts["variant"] = "bicycle"
                needs = gates.effective_vehicle(state, settings)
                if gate_name == "licence" and needs is not None:
                    rule = settings.licence_rules[state.country][needs]
                    facts["needed_licences"] = list(rule.classes)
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
    if p.location_unresolved == "which_country":
        # Before the right to work, which is about one country. Asked with a postcode on file too:
        # "no, vivo en Barcelona" can be the correction to the read-back.
        return _ask(state, "work_country", options=COUNTRIES)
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
                facts={"nearest": nearest.model_dump(include={"name", "km"})},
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
                facts={"explain": "a policy may only cover its owner, or leave out deliveries"},
                reask_reason="insurance_explicit",
            )

    if missing("availability"):
        if p.clarify_availability:
            return _ask(state, "availability", kind="clarify", options=[*p.clarify_availability])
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
        facts = {"start_date": f.start_date.isoformat(), "today": today.isoformat()}
        return _confirm(state, "start_date_confirm", facts)

    if missing("experience_years"):
        if "experience_years" in p.attempts and (p.has_some_experience or f.experience_platforms):
            return _ask(state, "experience", reask_reason="how_long")
        return _ask(state, "experience")

    if unconfirmed("confirm") and p.readback_refused:
        # No options: "yes" and "no" don't say what to change.
        return _ask(state, "confirm", kind="reask", reask_reason="what_to_change")
    if unconfirmed("confirm"):
        facts = {"readback": readback_facts(state), "today": today.isoformat()}
        return _confirm(state, "confirm", facts)

    return _outcome_step(state, settings, today, uploaded)


def pending_step(state: CandidateState, settings: Settings, today: date) -> Step | None:
    """The question they were last asked and haven't answered, to ask it again in a nudge. None if
    it isn't the next thing we need any more (a new day can change that), since their reply is
    still read as the answer to the last question sent."""
    if state.last_step == "insured_for_rider" and state.progress.insurance_reasked:
        # Asking the explicit re-ask marks it as asked, which moves next_step past it.
        state = state.model_copy(deep=True)
        state.progress.insurance_reasked = False
    step = next_step(state, settings, today)
    return step if step.id == state.last_step else None


def _after_outcome(state: CandidateState, settings: Settings) -> Step:
    if state.status is Status.QUALIFIED:
        # Everything else follows the upload (journey order), so we wait here and send the link
        # again if they write.
        return Step(id="upload", kind="waiting", upload_link=True)
    p = state.progress
    if state.status is Status.VERIFIED and (step := _verified_step(state, settings)) is not None:
        return step
    if (state.fields.keep_me is None or p.keep_me_pending) and "keep_me" not in p.gave_up:
        facts = {"retention_months": settings.retention_months}
        kind = "ask"
        if state.status is Status.VERIFIED:
            again = state.last_step == "keep_me"  # "Thanks! Separately" is only true once
            facts |= _after_booking(state) | {"variant": "again" if again else "separately"}
            kind = "reask" if again and p.attempts.get("keep_me") else "ask"
        return Step(id="keep_me", kind=kind, options=YES_NO, facts=facts)
    if state.status is Status.VERIFIED and p.call_slot is not None:
        return Step(id="done", kind="waiting", facts={"variant": "booked", "call": p.call_slot})
    return Step(id="done", kind="waiting")


def _verified_step(state: CandidateState, settings: Settings) -> Step | None:
    """The call, then the optional questions. ``agent/booking.py`` puts the free times in."""
    p, f = state.progress, state.fields
    if p.call_slot is None and "booking" not in p.gave_up:
        return Step(id="booking", kind="waiting")
    wanted = [f"optional.{name}" for name in settings.optional_questions]
    if not f.own_vehicle:  # nothing of theirs to be in anyone's name
        wanted = [step for step in wanted if step != "optional.vehicle_in_own_name"]
    left = [step for step in wanted if step not in p.optional_done]
    if not left:
        return None
    facts = _after_booking(state)
    if state.last_step not in OPTIONAL_STEPS:
        intro = "optional.intro" if len(left) > 1 else "optional.intro_one"
        facts["openings"] = [*facts.get("openings", []), intro]
    if left[0] == "optional.vehicle_in_own_name":
        facts["own_vehicle"] = f.vehicle_type
        return Step(id=left[0], kind="ask", options=YES_NO, facts=facts)
    return Step(id=left[0], kind="ask", facts=facts)


def _after_booking(state: CandidateState) -> dict:
    """What the message after the booking opens with: the call time, or who arranges it."""
    if state.last_step != "booking":
        return {}
    slot = state.progress.call_slot
    if slot is None:
        return {"openings": ["booking.later"]}
    return {"openings": ["booking.confirmed"], "call": slot}


def _outcome_step(
    state: CandidateState, settings: Settings, today: date, uploaded: Collection[str]
) -> Step:
    outcome = gates.decide_outcome(state, settings, today)
    facts = {
        "status": outcome.status.value,
        "reason": outcome.reason.value if outcome.reason else None,
        "ready_by": outcome.ready_by.isoformat() if outcome.ready_by else None,
        "today": today.isoformat(),
    }
    if outcome.status == Status.QUALIFIED and not missing_documents(state, uploaded, settings):
        # Nothing to upload, with these settings or because it's all in from before an answer
        # changed, so they're verified and book straight away.
        facts["openings"] = ["outcome.qualified.nothing_to_upload"]
        return Step(id="booking", kind="outcome", outcome=outcome.status, facts=facts)
    if outcome.status == Status.QUALIFIED:
        return Step(
            id="upload", kind="outcome", outcome=outcome.status, facts=facts, upload_link=True
        )
    only_one = len(outcome.reasons) == 1 and outcome.reason in gates.CAN_BE_FIXED
    if outcome.status == Status.NOT_ELIGIBLE and only_one:
        vehicle = gates.effective_vehicle(state, settings)
        classes = settings.licence_rules[state.country][vehicle].classes if vehicle else []
        facts["tip"] = {"vehicle": vehicle, "classes": list(classes)}
    if state.fields.keep_me is not None and not state.progress.keep_me_pending:
        # A second outcome, after an answer they changed. They've said whether to keep their
        # details, so nobody asks again.
        return Step(id="done", kind="outcome", outcome=outcome.status,
                    outcome_reason=outcome.reason, facts=facts)  # fmt: skip
    return Step(
        id="keep_me",
        kind="outcome",
        outcome=outcome.status,
        outcome_reason=outcome.reason,
        options=YES_NO,
        facts=facts | {"retention_months": settings.retention_months},
    )


def finalise_outcome(
    state: CandidateState, settings: Settings, today: date, uploaded: Collection[str] = ()
) -> None:
    """Record the outcome once it is told. Not eligible stays a draft for a recruiter. With every
    document they need already ``uploaded``, qualified is verified straight away."""
    outcome = gates.decide_outcome(state, settings, today)
    state.status = outcome.status
    state.reason = outcome.reason
    state.reasons = outcome.reasons
    state.ready_by = outcome.ready_by
    state.progress.outcome_told = True
    state.progress.outcome_before_change = None
    if state.status is Status.QUALIFIED and not missing_documents(state, uploaded, settings):
        state.status = Status.VERIFIED
    # Every question we gave up on that still has no answer, so the recruiter knows what to ask.
    for name in dict.fromkeys(FIELD_OF_STEP.values()):
        if name in state.progress.gave_up and getattr(state.fields, name) is None:
            state.add_flag(f"incomplete:{name}")
        elif name != "full_name":  # answered since; a one-word name keeps its flag
            state.set_flag(f"incomplete:{name}", False)
    commute_open = state.progress.commute_answer is None
    state.set_flag("incomplete:commute_to",
                   commute_open and "commute_offer" in state.progress.gave_up)  # fmt: skip


def mark_asked(state: CandidateState, step: Step) -> None:
    """Record that a step was sent, so the next message is read against it."""
    if step.id == "keep_me" and state.fields.keep_me is None:
        state.fields.keep_me = "no"  # silence counts as no; only a yes changes it
        state.progress.keep_me_pending = True
    if step.id == "insured_for_rider" and step.reask_reason == "insurance_explicit":
        state.progress.insurance_reasked = True
        state.add_flag("reasked:insured_for_rider")
    if step.name_country or step.id == "work_country":
        state.progress.country_named = True
    if step.id == "right_to_work":
        state.progress.ask_right_to_work_afresh = False
    if step.id == "booking":  # what a typed number will mean
        state.progress.call_slots_offered = list(step.options)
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
        kind=kind,  # type: ignore[arg-type]  # a plain str here, and Step checks it's a real kind
        field=name,
        options=options or [],
        facts=facts or {},
        reask_reason=reask_reason,
        name_country=step_id in PLACE_STEPS and not state.progress.country_named,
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
    supplied = any(d.vehicle_supplied for d in f.stores_in_reach)
    return {
        "full_name": f.full_name,
        "postcode": f.postcode,
        "stores": names,
        # A store vehicle only when a store in reach has one to lend.
        # A bicycle isn't an own vehicle while bicycles are off, but it's what they told us.
        "vehicle": f.vehicle_type
        if f.own_vehicle or (f.vehicle_type in ("bicycle", "e_bike") and not supplied)
        else ("store_vehicle" if supplied else None),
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
    "pending_step",
    "readback_facts",
]
