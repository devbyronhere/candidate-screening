---
title: Evals, with Claude as the baseline, not the benchmark
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: [../investigations/llm-neutral-comparison.md, ../investigations/simulated-candidate-evals.md]
settings: none
---
# Evals, with Claude as the baseline, not the benchmark

## At a glance
- **Decision:** Three layers of tests: unit tests, scripted scenarios, then a simulated candidate and a tone rubric. **The third layer is not built yet** ([roadmap](../roadmap.md)). Expected answers are written by us, never copied from a model. Claude is the baseline other models are compared against, not the source of truth.
- **Why:** If the model writes the answers, the eval just checks the model agrees with itself.
- **Basis:** Judgment.
- **What would change it:** A client-supplied set of real, labelled conversations.

## Decision

| Layer | What it checks | LLM needed |
|---|---|---|
| Unit tests | Licence table, status rules, settings, parsing, error handling | No |
| Scripted scenarios (33 in [evals/scenarios](../../evals/scenarios/README.md)), one YAML file each | Full conversations with expected fields and outcome | Yes |
| Wording variants (usually 4 per scenario: Spain Spanish, Mexico Spanish, English, typos and slang) | Same expected result whatever the phrasing. 173 runs in all, 144 can run today | Yes |
| Simulated candidate (an LLM playing personas, each with a hidden true profile). **Not built yet** | Failures we didn't script. Fields still checked exactly against the hidden profile | Yes |
| Quality rubric. **Not built yet**, a person reads the samples | Tone and clarity. Length and language are exact checks in the scenarios | Yes, plus a person |

- Plain pytest, plus a runner that prints a scorecard line per run. What's on it is in [how they run](evals-pytest-yaml-scenarios.md).
- Order of work: scenario files, then variants, then scorecard, then the simulated candidate. The first three are done. The simulated candidate, **not built yet**, follows the [research note](../investigations/simulated-candidate-evals.md): 6 to 10 personas with a hidden true profile, exact field and status checks, 5 runs each with an 80% pass bar, skipped by default, each failure turned into a new scripted scenario. It's the last eval step.
- The simulator's model will be a setting, `sim_model` (not built yet). v1 would use Claude so it runs on one API key. Once it works, swap it to a non-Claude model to limit self-preference. Until then, results would note that Claude is testing Claude.
- Scenarios are written alongside the design doc, before the code.
- Expected fields and outcomes are written by us.
- Claude is the baseline: when another model is tried, it's scored on the same scenarios and compared.

## Judge bias
Nothing is judged by a model today. This is for when the rubric is built.
- Claude grading Claude tends to be kind to itself.
- So the rubric is specific (for example "under 3 sentences", "asks one thing at a time"), and a native speaker spot checks Spanish replies.
- Hard checks (fields, outcome, status) are code, not a judge.

## Why
- The eval is how we prove the core works, and how a client would pick a production model.

## What would change it
- Real anonymised conversations from Grupo Sazón. Then add them as scenarios.
