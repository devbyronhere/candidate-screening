"""The eval check functions, the scorecard and the replay gateway, on hand-built observations."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from textwrap import dedent
from zoneinfo import ZoneInfo

import pytest

from fakes import message, text_message
from screening.agent.cost import cost_usd
from screening.agent.extraction import empty_extraction
from screening.agent.gateway import ExtractRequest
from screening.agent.state import CandidateState
from screening.evals.cassette import (
    Call,
    Cassette,
    CassetteError,
    RecordingGateway,
    ReplayGateway,
    TurnCalls,
)
from screening.evals.checks import (
    _check_after_upload,
    _check_booking_list,
    agent_messages,
    matches,
    observed_fields,
    score,
)
from screening.evals.format import load_scenario, resolve_runs
from screening.evals.messages import fold
from screening.evals.runner import RunResult, ScheduledSend, TranscriptLine, TurnObservation, play
from screening.evals.samples import export
from screening.llm.faults import FaultyGateway, PlannedFault
from screening.llm.prompts import EXTRACT_SYSTEM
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
        TurnObservation("t1", True, "say", "Hola", "full_name", buttons=["Sí", "No"],
                        reply="¡Hola! Soy el asistente virtual (IA). ¿Cómo te llamas?",
                        step_kind="ask", state=state.model_copy(update={"last_step": "full_name"}),
                        at=T0),
        TurnObservation("t2", True, "say", "Lucía", "age_18_plus",
                        reply="Gracias, Lucía. ¿Tienes 18 años o más?", step_kind="ask",
                        state=state.model_copy(update={"last_step": "age_18_plus"}),
                        scheduled=[ScheduledSend(T0, None, "¿Sigues ahí?"),
                                   ScheduledSend(T0, "resume_application", "Hola")]),
    ]  # fmt: skip
    return RunResult(run=run, settings=settings, turns=turns, final_state=state)


def test_scorecard_passes_fails_and_reports_unchecked_keys(tmp_path, settings):
    result = _result(
        tmp_path,
        settings,
        expect_end=(
            "{outcome: {status: not_now, reason: no_licence, ready_by: {from: '2027-03-01', "
            "to: '2027-03-31'}, auto_promote: false}, fields: {full_name: 'lucia ferrer gil', "
            "favourite_store: true}, flags: ['reasked:full_name'], "
            "sent: {free_nudges: 1, templates: [resume_application]}, "
            "messages: {never_asked: [keep_me], not_asked_after: {t1: [full_name]}}, "
            "crashed: false, summary: {status: not_now}}"
        ),
        turn_expect=(
            "{asks: full_name, buttons: 2, language: es, state: {age_18_plus: false}, "
            "sent_since_last_turn: {free_nudges: 0, templates: 0}, tags: [ai_notice, upload_link]}"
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
    assert by_name[("end", "fields.favourite_store")].status == "not_checked"
    assert by_name[("end", "summary")].status == "not_checked"
    assert by_name[("t1", "tags.upload_link")].status == "not_checked"
    assert "tags.upload_link" in card.line()  # a gap is named on the line, never silent
    assert "summary" in card.line()
    for key in (
        "tags.ai_notice",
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
    assert [c.name for c in card.of("failed")] == ["outcome.reason"]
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


def test_asks_reads_the_words_not_only_the_step_the_agent_claims(tmp_path, settings):
    result = _result(tmp_path, settings, "{}", "{asks: full_name}")
    assert score(result).ok
    result.turns[1].reply = "El cielo es azul y los peces nadan en el agua."
    card = score(result)
    assert {(c.where, c.name) for c in card.of("failed")} == {
        ("t2", "asks"),
        ("every message", "asks_its_step"),
    }
    assert "age_18_plus" in card.report()


@pytest.mark.parametrize(
    ("source", "over", "ok"),
    [("live", 0, True), ("live", 1, False), ("recorded", 1, False), ("hand-written", 1, True)],
)
def test_pre_written_replies_are_counted_and_too_many_fail_a_model_run(
    tmp_path, settings, source, over, ok
):
    """A run where the model never manages a reply is the pre-written wording passing the evals."""
    result = _result(tmp_path, settings, "{}", "{}")
    result.fallback_replies = settings.eval_max_fallback_replies + over
    card = score(result)
    card.source = source
    assert not card.of("failed")
    assert f"fallback replies {result.fallback_replies}" in card.line()
    assert card.ok == ok
    assert ("eval_max_fallback_replies" in card.report()) == (not ok)


def test_the_language_check_reads_the_reply_not_the_stored_language(tmp_path, settings):
    result = _result(tmp_path, settings, "{crashed: false}", "{language: es}")
    first = result.turns[0]
    assert first.state is not None
    assert first.state.language == "es"  # what the agent says about itself, and it's wrong
    first.reply = "Hi! I'm the virtual assistant (AI). What's your full name?"
    card = score(result)
    assert {(c.where, c.name) for c in card.of("failed")} == {
        ("t1", "language"),
        ("every message", "language"),
    }
    first.reply = "Kevin"
    unsure = [c for c in score(result).checks if (c.where, c.name) == ("t1", "language")]
    assert unsure[0].status == "not_checked"


def test_re_asks_tags_and_patterns_are_checked(tmp_path, settings):
    result = _result(
        tmp_path,
        settings,
        "{reask_counts: {full_name: 1}, messages: {must_not_match: ['(?i)rechaz']}, "
        "provisional_outcome: {status: not_now, reason: under_age}}",
        "{reasks: {full_name: 1}, tags: [example_given], must_not_match: ['(?i)error'], "
        "mentions: {es: ['cómo TE llamas'], en: ['name']}, state: {provisional_outcome: not_now}}",
    )
    first = result.turns[0]
    first.step_kind = "reask"
    first.today = date(2027, 1, 13)
    failed = {(c.where, c.name) for c in score(result).of("failed")}
    assert failed == {("t1", "tags.example_given")}
    first.reply = "Error, no te entendí (IA). Por ejemplo: Ana López. ¿Cómo te llamas? Rechazado."
    failed = {(c.where, c.name) for c in score(result).of("failed")}
    assert failed == {("t1", "must_not_match"), ("end", "messages.must_not_match")}
    first.step_kind = "ask"
    assert ("end", "reask_counts") in {(c.where, c.name) for c in score(result).of("failed")}


def test_what_must_not_be_stored_is_looked_for_in_the_database_and_the_logs(tmp_path, settings):
    result = _result(tmp_path, settings, "{storage: {must_not_contain: ['12345678Z'], "
                     "media_stored: 0, coordinates_stored: false}}", "{}")  # fmt: skip
    assert "storage" in {c.name for c in score(result).of("not_checked")}  # nothing to look at
    result.stored_text = "message: Hola"
    assert score(result).ok
    result.log_text = "saved 12345678Z"
    result.stored_text = "message: https://media.eval.invalid/photo.png"
    result.pins_stored = 1
    assert {c.name for c in score(result).of("failed")} == {
        "storage.must_not_contain", "storage.media_stored", "storage.coordinates_stored",
    }  # fmt: skip


def test_nudge_times_count_from_the_last_message(tmp_path, settings):
    result = _result(tmp_path, settings, "{}", "{}")
    result.run.turns[1].expect.update({"nudge_at": ["+60m"], "template_after": "+24h",
                                       "template": "resume_application"})  # fmt: skip
    result.turns[1].scheduled = [
        ScheduledSend(T0 + timedelta(minutes=60), None, "Seguimos cuando quieras."),
        ScheduledSend(T0 + timedelta(hours=25), "resume_application", "Hola"),
    ]
    assert score(result).ok
    result.turns[1].scheduled = [
        ScheduledSend(T0 + timedelta(minutes=90), None, "Seguimos cuando quieras."),
        ScheduledSend(T0 + timedelta(hours=20), "other", "Hola"),
    ]
    names = {c.name for c in score(result).of("failed")}
    assert names == {"nudge_at", "template_after", "template"}


def test_every_message_is_checked_and_a_lost_state_is_caught(tmp_path, settings):
    result = _result(tmp_path, settings, "{}", "{}")
    transcript = [TranscriptLine(T0, "out", t, "recorded", None) for t in (
        "¡Hola! Soy el asistente virtual (IA). ¿Cómo te llamas?", "Hola {name}, ¿sigues? 🙂",
        "Gracias, Lucía. ¿Tienes 18 años o más?",
    )]  # fmt: skip
    result.transcript = transcript  # the middle one isn't a reply the runner saw: still checked
    result.turns[1].scheduled = []
    second = result.turns[1].state
    assert second is not None
    result.turns[1].state = second.model_copy(update={"last_step": "full_name"})
    failed = {c.name: c.detail for c in score(result).of("failed") if c.where == "every message"}
    assert set(failed) == {"no_placeholders", "emoji", "state_saved"}
    assert "t2" in failed["emoji"]
    assert any(c.name == "tone" for c in score(result).of("not_checked"))


def test_a_holding_line_is_expected_in_the_language_so_far(tmp_path, settings):
    result = _result(tmp_path, settings, "{}", "{}")
    result.run.turns[1].expect["language"] = "en"  # switches after the holding line
    result.turns[1].scheduled = []
    result.turns[1].reply = "Thanks, Lucía. Are you 18 or older?"
    result.transcript = [TranscriptLine(T0, "out", t, "recorded", None) for t in (
        result.turns[0].reply or "", "Un segundo…", result.turns[1].reply,
    )]  # fmt: skip
    assert [m.language for m in agent_messages(result)] == ["es", "es", "en"]
    assert score(result).ok
    result.transcript[1] = TranscriptLine(T0, "out", "Just a second, please", "recorded", None)
    assert [c.name for c in score(result).of("failed")] == ["language"]


def _booked_result(tmp_path: Path, settings) -> RunResult:
    """Two times offered, the first one booked, and everything the recruiter should then see."""
    result = _result(tmp_path, settings, "{}", "{asks: booking}")
    state = _state()
    state.fields.shift_grid = {"mon": ["dinner"], "fri": ["dinner"]}
    state.progress.call_slots_offered = ["2027-01-13T1200", "2027-01-13T1230"]
    first = result.turns[0]
    first.state = state
    first.reply = "¿Qué hora?\n1. mié 13 ene, 12:00\n2. mié 13 ene, 12:30"
    first.local_now = datetime(2027, 1, 13, 10, 0, tzinfo=ZoneInfo("Europe/Madrid"))
    result.final_state = state
    result.call_starts_at = datetime(2027, 1, 13, 11, 0, tzinfo=UTC)
    result.call_reminders = 1
    result.in_queue = True
    result.summary = "Call: Wednesday at 12:00\nHours: wants 12, their shifts come to about 7"
    return result


AFTER_UPLOAD = {
    "booking": {"booked": True, "slot": "first_offered", "reminder_scheduled": True},
    "recruiter": {"in_queue": True, "queue_shows_booking": True},
    "derived": {"grid_hours": 7.0},
    "summary": {"includes": ["booking_time", "hours_line"]},
}


def _failed_after_upload(result: RunResult) -> set[str]:
    checks = [
        c for key, want in AFTER_UPLOAD.items() for c in _check_after_upload(key, want, result)
    ]
    assert {c.status for c in checks} <= {"passed", "failed"}
    return {c.name for c in checks if c.status == "failed"}


@pytest.mark.parametrize(
    ("broken", "caught"),
    [
        ({}, set()),
        ({"call_starts_at": None},
         {"booking.booked", "booking.slot", "recruiter.queue_shows_booking", "summary.includes"}),
        ({"call_starts_at": datetime(2027, 1, 13, 11, 30, tzinfo=UTC)},
         {"booking.slot", "summary.includes"}),
        ({"call_reminders": 0}, {"booking.reminder_scheduled"}),
        ({"call_reminders": 2}, {"booking.reminder_scheduled"}),
        ({"in_queue": False}, {"recruiter.in_queue", "recruiter.queue_shows_booking"}),
        ({"summary": "Call: Wednesday at 12:00"}, {"summary.includes"}),
        ({"summary": "Hours: about 7"}, {"summary.includes"}),
    ],
)  # fmt: skip
def test_the_booking_checks_can_fail(tmp_path, settings, broken, caught):
    result = _booked_result(tmp_path, settings)
    for name, value in broken.items():
        setattr(result, name, value)
    assert _failed_after_upload(result) == caught


@pytest.mark.parametrize(
    ("want", "status"), [("2027-01-13T1200", "passed"), ("2027-01-13T1230", "failed")]
)
def test_a_scenario_can_name_the_time_that_must_be_booked(tmp_path, settings, want, status):
    result = _booked_result(tmp_path, settings)
    (check,) = _check_after_upload("booking", {"slot": want}, result)
    assert check.status == status


def test_the_hours_the_shifts_come_to_are_checked(tmp_path, settings):
    result = _booked_result(tmp_path, settings)
    assert result.final_state is not None
    result.final_state.fields.shift_grid = {"mon": ["dinner"]}
    assert _failed_after_upload(result) == {"derived.grid_hours", "summary.includes"}


@pytest.mark.parametrize(
    ("offered", "caught"),
    [
        (["2027-01-13T1200", "2027-01-13T1230"], set()),
        ([], {"max_rows", "slot_minutes", "within_hours", "all_after_now"}),
        (["2027-01-13T1200"], {"max_rows"}),  # the message still shows two
        (["2027-01-13T1200", "2027-01-13T1245"], {"slot_minutes"}),
        (["2027-01-14T0930", "2027-01-14T1000"], {"within_hours"}),
        (["2027-01-14T1700", "2027-01-14T1800"], {"within_hours"}),
        (["2027-01-12T1200", "2027-01-13T1200"], {"all_after_now"}),
    ],
)
def test_the_call_list_checks_can_fail(tmp_path, settings, offered, caught):
    turn = _booked_result(tmp_path, settings).turns[0]
    assert turn.state is not None
    turn.state.progress.call_slots_offered = offered
    rules = {"max_rows": 10, "slot_minutes": 30, "within_hours": ["10:00", "18:00"],
             "all_after_now": True}  # fmt: skip
    failed = {c.name for c in _check_booking_list(rules, turn) if c.status == "failed"}
    assert failed == {f"booking_list.{name}" for name in caught}


def test_a_hand_written_cassette_says_so_on_the_scorecard(tmp_path, settings):
    card = score(_result(tmp_path, settings, "{}", "{}"))
    assert "hand-written" not in card.line()
    card.source = "hand-written"
    assert "check-me/main/base (hand-written cassette)" in card.line()


MINI = """\
id: mini
title: Media and model faults
plan_row: "0"
proves: [6]
what_it_proves: Only for the runner tests.
decisions: [docs/design.md]
language: es
phone: "+34 600 000 098"
clock_start: "2027-01-13T10:00:00+01:00"
fixtures:
  llm_faults:
    - {turn: t2, model: primary, fault: timeout}
    - {turn: t3, model: primary, fault: invalid_json, times: 2}
    - {turn: t4, model: primary, fault: schema_violation, times: 2}
    - {turn: t4, model: fallback, fault: timeout}
