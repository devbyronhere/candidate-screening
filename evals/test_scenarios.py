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

# Runs that fail because the agent and the scenario disagree, each logged as an open question.
# Strict xfail: the scorecard still shows FAIL, and the test turns red the day it passes, so the
# entry can't outlive the fix. Never add a run here to hide a harness bug.
KNOWN_FINDINGS = {
    "under-18/main/base": (
        "After 'no licence yet' the agent asks plan_to_fix.licence; the scenario expects the age "
        "plan's date to cover the licence and the insurance question next (t8, t9)"
    ),
}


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
    run: Run, gateway: EvalGateway, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    result = await play(run, gateway, tmp_path / "eval.db")
    card = score(result)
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
    await _play_and_check(run, ReplayGateway(load_cassette(path, run)), tmp_path, request)


@pytest.mark.live
@pytest.mark.parametrize("run", RUNS)
async def test_scenario_live(run: Run, tmp_path: Path, request: pytest.FixtureRequest) -> None:
    _skip_if_blocked(run)
    from screening.llm.gateway import ClaudeGateway  # only here: needs a key and the network

    gateway = RecordingGateway(ClaudeGateway(run_settings(run)), run)
    try:
        await _play_and_check(run, gateway, tmp_path, request)
    finally:
        if request.config.getoption("--record-cassettes"):
            save_cassette(gateway.cassette, cassette_path(run))
