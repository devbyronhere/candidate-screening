---
title: Run evals in pytest from YAML scenarios, simulated candidate opt-in
status: proposed
date: 2026-12-27
basis: Judgment + Evidence
backed_by: [../investigations/claude-api-for-extraction.md]
settings: [sim_evals_enabled, sim_runs_per_persona, sim_pass_bar]
---
# Run evals in pytest from YAML scenarios, simulated candidate opt-in

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** one pytest runner for unit tests and scenarios. Each YAML scenario drives the real agent through the [sender interface and test clock](sender-interface-and-simulated-templates.md), with exact checks on fields and status. Simulated-candidate runs sit behind a flag and use the async client.
- **Why:** gate 9 is the most convincing thing to show a reviewer. One command, exact and repeatable checks.
- **Basis:** Judgment for the harness, Evidence that the Batch API suits only single-turn tests, so multi-turn runs use the async client ([Claude API note](../investigations/claude-api-for-extraction.md)).
- **What would change it:** a client-supplied eval tool or labelled real conversations.

The what of the evals (three layers, our own expected answers, Claude as baseline) is already agreed in [evals with Claude as the baseline](evals-with-claude-as-baseline.md). This decision covers only how they run.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. pytest with YAML scenarios, simulated candidate opt-in** | One command; exact, repeatable checks; can run offline on recorded model calls | We write the harness | Ours |
| B. promptfoo or another eval tool | Nice reports | Built for single prompts, not stateful multi-turn flows | Prompt comparisons |
| C. Manual scripts only | No harness | Not repeatable, weak evidence | Never as the only check |

## Chosen and why
**A.**
- `pytest` runs unit tests and scripted scenarios. A marker runs the slower live-model scenarios.
- `sim_evals_enabled` (off) gates the simulated candidate. When on, each persona runs `sim_runs_per_persona` (5) times and passes at `sim_pass_bar` (80%), as in the [simulated candidate note](../investigations/simulated-candidate-evals.md).
- The scorecard (field accuracy, outcome, turns, re-asks, message length, language) prints after each run.
- Model calls can be recorded once and replayed, so CI runs without an API key.
- Passing runs export sample conversations to `samples/`.
- Scenarios move time with the same [test clock](sender-interface-and-simulated-templates.md) as the demo: a step like `advance: 25h` or `advance: next_event`, then checks on what was sent and through which sender. Scenarios cover the in-window nudge (real sender), the window closing (simulated template), a reply reopening the window, and a jump during a live turn not cutting it short.

## Risks
- Model misreads fields: wording variants in scenarios catch it early. See [risks](../risks.md).