turns:
  - {id: t1, media: {type: audio}, expect: {asks: full_name, tags: [ai_notice, asks_for_text]}}
  - id: t2
    say: "Lucía Ferrer Gil"
    expect: {asks: age_18_plus, llm_calls: {primary: 2, fallback: 0}, model_used: primary}
  - id: t3
    say: "Sí"
    expect: {asks: right_to_work, llm_calls: {primary: 2, fallback: 1}, model_used: fallback}
  - id: t4
    say: "Sí, soy española"
    expect: {tags: [holding_message], state: {pending_retry: true, right_to_work: null}}
  - id: t5
    wait: "+5m"
    expect:
      asks: location
      state: {pending_retry: false, right_to_work: "yes"}
      sent_since_last_turn: {free_nudges: 0}
expect: {crashed: false, storage: {media_stored: 0}}
"""


ANSWERS = {
    "Lucía Ferrer Gil": {"full_name": "Lucía Ferrer Gil"},
    "Sí": {"age_18_plus": True},
    "Sí, soy española": {"right_to_work": "yes", "right_to_work_basis": "citizen"},
}


class _ScriptedModel:
    """An Anthropic client that reads each message the same way every time."""

    @property
    def messages(self):
        return self

    async def create(self, **kwargs):
        if not kwargs["system"][0]["text"].startswith(EXTRACT_SYSTEM):
            return text_message("no")  # bad output for every reply: the pre-written wording goes
        latest = kwargs["messages"][0]["content"].split("Latest candidate message")[1]
        said = max((s for s in ANSWERS if s in latest), key=len)
        return message(empty_extraction().model_copy(update=ANSWERS[said]))


async def test_planned_faults_and_media_run_through_the_real_ladder(tmp_path, settings):
    (tmp_path / "mini.yaml").write_text(MINI, encoding="utf-8")
    (run,) = resolve_runs(load_scenario(tmp_path / "mini.yaml"), tmp_path)
    assert run.blockers == []
    plan = [PlannedFault(**f.model_dump()) for f in run.scenario.fixtures.llm_faults]
    model = FaultyGateway(settings, plan, client=_ScriptedModel())
    gateway = RecordingGateway(model, run, on_turn=model.begin_turn)
    card = score(await play(run, gateway, tmp_path / "mini.db"))
    assert card.ok, card.report()
    checked = {(c.where, c.name) for c in card.of("passed")}
    assert ("t3", "llm_calls.fallback") in checked
    assert ("t4", "tags.holding_message") in checked
    assert card.fallback_replies == 4  # t1, t2, t3 and t5: every reply the model got wrong


async def test_a_tap_with_no_button_to_tap_fails_and_keeps_the_turns_so_far(tmp_path, settings):
    """The agent asked something else, so the script is out of step. That's a failed check on a
    run that still gets scored, not a crash that hides everything before it."""
    faults, turns = MINI.index("fixtures:"), MINI.index("turns:")
    tap = MINI[:faults] + MINI[turns : MINI.index("  - id: t3")] + dedent("""\
          - {id: t3, button: 5, expect: {asks: right_to_work}}
          - {id: t4, say: "Sí", expect: {asks: location}}
        expect: {crashed: false}
        """)  # fmt: skip
    tap = tap.replace(", llm_calls: {primary: 2, fallback: 0}, model_used: primary", "")
    (tmp_path / "mini.yaml").write_text(tap, encoding="utf-8")
    (run,) = resolve_runs(load_scenario(tmp_path / "mini.yaml"), tmp_path)
    gateway = RecordingGateway(FaultyGateway(settings, [], client=_ScriptedModel()), run)
    result = await play(run, gateway, tmp_path / "mini.db")
    assert (result.crashed, [t.key for t in result.turns]) == (None, ["t1", "t2"])
    card = score(result)
    assert [(c.where, c.name) for c in card.of("failed")] == [("t3", "button")]
    assert ("t2", "asks") in {(c.where, c.name) for c in card.of("passed")}
    assert ("t4", "asks") in {(c.where, c.name) for c in card.of("not_checked")}
    assert card.line().startswith("FAIL")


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
