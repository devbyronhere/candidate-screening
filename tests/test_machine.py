"""The state machine against the scenario files' paths, with scripted extractions.

Each test mirrors a file in evals/scenarios/: the same answers, the same expected ``asks`` and
outcome. The model is replaced by the values it should have read, so these test the rules only.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from conftest import TODAY, Chat, ex, make_settings
from screening.agent import gates
from screening.agent.extraction import ShiftGrid
from screening.agent.machine import Inbound, apply_extraction
from screening.agent.rules import work_permit_upload_required
from screening.agent.state import GATES, CandidateState, Gate
from screening.vocab import Country, Language, Reason, Status

GRID = ShiftGrid(
    mon=["dinner"], tue=None, wed=["dinner"], thu=["dinner"], fri=None, sat=["lunch", "dinner"],
    sun=None,
)  # fmt: skip


def test_every_button_step_reads_a_tap_with_no_text(settings):
    """Twilio can send just the button id. Each step that offers buttons takes it as the answer."""
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil")
    assert chat.say(button="yes").id == "right_to_work"
    assert chat.state.fields.age_18_plus is True
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    chat.say(location_text="28010")
    assert chat.say(button="store_all").id == "own_vehicle"
    assert chat.say(button="yes").id == "vehicle_type"
    assert chat.say(button="moped").id == "licence_class"
    assert chat.say(button="AM").id == "insured_for_rider"
    assert chat.state.fields.licence_held is True
    assert chat.say(button="yes").id == "availability"
    assert chat.say(button="part_time").id == "preferred_schedule"
    assert chat.say(button="evening").id == "shift_grid"
    assert chat.state.fields.preferred_schedule == "evening"


def test_licence_none_button_means_no_licence(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True)
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    chat.say(location_text="28010")
    chat.say(button="store_all")
    chat.say(own_vehicle=True, vehicle_type="moped")
    assert chat.asks == "licence_class"
    assert chat.say(button="none").id == "plan_to_fix.licence"
    assert chat.state.fields.licence_held is False


def test_a_tap_that_isnt_an_answer_for_the_step_is_ignored(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil")
    assert chat.say(button="store_all").id == "age_18_plus"  # stale button from another step
    assert chat.state.fields.age_18_plus is None


def test_happy_path_spain_moped_one_field_at_a_time(settings):
    chat = Chat(settings)
    assert chat.asks == "full_name"
    assert chat.say(full_name="Lucía Ferrer Gil").id == "age_18_plus"
    assert chat.say(age_18_plus=True).id == "right_to_work"
    assert chat.say(right_to_work="yes", right_to_work_basis="citizen").id == "location"
    step = chat.say(location_text="28010")
    assert step.id == "store_choice"
    assert [s["name"] for s in step.facts["stores"]] == [
        "Sazón Chamberí", "Sazón Salamanca", "Sazón Centro", "Sazón Retiro", "Sazón Tetuán",
        "Sazón Vallecas", "Sazón Carabanchel",
    ]  # fmt: skip
    assert step.options == ["store_all", "store_choose"]
    assert chat.say(button="store_all").id == "own_vehicle"
    assert chat.say(own_vehicle=True).id == "vehicle_type"
    assert chat.say(vehicle_type="moped").id == "licence_class"
    assert chat.say(licence_class="AM").id == "insured_for_rider"
    assert chat.say(insured_for_rider="yes").id == "availability"
    assert chat.say(availability="part_time").id == "preferred_schedule"
    assert chat.say(preferred_schedule="evening").id == "shift_grid"
    assert chat.say(shift_grid=GRID).id == "shift_grid_confirm"
    assert chat.say(confirmation="yes").id == "start_date"
    step = chat.say(start_date_text="el lunes que viene")
    assert step.id == "start_date_confirm"
    assert step.facts["start_date"] == "2027-01-18"
    assert chat.say(confirmation="yes").id == "experience"
    assert chat.say(experience_years=1, experience_platforms=["glovo"]).id == "confirm"
    step = chat.say(confirmation="yes")
    assert step.id == "upload"
    assert step.kind == "outcome"
    assert step.upload_link

    s = chat.state
    assert s.status == Status.QUALIFIED
    assert s.reason is None
    assert s.flags == []
    f = s.fields
    assert f.full_name == "Lucía Ferrer Gil"
    assert f.postcode == "28010"
    assert f.stores_chosen == "all"
    assert [(d.name, d.km) for d in f.stores_in_reach][-1] == ("Sazón Carabanchel", 6.4)
    assert work_permit_upload_required(s, settings) is False
    assert f.shift_grid == {"mon": ["dinner"], "wed": ["dinner"], "thu": ["dinner"],
                            "sat": ["lunch", "dinner"]}  # fmt: skip
    assert f.start_date == date(2027, 1, 18)
    assert f.keep_me is None


@pytest.mark.parametrize(
    ("answer", "required"),
    [
        ({"right_to_work": "yes", "right_to_work_basis": "citizen"}, False),
        ({"right_to_work": "yes", "right_to_work_basis": "permit"}, True),
        ({"right_to_work": "not_sure"}, False),  # nothing to photograph: a recruiter checks
        ({"right_to_work": "yes"}, None),  # not known yet: the recruiter checks
    ],
)
def test_who_uploads_a_work_permit_is_a_setting_per_country(answer, required):
    only_spain = make_settings(require_work_permit_upload={"ES": True, "MX": False})
    spain, mexico = Chat(only_spain, country="ES"), Chat(only_spain, country="MX")
    spain.say(**answer)
    mexico.say(**answer)
    assert work_permit_upload_required(spain.state, only_spain) is required
    assert work_permit_upload_required(mexico.state, only_spain) is False


# --- a gate that lets everyone through, and flags for the recruiter ------------------------------


def _outcome_with(settings, right_to_work: dict, vehicle: dict) -> CandidateState:
    """A whole chat where only the right to work and the vehicle change."""
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True)
    for _ in range(2):  # the second one is the re-ask, when the first said nothing
        if chat.asks == "right_to_work":
            chat.say(**right_to_work)
    if chat.asks == "plan_to_fix.right_to_work":
        chat.say(plan_has_plan=True, plan_ready_by_text="1 de marzo")
    chat.say(location_text="28010")
    chat.say(button="store_all")
    chat.say(**vehicle)
    if chat.asks == "plan_to_fix.vehicle":
        chat.say(plan_has_plan=False)
    if chat.asks == "licence_class":
        chat.say(licence_class="B")
    _finish_work_fit(chat)
    chat.say(confirmation="yes")
    return chat.state


CITIZEN = {"right_to_work": "yes", "right_to_work_basis": "citizen"}
CAR = {"own_vehicle": True, "vehicle_type": "car"}


def test_no_right_to_work_never_qualifies(settings):
    assert _outcome_with(settings, CITIZEN, CAR).status == Status.QUALIFIED
    state = _outcome_with(settings, {"right_to_work": "no"}, CAR)
    assert (state.status, state.reason) == (Status.NOT_NOW, Reason.NO_RIGHT_TO_WORK)
    assert state.ready_by == date(2027, 3, 1)


def test_an_unanswered_right_to_work_never_qualifies(settings):
    state = _outcome_with(settings, {}, CAR)
    assert (state.status, state.reason) == (Status.NOT_ELIGIBLE, Reason.INCOMPLETE_ANSWERS)
    assert "incomplete:right_to_work" in state.flags


def test_only_a_bicycle_is_its_own_reason(settings):
    """The recruiter and the candidate are told it's the bicycle, not that they have nothing."""
    state = _outcome_with(settings, CITIZEN, {"vehicle_type": "bicycle"})
    assert (state.status, state.reason) == (Status.NOT_NOW, Reason.BICYCLE_ONLY)


