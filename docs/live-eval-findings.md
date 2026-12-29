# Live eval findings (28 Dec)

**This is the history of the early rounds.** The final result, 122 of 125, is on the [eval scorecard](eval-scorecard.md).

**TL;DR:** the first live run stopped at turn one. The Claude API refuses the extraction schema: it has 28 nullable fields at the top level and the limit is 16. So every real extract call fails with a 400, the agent falls back to its holding message, and no scenario can pass live. Reply calls work. Total spent: under $0.01. No cassettes were kept, so the replay suite is unchanged. The fix is small and sits in `agent/extraction.py` or `llm/`; it's below with how we'd know it worked.

**What we built (28 Dec, Byron's call):** not option A below. Haiku now gets the extraction schema in its prompt and code checks the reply; the Sonnet fallback stays schema-enforced. See [Claude calls](decisions/claude-calls-json-outputs-two-step.md).

## Trying the stricter checks: every message checked (29 Dec)
**TL;DR:** 17 of 19 live runs passed with the stricter checks, across 14 scenario files. The two failures were the same thing: the model asked the same question twice in one message. Nothing was recorded in this round.

| What the new checks caught | What we did |
|---|---|
| The country wasn't named when asking where they live | A new enforced reply check, plus pre-written wording that names it |
| Outcomes and read-backs over the length limit | Limits now count the whole message, lists included; days in a row read as a range |
| Emoji in the middle of a chat | Code takes it out |
| No "where we left off" line after a pause | Prompt fixed |
| "hi" answered in English | Prompt now follows the design: "hi" shows no language, so Spanish |
| "Sí, me cubre a mí" on insurance read as unclear, which ended in not eligible | Extraction rule fixed: a yes to the question is a yes |
| **Two question marks in one message** | **Still happens** in some runs (2 of 19). The prompt asks for one. Whether code should block it is in [open questions](open-questions.md) |

One pass per run isn't proof: the model varies, and earlier rounds the same night failed on different runs.
## At a glance (first round, 28 Dec)
| | |
|---|---|
| Runs tried live | 1 of 158 runnable (`happy-path-spain-moped/main/base`) |
| Passed / failed | 0 / 1 (failed at `t6`; every extract call before it was a 400) |
| Other scenarios | Not run. Each one would hit the same 400 on its first extract call, so spending on them buys nothing |
| Spend | Under $0.01 (see [cost](#cost)) |
| Cassettes kept | None. A cassette full of 400s needs re-recording after the fix anyway, and replaying it can't match the live run exactly (see finding 2) |
| Samples exported | None new. `--export-samples` only exports passing runs, and the only cassette then was a hand-written `under-18/main--base`, since replaced by a real recording |
| Replay suite | 373 passed, unchanged |

## Scorecard per scenario
| Scenario | Live runs | Pass | Fail | Note |
|---|---|---|---|---|
| happy-path-spain-moped | 1 (base) | 0 | 1 | Extract 400 on t1 to t5; t6 taps a button the holding message didn't have |
| The other 29 files | 0 | 0 | 0 | Not run, blocked by finding 1 |

## Finding 1: the extraction schema is too big for the API
**Basis: Evidence** (live calls on 28 Dec).

### What happened
- On `t1` to `t5` of `happy-path-spain-moped/main/base`, every extract call came back `client_error` in about 0.4 to 0.7 s, one attempt each, no fallback (a client error raises an alert and stops the ladder, as designed).
- The agent sent its holding message ("Dame un momento...") each time and never got past the name.
- On `t6` the script taps button 1, but the last agent message had no buttons, so the runner stopped: `ScenarioError: turn t6: button 1, but the last agent message had no buttons`.
- Expected on `t1`: `asks: full_name`, with the AI notice. Actual: the holding message, nothing extracted.

### The exact error
A direct `messages.parse` call with `output_format=Extraction` on `claude-haiku-5-5`, with and without `output_config={"effort": "medium"}`, returned:

```
400 Schemas contains too many parameters with union types (28 parameters with type arrays or anyOf). This causes exponential compilation cost. Reduce the number of nullable or union-typed parameters (limit: 16 parameters with unions). (path: /v1/messages, type: invalid_request_error)
```

### Cause, in code
- [`agent/extraction.py`](../src/screening/agent/extraction.py) makes every field "required and nullable", the shape the [extraction investigation](investigations/claude-api-for-extraction.md) found holds up best. Each `X | None` becomes an `anyOf` in the JSON schema.
- `Extraction` has exactly 28 nullable fields at its top level: language, the brief fields, store choice and numbers, vehicle options, confirmation, the plan fields, keep-me, opt-out, preferred name and contact time. That matches the "28" in the error.
- The investigation didn't know about the limit. **Why CI never saw it:** unit tests use a fake client and replay uses cassettes, so the real schema had never been sent to the API.

### Probe results: what the limit counts
Six small probe calls on Haiku 5.5, each with the user message "Hola, soy Ana".

| Schema sent as `output_format` | Result |
|---|---|
| `Extraction` as it is, with effort medium | 400, the error above, "28 parameters" |
| `Extraction` as it is, no effort setting | 400, same error |
| `Reply` as it is, with and without effort | OK, `end_turn` (492 in, about 60 out) |
| 16 nullable string fields at the top level | OK (1,245 in, 105 out) |
| 17 nullable string fields at the top level | 400: `Schemas contains too many parameters with union types (17 parameters with type arrays or anyOf)...` |
| 10 nullable at the top, plus a nested object holding 10 more nullable fields | OK (1,615 in, 135 out) |
| 28 string fields, none nullable | OK (1,113 in, 150 out) |

- The count is per object level, or nested objects aren't counted at all. These probes can't tell which (Judgment).
- `ShiftGrid` (7 nullable) and `MemoryOp` (6 nullable) are nested, and the error counted 28, not 41, which fits either reading.
- Either way, grouping fields into nested objects of 16 or fewer each passes.

### Improvement plan
**Basis: Judgment.** Smallest fix first.

| Option | Change | Trade-off |
|---|---|---|
| **A. Group the fields (suggested)** | In `agent/extraction.py`, move fields into a few nested objects, each with 16 or fewer nullable fields, for example `screening` (name to experience) and `followups` (confirmation, plan, keep-me, opt-out, preferred name, contact time). Keep a flat view for the state machine, so `agent/machine.py` doesn't change | Keeps "required and nullable", which the investigation found most reliable. Hand-written cassettes give flat fields today, so `evals/cassette.py` or the cassettes change too |
| B. A wire schema in `llm/` | `llm/gateway.py` sends a grouped `ExtractionWire` and maps it back to today's `Extraction`. `agent/` and cassettes untouched | Two models to keep in step |
| C. No nulls | Empty string, empty list or an `"unknown"` enum value instead of null | Changes what the model sees; "unknown" vs a real value is easier to get wrong |

**How we'd know it worked:**
1. A unit test builds the JSON schema the SDK sends for `Extraction` and `Reply` and fails if any object has more than 16 `anyOf` or type-array properties. That catches it offline next time.
2. `uv run pytest evals --live --record-cassettes -k "test_scenario_live and happy-path-spain-moped/main/base"` gets past `t1` with `asks: full_name`.
3. Then the full live round below, inside the cost cap.

## Finding 2: replaying a client error loses the alert
**Basis: Evidence** (code reading, [`evals/cassette.py`](../src/screening/evals/cassette.py)).

- **What happens.** Live, a 400 comes back as `CallResult(..., alert=True)`. A cassette stores only the failure kind, and `ReplayGateway` always returns `alert=False`. So a replayed `client_error` isn't the turn the agent saw live.
- **Why it matters.** Small today, since no one keeps a client-error cassette. It matters once a fault test wants to prove the alert path.
- **Smallest fix.** In `cassette.py`, set `alert` from the failure kind on replay (`client_error` means an alert, as `llm/caller.py` decides), or store `alert` on `Call`.
- **How we'd know.** A unit test that replays a `client_error` call and checks `alert` is true.

## Finding 3: token usage isn't recorded anywhere
**Basis: Evidence** (code reading).

- `Attempt` keeps call, model, attempt number, ms and result. Cassettes and traces copy that. No token counts.
- Tonight a throwaway pytest plugin outside the repo wrapped the SDK's `messages.parse` and logged each call's usage. It logged nothing, since no call succeeded.
- **Smallest fix.** Add input and output tokens to `Attempt`, filled in `llm/caller.py` from `message.usage`. Then a live round prices itself from its cassettes.
- **How we'd know.** A caller unit test with a fake usage block checks the numbers land on the attempt.

## Cost of a full live round
**Basis: Evidence** for the cost per run (measured 29 Dec, once the extraction fix was in), **Judgment** for the round.

- **Per run.** About $0.015, priced from the tokens each call reports (Haiku 5.5 at $0.10 in and $0.50 out per million).
- **Full round.** 158 runs at that price comes to about $2.40. Fallback calls to Sonnet 5.6 ($2 in, $10 out) are what would push it up.
- **Before it was measured** we guessed $0.022 a run and $3.50 a round, on purpose a bit high.

## Cost
**Basis: Evidence** for the token counts, **Assumption** that 400s aren't billed.

| Calls | Input tokens | Output tokens |
|---|---|---|
| 1 tiny auth check | 10 | 14 |
| 2 reply probes | 984 | 120 |
| 3 schema-limit probes that succeeded | 3,973 | 390 |
| 2 token counts | free | free |
| About 10 extract calls in the run, plus 3 failed probes | rejected with 400 | none |
| **Total** | **about 5,000** | **about 520** |

That's about $0.0008 at Haiku prices. Reported as under $0.01.

## Next live round, once finding 1 is fixed
1. One run with usage logged, then project the rest.
2. One base run per file, then the variants, in batches, tracking spend.
3. Failing runs keep their cassette and go in `KNOWN_FINDINGS` in `evals/test_scenarios.py` as strict xfails, each with a row in [open questions](open-questions.md).
4. `uv run pytest evals --export-samples` to write `samples/`.
