"""Scenario files: load them strictly, then resolve each into runs (evals/scenarios/README.md).

    file ──► Scenario (unknown keys fail, so a typo is caught) ──► resolve_runs()
                                                                    one Run per path x variant
    path    = main (the shared turns) or a branch (shared turns, then its own)
    variant = base, or other wordings: ``say`` overrides per turn id, never other expectations
    prelude = another file's base turns first, up to ``stop_before``; their checks don't run

A run that uses something the runner can't drive yet (a turn kind, a fixture, a setting that
doesn't exist) carries ``blockers``, so it is skipped with the reason instead of passing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from screening.settings import REPO_ROOT, Settings
from screening.vocab import Language

SCENARIOS_DIR = REPO_ROOT / "evals" / "scenarios"
MAIN = "main"
BASE = "base"

# Turn kinds in the format, and the ones the runner drives today.
ACTIONS = ("say", "button", "select", "location", "media", "event", "wait")
DRIVEN_ACTIONS = frozenset(ACTIONS) - {"select"}  # we send no tappable lists
UPLOAD_COMPLETED = "upload_completed"  # the one event type driven today

_OFFSET = re.compile(r"^\+(\d+(?:\.\d+)?)([smhd])$")
_UNITS = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}


class ScenarioError(Exception):
    """A scenario file that doesn't follow the format."""


def parse_offset(text: str) -> timedelta:
    """'+30s', '+2m', '+3h', '+7d' as a timedelta."""
    match = _OFFSET.match(text.strip())
    if match is None:
        raise ValueError(f"not a clock offset like '+30s', '+3h' or '+7d': {text!r}")
    return timedelta(**{_UNITS[match.group(2)]: float(match.group(1))})


def parse_wait(text: str) -> timedelta | datetime:
    """A ``wait`` value: an offset, or 'until <ISO time with offset>'."""
    if text.startswith("until "):
        moment = datetime.fromisoformat(text.removeprefix("until ").strip())
        if moment.tzinfo is None:
            raise ValueError(f"'until' needs a time with an offset: {text!r}")
        return moment
    return parse_offset(text)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Checks, as the format names them -----------------------------------------------------------
# Every key the README lists is accepted. A few keys used in the scenario files but not in the
# README are accepted too, marked "off-format" below, so the runner reports them as not checked
# instead of refusing the file. Anything else is a typo and fails the load.


class TurnExpect(_Strict):
    asks: str | list[str] | None = None
    state: dict[str, Any] | None = None
    reasks: dict[str, int] | None = None
    language: Language | None = None
    tags: list[str] | None = None
    mentions: list[str] | dict[str, list[str]] | None = None
    names_country: str | None = None
    store_list: list[str] | None = None
    store_list_km: Any = None
    buttons: int | None = None
    booking_list: Any = None
    sent_as: str | None = None
    template: str | None = None
    sent_since_last_turn: dict[str, int] | None = None
    nudge_at: list[str] | None = None
    template_after: str | None = None
    llm_calls: dict[str, int] | None = None
    model_used: str | None = None
    must_not_match: list[str] | None = None
    judge: str | None = None
    # Off-format: used in the files, not in the README's per-turn table.
    window_reopened: bool | None = None
    upload_page_slots: Any = None
    transcript: Any = None
    model_calls: Any = None
    talent_pool: Any = None


class OutcomeExpect(_Strict):
    status: str | None = None
    reason: str | None = None
    ready_by: str | date | dict[str, str | date] | None = None
    auto_promote: bool | None = None
    draft: bool | None = None
    confirmed_by_recruiter: bool | None = None
    candidate_told: bool | None = None


class SentExpect(_Strict):
    free_nudges: int | None = None
    templates: list[str] | None = None


class MessagesExpect(_Strict):
    never_asked: list[str] | None = None
    never_asked_again: list[str] | None = None
    not_asked_after: dict[str, list[str]] | None = None
    must_not_match: list[str] | None = None
    judge: str | None = None
    # Off-format: used in foreign-number-lives-in-madrid.yaml.
    from_turn_t4: Any = None
    never_asks_for: Any = None


