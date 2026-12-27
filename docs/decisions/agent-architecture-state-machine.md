---
title: Agent architecture, a state machine in code with the model reading and wording
status: proposed
date: 2026-12-27
basis: Judgment
backed_by: [../investigations/claude-api-for-extraction.md]
settings: none
---
# Agent architecture, a state machine in code with the model reading and wording

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** our code runs the conversation as a state machine. It holds the required fields, gates, stages and outcomes. The model only does two jobs: read a message into fields, and word the reply for the step code picked.
- **Why:** every rule in our decisions becomes plain, testable code, and a bad model answer can only ever lead to a re-ask, never a wrong outcome.
- **Basis:** Judgment.
- **What would change it:** evals showing the replies feel too scripted to candidates, even after a wording pass.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. State machine in code, model extracts and words replies** | Deterministic outcomes and gates; exact unit tests and evals; bad output caught by validation; several answers in one message still fill several fields | More code up front; can feel scripted if wording is weak | Fixed-rule flows with human sign-off, like ours |
| B. Model-driven loop with tools (`save_field`, `set_outcome`) | Fastest first demo; most natural chat | Rules live in a prompt and can be skipped; fuzzy evals; a wrong `set_outcome` is a wrong rejection | Open-ended assistants |
| C. Hybrid, model picks the next step from an allowed list | More natural ordering than A, still bounded | Two sources of truth for flow; harder to test for little gain | Long flows where order really varies |
| D. Rules only, no LLM | Cheapest, fully predictable | Fails gate 1 (several fields in one message) and free-text availability | Pure button forms |

## Chosen and why
**A.** Each turn runs the same loop:
```
message ──► model extracts fields ──► code validates
                                          │
                  invalid or unclear ◄────┤────► valid: code picks next step
                  (re-ask)                │
                                          ▼
                              model words the reply for that step
```
- The [journey order](journey-order-booking-and-reprompts.md), [outcomes](outcomes-and-statuses.md), [licence gate](licence-gate-by-vehicle.md) and plan-to-fix follow-ups in [screening questions](screening-questions.md) are all code paths (Judgment).
- The model never sets a status. That fits [human sign-off](human-sign-off-on-outcomes.md): code drafts an outcome, a person confirms negative ones.
- The call pattern that fits this is in [Claude calls](claude-calls-json-outputs-two-step.md).

## Risks
- Scripted feel: give reply wording its own prompt and a tone rubric in the [evals](evals-pytest-yaml-scenarios.md).
- Running out of time: the [core-first gate](core-first-gate.md) keeps the scope fixed. See [risks](../risks.md).
