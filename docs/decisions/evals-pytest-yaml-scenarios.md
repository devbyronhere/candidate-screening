---
title: Run evals in pytest from YAML scenarios, simulated candidate opt-in
status: agreed
date: 2026-12-28
basis: Judgment + Evidence
backed_by: [../investigations/claude-api-for-extraction.md, ../investigations/observability-tools.md]
settings: [eval_turn_gap_seconds, eval_max_message_chars, eval_max_list_message_chars, eval_max_tip_message_chars, eval_max_emoji, eval_max_fallback_replies, eval_min_replayed_runs]
---
# Run evals in pytest from YAML scenarios, simulated candidate opt-in

Status: agreed by Byron on 28 Dec 2026, as pytest scenarios now with Langfuse planned for the pilot (see below).

## At a glance
- **Decision:** one pytest runner for unit tests and scenarios. Each YAML scenario drives the real agent through the [sender interface](sender-interface-and-simulated-templates.md) and a fake clock, with exact checks on fields and status. Simulated-candidate runs would be opt-in (**not built yet**, [roadmap](../roadmap.md)). Langfuse is planned for the pilot, beside the scenarios, not instead of them.
- **Why:** gate 9 is the most convincing thing to show a reviewer. One command, exact and repeatable checks. The scenarios are the part no tool gives us, so they stay when Langfuse arrives.
- **Basis:** Judgment for the harness, Evidence that the Batch API suits only single-turn tests, so multi-turn runs use the async client ([Claude API note](../investigations/claude-api-for-extraction.md)). Evidence for what Langfuse does and costs ([observability tools](../investigations/observability-tools.md)).
- **What would change it:** a client-supplied eval tool or labelled real conversations.

## How we got here (28 Dec)
- **Byron's question:** is something like Langfuse the same as option B? Not quite. promptfoo is a test runner for single prompts. Langfuse is mainly observability: traces of real calls, with eval features on top (datasets, scores, an LLM judge on traces, prompt versions). It records and scores conversations, but it doesn't drive our multi-turn flow or check fields, statuses and nudge timing.
- **So they fit together:** pytest scenarios prove the agent behaves before a change ships; Langfuse would watch and score real conversations in the pilot, and could store each eval run's scores so runs compare over time.
- **Agreed:** pytest now, Langfuse as a later add. Byron's justification: pytest works now and leaves room for Langfuse later, so nothing built for the hand-in is thrown away.
- **Why not Langfuse for the hand-in:** it's a second hosted service, about $143 a month at pilot volume (Evidence for prices, Assumption for units per turn), heavy to self-host (Postgres, ClickHouse, Redis, S3), and traces carry message text, so candidate data would leave our database unless content capture is off. It also needs a data agreement with the client, like any hosted tracing ([observability tools](../investigations/observability-tools.md)).

## Moving to Langfuse later
- Keep the scenarios and their exact checks as they are; Langfuse adds reports, not the checks.
- Send each eval run's scorecard to Langfuse as scores on a dataset run, so prompt versions compare side by side.
- In the pilot, trace live turns with content capture off (reason codes and timings only, as in our own `turn_trace`), and score a sample with the naturalness judge (not built yet).
- Decide then whether it replaces or joins the error tracker ([roadmap](../roadmap.md), production ready).

The what of the evals (three layers, our own expected answers, Claude as baseline) is already agreed in [evals with Claude as the baseline](evals-with-claude-as-baseline.md). This decision covers only how they run.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. pytest with YAML scenarios, simulated candidate opt-in** | One command; exact, repeatable checks; can run offline on recorded model calls | We write the harness | Ours |
| B. promptfoo or another eval tool | Nice reports | Built for single prompts, not stateful multi-turn flows | Prompt comparisons |
| B2. Langfuse | Traces real conversations, scores them, versions prompts, compares eval runs | Doesn't run our scenarios or exact checks; second hosted service; message text leaves our database unless turned off | Later, beside A (planned for the pilot) |
| C. Manual scripts only | No harness | Not repeatable, weak evidence | Never as the only check |

## Chosen and why
**A.**
- `pytest` runs unit tests and scripted scenarios. A marker runs the slower live-model scenarios.
- **Not built yet:** the simulated candidate, off by default. Each persona would run 5 times and pass at 80%, as in the [simulated candidate note](../investigations/simulated-candidate-evals.md). The three `sim_` settings for it don't exist yet ([roadmap](../roadmap.md)).
- The scorecard prints a line per run: checks passed and failed, field accuracy, outcome, turns, longest message, pre-written replies and spend. Re-asks and language are checked too, and a miss is named in the failure report.
- Model calls can be recorded once and replayed, so CI runs without an API key.
- With `--export-samples`, passing runs write their conversation to `samples/`.
- Scenarios move a fake clock: `wait: "+25h"` lets time pass and runs what's due, and `after: "+2m"` moves it before a message. Then they check what was sent and how. They cover the in-window nudges, the window closing (simulated template) and a reply reopening the window.

## What a pass is allowed to mean
**Agreed 29 Dec 2026** (Byron is reviewing it on the decisions review page and may change it): recorded answers are never edited by hand, and hand-written ones are labelled.

- **Cassettes:** a changed prompt or scenario means recording again. Editing a recorded answer would make the eval test our guess about the model, not the model.
- **Hand-written cassettes** are fine for testing the harness or a rule before a recording exists. The scorecard says `(hand-written cassette)`, so nobody reads it as a model result.
- **A floor on coverage:** the suite fails if fewer than `eval_min_replayed_runs` runs have a cassette. Otherwise the replay suite could skip everything and still be green.
- **Every message is checked,** not only the turns a file mentions: length, one question, emoji, AI notice, country wording, ID boundary, internals, unfilled placeholders, language. The language check reads the words sent, not the language the agent stored.
- **What it asks is read from the words** (29 Dec, default taken, Byron to review). The agent saying it asked about the licence isn't enough: the message needs one of that step's words. Of 125 recorded runs replayed with nonsense in place of the model's mid-chat replies, 55 passed before and 1 does now.
- **Pre-written replies are counted** (29 Dec, default taken, Byron to review). They're on the scorecard line, and a live or recorded run with more than `eval_max_fallback_replies` (1) fails. With every reply call failing, 111 of the 125 used to pass on the pre-written wording alone, and 1 does now (it's a single turn).
- **A script out of step is a failed check, not a crash.** If there's no button to tap, the run stops there and the turns so far are still scored.
- **One question means one, plus what the design allows:** "If so, when?" or "Yes or No?" straight after it. A question asked twice still fails.
- **Gaps are named.** The scorecard line ends with what wasn't checked.
- **Model faults** (`llm_faults`) are injected below our own retry and fallback code, so a run goes through the real ladder.
- **How we got here:** the only cassette was written by hand and its pass looked like a model result. The code review flagged it, so the rule and the label came in together. Since the final round on 29 Dec, every committed cassette is a real recording ([scorecard](../eval-scorecard.md)).

## Risks
- Model misreads fields: wording variants in scenarios catch it early. See [risks](../risks.md).