class EndExpect(_Strict):
    outcome: OutcomeExpect | None = None
    fields: dict[str, Any] | None = None
    flags: list[str] | None = None
    unanswered_questions: Any = None
    reask_counts: dict[str, int] | None = None
    redirect_counts: Any = None
    field_changes: dict[str, int] | None = None
    uploads_required: Any = None
    upload_page_slots: Any = None
    next: Any = None
    sent: SentExpect | None = None
    scheduled: Any = None
    storage: Any = None
    recruiter: Any = None
    summary: Any = None
    messages: MessagesExpect | None = None
    fields_match_scenario: Any = None
    crashed: bool | None = None
    # Off-format: used in the files, not in the README's end-of-chat table.
    history: Any = None
    derived: Any = None
    booking: Any = None
    provisional_outcome: OutcomeExpect | None = None  # before it's told; not stored yet
    transcript: Any = None
    logs: Any = None
    scheduled_not_affected_by_keep_me: Any = None
    talent_pool: Any = None
    model_calls: Any = None
    upload_page_language: Any = None
    turn_count: Any = None


# --- The file -----------------------------------------------------------------------------------


class Turn(_Strict):
    id: str
    say: str | None = None
    button: int | None = Field(default=None, ge=1)
    select: Any = None
    location: dict[str, Any] | None = None
    media: dict[str, Any] | None = None
    event: dict[str, Any] | None = None
    wait: str | None = None
    after: str | None = None
    expect: TurnExpect = Field(default_factory=TurnExpect)

    @model_validator(mode="after")
    def _one_action(self) -> Turn:
        given = [name for name in ACTIONS if getattr(self, name) is not None]
        if len(given) != 1:
            raise ValueError(f"turn {self.id!r} needs exactly one of {ACTIONS}, got {given}")
        if self.after is not None:
            if self.wait is not None:
                raise ValueError(f"turn {self.id!r}: a wait turn takes no 'after'")
            parse_offset(self.after)
        if self.wait is not None:
            parse_wait(self.wait)
        if self.location is not None and not {"lat", "lon"} <= set(self.location):
            raise ValueError(f"turn {self.id!r}: a location needs lat and lon")
        return self

    @property
    def action(self) -> str:
        return next(name for name in ACTIONS if getattr(self, name) is not None)


class Prelude(_Strict):
    scenario: str
    stop_before: str | None = None


class Variant(_Strict):
    id: str
    say: dict[str, str] = Field(default_factory=dict)
    language: Language | None = None
    note: str | None = None


class Branch(_Strict):
    id: str
    note: str | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    replace_from: str | None = None
    expect_mode: Literal["merge", "replace"] = "merge"
    stop_after: str | None = None
    turns: list[Turn] = Field(default_factory=list)
    expect: EndExpect = Field(default_factory=EndExpect)


class Unresolved(_Strict):
    check: str
    note: str


class LlmFault(_Strict):
    """The model fails on this turn, ``times`` calls in a row, starting with the extract call."""

    turn: str
    model: Literal["primary", "fallback"]
    fault: Literal["timeout", "invalid_json", "schema_violation"]
    times: int = Field(default=1, ge=1)


class Fixtures(_Strict):
    stores_closed: Any = None
    vehicle_supplied: Any = None
    llm_faults: list[LlmFault] = Field(default_factory=list)


