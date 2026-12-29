"""The portal shows plain words, never the ids the database keeps."""

from __future__ import annotations

from typing import get_args

import pytest

from screening.agent.machine import TO_CHECK_FLAG
from screening.agent.state import GATES, UNREAD_FLAG, Fields
from screening.agent.steps import CONFIRM_STEPS, FIELD_OF_STEP
from screening.stall_retry import STALL_FLAG
from screening.store.candidates import BLOCKED_FLAG, COST_LIMIT_FLAG
from screening.vocab import VehicleType
from screening.web.labels import (
    FIELD_LABELS,
    FLAG_LABELS,
    date_label,
    detail_rows,
    flag_label,
    value_label,
)


@pytest.mark.parametrize(
    ("flag", "label"),
    [
        ("reasked:insured_for_rider", "Asked twice: insurance"),
        ("failed_twice:full_name", "Unclear twice: full name"),
        ("incomplete:start_date", "Missing: start date"),
        ("reasked:plan_to_fix.licence", "Asked twice: plan to get a licence"),
        ("commute_distance:es-centro:14.2", "Long commute: 14.2 km"),
        ("right_to_work_not_sure", "Not sure: right to work"),
        # Ones nobody has labelled yet still read as words.
        ("asked_about_pay", "Asked about pay"),
        ("some_new_kind:start_date", "Some new kind: start date"),
        ("some_new_kind:other_thing", "Some new kind: other thing"),
    ],
)
def test_flags_read_as_plain_words(flag, label):
    assert flag_label(flag) == label


def test_every_field_and_question_that_can_be_flagged_has_a_label():
    plans = {f"plan_to_fix.{gate}" for gate in GATES}
    asked = {*FIELD_OF_STEP.values(), *CONFIRM_STEPS, *plans, "commute_offer", "keep_me"}
    # The card shows the stores and the permit upload in their own way.
    shown = set(Fields.model_fields) - {"stores_in_reach"}
    assert asked | shown <= set(FIELD_LABELS)


def test_every_flag_the_app_sets_on_its_own_has_a_label():
    assert {STALL_FLAG, BLOCKED_FLAG, COST_LIMIT_FLAG, UNREAD_FLAG, TO_CHECK_FLAG} <= set(
        FLAG_LABELS
    )


def test_no_label_shows_an_underscore():
    for name in FIELD_LABELS:
        assert "_" not in flag_label(f"reasked:{name}")
    for vehicle in get_args(VehicleType):
        assert "_" not in value_label(vehicle)


def test_the_card_shows_answers_in_words():
    fields = {
        "full_name": "Ana Prueba",
        "age_18_plus": True,
        "right_to_work_basis": "permit",
        "stores_chosen": ["es-centro"],
        "commute_to": {"store_id": "es-retiro", "name": "Sazón Retiro", "km": 14.0},
        "shift_grid": {"mon": ["dinner"], "tue": None, "sat": ["lunch", "dinner"]},
        "start_date": "2027-01-22",
        "experience_years": 0.0,
        "experience_platforms": ["uber_eats", "glovo"],
        "keep_me": None,
    }
    assert detail_rows(fields, {"es-centro": "Sazón Centro"}) == [
        ("Full name", "Ana Prueba"),
        ("18 or over", "Yes"),
        ("Right to work through", "Work permit"),
        ("Stores chosen", "Sazón Centro"),
        ("Commute", "Sazón Retiro, 14 km"),
        ("Days and shifts", "Mon dinner, Sat lunch and dinner"),
        ("Start date", "22 Jan 2027"),
        ("Years of experience", "0"),
        ("Delivery apps", "Uber Eats, Glovo"),
    ]


def test_a_missing_date_is_blank():
    assert date_label(None) == ""
