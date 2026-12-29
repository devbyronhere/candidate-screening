"""The scenario loader: strict keys, preludes, branches and variants (evals/scenarios/README.md)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from textwrap import dedent

import pytest

from screening.evals.format import (
    ScenarioError,
    all_runs,
    deep_merge,
    load_scenario,
    parse_offset,
    resolve_runs,
)

HEADER = """\
id: {id}
title: A test scenario
plan_row: "0"
proves: [1]
what_it_proves: Only for the loader tests.
decisions: [docs/design.md]
phone: "+34 600 000 099"
"""


def write(directory: Path, name: str, body: str) -> Path:
    path = directory / f"{name}.yaml"
    path.write_text(HEADER.format(id=name) + dedent(body), encoding="utf-8")
    return path


@pytest.fixture
def base(tmp_path: Path) -> Path:
    write(tmp_path, "base", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns:
          - {id: t1, say: "Hola", expect: {asks: full_name}}
          - {id: t2, say: "Ana López Ruiz", expect: {asks: age_18_plus}}
          - {id: t3, say: "Sí", expect: {asks: right_to_work, language: es}}
        expect:
          fields: {full_name: "Ana López Ruiz", location: {postcode: "28010"}}
        variants:
          - {id: en, language: en, say: {t2: "Ana Lopez Ruiz", t3: "Yes"}}
        """)  # fmt: skip
    return tmp_path


def test_every_real_scenario_file_loads_and_resolves():
    runs = all_runs()
    assert len({r.scenario.id for r in runs}) == 33
    assert all(r.id.count("/") == 2 for r in runs)


def test_an_unknown_key_fails_the_load(tmp_path: Path):
    path = write(tmp_path, "typo", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns:
          - {id: t1, say: "Hola", expect: {aks: full_name}}
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="aks"):
        load_scenario(path)


def test_a_typo_in_an_end_check_fails_too(tmp_path: Path):
    path = write(tmp_path, "typo", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns: [{id: t1, say: "Hola"}]
        expect: {outcome: {staus: qualified}}
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="staus"):
        load_scenario(path)


def test_a_turn_needs_exactly_one_action(tmp_path: Path):
    path = write(tmp_path, "two", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns: [{id: t1, say: "Hola", button: 1}]
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="exactly one"):
        load_scenario(path)


def test_the_id_must_match_the_file_name(tmp_path: Path):
    path = tmp_path / "other.yaml"
    path.write_text(HEADER.format(id="not-other") + "turns: []\n", encoding="utf-8")
    with pytest.raises(ScenarioError, match="file name"):
        load_scenario(path)


def test_a_variant_naming_a_missing_turn_fails(tmp_path: Path):
    path = write(tmp_path, "bad-variant", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns: [{id: t1, say: "Hola"}]
        variants: [{id: en, say: {t9: "Hi"}}]
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="t9"):
        load_scenario(path)


def test_variants_reword_only_and_switch_language_from_the_first_change(base: Path):
    runs = resolve_runs(load_scenario(base / "base.yaml"), base)
    assert [r.variant for r in runs] == ["base", "en"]
    plain, english = runs
    assert [t.turn.say for t in english.turns] == ["Hola", "Ana Lopez Ruiz", "Yes"]
    assert english.turns[2].expect["language"] == "en"
    assert plain.turns[2].expect["language"] == "es"
    # Expected fields never change, except language, which follows the latest message.
    assert english.expect["fields"]["full_name"] == "Ana López Ruiz"


def test_a_prelude_replays_another_files_turns_up_to_stop_before(base: Path):
    write(base, "later", """\
        prelude: {scenario: base, stop_before: t3}
        turns: [{id: c1, say: "Otra cosa", expect: {asks: right_to_work}}]
        """)  # fmt: skip
    (run,) = resolve_runs(load_scenario(base / "later.yaml"), base)
    assert [t.key for t in run.turns] == ["base:t1", "base:t2", "c1"]
    assert [t.own for t in run.turns] == [False, False, True]
    assert run.turns[0].expect == {}  # the prelude's own checks don't run
    assert run.clock_start is not None  # taken from the prelude
    assert run.blockers == []