class Scenario(_Strict):
    id: str
    title: str
    plan_row: str | int
    proves: list[int]
    what_it_proves: str
    decisions: list[str]
    language: Language | None = None
    dialect: str | None = None
    phone: str | None = None
    clock_start: datetime | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    fixtures: Fixtures = Field(default_factory=Fixtures)
    prelude: Prelude | None = None
    turns: list[Turn] = Field(default_factory=list)
    main_path: bool = True
    branches: list[Branch] = Field(default_factory=list)
    expect: EndExpect = Field(default_factory=EndExpect)
    variants: list[Variant] = Field(default_factory=list)
    unresolved: list[Unresolved] = Field(default_factory=list)
    # The recruiter-tool file seeds other scenarios and drives the portal; not driven yet.
    seed: list[dict[str, Any]] | None = None
    recruiter_actions: list[dict[str, Any]] | None = None

    @field_validator("clock_start")
    @classmethod
    def _aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("clock_start needs a UTC offset")
        return value

    @model_validator(mode="after")
    def _ids_line_up(self) -> Scenario:
        shared = _unique([t.id for t in self.turns], "turn")
        branch_ids = _unique([b.id for b in self.branches], "branch")
        for branch in self.branches:
            own = _unique([t.id for t in branch.turns], f"turn in branch {branch.id!r}")
            if branch.replace_from is not None and branch.replace_from not in shared:
                raise ValueError(f"branch {branch.id!r}: replace_from {branch.replace_from!r} "
                                 "is not a shared turn")  # fmt: skip
            if branch.stop_after is not None and branch.stop_after not in shared | own:
                raise ValueError(f"branch {branch.id!r}: stop_after {branch.stop_after!r} "
                                 "is not one of its turns")  # fmt: skip
        variant_ids = _unique([v.id for v in self.variants], "variant")
        if BASE in variant_ids:
            raise ValueError(f"{BASE!r} is the name of the unchanged run, not a variant")
        if MAIN in branch_ids:
            raise ValueError(f"{MAIN!r} is the name of the shared path, not a branch")
        by_branch = {b.id: {t.id for t in b.turns} for b in self.branches}
        every_turn = shared.union(*by_branch.values())
        for fault in self.fixtures.llm_faults:
            if fault.turn not in every_turn:
                raise ValueError(f"llm_faults: no turn {fault.turn!r}")
        for variant in self.variants:
            for key in variant.say:
                if "." in key:
                    branch_id, turn_id = key.split(".", 1)
                    if turn_id not in by_branch.get(branch_id, set()):
                        raise ValueError(f"variant {variant.id!r}: no turn {key!r}")
                elif key not in every_turn:
                    raise ValueError(f"variant {variant.id!r}: no turn {key!r}")
        return self


def _unique(ids: list[str], what: str) -> set[str]:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            raise ValueError(f"{what} id {item!r} is used twice")
        seen.add(item)
    return seen


def load_scenario(path: Path) -> Scenario:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        scenario = Scenario.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ScenarioError(f"{path.name}: {exc}") from exc
    if scenario.id != path.stem:
        raise ScenarioError(f"{path.name}: id {scenario.id!r} must match the file name")
    return scenario


def scenario_files(directory: Path = SCENARIOS_DIR) -> list[Path]:
    return sorted(directory.glob("*.yaml"))


# --- Runs ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RunTurn:
    key: str  # unique in the run: "t3", or "happy-path-spain-moped:t3" for a prelude turn
    turn: Turn  # with the variant's wording applied
    own: bool  # False for prelude turns, whose checks don't run
    expect: dict[str, Any] = field(default_factory=dict)  # only the keys the file sets
    language: Language | None = None  # set once a variant has switched the candidate's language


@dataclass(frozen=True)
class Run:
    scenario: Scenario
    path: str
    variant: str
    turns: list[RunTurn]
    expect: dict[str, Any]
    settings: dict[str, Any]
    phone: str | None
    clock_start: datetime | None
    blockers: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"{self.scenario.id}/{self.path}/{self.variant}"

    @property
    def uploads_photos(self) -> bool:
        return any(t.turn.event is not None for t in self.turns)

    @property
    def unresolved(self) -> list[Unresolved]:
        return list(self.scenario.unresolved)

    def languages(self) -> list[Language]:
        """The language the script expects after each turn: the file's, until a turn's own
        ``language`` check or a variant changes it."""
        current: Language = self.scenario.language or "es"
        out: list[Language] = []
        for run_turn in self.turns:
            current = run_turn.expect.get("language") or run_turn.language or current
            out.append(current)
        return out


