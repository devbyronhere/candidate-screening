"""Every scenario run (file x path x variant) through the real agent.

Replay is the default: model calls come from evals/cassettes/, so no network and no key. A run
with no cassette yet, or one the runner can't drive yet, is skipped with the reason.

Live runs (``--live``) call Claude for real and cost money; ``--record-cassettes`` saves their
calls so the next replay runs offline.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from screening.evals.cassette import (
    RecordingGateway,
    ReplayGateway,
    cassette_path,
    load_cassette,
    save_cassette,
)
from screening.evals.checks import score
from screening.evals.format import Run, all_runs
from screening.evals.pytest_plugin import record_scorecard
from screening.evals.runner import EvalGateway, play, run_settings
from screening.evals.samples import export
from screening.settings import load_settings

# Runs that fail because the agent and the scenario disagree, each logged as an open question.
# Strict xfail: the scorecard still shows FAIL, and the test turns red the day it passes, so the
# entry can't outlive the fix. Never add a run here to hide a harness bug.
KNOWN_FINDINGS: dict[str, str] = {}

# Recordings made before Byron's decisions of 29 Dec changed who writes a message: code now sends
# wording the model used to, so the recording holds a call that's never made. Skipped by name until
# they're recorded again, then the entry goes. Never add a run here because it fails.
_NOT_UNDERSTOOD = "code now writes the re-ask after an answer we can't use"
NEEDS_RECORDING_AGAIN: dict[str, str] = {
    f"{scenario}/main/{variant}": reason
    for scenario, variants, reason in [
        ("foreign-number-lives-in-madrid", ("base", "es-MX", "en", "typos"),
         "code now writes the first question after a country switch"),
        ("invalid-answer-twice", ("base", "es-MX", "en", "typos"), _NOT_UNDERSTOOD),
        ("unknown-place-then-pin", ("base", "es-MX", "en", "typos"), _NOT_UNDERSTOOD),
        ("junk-emoji-voice-note", ("base",), _NOT_UNDERSTOOD),
    ]
    for variant in variants
}  # fmt: skip


def _params() -> list[object]:
    return [
        pytest.param(run, id=run.id, marks=pytest.mark.xfail(reason=KNOWN_FINDINGS[run.id],
                                                             strict=True))
        if run.id in KNOWN_FINDINGS else pytest.param(run, id=run.id)
        for run in all_runs()
    ]  # fmt: skip


RUNS = _params()


def _skip_if_blocked(run: Run) -> None:
    if run.blockers:
        pytest.skip("not runnable yet: " + "; ".join(run.blockers))


async def _play_and_check(
    run: Run, gateway: EvalGateway, source: str, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    result = await play(run, gateway, tmp_path / "eval.db")
    card = score(result)
    card.source = source
    record_scorecard(request.config, card)
    if card.ok and request.config.getoption("--export-samples"):
        export(result)
    assert card.ok, card.report()


@pytest.mark.parametrize("run", RUNS)
async def test_scenario(run: Run, tmp_path: Path, request: pytest.FixtureRequest) -> None:
    _skip_if_blocked(run)
    path = cassette_path(run)
    if not path.exists():
        pytest.skip("no cassette recorded yet (record with --live --record-cassettes)")
    if run.id in NEEDS_RECORDING_AGAIN:
        pytest.skip("needs recording again: " + NEEDS_RECORDING_AGAIN[run.id])
    cassette = load_cassette(path, run)
    await _play_and_check(run, ReplayGateway(cassette), cassette.source, tmp_path, request)


def test_enough_runs_have_a_cassette() -> None:
    """A run with no cassette is skipped, so without a floor the suite could go green on nothing.
    Raise ``eval_min_replayed_runs`` with every recording round."""
    replayed = [
        r.id for r in all_runs()
        if not r.blockers and cassette_path(r).exists() and r.id not in NEEDS_RECORDING_AGAIN
    ]  # fmt: skip
    floor = load_settings().eval_min_replayed_runs
    assert len(replayed) >= floor, f"{len(replayed)} runs can replay, the floor is {floor}"


@pytest.mark.live
@pytest.mark.parametrize("run", RUNS)
async def test_scenario_live(run: Run, tmp_path: Path, request: pytest.FixtureRequest) -> None:
    _skip_if_blocked(run)
    from screening.llm.faults import FaultyGateway, PlannedFault  # only here: needs a key

    plan = [PlannedFault(**f.model_dump()) for f in run.scenario.fixtures.llm_faults]
    model = FaultyGateway(run_settings(run), plan)  # with no faults planned, the real gateway
    gateway = RecordingGateway(model, run, on_turn=model.begin_turn)
    try:
        await _play_and_check(run, gateway, "live", tmp_path, request)
    finally:
        if request.config.getoption("--record-cassettes"):
            save_cassette(gateway.cassette, cassette_path(run))