def test_several_fields_in_one_message_skips_ahead(settings):
    chat = Chat(settings, country="MX")
    step = chat.say(
        full_name="Diego Ramírez Soto",
        location_text="Roma Norte",
        own_vehicle=True,
        vehicle_type="car",
        licence_class="A",
        availability="full_time",
        preferred_schedule="evening",
        experience_years=2,
        experience_platforms=["uber_eats"],
        start_date_text="now",
    )
    # Only what's still missing is asked, in journey order.
    assert step.id == "age_18_plus"
    assert chat.state.fields.vehicle_type == "car"
    assert chat.state.fields.postcode == "06700"
    assert chat.say(age_18_plus=True).id == "right_to_work"
    assert chat.say(right_to_work="yes", right_to_work_basis="citizen").id == "store_choice"
    assert chat.say(button="store_all").id == "insured_for_rider"


def test_licence_mismatch_with_a_plan_is_not_now_with_ready_by(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="motorbike")
    assert chat.say(licence_class="B").id == "licence_years_held"
    step = chat.say(licence_years_held=1)
    assert step.id == "plan_to_fix.licence"
    assert step.kind == "plan"
    assert chat.say(plan_has_plan=True, plan_ready_by_text="en marzo").id == "insured_for_rider"
    _finish_work_fit(chat)
    step = chat.say(confirmation="yes")
    assert step.id == "keep_me"
    assert step.kind == "outcome"
    assert chat.state.status == Status.NOT_NOW
    assert chat.state.reason == Reason.LICENCE_MISMATCH
    assert chat.state.ready_by == date(2027, 3, 1)
    assert chat.say(keep_me="yes").id == "done"
    assert chat.state.fields.keep_me == "yes"