def resolve_runs(scenario: Scenario, directory: Path = SCENARIOS_DIR) -> list[Run]:
    """Every run in a file: each path, base wording first, then each variant that changes it."""
    prelude = _prelude_turns(scenario, directory, seen=(scenario.id,))
    paths: list[tuple[str, Branch | None]] = []
    if scenario.main_path and scenario.turns:
        paths.append((MAIN, None))
    paths += [(b.id, b) for b in scenario.branches]
    if not paths:
        paths.append((MAIN, None))  # a file with no turns still gets one run, to report why

    runs: list[Run] = []
    for path, branch in paths:
        own = _path_turns(scenario, branch)
        expect = _path_expect(scenario, branch)
        settings = {**scenario.settings, **(branch.settings if branch else {})}
        for variant in [None, *scenario.variants]:
            turns, changed = _apply_variant(own, path, variant)
            if variant is not None and not changed:
                continue  # this variant only rewords other paths; the run would repeat base
            run_expect = _variant_expect(expect, variant)
            runs.append(
                Run(
                    scenario=scenario,
                    path=path,
                    variant=variant.id if variant else BASE,
                    turns=prelude + turns,
                    expect=run_expect,
                    settings=settings,
                    phone=scenario.phone,
                    clock_start=_clock_start(scenario, directory),
                    blockers=_blockers(scenario, prelude + turns, settings),
                )
            )
    return runs


def all_runs(directory: Path = SCENARIOS_DIR) -> list[Run]:
    return [run for path in scenario_files(directory)
            for run in resolve_runs(load_scenario(path), directory)]  # fmt: skip


def _prelude_turns(scenario: Scenario, directory: Path, seen: tuple[str, ...]) -> list[RunTurn]:
    if scenario.prelude is None:
        return []
    name = scenario.prelude.scenario
    if name in seen:
        raise ScenarioError(f"{scenario.id}: prelude loop through {name!r}")
    path = directory / f"{name}.yaml"
    if not path.exists():
        raise ScenarioError(f"{scenario.id}: prelude {name!r} has no file")
    source = load_scenario(path)
    turns = list(source.turns)
    stop = scenario.prelude.stop_before
    if stop is not None:
        ids = [t.id for t in turns]
        if stop not in ids:
            raise ScenarioError(f"{scenario.id}: prelude {name!r} has no turn {stop!r}")
        turns = turns[: ids.index(stop)]
    earlier = _prelude_turns(source, directory, (*seen, name))
    return earlier + [RunTurn(key=f"{name}:{t.id}", turn=t, own=False) for t in turns]


def _path_turns(scenario: Scenario, branch: Branch | None) -> list[RunTurn]:
    shared = list(scenario.turns)
    if branch is None:
        chosen = shared
    else:
        if branch.replace_from is not None:
            shared = shared[: [t.id for t in shared].index(branch.replace_from)]
        chosen = shared + list(branch.turns)
        if branch.stop_after is not None:
            ids = [t.id for t in chosen]
            if branch.stop_after not in ids:
                raise ScenarioError(f"{scenario.id}: branch {branch.id!r} drops its stop_after "
                                    f"turn {branch.stop_after!r}")  # fmt: skip
            chosen = chosen[: ids.index(branch.stop_after) + 1]
    _unique([t.id for t in chosen], f"turn on path {branch.id if branch else MAIN!r}")
    return [
        RunTurn(key=t.id, turn=t, own=True, expect=t.expect.model_dump(exclude_unset=True))
        for t in chosen
    ]


