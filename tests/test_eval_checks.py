"""The eval check functions, the scorecard and the replay gateway, on hand-built observations."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from textwrap import dedent

import pytest

from screening.agent.cost import cost_usd
from screening.agent.extraction import empty_extraction
from screening.agent.gateway import ExtractRequest
from screening.agent.state import CandidateState
from screening.evals.cassette import Call, Cassette, CassetteError, ReplayGateway, TurnCalls
from screening.evals.checks import fold, matches, observed_fields, score
from screening.evals.format import load_scenario, resolve_runs
from screening.evals.runner import RunResult, ScheduledSend, TranscriptLine, TurnObservation
from screening.evals.samples import export
from screening.vocab import Reason, Status

T0 = datetime(2027, 1, 13, 9, 0, tzinfo=UTC)


def test_names_ignore_case_and_accents_other_text_does_not():
    assert matches("Lucía Ferrer Gil", "lucia ferrer gil", "full_name")
    assert not matches("yes", "Yes", "right_to_work")
    assert fold(" Ñandú ") == "nandu"


def test_number_date_and_bool_rules():
    assert matches(1, 1.0, "experience_years")
    assert matches(1.5, 1.54, "km")
    assert not matches(1.5, 1.6, "km")
    assert matches(date(2027, 1, 18), "2027-01-18", "start_date")
    assert not matches(True, 1, "own_vehicle")  # a bool never equals a number
    assert matches(None, None, "keep_me")


def test_a_date_range_includes_both_ends_and_needs_a_date():
    march = {"from": "2027-03-01", "to": "2027-03-07"}
    assert matches(march, "2027-03-01", "start_date")
    assert matches(march, "2027-03-07", "start_date")
    assert not matches(march, "2027-03-08", "start_date")
    assert not matches(march, None, "start_date")


def test_maps_lists_and_order():
    assert matches({"postcode": "28010"}, {"postcode": "28010", "stores_chosen": "all"}, "location")
    grid = {"mon": ["dinner"], "sat": ["lunch", "dinner"]}
    assert matches(grid, grid, "shift_grid")
    assert not matches({"mon": ["dinner"]}, grid, "shift_grid")  # days not listed are empty
    assert matches(["b", "a"], ["a", "b"], "flags")
    assert not matches(["b", "a"], ["a", "b"], "stores_in_reach")
    assert matches(["Sazón Centro"], ["sazon centro"], "stores_chosen")


def _state() -> CandidateState:
    state = CandidateState(phone="whatsapp:+34600000099", country="ES", language="es")
    state.fields.full_name = "Lucía Ferrer Gil"
    state.fields.postcode = "28010"
    state.fields.stores_chosen = "all"
    state.fields.age_18_plus = False
    state.status = Status.NOT_NOW
    state.reason = Reason.UNDER_AGE
    state.ready_by = date(2027, 3, 2)
    state.flags = ["reasked:full_name"]
    return state


def test_observed_fields_use_the_scenario_shape(settings):
    seen = observed_fields(_state(), settings)
    assert seen["location"]["postcode"] == "28010"
    assert seen["location"]["stores_chosen"] == "all"
    assert seen["country"] == "ES"
    assert seen["status"] == "not_now"


def _result(tmp_path: Path, settings, expect_end: str, turn_expect: str) -> RunResult:
    body = dedent(f"""\
        id: check-me
        title: Checks
        plan_row: "0"
        proves: [1]
        what_it_proves: Only for the check tests.
        decisions: [docs/design.md]
        phone: "+34 600 000 099"
        clock_start: "2027-01-13T10:00:00+01:00"
        turns:
          - id: t1
            say: "Hola"
            expect: {turn_expect}
          - {{id: t2, say: "Lucía Ferrer Gil", expect: {{asks: age_18_plus}}}}
        expect: {expect_end}
        unresolved:
          - {{check: outcome.reason, note: Which reason wins is open.}}
        """)  # fmt: skip
    (tmp_path / "check-me.yaml").write_text(body, encoding="utf-8")
    (run,) = resolve_runs(load_scenario(tmp_path / "check-me.yaml"), tmp_path)
    state = _state()
    turns = [
        TurnObservation("t1", True, "say", "Hola", "full_name", buttons=["Sí", "No"], state=state,
                        scheduled=[ScheduledSend(T0, None, "¿Sigues ahí?")]),
        TurnObservation("t2", True, "say", "Lucía", "age_18_plus", state=state,
                        scheduled=[ScheduledSend(T0, "resume_application", "Hola")]),
    ]  # fmt: skip
    return RunResult(run=run, settings=settings, turns=turns, final_state=state)


def test_scorecard_passes_fails_and_reports_unchecked_keys(tmp_path, settings):
    result = _result(
        tmp_path,
        settings,
        expect_end=(
            "{outcome: {status: not_now, reason: no_licence, ready_by: {from: '2027-03-01', "
            "to: '2027-03-31'}, auto_promote: false}, fields: {full_name: 'lucia ferrer gil', "
            "vehicle_in_own_name: true}, flags: ['reasked:full_name'], "
            "sent: {free_nudges: 1, templates: [resume_application]}, "
            "messages: {never_asked: [keep_me], not_asked_after: {t1: [full_name]}}, "
            "crashed: false, summary: {status: not_now}}"
        ),
        turn_expect=(
            "{asks: full_name, buttons: 2, language: es, state: {age_18_plus: false}, "
            "sent_since_last_turn: {free_nudges: 1, templates: 0}, tags: [ai_notice]}"
        ),
    )
    card = score(result)
    by_name = {(c.where, c.name): c for c in card.checks}
    assert by_name[("end", "outcome.status")].status == "passed"
    assert by_name[("end", "outcome.ready_by")].status == "passed"
    reason = by_name[("end", "outcome.reason")]
    assert reason.status == "failed"
    assert reason.needs_decision == "Which reason wins is open."
    assert by_name[("end", "outcome.auto_promote")].status == "not_checked"
    assert by_name[("end", "fields.full_name")].status == "passed"
    assert by_name[("end", "fields.vehicle_in_own_name")].status == "not_checked"
    assert by_name[("end", "summary")].status == "not_checked"
    assert by_name[("t1", "tags")].status == "not_checked"
    for key in (
        "asks",
        "buttons",
        "language",
        "state.age_18_plus",
        "sent_since_last_turn.free_nudges",
        "sent_since_last_turn.templates",
    ):
        assert by_name[("t1", key)].status == "passed", key  # fmt: skip
    for key in (
        "flags",
        "sent.free_nudges",
        "sent.templates",
        "messages.never_asked",
        "messages.not_asked_after.t1",
        "crashed",
    ):
        assert by_name[("end", key)].status == "passed", key  # fmt: skip
    assert not card.ok  # one failure, and not-checked keys never count as passes
    assert card.field_accuracy == (1, 1)
    assert "needs a decision" in card.report()


def test_a_crash_fails_the_run_and_asks_again_is_caught(tmp_path, settings):
    result = _result(tmp_path, settings, expect_end="{messages: {never_asked: [age_18_plus]}}",
                     turn_expect="{asks: location}")  # fmt: skip
    result.crashed = "turn t2: ValueError: boom"
    card = score(result)
    failed = {c.name for c in card.of("failed")}
    assert failed == {"asks", "messages.never_asked"}
    assert not card.ok
    assert "CRASH" in card.line()


def test_a_run_over_the_cost_limit_fails_and_its_spend_is_reported(tmp_path, settings):
    result = _result(tmp_path, settings, expect_end="{crashed: false}",
                     turn_expect="{asks: full_name}")  # fmt: skip
    result.cost_usd = 0.0153
    card = score(result)
    assert card.ok
    assert "spend $0.0153" in card.line()

    result.cost_usd = settings.max_cost_per_screening_usd + 0.01
    card = score(result)
    assert not card.of("failed")  # every check passed, the spend alone fails it
    assert not card.ok
    assert "FAIL" in card.line()
    assert "over the cost limit" in card.report()


def _gateway(**turns: TurnCalls) -> ReplayGateway:
    return ReplayGateway(Cassette(scenario="s", path="main", variant="base",
                                  source="hand-written", turns=turns))  # fmt: skip


REQUEST = ExtractRequest(message="x", asked=None, known={}, history=[], today="2027-01-13",
                         country="ES", language="es")  # fmt: skip


async def test_a_replayed_call_without_token_counts_costs_nothing(settings):
    recorded = [{"call": "extract", "model": "claude-haiku-5-5", "attempt": 1, "ms": 900,
                 "result": "ok", "input_tokens": 2_000, "output_tokens": 300}]  # fmt: skip
    gateway = _gateway(t1=TurnCalls(extract=[Call(value={}), Call(value={}, attempts=recorded)]))
    gateway.begin_turn("t1")
    hand_written = await gateway.extract(REQUEST, 1.0)
    with_tokens = await gateway.extract(REQUEST, 1.0)
    gateway.end_turn()
    assert cost_usd(hand_written.attempts, settings) == 0.0
    assert cost_usd(with_tokens.attempts, settings) == pytest.approx(0.00035)


async def test_replay_fills_a_partial_extraction_and_replays_failures():
    gateway = _gateway(t1=TurnCalls(extract=[Call(value={"age_18_plus": True})],
                                    reply=[Call(failure="timeout")]))  # fmt: skip
    gateway.begin_turn("t1")
    got = await gateway.extract(REQUEST, 1.0)
    assert got.value == empty_extraction().model_copy(update={"age_18_plus": True})
    failed = await gateway.reply(None, 1.0)  # type: ignore[arg-type]
    assert (failed.value, failed.failure) == (None, "timeout")
    gateway.end_turn()


async def test_replay_keeps_the_alert_on_a_failure_a_retry_cant_fix():
    gateway = _gateway(t1=TurnCalls(extract=[Call(failure="client_error", alert=True)],
                                    reply=[Call(failure="timeout")]))  # fmt: skip
    gateway.begin_turn("t1")
    got = await gateway.extract(REQUEST, 1.0)
    assert (got.failure, got.alert) == ("client_error", True)
    assert not (await gateway.reply(None, 1.0)).alert  # type: ignore[arg-type]
    gateway.end_turn()


async def test_replay_is_strict_about_missing_and_unused_calls():
    gateway = _gateway(t1=TurnCalls(extract=[Call(value={}), Call(value={})]))
    gateway.begin_turn("t1")
    await gateway.extract(REQUEST, 1.0)
    with pytest.raises(CassetteError, match="didn't make"):
        gateway.end_turn()
    gateway.begin_turn("t2")
    with pytest.raises(CassetteError, match="no more extract"):
        await gateway.extract(REQUEST, 1.0)


def test_a_call_needs_a_value_or_a_failure():
    with pytest.raises(ValueError, match="value or a failure"):
        Call()


async def test_a_recorded_extraction_with_a_typo_is_refused():
    gateway = _gateway(t1=TurnCalls(extract=[Call(value={"age_18_plsu": True})]))
    gateway.begin_turn("t1")
    with pytest.raises(CassetteError, match="bad recorded extraction"):
        await gateway.extract(REQUEST, 1.0)


def test_a_sample_is_the_transcript_as_a_table(tmp_path, settings):
    result = _result(tmp_path, settings, expect_end="{}", turn_expect="{}")
    result.transcript = [
        TranscriptLine(T0, "in", "Hola", None, None),
        TranscriptLine(T0, "out", "¿Cómo te llamas? | nombre", "recorded", None),
        TranscriptLine(T0, "out", "Seguimos", "simulated_template", "resume_application"),
    ]
    path = export(result, tmp_path / "samples")
    assert path.name == "check-me-base.md"
    text = path.read_text(encoding="utf-8")
    assert "**Outcome:** not_now, under_age, ready by 2027-03-02" in text
    assert "| Agent (template resume_application) | Seguimos |" in text
    assert "nombre" in text
    assert "\\|" in text  # a pipe in a message can't break the table
