"""pytest options and the scorecard summary for the scenario evals. Loaded through ``-p`` in
pyproject.toml, so the options exist however pytest is started.

    --live              also run the live-model evals (real Claude calls, costs money)
    --record-cassettes  with --live, write each run's model calls to evals/cassettes/
    --export-samples    write each passing run's conversation to samples/
"""

from __future__ import annotations

import os

import pytest

from screening.evals.checks import Scorecard

SCORECARDS = pytest.StashKey[list[Scorecard]]()


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("evals", "scenario evals")
    group.addoption(
        "--live",
        action="store_true",
        help="Run the live-model scenario evals. Real Claude calls: costs money.",
    )
    group.addoption(
        "--record-cassettes",
        action="store_true",
        help="With --live, write each run's model calls to evals/cassettes/.",
    )
    group.addoption("--export-samples", action="store_true",
                    help="Write each passing scenario run's conversation to samples/.")  # fmt: skip


def pytest_configure(config: pytest.Config) -> None:
    config.stash[SCORECARDS] = []
    # The app refuses to run without this key. Tests and evals only hash made-up numbers.
    os.environ.setdefault("PHONE_HASH_KEY", "tests-only")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--live"):
        return
    skip = pytest.mark.skip(reason="live model evals make real calls and cost money; use --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


def record_scorecard(config: pytest.Config, card: Scorecard) -> None:
    config.stash[SCORECARDS].append(card)


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    cards = config.stash.get(SCORECARDS, [])
    if not cards:
        return
    terminalreporter.section("scenario eval scorecards")
    for card in cards:
        terminalreporter.write_line(card.line())