def _path_expect(scenario: Scenario, branch: Branch | None) -> dict[str, Any]:
    top = scenario.expect.model_dump(exclude_unset=True)
    if branch is None:
        return top
    own = branch.expect.model_dump(exclude_unset=True)
    if branch.expect_mode == "replace":
        return own
    return deep_merge(top, own)


def deep_merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    """The branch's expect over the top-level one, key by key: nested maps merge, the rest
    (lists, values) are replaced."""
    merged = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _apply_variant(
    turns: list[RunTurn], path: str, variant: Variant | None
) -> tuple[list[RunTurn], bool]:
    if variant is None:
        return turns, False
    out: list[RunTurn] = []
    changed = False
    switched = False  # the variant's language applies from the first reworded turn on
    for run_turn in turns:
        text = variant.say.get(f"{path}.{run_turn.turn.id}", variant.say.get(run_turn.turn.id))
        turn, expect = run_turn.turn, dict(run_turn.expect)
        if text is not None:
            turn = _reword(turn, text)
            changed = True
            switched = True
        if switched and variant.language is not None and "language" in expect:
            expect["language"] = variant.language
        language = variant.language if switched else None
        out.append(replace(run_turn, turn=turn, expect=expect, language=language))
    return out, changed


def _reword(turn: Turn, text: str) -> Turn:
    if turn.say is not None:
        return turn.model_copy(update={"say": text})
    if turn.button is not None:  # typing the label instead of tapping must work too
        return turn.model_copy(update={"button": None, "say": text})
    if turn.media is not None:
        return turn.model_copy(update={"media": {**turn.media, "caption": text}})
    raise ScenarioError(f"turn {turn.id!r}: a variant can't reword a {turn.action!r} turn")


def _variant_expect(expect: dict[str, Any], variant: Variant | None) -> dict[str, Any]:
    """A variant never changes a field, status or flag. The one exception is the language
    field, which is defined as the language of the latest message, so it follows the variant."""
    if variant is None or variant.language is None:
        return expect
    fields = expect.get("fields")
    if isinstance(fields, dict) and "language" in fields:
        return {**expect, "fields": {**fields, "language": variant.language}}
    return expect


def _clock_start(scenario: Scenario, directory: Path) -> datetime | None:
    if scenario.clock_start is not None:
        return scenario.clock_start
    if scenario.prelude is not None:
        path = directory / f"{scenario.prelude.scenario}.yaml"
        return _clock_start(load_scenario(path), directory)
    return None


def _blockers(scenario: Scenario, turns: list[RunTurn], settings: dict[str, Any]) -> list[str]:
    """Why a run can't be driven yet. Each is reported as the skip reason."""
    blockers: list[str] = []
    if scenario.seed is not None or scenario.recruiter_actions is not None:
        blockers.append("recruiter tool scenarios (seed, recruiter_actions) aren't driven yet")
    if not turns:
        blockers.append("no candidate turns")
    for name in ("stores_closed", "vehicle_supplied"):
        if getattr(scenario.fixtures, name) is not None:
            blockers.append(f"fixture {name!r} isn't supported yet")
    kinds = sorted({t.turn.action for t in turns} - DRIVEN_ACTIONS)
    if kinds:
        blockers.append(f"turn kinds {kinds} aren't driven yet")
    events = {str(t.turn.event.get("type")) for t in turns if t.turn.event is not None}
    if unknown_events := sorted(events - {UPLOAD_COMPLETED}):
        blockers.append(f"event types {unknown_events} aren't driven yet")
    known = set(Settings.model_fields)
    unknown = sorted(set(settings) - known)
    if unknown:
        blockers.append(f"settings {unknown} don't exist in config/")
    if scenario.phone is None:
        blockers.append("no phone number")
    if _clock_start_missing(scenario, turns):
        blockers.append("no clock_start (in the file or its prelude)")
    return blockers


def _clock_start_missing(scenario: Scenario, turns: list[RunTurn]) -> bool:
    return scenario.clock_start is None and scenario.prelude is None and bool(turns)
