"""Nudge planning, pure: when each nudge falls due and when none is wanted."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from conftest import make_settings
from screening.agent.nudges import (
    plan_nudges,
    returning_after_silence,
    still_wanted,
    window_closes_at,
    window_open,
)
from screening.agent.state import CandidateState
from screening.settings import InWindowNudge
from screening.vocab import Status

T0 = datetime(2027, 1, 13, 10, 0, tzinfo=UTC)


def _state(**kw) -> CandidateState:
    return CandidateState(phone="+34600000001", country="ES", language="es", **kw)


def test_default_plan_is_two_free_nudges_then_one_template(settings):
    plan = plan_nudges(_state(), T0, settings)
    assert [(n.rule_id, n.phase, n.due_at - T0) for n in plan] == [
        ("silence", "in_window", timedelta(minutes=60)),
        ("before_close", "in_window", timedelta(hours=22)),
        ("resume", "outside_window", timedelta(hours=25)),
    ]
    assert (plan[2].template, plan[2].category) == ("resume_application", "utility")


@pytest.mark.parametrize(
    ("late", "in_window"),
    [
        (timedelta(seconds=30), [("silence", timedelta(minutes=60))]),
        (timedelta(hours=2), [("silence", timedelta(hours=3))]),  # an hour after our reply
        (timedelta(hours=22, minutes=30), [("silence", timedelta(hours=23, minutes=30))]),
        (timedelta(hours=23, minutes=30), []),
    ],
)
def test_a_late_reply_is_never_chased_straight_away(settings, late, in_window):
    plan = plan_nudges(_state(), T0, settings, T0 + late)
    found = [(n.rule_id, n.due_at - T0) for n in plan if n.phase == "in_window"]
    if late < timedelta(hours=22):
        in_window = [*in_window, ("before_close", timedelta(hours=22))]
    assert found == in_window


def test_free_nudges_that_would_fall_outside_the_window_are_dropped():
    settings = make_settings(
        in_window_nudges=[
            {"id": "too_late", "after_silence_minutes": 25 * 60},
            {"id": "before_start", "before_close_minutes": 30 * 60},
            {"id": "silence", "after_silence_minutes": 60},
        ]
    )
    in_window = [n.rule_id for n in plan_nudges(_state(), T0, settings) if n.phase == "in_window"]
    assert in_window == ["silence"]


@pytest.mark.parametrize(
    "state",
    [_state(status=Status.QUALIFIED), _state(status=Status.NOT_ELIGIBLE)],
    ids=["qualified", "not_eligible"],
)
def test_no_plan_once_the_candidate_has_an_outcome(settings, state):
    assert plan_nudges(state, T0, settings) == []
    assert not still_wanted(state, "in_window", settings)


def test_no_plan_after_opting_out(settings):
    state = _state()
    state.progress.opted_out = True
    assert plan_nudges(state, T0, settings) == []


def test_a_stage_can_switch_off_one_phase():
    settings = make_settings(
        reprompt_enabled_by_stage={"required_questions": {"in_window": False,
                                                          "outside_window": True}}
    )  # fmt: skip
    assert [n.phase for n in plan_nudges(_state(), T0, settings)] == ["outside_window"]
    assert not still_wanted(_state(), "in_window", settings)
    assert still_wanted(_state(), "outside_window", settings)


@pytest.mark.parametrize(
    "timings",
    [{}, {"after_silence_minutes": 60, "before_close_minutes": 120}],
    ids=["neither", "both"],
)
def test_an_in_window_nudge_needs_exactly_one_timing(timings):
    with pytest.raises(ValidationError, match="exactly one"):
        InWindowNudge(id="x", **timings)


def test_window_is_open_until_24_hours_after_the_last_message(settings):
    closes = window_closes_at(T0, settings)
    assert closes - T0 == timedelta(hours=24)
    assert window_open(T0, closes - timedelta(seconds=1), settings)
    assert not window_open(T0, closes, settings)
    assert not window_open(None, T0, settings)


def test_recap_only_after_a_long_enough_silence(settings):
    assert not returning_after_silence(None, T0, settings)
    assert not returning_after_silence(T0, T0 + timedelta(minutes=59), settings)
    assert returning_after_silence(T0, T0 + timedelta(minutes=60), settings)
