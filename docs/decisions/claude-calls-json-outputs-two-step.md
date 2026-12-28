---
title: Call Claude with JSON outputs, in two steps per turn
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/claude-api-for-extraction.md]
settings: [llm_max_tokens]
---
# Call Claude with JSON outputs, in two steps per turn

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** each turn makes two calls. First `messages.parse()` with a Pydantic model extracts fields. Code then decides the next step. A second short call words the reply for that step.
- **Why:** JSON outputs work on both Haiku 5.5 and Sonnet 5.6, while forced tool use returns a 400 on Sonnet and would break the [fallback](model-timeouts-and-fallback.md). Two calls let code decide between reading and replying, which matches the [state machine](agent-architecture-state-machine.md).
- **Basis:** Evidence for the API facts ([Claude API note](../investigations/claude-api-for-extraction.md)), Judgment for two calls over one.
- **What would change it:** latency in evals too high for chat, then try one call (option B) as a speed tweak.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. JSON outputs, two calls** | Schema-shaped and Pydantic-validated; works on both models; extraction evals run on their own; about $0.008 per 20-turn chat on Haiku | Two round trips; Haiku guarantees are softer | Code-owned flows, ours |
| B. JSON outputs, one call (fields plus reply) | One round trip, cheapest | Reply is written before code decides, so it can promise the wrong next step | Simple Q and A bots, or a later speed tweak |
| C. Forced tool use | Familiar, strong on Haiku | Sonnet 5.6 rejects forced `tool_choice`; Haiku skips thinking when forced | Single-model setups on older models |
| D. Free text plus our own parsing | No schema features | Fragile on real messages | Never here |

## Chosen and why
**A**, with the Haiku 5.5 rules from the [Claude API note](../investigations/claude-api-for-extraction.md) (Evidence):
- Every schema field required and nullable. Enum casing normalised in code.
- Parse only when `stop_reason` is `end_turn`. Anything else counts as a failure.
- Thinking is on by default and counts toward `max_tokens`, so `llm_max_tokens` defaults to 1,024.
- Don't change `temperature` (400 on Haiku), no prefill, read content blocks by type.
- Candidate text is wrapped as untrusted data and the model gets no tools (see [logging and privacy](logging-security-privacy.md)).
- Prompt caching on the system prompt. Caches are per model, so a fallback starts cold. Cost stays in cents either way.

**Updated after the [agent architecture](agent-architecture-state-machine.md) was agreed (28 Dec):**
- **Call 1, extract** also returns side remarks (notes and questions) and memory updates (add, update or resolve by item id).
- **Call 2, reply** gets the cached tone guide, the memory, the chat, the [allowed facts](reply-checks-and-allowed-facts.md) and the step, and returns `text`, `asks`, `language` and `acknowledges`. Code runs the reply checks; on an enforced fail, one regenerate (a rare third call).
- **Why two calls matters more now:** code picks the step between the calls, so the reply can be given exactly the right facts and checked against that step. One call (option B) couldn't.
- **Watch in evals:** the bigger extraction schema may lower Haiku accuracy, and thinking counts toward `llm_max_tokens` (1,024), which may need raising.
- **Cost:** about one cent per conversation on Haiku with all add-ons.

## Risks
- Model misreads a field: Pydantic validation, a read-back confirm and a re-ask, plus [wording variants](evals-with-claude-as-baseline.md) in evals. See [risks](../risks.md).
