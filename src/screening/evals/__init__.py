"""Scenario evals: load the YAML scenarios, replay them through the real agent, check and score
(docs/decisions/evals-pytest-yaml-scenarios.md, evals/scenarios/README.md).

    format.py    scenario files ──► strict models ──► runs (path x variant, preludes resolved)
    runner.py    one run ──► handle_inbound turn by turn, FixedClock and run_tick for waits
    cassette.py  recorded model calls: replay in CI, record from a live run
    checks.py    observations ──► exact checks ──► scorecard (unchecked keys reported, never passed)
    samples.py   a passing run's transcript ──► samples/*.md
"""
