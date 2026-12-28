---
title: Model timeouts, one retry, Sonnet fallback, then a canned reply
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/claude-api-for-extraction.md]
settings: [llm_timeout_seconds, llm_max_retries, llm_fallback_model]
---
# Model timeouts, one retry, Sonnet fallback, then a canned reply

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** a short ladder on every model call. Haiku with a 5 second timeout and 1 retry. If that fails, Sonnet once. If that fails too, the candidate gets a canned "give me a moment" and the turn is saved for retry and flagged for review.
- **Why:** gate 6 says no crash on an LLM timeout or bad output. The SDK default is a 10 minute timeout with 2 retries, far past anything a chat can wait (Evidence, [Claude API note](../investigations/claude-api-for-extraction.md)).
- **Basis:** Evidence for the SDK defaults, Judgment for the 5 seconds and the ladder.
- **What would change it:** eval timings showing Haiku often needs more than 5 seconds.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Short timeout, one retry, Sonnet, canned message** | Bounded wait; always replies; fallback has a different failure profile | Sonnet costs about 20x more (still cents); cache starts cold on the fallback | Live chat, where silence is the worst outcome |
| B. SDK defaults | Nothing to build | A hung call can take minutes, candidate sees nothing | Batch jobs |
| C. Queue and retry later | Survives long outages | Candidate waits with no feedback; more moving parts | Back-office processing |

## Chosen and why
**A.** The ladder:
```
Haiku (llm_timeout_seconds 5) ─fail─► Haiku retry (llm_max_retries 1)
   ─fail─► llm_fallback_model once ─fail─► "give me a moment" + turn saved for retry + flagged
```
- "Fail" means a timeout, an API error, a refusal, a non-`end_turn` stop or output that fails Pydantic validation.
- This fits [which LLM](llm-choice.md), which says Sonnet takes over after two failed validations: the first try plus one retry are those two.
- The canned reply ("give me a moment") is in both languages. The turn is saved for retry, so the [state machine](agent-architecture-state-machine.md) stays where it was. Same wording as the [design](../design.md) edge cases and the [technical design](../technical-design.md) failure ladder.
- The whole ladder runs in the background turn, so it never holds up Twilio ([webhook](twilio-webhook-ack-then-reply.md)).

**Updated after the [agent architecture](agent-architecture-state-machine.md) was agreed (28 Dec):** the ladder runs per call, and the last rung depends on which call failed.
- Extraction fails all the way: the canned "give me a moment", turn saved for retry and flagged.
- Extraction worked but the reply call fails all the way: code already knows the next step, so it sends the pre-written wording for that step instead of the canned message.
- The reply fails an enforced check: one regenerate, then the same pre-written wording ([reply checks](reply-checks-and-allowed-facts.md)).
- Every rung is recorded in the [turn trace](turn-traces-and-event-log.md).

## Risks
- Claude outage or a low rate-limit tier during the demo: top up and test limits early, the canned reply covers the rest. See [risks](../risks.md).
