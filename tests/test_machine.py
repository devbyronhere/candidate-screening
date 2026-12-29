"""The state machine against the scenario files' paths, with scripted extractions.

Each test mirrors a file in evals/scenarios/: the same answers, the same expected ``asks`` and
outcome. The model is replaced by the values it should have read, so these test the rules only.
"""

from __future__ import annotations

from datetime import date

from conftest import Chat, make_settings
from screening.agent.extraction import ShiftGrid
from screening.vocab import Reason, Status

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
    assert f.work_permit_upload_required is False
    assert f.shift_grid == {"mon": ["dinner"], "wed": ["dinner"], "thu": ["dinner"],
                            "sat": ["lunch", "dinner"]}  # fmt: skip
    assert f.start_date == date(2027, 1, 18)
    assert f.keep_me is None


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
    step = chat.say(start_date_text="cuando sea jaja")
    assert (step.id, step.kind) == ("start_date", "reask")
    assert chat.say(start_date_text="ni idea, ahí vemos").id == "experience"
    assert "failed_twice:start_date" in chat.state.flags
    chat.say(experience_years=1, experience_platforms=["glovo"])
    chat.say(confirmation="yes")
    # Nothing failed, so qualified, with the gap flagged (scenario assumption).
    assert chat.state.status == Status.QUALIFIED
    assert "incomplete:start_date" in chat.state.flags


def test_ambiguous_bike_asks_a_choice_and_does_not_count_as_a_failed_try(settings):
    chat = _through_location(settings)
    chat.say(own_vehicle=True)
    step = chat.say(vehicle_options=["motorbike", "bicycle"])
    assert (step.id, step.kind) == ("vehicle_type", "clarify")
    assert step.options == ["motorbike", "bicycle"]
    assert chat.say(vehicle_type="motorbike").id == "licence_class"
    assert chat.state.progress.attempts == {}


def test_let_me_choose_reads_numbers_and_confirms(settings):
    chat = _through_basics(settings)
    chat.say(location_text="28010")
    assert chat.say(button="store_choose").id == "store_choice_numbers"
    step = chat.say(store_numbers=[1, 3])
    assert step.id == "store_choice_confirm"
    assert chat.state.fields.stores_chosen == ["es-chamberi", "es-centro"]
    assert chat.say(confirmation="yes").id == "own_vehicle"


def test_no_store_in_reach_offers_the_nearest_store():
    # Alcobendas closed, so a far-north postcode has nothing within reach.
    stores = [s.model_dump() for s in make_settings().stores]
    for s in stores:
        if s["id"] == "es-alcobendas":
            s["open"] = False
    chat = _through_basics(make_settings(stores=stores))
    step = chat.say(location_text="28120")
    assert step.id == "commute_offer"
    assert step.facts["nearest"]["name"] == "Sazón Tetuán"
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


def test_one_word_name_is_reasked(settings):
    chat = Chat(settings)
    step = chat.say(full_name="Lucía")
    assert (step.id, step.kind) == ("full_name", "reask")
    assert "reasked:full_name" in chat.state.flags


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