def test_no_licence_and_no_plan_is_a_not_eligible_draft(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    assert chat.say(licence_held=False).id == "plan_to_fix.licence"
    # The rest is still collected after a failed gate.
    assert chat.say(plan_has_plan=False).id == "insured_for_rider"
    _finish_work_fit(chat)
    step = chat.say(confirmation="yes")
    assert step.id == "keep_me"
    assert step.outcome == Status.NOT_ELIGIBLE
    assert chat.state.status == Status.NOT_ELIGIBLE
    assert chat.state.reason == Reason.NO_LICENCE


def test_under_18_with_a_date_is_not_now_and_reasons_keep_journey_order(settings):
    chat = Chat(settings, country="MX")
    chat.say(full_name="Sofía Herrera Luna")
    assert chat.say(age_18_plus=False).id == "plan_to_fix.age"
    assert chat.say(plan_ready_by_text="2 March").id == "right_to_work"
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    chat.say(location_text="53100", own_vehicle=True, vehicle_type="motorbike")
    chat.say(button="store_all")
    assert chat.say(licence_held=False).id == "plan_to_fix.licence"
    chat.say(plan_has_plan=True, plan_ready_by_text="2 March")
    chat.say(insured_for_rider="yes")
    chat.say(availability="part_time")
    chat.say(preferred_schedule="afternoon")
    chat.say(shift_grid=GRID)
    chat.say(confirmation="yes")
    chat.say(start_date_text="2 March")
    chat.say(experience_years=0, experience_platforms=[])
    chat.say(confirmation="yes")
    s = chat.state
    assert s.status == Status.NOT_NOW
    assert s.reason == Reason.UNDER_AGE
    assert s.reasons == [Reason.UNDER_AGE, Reason.NO_LICENCE, Reason.START_DATE_TOO_FAR]
    assert s.ready_by == date(2027, 3, 2)


def test_insurance_not_sure_gets_one_explicit_reask(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="car")
    assert chat.say(licence_class="B").id == "insured_for_rider"
    step = chat.say(insured_for_rider="not_sure")
    assert step.id == "insured_for_rider"
    assert step.reask_reason == "insurance_explicit"
    assert chat.say(insured_for_rider="no").id == "plan_to_fix.insurance"
    assert "reasked:insured_for_rider" in chat.state.flags


def test_insurance_reask_off_flags_not_sure_and_moves_on():
    chat = _through_location(make_settings(insurance_reask_enabled=False))
    chat.say(own_vehicle=True, vehicle_type="car")
    chat.say(licence_class="B")
    assert chat.say(insured_for_rider="not_sure").id == "availability"
    _finish_work_fit(chat)
    chat.say(confirmation="yes")
    assert chat.state.status == Status.QUALIFIED
    assert "insurance_not_sure" in chat.state.flags


def test_invalid_answer_twice_moves_on_and_flags(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    chat.say(insured_for_rider="yes")
    chat.say(availability="weekends")
    chat.say(preferred_schedule="flexible")
    chat.say(shift_grid=GRID)
    assert chat.say(confirmation="yes").id == "start_date"
    step = chat.say(start_date_text="el 47 de nuncembre jaja")
    assert (step.id, step.kind) == ("start_date", "reask")
    assert chat.say(start_date_text="ni idea, ahí vemos").id == "experience"
    assert "failed_twice:start_date" in chat.state.flags
    chat.say(experience_years=1, experience_platforms=["glovo"])
    chat.say(confirmation="yes")
    # The start date is a gate, and an unanswered gate counts as not passed.
    assert chat.state.status == Status.NOT_ELIGIBLE
    assert chat.state.reason == Reason.INCOMPLETE_ANSWERS
    assert "incomplete:start_date" in chat.state.flags


def test_an_unanswered_question_that_isnt_a_gate_still_qualifies(settings):
    chat = _to_experience(settings)
    chat.say()
    assert chat.say().id == "confirm"
    chat.say(confirmation="yes")
    assert chat.state.status == Status.QUALIFIED
    assert "incomplete:experience_years" in chat.state.flags


def test_a_definite_no_is_listed_before_an_unanswered_gate(settings):
    chat = Chat(settings)
    chat.say(full_name="Ana López Ruiz")
    chat.say(age_18_plus=False)
    chat.say(plan_has_plan=False)
    for _ in range(40):
        if chat.step.kind == "outcome":
            break
        chat.say(confirmation="yes" if chat.asks == "confirm" else None)
    assert chat.state.status == Status.NOT_ELIGIBLE
    assert chat.state.reasons == [Reason.UNDER_AGE, Reason.INCOMPLETE_ANSWERS]


def test_not_eligible_beats_not_now_and_the_latest_ready_by_wins(settings):
    def outcome(licence_plan):
        chat = _through_location(settings)
        chat.say(own_vehicle=True, vehicle_type="motorbike")
        chat.say(licence_class="AM")
        chat.say(**licence_plan)
        chat.say(insured_for_rider="yes")
        chat.say(availability="weekends", preferred_schedule="flexible", shift_grid=GRID)
        chat.say(confirmation="yes")
        chat.say(start_date_text="1 de diciembre")
        chat.say(experience_years=1, experience_platforms=["glovo"])
        chat.say(confirmation="yes")
        return chat.state

    no_plan = outcome({"plan_has_plan": False})
    assert no_plan.status == Status.NOT_ELIGIBLE
    assert no_plan.reasons == [Reason.LICENCE_MISMATCH, Reason.START_DATE_TOO_FAR]

    planned = outcome({"plan_ready_by_text": "1 de febrero"})
    assert planned.status == Status.NOT_NOW
    max_days = timedelta(days=settings.start_date_max_days)
    assert planned.ready_by == date(2027, 12, 1) - max_days


# --- how the model's words map to stored values ---------------------------------------------------


def _to_experience(settings) -> Chat:
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    chat.say(insured_for_rider="yes")
    chat.say(availability="weekends", preferred_schedule="flexible", shift_grid=GRID)
    chat.say(confirmation="yes")
    assert chat.say(start_date_text="1 de febrero").id == "experience"
    return chat


def test_platform_names_map_to_ids_however_they_are_written(settings):
    chat = _to_experience(settings)
    names = [
        "Glovo",
        "Just Eat",
        "UberEats",
        "uber-eats",
        "RAPPI",
        "DiDi Food",
        "DiDi",
        "Deliveroo",
    ]
    chat.say(experience_years=2, experience_platforms=names)
    assert chat.state.fields.experience_platforms == [
        "glovo", "just_eat", "uber_eats", "rappi", "didi_food", "deliveroo",
    ]  # fmt: skip


def test_an_unknown_platform_is_other_and_no_experience_has_none(settings):
    chat = _to_experience(settings)
    chat.say(experience_years=2, experience_platforms=["Pidelo Ya", "La pizzería de mi tío"])
    assert chat.state.fields.experience_platforms == ["other"]
    chat = _to_experience(settings)
    assert chat.say(experience_years=0).id == "confirm"
    assert chat.state.fields.experience_platforms == []


@pytest.mark.parametrize("text", ["ya", "right away", "el 18", "1 de febrero"])
def test_a_named_start_date_needs_no_confirm(settings, text):
    chat = _to_experience(settings)
    chat.state.fields.start_date = None
    chat.state.last_step = "start_date"
    assert chat.say(start_date_text=text).id == "experience"


def test_a_start_date_worked_out_by_code_is_confirmed(settings):
    chat = _to_experience(settings)
    chat.state.fields.start_date = None
    chat.state.last_step = "start_date"
    assert chat.say(start_date_text="el lunes que viene").id == "start_date_confirm"
    assert chat.say(confirmation="yes").id == "experience"


def test_a_correction_at_the_readback_is_only_read_back(settings):
    chat = _to_experience(settings)
    assert chat.say(experience_years=1, experience_platforms=["glovo"]).id == "confirm"
    chat.say(confirmation="no", start_date_text="el lunes que viene")
    assert chat.asks == "confirm"
    friday = ShiftGrid(mon=None, tue=None, wed=None, thu=None, fri=["dinner"], sat=None, sun=None)
    chat.say(confirmation="no", shift_grid=friday)
    assert chat.asks == "confirm"
    assert chat.state.fields.start_date == date(2027, 1, 18)
    assert chat.state.fields.shift_grid == {"fri": ["dinner"]}


def test_repeating_the_same_shifts_keeps_the_confirmation(settings):
    chat = _to_experience(settings)
    assert chat.say(experience_years=1, experience_platforms=[], shift_grid=GRID).id == "confirm"


# --- not sure, off topic, unclear -----------------------------------------------------------------


def test_not_sure_is_flagged_at_once_and_cleared_when_they_find_out(settings):
    chat = Chat(settings)
    chat.say(full_name="Ana López Ruiz")
    chat.say(age_18_plus=True)
    chat.say(right_to_work="not_sure")
    assert "right_to_work_not_sure" in chat.state.flags
    chat.say(right_to_work="yes")
    assert "right_to_work_not_sure" not in chat.state.flags


def test_insurance_not_sure_is_flagged_once_the_explicit_reask_is_used(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    assert chat.say(insured_for_rider="not_sure").id == "insured_for_rider"
    assert "insurance_not_sure" not in chat.state.flags
    assert chat.say(insured_for_rider="not_sure").id == "availability"
    assert "insurance_not_sure" in chat.state.flags


def test_a_question_to_us_is_never_a_failed_try(settings):
    chat = Chat(settings)
    for _ in range(3):
        assert chat.say(questions=["¿Cuánto se cobra?"]).id == "full_name"
    assert chat.state.flags == []
    assert len(chat.state.memory.deferred_questions) == 3


def test_off_topic_gets_one_free_redirect_then_counts(settings):
    chat = Chat(settings)
    chat.say(off_topic=True)
    assert chat.state.progress.attempts == {}
    chat.say(off_topic=True)
    assert chat.state.progress.attempts == {"full_name": 1}
    assert chat.say(off_topic=True).id == "age_18_plus"
    assert "failed_twice:full_name" in chat.state.flags


def test_a_vehicle_still_ambiguous_after_the_choices_moves_on(settings):
    chat = _through_location(settings)
    options = ["motorbike", "bicycle"]
    assert chat.say(vehicle_options=options).kind == "clarify"
    assert chat.say(vehicle_options=options).kind == "clarify"
    assert chat.say(vehicle_options=options).id == "availability"
    assert "failed_twice:vehicle_type" in chat.state.flags
    assert chat.state.progress.clarify_options is None


def test_a_planned_vehicle_isnt_one_they_have(settings):
    chat = _through_location(settings)
    assert chat.say(own_vehicle=False).id == "plan_to_fix.vehicle"
    chat.say(vehicle_type="motorbike", plan_ready_by_text="a finales de febrero")
    assert chat.state.fields.own_vehicle is False
    assert chat.state.fields.vehicle_type is None
    assert chat.state.progress.plans["vehicle"].ready_by == date(2027, 2, 25)


def test_ambiguous_bike_asks_a_choice_and_does_not_count_as_a_failed_try(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True)
    step = chat.say(vehicle_options=["motorbike", "bicycle"])
    assert (step.id, step.kind) == ("vehicle_type", "clarify")
    assert step.options == ["motorbike", "bicycle"]
    assert chat.say(vehicle_type="motorbike").id == "licence_class"
    assert chat.state.progress.attempts == {}


def _to_availability(settings) -> Chat:
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    assert chat.say(insured_for_rider="yes").id == "availability"
    return chat


BOTH = ["weekends", "part_time"]


def test_availability_that_fits_two_options_asks_which(settings):
    chat = _to_availability(settings)
    step = chat.say(availability_options=BOTH)
    assert (step.id, step.kind, step.options) == (
        "availability", "clarify", ["part_time", "weekends"],
    )  # fmt: skip
    assert chat.state.fields.availability is None  # never guessed
    assert chat.say(button="weekends").id == "preferred_schedule"
    assert chat.state.fields.availability == "weekends"
    assert chat.state.progress.attempts == {}  # offering the choice was free
    assert chat.state.progress.clarify_availability is None


def test_a_guess_beside_the_two_options_is_not_taken(settings):
    chat = _to_availability(settings)
    assert chat.say(availability="weekends", availability_options=BOTH).kind == "clarify"
    assert chat.state.fields.availability is None


def test_one_option_is_an_answer_not_a_choice(settings):
    chat = _to_availability(settings)
    chat.say(availability="weekends", availability_options=["weekends"])
    assert chat.state.fields.availability == "weekends"


def test_two_options_given_early_are_asked_about_in_their_turn(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped", availability_options=BOTH)
    chat.say(licence_class="AM")
    step = chat.say(insured_for_rider="yes")
    assert (step.id, step.kind) == ("availability", "clarify")


def test_naming_days_once_we_know_does_not_open_it_again(settings):
    chat = _to_availability(settings)
    chat.say(availability="part_time")
    chat.say(preferred_schedule="evening", availability_options=BOTH)
    assert chat.state.fields.availability == "part_time"


def test_availability_still_unclear_after_the_choices_moves_on(settings):
    chat = _to_availability(settings)
    for _ in range(2):
        assert chat.say(availability_options=BOTH).kind == "clarify"
    assert chat.say(availability_options=BOTH).id == "preferred_schedule"
    assert "failed_twice:availability" in chat.state.flags
    assert chat.state.progress.clarify_availability is None


def test_an_unclear_correction_at_the_readback_asks_which(settings):
    chat = _to_availability(settings)
    _finish_work_fit(chat)
    step = chat.say(confirmation="no", availability_options=BOTH)
    assert (step.id, step.kind) == ("availability", "clarify")
    chat.say(availability="weekends")
    assert chat.asks == "confirm"  # read back again with the new value
    assert chat.step.facts["readback"]["availability"] == "weekends"


def test_tapping_a_licence_says_nothing_about_the_vehicle(settings):
    """The label reads "B (coche)", so the model may see a car in it."""
    chat = _through_location(settings)
    assert chat.say(own_vehicle=True, vehicle_type="moped").id == "licence_class"
    chat.say(ex(licence_class="B", vehicle_type="car", own_vehicle=True), button="B")
    assert chat.state.fields.licence_class == "B"
    assert chat.state.fields.vehicle_type == "moped"


def test_let_me_choose_reads_numbers_and_confirms(settings):
    chat = _through_basics(settings)
    chat.say(location_text="28010")
    assert chat.say(button="store_choose").id == "store_choice_numbers"
    step = chat.say(store_numbers=[1, 3])
    assert step.id == "store_choice_confirm"
    assert chat.state.fields.stores_chosen == ["es-chamberi", "es-centro"]
    assert chat.say(confirmation="yes").id == "own_vehicle"


def _too_far_from_any_store() -> Chat:
    """Alcobendas closed, so a far-north postcode has nothing within reach."""
    stores = [s.model_dump() for s in make_settings().stores]
    for s in stores:
        if s["id"] == "es-alcobendas":
            s["open"] = False
    chat = _through_basics(make_settings(stores=stores))
    assert chat.say(location_text="28120").id == "commute_offer"
    return chat


def test_a_long_commute_they_accept_is_flagged_with_the_store_and_the_distance():
    chat = _too_far_from_any_store()
    nearest = chat.step.facts["nearest"]
    assert chat.say(confirmation="yes").id == "own_vehicle"
    store = chat.state.fields.commute_to
    assert store is not None
    assert (store.store_id, store.name) == ("es-tetuan", nearest["name"])
    assert chat.state.flags == [f"commute_distance:es-tetuan:{nearest['km']}"]


def test_no_store_in_reach_offers_the_nearest_store():
    chat = _too_far_from_any_store()
    assert chat.step.facts["nearest"]["name"] == "Sazón Tetuán"
    assert chat.say(confirmation="no").id == "own_vehicle"
    chat.say(own_vehicle=True, vehicle_type="car")
    chat.say(licence_class="B")
    chat.say(insured_for_rider="yes")
    _finish_work_fit(chat, from_availability=True)
    chat.say(confirmation="yes")
    assert chat.state.status == Status.NOT_NOW
    assert chat.state.reason == Reason.OUTSIDE_AREA


def test_store_supplies_vehicle_skips_insurance_and_needs_a_licence():
    stores = [s.model_dump() for s in make_settings().stores]
    for s in stores:
        if s["id"] in ("es-chamberi", "es-centro"):
            s["vehicle_supplied"] = True
    chat = _through_basics(make_settings(stores=stores))
    chat.say(location_text="28010")
    chat.say(button="store_all")
    step = chat.say(own_vehicle=False)
    assert step.id == "licence_class"
    assert step.facts["vehicle"] == "moped"
    # B covers a store moto in Spain; no insurance question for a store vehicle.
    assert chat.say(licence_class="B").id == "availability"
    reach = chat.state.fields.stores_in_reach
    assert [d.name for d in reach] == ["Sazón Chamberí", "Sazón Centro"]


def test_no_vehicle_and_no_supplied_store_is_not_now_even_without_a_plan(settings):
    chat = _through_location(settings)
    assert chat.say(own_vehicle=False).id == "plan_to_fix.vehicle"
    chat.say(plan_has_plan=False)
    assert chat.state.fields.stores_in_reach == []
    chat.say(licence_class="B")
    _finish_work_fit(chat, from_availability=True)
    chat.say(confirmation="yes")
    assert chat.state.status == Status.NOT_NOW
    assert chat.state.reason == Reason.NO_VEHICLE


def test_start_date_too_far_is_not_now_with_ready_by_minus_max_days(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    chat.say(insured_for_rider="yes")
    chat.say(availability="full_time")
    chat.say(preferred_schedule="morning")
    chat.say(shift_grid=GRID)
    chat.say(confirmation="yes")
    # An explicit date needs no confirm step.
    assert chat.say(start_date_text="15 de marzo").id == "experience"
    chat.say(experience_years=1, experience_platforms=["glovo"])
    chat.say(confirmation="yes")
    assert chat.state.status == Status.NOT_NOW
    assert chat.state.reason == Reason.START_DATE_TOO_FAR
    assert chat.state.ready_by == date(2027, 2, 13)


@pytest.mark.parametrize(
    ("text", "language"),
    [("lucia ferrer gil.", "en"), ("Me llamo Lucía Ferrer Gil", "es")],
)
def test_a_name_on_its_own_does_not_switch_the_language(settings, text, language):
    chat = Chat(settings)
    chat.state.language = "en"
    chat.say(text=text, full_name="Lucía Ferrer Gil", language="es")
    assert chat.state.language == language


def test_a_postcode_on_its_own_does_not_switch_the_language(settings):
    chat = Chat(settings)
    chat.state.language = "en"
    chat.say(text="28010", location_text="28010", language="es")
    assert chat.state.language == "en"


def test_language_follows_the_latest_message(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil", language="es")
    chat.say(age_18_plus=True, language="en")
    assert chat.state.language == "en"
    # No clear language (an emoji, "ok") keeps the current one.
    chat.say(right_to_work="yes", language=None)
    assert chat.state.language == "en"


def test_postcode_in_the_other_country_switches_country(settings):
    chat = Chat(settings, country="MX")
    chat.say(full_name="Andrés Pérez Mora", age_18_plus=True, right_to_work="yes")
    chat.say(location_text="Vivo en Madrid, 28013")
    assert chat.state.country == "ES"


@pytest.mark.parametrize("text", ["Madrid", "España"])
def test_naming_the_city_switches_country_and_asks_the_right_to_work_again(settings, text):
    chat = Chat(settings, country="MX")
    chat.say(full_name="Andrés Pérez Linares")
    assert chat.say(age_18_plus=True).id == "right_to_work"
    step = chat.say(location_text=text)
    assert (step.id, step.kind, step.facts) == ("right_to_work", "ask", {"country": "ES"})
    assert chat.state.flags == []
    # The city is too wide to match a store, so the postcode is still asked for.
    assert chat.say(right_to_work="yes", right_to_work_basis="permit").id == "location"


def test_an_answer_about_the_old_country_is_asked_again(settings):
    chat = Chat(settings, country="MX")
    chat.say(full_name="Andrés Pérez Linares", age_18_plus=True, right_to_work="yes")
    chat.say(location_text="28010, Madrid")
    assert chat.asks == "right_to_work"
    assert chat.state.fields.postcode == "28010"
    # Said in the same message as the move, it's about the new country and stands.
    chat = Chat(settings, country="MX")
    chat.say(full_name="Andrés Pérez Linares", age_18_plus=True)
    assert chat.say(location_text="28010 Madrid", right_to_work="yes").id == "store_choice"


@pytest.mark.parametrize(
    ("country", "text"),
    [("ES", "La Paz"), ("ES", "Monterrey"), ("MX", "Salamanca"), ("MX", "28010")],
)
def test_a_name_or_postcode_only_the_other_country_has_asks_which_country(settings, country, text):
    """The two countries share names and five digit postcodes, so one we only know in the other
    country says nothing by itself. We ask which country they want to work in, and it's no failed
    try: their answer was clear."""
    chat = Chat(settings, country=country)
    chat.say(full_name="Andrés Pérez Mora", age_18_plus=True, right_to_work="yes")
    step = chat.say(location_text=text)
    assert (step.id, step.kind, step.options) == ("work_country", "ask", ["ES", "MX"])
    assert chat.state.progress.attempts == {}
    assert (chat.state.country, chat.state.fields.right_to_work) == (country, "yes")


@pytest.mark.parametrize("text", ["Barcelona", "Barcelona 08020", "08500", "Sevilla", "Valencia"])
def test_a_city_with_no_store_is_an_answer_and_ends_outside_the_area(settings, text):
    chat = Chat(settings)
    chat.say(full_name="Andrés Pérez Mora", age_18_plus=True, right_to_work="yes")
    assert chat.say(location_text=text).id == "commute_offer"
    assert (chat.state.country, chat.state.fields.right_to_work) == ("ES", "yes")
    chat.say(button="no")
    area = gates.evaluate(chat.state, settings, TODAY)["area"]
    assert (area.status, area.reason) == ("fail", Reason.OUTSIDE_AREA)
    assert not any(flag.startswith("incomplete") for flag in chat.state.flags)


def test_a_pin_in_the_other_country_moves_them(settings):
    chat = Chat(settings, country="MX")
    chat.say(pin=(40.4188, -3.7074))
    assert chat.state.country == "ES"


def test_moving_country_asks_the_licence_again(settings):
    """A Mexican A1 isn't a Spanish A1, though the letters are the same."""
    chat = Chat(settings, country="MX")
    chat.say(full_name="Andrés Pérez Mora", age_18_plus=True, right_to_work="yes",
             own_vehicle=True, vehicle_type="motorbike", licence_class="A1")  # fmt: skip
    chat.say(location_text="Madrid 28013")
    chat.say(right_to_work="yes")
    assert chat.say(button="store_all").id == "licence_class"
    assert chat.state.fields.licence_class is None
    # Said in the same message as the move, it's the new country's licence and stands.
    chat = Chat(settings, country="MX")
    chat.say(location_text="Madrid 28013", vehicle_type="motorbike", licence_class="A1")
    assert chat.state.fields.licence_class == "A1"


def test_today_is_the_new_countrys_date_when_the_message_moves_them(settings):
    chat = Chat(settings, country="MX")
    days = {"MX": TODAY, "ES": TODAY + timedelta(days=1)}
    apply_extraction(
        chat.state, ex(location_text="Madrid", start_date_text="mañana"), Inbound(), settings,
        days.__getitem__,
    )  # fmt: skip
    assert chat.state.fields.start_date == TODAY + timedelta(days=2)


@pytest.mark.parametrize("surname", ["Ferrer", "Ferrer Gil"])
def test_a_surname_on_its_own_joins_the_first_name(settings, surname):
    chat = Chat(settings)
    assert chat.say(full_name="Lucía").id == "full_name"
    assert chat.say(full_name=surname).id == "age_18_plus"
    assert chat.state.fields.full_name == f"Lucía {surname}"
    assert "incomplete:full_name" not in chat.state.flags


def test_the_first_name_said_again_is_not_doubled(settings):
    chat = Chat(settings)
    chat.say(full_name="lucia")
    chat.say(full_name="Lucía Ferrer Gil")
    assert chat.state.fields.full_name == "Lucía Ferrer Gil"


@pytest.mark.parametrize(
    "name",
    ["Ma. Fernanda López Ruiz", "José Ortega y Gasset", "Juan P. García", "Liam O'Brien",
     "Ana D\u2019Angelo", "María de la O Ruiz"],
)  # fmt: skip
def test_real_names_with_short_parts_are_accepted(settings, name):
    chat = Chat(settings)
    assert chat.say(full_name=name).id == "age_18_plus"
    assert chat.state.fields.full_name == name


def test_what_they_gave_of_a_name_is_kept_when_we_stop_asking(settings):
    chat = Chat(settings)
    assert chat.say(full_name="Juan P.").id == "full_name"
    assert chat.say(full_name="Juan P.").id == "age_18_plus"
    assert chat.state.fields.full_name == "Juan P."
    assert "incomplete:full_name" in chat.state.flags


@pytest.mark.parametrize(
    "again", [{"start_date_text": "pasado mañana"}, {}], ids=["same message", "next message"]
)
def test_a_date_they_keep_correcting_to_the_same_day_stops_after_two_tries(settings, again):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped", licence_class="AM", insured_for_rider="yes",
             availability="weekends", preferred_schedule="flexible", shift_grid=GRID)  # fmt: skip
    assert chat.say(confirmation="yes").id == "start_date"
    chat.say(start_date_text="pasado mañana")
    for _ in range(6):
        if chat.asks == "start_date_confirm":
            chat.say(confirmation="no", **again)
        elif chat.asks == "start_date":
            chat.say(start_date_text="pasado mañana")
    assert chat.asks == "experience"
    assert chat.state.fields.start_date == TODAY + timedelta(days=2)
    assert "failed_twice:start_date_confirm" in chat.state.flags


def test_a_bicycle_is_not_an_own_vehicle_while_bicycles_are_off(settings):
    """Set by code, so it doesn't depend on how the model reads "tengo una bici"."""
    for own in (None, True, False):
        chat = _through_location(settings)
        assert chat.say(vehicle_type="bicycle", own_vehicle=own).id == "plan_to_fix.vehicle"
        f = chat.state.fields
        assert (f.own_vehicle, f.vehicle_type) == (False, "bicycle")
        chat.say(own_vehicle=False, plan_has_plan=False)
        assert chat.state.fields.vehicle_type == "bicycle"
    allowed = make_settings(bicycles_allowed=True)
    chat = _through_location(allowed)
    chat.say(vehicle_type="bicycle")
    assert chat.state.fields.own_vehicle is True


def test_no_to_the_read_back_asks_what_to_change(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped", licence_class="AM")
    _finish_work_fit(chat)
    step = chat.say(confirmation="no")
    assert (step.id, step.kind, step.reask_reason) == ("confirm", "reask", "what_to_change")
    assert (step.options, step.facts) == ([], {})
    assert chat.state.progress.attempts == {}  # "no" was an answer
    step = chat.say(experience_years=2)
    assert (step.id, step.kind) == ("confirm", "confirm")  # the new read-back
    assert step.facts["readback"]["experience_years"] == 2
    assert chat.say(confirmation="yes").id == "upload"


def test_no_to_the_read_back_with_nothing_to_change_ends(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped", licence_class="AM")
    _finish_work_fit(chat)
    for _ in range(3):
        assert chat.asks == "confirm"
        chat.say(confirmation="no")
    assert chat.asks == "upload"
    assert "failed_twice:confirm" in chat.state.flags


PLACES = [("ES", "es"), ("MX", "es"), ("ES", "en")]


def _qualified(settings, country: Country = "ES", language: Language = "es") -> Chat:
    chat = Chat(settings, country=country, language=language)
    chat.say(full_name="Lucía Ferrer Gil", age_18_plus=True, right_to_work="yes")
    chat.say(location_text="28010" if country == "ES" else "06700")
    chat.say(button="store_all")
    chat.say(own_vehicle=True, vehicle_type="motorbike", licence_class="A1")
    _finish_work_fit(chat)
    chat.say(confirmation="yes")
    assert chat.state.status == Status.QUALIFIED
    return chat


@pytest.mark.parametrize(("country", "language"), PLACES)
def test_losing_a_gate_after_the_outcome_asks_the_plan_then_gives_the_new_one(
    settings, country, language
):
    chat = _qualified(settings, country, language)
    chat.say(experience_years=4)  # not a gate, so nothing reopens
    assert chat.state.status == Status.QUALIFIED
    assert chat.say(licence_held=False).id == "plan_to_fix.licence"
    assert chat.state.status == Status.IN_PROGRESS
    step = chat.say(plan_has_plan=False)
    assert (step.kind, step.outcome) == ("outcome", Status.NOT_ELIGIBLE)
    assert (chat.state.status, chat.state.reason) == (Status.NOT_ELIGIBLE, Reason.NO_LICENCE)
    assert "answers_changed_after_outcome" not in chat.state.flags


@pytest.mark.parametrize(("country", "language"), PLACES)
def test_getting_a_gate_back_after_the_outcome_qualifies_them(settings, country, language):
    chat = _qualified(settings, country, language)
    chat.say(licence_held=False)
    chat.say(plan_has_plan=False)
    step = chat.say(licence_class="A1")
    assert (step.id, step.kind, chat.state.status) == ("upload", "outcome", Status.QUALIFIED)
    # Lost a second time, the old "no plan" is out of date, so it's asked again.
    assert chat.say(licence_held=False).id == "plan_to_fix.licence"


def test_a_later_plan_moves_not_eligible_to_not_now_without_asking_consent_twice(settings):
    chat = _qualified(settings)
    chat.say(licence_held=False)
    chat.say(plan_has_plan=False)
    chat.say(keep_me="yes")
    step = chat.say(plan_has_plan=True, plan_ready_by_text="1 de marzo")
    assert (step.id, step.kind, chat.state.status) == ("done", "outcome", Status.NOT_NOW)
    assert chat.state.ready_by == date(2027, 3, 1)
    assert chat.state.fields.keep_me == "yes"


def test_a_gate_nobody_answered_can_be_answered_after_the_outcome(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil", right_to_work="yes", location_text="28010")
    chat.say(text="mmm")
    chat.say(text="mmm")
    chat.say(button="store_all")
    chat.say(own_vehicle=True, vehicle_type="motorbike", licence_class="A1")
    _finish_work_fit(chat)
    chat.say(confirmation="yes")
    assert "incomplete:age_18_plus" in chat.state.flags
    chat.say(age_18_plus=True)
    assert chat.state.status == Status.QUALIFIED
    assert "incomplete:age_18_plus" not in chat.state.flags


@pytest.mark.parametrize(
    "text",
    ["¿Y si no tuviera carnet?", "Y si no tuviera carnet", "¿Qué pasa si no tengo licencia?",
     "What if I had no licence?", "what happens if i lose my licence"],
)  # fmt: skip
def test_a_what_if_after_the_outcome_changes_nothing(settings, text):
    chat = _qualified(settings)
    chat.say(text=text, licence_held=False)
    assert chat.state.status == Status.QUALIFIED
    assert chat.state.fields.licence_class == "A1"


@pytest.mark.parametrize(
    "text", ["No tengo carnet, al final. ¿Pasa algo?", "Actually I have no licence"]
)
def test_a_clear_statement_counts_even_beside_a_question(settings, text):
    chat = _qualified(settings)
    assert chat.say(text=text, licence_held=False).id == "plan_to_fix.licence"


def test_an_answer_against_a_document_we_hold_is_only_flagged(settings):
    chat = _qualified(settings)
    held: frozenset[Gate] = frozenset({"licence"})

    def say(**said):
        apply_extraction(chat.state, ex(**said), Inbound(), settings, TODAY, held)

    say(licence_held=False)
    assert chat.state.status == Status.QUALIFIED
    assert "answers_changed_after_outcome" in chat.state.flags
    say(licence_class="A1")  # a slip, put right
    assert "answers_changed_after_outcome" not in chat.state.flags
    say(insured_for_rider="no")  # no document for that one
    assert chat.state.status == Status.IN_PROGRESS


def test_after_a_decision_a_change_is_flagged_even_if_the_answers_work_out_the_same(settings):
    """A recruiter let someone through with no start date. Then they lose their insurance: not
    eligible by the answers both times, but the recruiter only knew about the first."""
    chat = _qualified(settings)
    chat.state.fields.start_date = None
    chat.state.progress.gave_up.append("start_date")
    chat.state.status, chat.state.reasons = Status.QUALIFIED, []  # the recruiter's decision
    before = chat.state.model_copy(deep=True)

    def say(held, **said):
        apply_extraction(chat.state, ex(**said), Inbound(), settings, TODAY, held)

    decided = frozenset(GATES)
    say(decided, preferred_schedule="morning")
    assert "answers_changed_after_outcome" not in chat.state.flags  # no gate is about that
    say(decided, insured_for_rider="no")
    was = gates.decide_outcome(before, settings, TODAY)
    assert was == gates.decide_outcome(chat.state, settings, TODAY)
    assert was.status == Status.NOT_ELIGIBLE
    assert "answers_changed_after_outcome" in chat.state.flags
    assert chat.state.status == Status.QUALIFIED
    assert chat.state.progress.outcome_told  # the decision stands, and nothing is asked again


def test_a_message_from_before_the_question_never_gives_consent(settings):
    chat = _to_keep_me(settings)
    early = Inbound(text="Sí, todo bien", before_question=True)
    apply_extraction(chat.state, ex(confirmation="yes"), early, settings, TODAY)
    assert chat.state.fields.keep_me == "no"
    assert chat.state.progress.keep_me_pending
    assert chat.say(confirmation="yes").id == "done"
    assert chat.state.fields.keep_me == "yes"


@pytest.mark.parametrize(
    ("button", "early"), [("confirm:yes", False), ("keep_me:yes", True), ("yes", True)]
)
def test_a_tap_on_an_older_question_never_gives_consent(settings, button, early):
    chat = _to_keep_me(settings)
    tap = Inbound(text="Sí", button_id=button, before_question=early)
    apply_extraction(chat.state, ex(keep_me="yes", confirmation="yes"), tap, settings, TODAY)
    assert chat.state.fields.keep_me == "no"


def test_a_tap_names_the_question_it_answers(settings):
    chat = _to_keep_me(settings)
    assert chat.say(button="keep_me:yes").id == "done"
    assert chat.state.fields.keep_me == "yes"


def test_a_place_sent_before_the_question_still_counts(settings):
    """Only consent, confirmations and gates need an answer of their own."""
    chat = _through_basics(settings)
    early = Inbound(text="28010", before_question=True)
    apply_extraction(chat.state, ex(location_text="28010"), early, settings, TODAY)
    assert chat.state.fields.postcode == "28010"


def test_one_word_name_is_reasked_then_kept_and_flagged(settings):
    chat = Chat(settings)
    step = chat.say(full_name="Lucía")
    assert (step.id, step.kind) == ("full_name", "reask")
    assert chat.state.flags == ["reasked:full_name"]
    assert chat.say(full_name="Lucía").id == "age_18_plus"
    assert chat.state.fields.full_name == "Lucía"
    assert chat.state.flags == [
        "reasked:full_name", "failed_twice:full_name", "incomplete:full_name",
    ]  # fmt: skip
    chat.say(full_name="Lucía Ferrer Gil")
    assert chat.state.fields.full_name == "Lucía Ferrer Gil"
    assert "incomplete:full_name" not in chat.state.flags


def test_silence_after_the_keep_me_question_counts_as_no(settings):
    chat = _to_keep_me(settings)
    assert chat.state.fields.keep_me == "no"
    assert chat.say(text="hmm").id == "keep_me"  # unclear, so asked again
    assert chat.say(keep_me="yes").id == "done"
    assert chat.state.fields.keep_me == "yes"


def test_stop_after_a_yes_withdraws_it(settings):
    chat = _to_keep_me(settings)
    chat.say(keep_me="yes")
    chat.say(opt_out=True)
    assert chat.state.fields.keep_me == "no"


def test_readback_correction_reads_back_again(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True, vehicle_type="moped")
    chat.say(licence_class="AM")
    chat.say(insured_for_rider="yes")
    _finish_work_fit(chat, from_availability=True)
    assert chat.asks == "confirm"
    # "No, it's weekends, not part-time": a correction, so the read-back comes again.
    step = chat.say(confirmation="no", availability="weekends")
    assert step.id == "confirm"
    assert step.facts["readback"]["availability"] == "weekends"
    assert chat.say(confirmation="yes").id == "upload"


def test_opt_out_ends_the_chat(settings):
    chat = Chat(settings)
    assert chat.say(opt_out=True).id == "done"


# --- helpers -------------------------------------------------------------------------------


def _through_basics(settings):
    chat = Chat(settings)
    chat.say(full_name="Lucía Ferrer Gil")
    chat.say(age_18_plus=True)
    chat.say(right_to_work="yes", right_to_work_basis="citizen")
    return chat


def _through_location(settings):
    chat = _through_basics(settings)
    chat.say(location_text="28010")
    chat.say(button="store_all")
    return chat


def _to_keep_me(settings) -> Chat:
    """A chat that ended not now, with the keep-me question just asked."""
    chat = _to_experience(settings)
    chat.state.fields.start_date = TODAY + timedelta(days=settings.start_date_max_days + 30)
    chat.say(experience_years=1, experience_platforms=["glovo"])
    assert chat.say(confirmation="yes").id == "keep_me"
    assert chat.state.status == Status.NOT_NOW
    return chat


def _finish_work_fit(chat: Chat, *, from_availability: bool = True) -> None:
    if chat.asks == "insured_for_rider":
        chat.say(insured_for_rider="yes")
    if from_availability and chat.asks == "availability":
        chat.say(availability="part_time")
    if chat.asks == "preferred_schedule":
        chat.say(preferred_schedule="evening")
    if chat.asks == "shift_grid":
        chat.say(shift_grid=GRID)
    if chat.asks == "shift_grid_confirm":
        chat.say(confirmation="yes")
    if chat.asks == "start_date":
        chat.say(start_date_text="1 de febrero")
    if chat.asks == "experience":
        chat.say(experience_years=1, experience_platforms=["glovo"])
    assert chat.asks == "confirm", chat.asks


@pytest.mark.parametrize("own", [None, True])
def test_a_bicycle_corrected_to_a_motorbike_ends_qualified(settings, own):
    chat = _through_location(settings)
    assert chat.say(vehicle_type="bicycle").id == "plan_to_fix.vehicle"
    chat.say(vehicle_type="motorbike", own_vehicle=own, confirmation="no")
    assert chat.state.fields.own_vehicle is True
    assert chat.asks == "licence_class"
    assert chat.say(licence_class="A2").id == "insured_for_rider"
    chat.say(insured_for_rider="yes")
    _finish_work_fit(chat)
    assert gates.decide_outcome(chat.state, settings, TODAY).status == Status.QUALIFIED


def test_a_motorbike_a_bicycle_owner_plans_to_buy_is_not_theirs_yet(settings):
    chat = _through_location(settings)
    chat.say(vehicle_type="bicycle")
    chat.say(vehicle_type="motorbike", confirmation="yes")
    assert (chat.state.fields.own_vehicle, chat.state.fields.vehicle_type) == (False, "bicycle")


@pytest.mark.parametrize(
    "text",
    ["None", "no", "Nothing", "Nope, not yet", "No experience", "Ninguna", "nada", "No.", "Nunca",
     "ninguna de momento, gracias", "ningna", "Ninguna, la verdad", "0"],
)  # fmt: skip
def test_a_bare_none_to_the_experience_question_is_no_experience(settings, text):
    """Our own question says "just say None", so it can't depend on how the model reads it."""
    chat = _to_experience(settings)
    apply_extraction(chat.state, ex(), Inbound(text=text), settings, TODAY)
    f = chat.state.fields
    assert (f.experience_years, f.experience_platforms) == (0, [])
    assert "reasked:experience_years" not in chat.state.flags


@pytest.mark.parametrize(
    "text", ["No, tengo experiencia", "no sé", "None of your business", "gracias"]
)
def test_more_than_a_bare_none_is_left_to_the_model(settings, text):
    chat = _to_experience(settings)
    apply_extraction(chat.state, ex(), Inbound(text=text), settings, TODAY)
    assert chat.state.fields.experience_years is None


def test_a_none_only_counts_as_no_experience_for_that_question(settings):
    early = _to_experience(settings).state
    apply_extraction(early, ex(), Inbound(text="no", before_question=True), settings, TODAY)
    assert early.fields.experience_years is None  # it answered the question before
    named_an_app = _to_experience(settings).state
    named_an_app.fields.experience_platforms = ["glovo"]
    apply_extraction(named_an_app, ex(), Inbound(text="nada"), settings, TODAY)
    assert named_an_app.fields.experience_years is None
    other_step = _through_location(settings).state
    apply_extraction(other_step, ex(own_vehicle=False), Inbound(text="no"), settings, TODAY)
    assert other_step.fields.experience_years is None