def test_a_prelude_with_an_unknown_stop_fails(base: Path):
    write(base, "later", """\
        prelude: {scenario: base, stop_before: t9}
        turns: [{id: c1, say: "x"}]
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="t9"):
        resolve_runs(load_scenario(base / "later.yaml"), base)


def test_branches_share_turns_replace_from_stop_after_and_merge_expect(tmp_path: Path):
    write(tmp_path, "forks", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        settings: {bicycles_allowed: false}
        turns:
          - {id: t1, say: "Hola"}
          - {id: t2, say: "Ana López Ruiz"}
          - {id: t3, say: "Sí"}
        expect:
          outcome: {status: in_progress}
          fields: {full_name: "Ana López Ruiz"}
        main_path: false
        branches:
          - id: extends
            settings: {insurance_reask_enabled: false}
            turns: [{id: b1, say: "Más"}]
            expect: {fields: {age_18_plus: true}}
          - id: replaces
            replace_from: t2
            stop_after: b1
            expect_mode: replace
            turns: [{id: b1, say: "Otra"}, {id: b2, say: "Nunca"}]
            expect: {flags: []}
        variants:
          - {id: en, say: {replaces.b1: "Other"}}
        """)  # fmt: skip
    runs = resolve_runs(load_scenario(tmp_path / "forks.yaml"), tmp_path)
    assert [r.id for r in runs] == ["forks/extends/base", "forks/replaces/base",
                                    "forks/replaces/en"]  # fmt: skip
    extends, replaces, english = runs
    assert [t.key for t in extends.turns] == ["t1", "t2", "t3", "b1"]
    assert extends.settings == {"bicycles_allowed": False, "insurance_reask_enabled": False}
    assert extends.expect == {
        "outcome": {"status": "in_progress"},
        "fields": {"full_name": "Ana López Ruiz", "age_18_plus": True},
    }
    assert [t.key for t in replaces.turns] == ["t1", "b1"]
    assert replaces.expect == {"flags": []}
    assert english.turns[1].turn.say == "Other"


def test_runs_that_cant_be_driven_say_why(tmp_path: Path):
    write(tmp_path, "blocked", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        settings: {no_such_setting: 1}
        fixtures: {stores_closed: ["Sazón Centro"]}
        turns: [{id: t1, event: {type: upload_completed}}]
        """)  # fmt: skip
    (run,) = resolve_runs(load_scenario(tmp_path / "blocked.yaml"), tmp_path)
    text = " ".join(run.blockers)
    assert "stores_closed" in text
    assert "event" in text
    assert "no_such_setting" in text


def test_a_fault_on_a_turn_that_does_not_exist_is_refused(tmp_path: Path):
    write(tmp_path, "faulty", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        fixtures: {llm_faults: [{turn: t9, model: primary, fault: timeout}]}
        turns: [{id: t1, say: "Hola"}]
        """)  # fmt: skip
    with pytest.raises(ScenarioError, match="t9"):
        load_scenario(tmp_path / "faulty.yaml")


def test_a_variant_changes_the_expected_language_from_its_first_new_wording(tmp_path: Path):
    write(tmp_path, "switch", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns: [{id: t1, say: "Hola"}, {id: t2, say: "Ana"}, {id: t3, say: "Sí"}]
        variants: [{id: en, language: en, say: {t2: "I'm Ana"}}]
        """)  # fmt: skip
    base_run, english = resolve_runs(load_scenario(tmp_path / "switch.yaml"), tmp_path)
    assert base_run.languages() == ["es", "es", "es"]
    assert english.languages() == ["es", "en", "en"]


def test_a_button_turn_reworded_by_a_variant_becomes_typed_text(tmp_path: Path):
    write(tmp_path, "tap", """\
        clock_start: "2027-01-13T10:00:00+01:00"
        turns: [{id: t1, say: "Hola"}, {id: t2, button: 1}]
        variants: [{id: en, say: {t2: "All of them"}}]
        """)  # fmt: skip
    _, english = resolve_runs(load_scenario(tmp_path / "tap.yaml"), tmp_path)
    assert (english.turns[1].turn.button, english.turns[1].turn.say) == (None, "All of them")


def test_offsets_and_merge():
    assert parse_offset("+30s") == timedelta(seconds=30)
    assert parse_offset("+7d") == timedelta(days=7)
    with pytest.raises(ValueError, match="offset"):
        parse_offset("30 minutes")
    assert deep_merge({"a": {"x": 1, "y": 2}, "b": [1]}, {"a": {"y": 3}, "b": [2]}) == {
        "a": {"x": 1, "y": 3},
        "b": [2],
    }
