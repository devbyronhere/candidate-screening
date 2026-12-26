---
title: Evals, with Claude as the baseline, not the benchmark
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: [../investigations/llm-neutral-comparison.md]
settings: none
---
# Evals, with Claude as the baseline, not the benchmark

## At a glance
- **Decision:** Three layers of tests. Expected answers are written by us, never copied from a model. Claude is the baseline other models are compared against, not the source of truth.
- **Why:** If the model writes the answers, the eval just checks the model agrees with itself.
- **Basis:** Judgment.
- **What would change it:** A client-supplied set of real, labelled conversations.

## Decision

| Layer | What it checks | LLM needed |
|---|---|---|
| Unit tests | Licence table, status rules, settings, parsing, error handling | No |
| Scripted scenarios (about 15) | Full conversations with expected fields and outcome | Yes |
| Quality rubric | Tone, length, language, clarity | Yes, plus a person |

- Plain pytest, plus a runner that prints a scorecard.
- Scenarios are written alongside the design doc, before the code.
- Expected fields and outcomes are written by us.
- Claude is the baseline: when another model is tried, it's scored on the same scenarios and compared.

## Judge bias
- Claude grading Claude tends to be kind to itself.
- So the rubric is specific (for example "under 3 sentences", "asks one thing at a time"), and a native speaker spot checks Spanish replies.
- Hard checks (fields, outcome, status) are code, not a judge.

## Why
- The eval is how we prove the core works, and how a client would pick a production model.

## What would change it
- Real anonymised conversations from Grupo Sazón. Then add them as scenarios.
