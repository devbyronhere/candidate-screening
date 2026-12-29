# Lens: tests-evals

CI can see that a test passed, never whether it tests anything. This lens closes that gap for `tests/`, `evals/` and `src/screening/evals/`.

**Rules to read:**
- [evals/CLAUDE.md](../../../evals/CLAUDE.md), all of it
- [evals-pytest-yaml-scenarios.md](../../../docs/decisions/evals-pytest-yaml-scenarios.md), [evals-with-claude-as-baseline.md](../../../docs/decisions/evals-with-claude-as-baseline.md)
- [evals/scenarios.md](../../../evals/scenarios.md), and the gate in [CLAUDE.md](../../../CLAUDE.md) (item 9)
- The test columns of [coding-rules.md](../../../docs/coding-rules.md)

## Mandate

- **Token touches.** A one-line test edit beside 200 lines of new logic covers nothing. Compare what changed in `src/` with what the new tests assert.
- **Assertions that can't fail.** `assert result`, an assertion on the fake's own return value, `assert x is not None` where the bug would give a wrong non-None value. Assert the state you wanted, not just the absence of an error.
- **Fake model only in unit tests.** `tests/` uses `tests/fakes.py`; no network, no API key. A test that would call Anthropic or Twilio for real, or reads a key from the environment, is a finding.
- **Fakes at the right boundary.** A fake placed below the code under test tests the fake. A fake that returns a shape the real SDK never returns (no `stop_reason`, no content blocks) makes the test pass against a reply production never sees.
- **Never copy model output into an expected answer** ([evals/CLAUDE.md](../../../evals/CLAUDE.md)). Expected answers come from the design doc. A scenario whose expected values match a cassette word for word, or that was changed in the same PR as a re-recorded cassette, is a finding unless the PR says why the design changed.
- **Never loosen an expected answer to make it pass.** A widened `any_of`, a dropped check, a status changed from `qualified` to a looser match, or a scenario moved to skip. A failing eval is a finding to fix in code, or a design change recorded in the same PR.
- **Cassettes are recordings, not fixtures.** A cassette in `evals/cassettes/` edited by hand stops being a recording of a real call, and the eval proves nothing. Look for cassette diffs with no matching scenario or prompt change, or changes to a single field inside a response.
- **One scenario per path and edge case** in design.md. A change to the design or to a step with no matching scenario update is a finding.
- **Exact checks before judged ones.** Field values, status, message count and language are checked exactly. An LLM judge is only for tone and clarity, and isn't built yet.
- **Tests that skip themselves.** `pytest.mark.skip`, `xfail` with no reason, a test that returns early when a file is missing. Green and skipped look the same in CI.
- **Refusal tests for permission gates.** A new portal or admin route, or a new role check, needs a test that the wrong user (no session, recruiter instead of admin) is refused, in `tests/test_web.py` or beside it.
- **Scheduler jobs run twice.** A new job needs the test that runs it twice and checks one send ([coding-rules.md, Portability](../../../docs/coding-rules.md)).
- **Lost tests.** A renamed or rewritten test file can drop cases without failing. If test names disappeared, list them.
- **Synthetic data only** in fixtures, scenarios and samples.

## Report

Point at the source behaviour that's untested and the test that should cover it.

Good:
```
- **bug** `evals/scenarios/under-18.yaml:14` - evals/CLAUDE.md: the expected outcome was changed from `not eligible` to `not now` in the same PR that re-recorded the cassette. Design section 3 says under 18 with no date they turn 18 is not eligible, so the eval now passes on the wrong outcome.
```

If coverage is genuinely fine, write nothing.
