---
title: Model timeouts, retries by failure type, Sonnet fallback, then a pre-written reply
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/claude-api-for-extraction.md, ../investigations/observability-tools.md, ../investigations/observability-posthog.md]
settings: [llm_timeout_seconds, llm_max_retries, llm_fallback_model, llm_fallback_budget_share, llm_retry_max_tokens, stalled_turn_retry_minutes]
---
# Model timeouts, retries by failure type, Sonnet fallback, then a pre-written reply

Status: agreed by Byron on 28 Dec 2026, with his changes below (conservative timeouts, per-step timings, retries by failure type, stall rescue, cold cache accepted). The original 5 second version is kept for the history.

## Retries move into our code, Sonnet keeps half the time (29 Dec)
**Status:** Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).

**TL;DR:** the SDK no longer retries anything. Our code does, so every try is counted, traced and inside the 60 seconds, and Haiku can't use up Sonnet's turn.

- **What was wrong:** the SDK's own retry got a fresh 30 seconds. Two slow Haiku tries spent all 60, so Sonnet never ran in exactly the case it's there for. The trace showed one try, not two.
- **Also wrong:** the SDK read a cut-off or refused reply as bad JSON before we saw why it stopped, so "ran out of tokens" and "refusal" never reached their own rung on calls with an enforced schema.
- **Now:** each Haiku try gets at most the time left minus `llm_fallback_budget_share` (0.5). Two timeouts take 30 + 15 seconds and leave Sonnet 15.
- **Sonnet gets exactly one try,** starting with the larger token budget. Before, it got Haiku's full set of retries.
- **429:** we wait as long as the API asks, once, if that fits Haiku's share. No wait given, or a long one: straight to Sonnet, which has its own limit.
- **Token budget raised:** `llm_max_tokens` 1,024 to 2,048, and `llm_retry_max_tokens` 2,048 to 4,096. In our recorded live runs 90 of 1,607 Haiku extraction tries (5.6%) were cut off at 1,024, and the longest good one used 1,573 (Evidence, our cassettes). You pay for tokens used, not for the limit.
- **Not:** keeping the SDK retry with a shorter timeout. The retry would still be missing from the trace and ignore the budget.
- **How we got here:** the code review added up the timeouts and found Sonnet could never run after two slow Haiku tries, which broke the ladder agreed the day before.

## Nothing gets past the ladder (29 Dec)
**Status:** build default, Byron to review.

- **The 30 seconds are for the whole try.** The SDK's timeout starts again with every piece that arrives, so a reply that trickled in could run far past it.
- **No API key** counts as a client error: alert at once, no retry, and the candidate gets the pre-written line. The SDK raises its own plain error for this, which used to crash the turn.
- **Any other error we didn't expect** counts as bad output and goes down the ladder. Only its type is logged, never its text.
- **A turn that still crashes** goes on the stalled-turn retry schedule, so the message is answered without waiting for a restart.

## What was built (29 Dec)
**TL;DR:** the ladder, the holding message and now the stalled-turn retries. The suspected-stall flag and the outage check are not built yet.

| Part | Built as |
|---|---|
| Stall | Extraction fails all the way: "give me a moment" goes out, the state isn't saved, no nudges are planned, and a `stall_retry` due row is written for `stalled_turn_retry_minutes[0]` after the stall (`stall_retry.py`, `conversation.py`) |
| Retry | The scheduler tick reruns the stored message through `run_stored_turn`, with no holding message. If it works, the reply opens with "perdona la espera", the state is saved, nudges are planned again and `system_stalled` clears. If it fails, nothing is sent and the next delay gets a row |
| Give up | After the last delay (1, 5, 15 minutes after the stall), the candidate gets the `system_stalled` flag and nothing more is scheduled. A later turn that works clears the flag. If that turn still can't read the earlier message, `message_not_read` takes its place ([STOP](logging-security-privacy.md#stop-works-without-claude-29-dec)) |
| What the candidate hears | One line on give-up, in their language: "we're having a technical problem, a recruiter will message you" (`stall_gave_up` in fallbacks.yaml). **Final, Byron's call, 29 Dec 2026** |
| No silence nudge | While a stalled turn waits for its retry, no nudge is planned: the stall clears the candidate's pending nudges, since they are waiting on us, not quiet. A retry that works plans nudges from its reply. After giving up there are none either; a recruiter takes over |
| Newer message | Supersedes a waiting retry, so an old message is never answered after a new one |
| Idempotent | The row closes in the turn's save transaction, beside its trace. A rerun of a closed row, or of a message with a working trace, sends nothing (`tests/test_stall_retry.py`) |
| Restart | The same retry path answers a message whose turn a restart cut off ([webhook](twilio-webhook-ack-then-reply.md)) |

**The give-up line (final, Byron, 29 Dec):**
- **Why:** the candidate was told "give me a moment". Silence after that looks like we forgot them. First built as silent, then Byron chose to tell them.
- **Only inside the 24 hour window.** After it, free text isn't allowed, so nothing goes out and the flag does the work.
- **Never twice.** The flag is saved first and the line goes out after. A crash in between loses the line, which is the better mistake. While the flag is on, a second give-up says nothing new.
- **If they wrote again while the last try ran,** no line and no flag: that message gets its own turn.

Still a draft in [open questions](../open-questions.md#twilio-webhook-build-29-dec): delays counted from the stall, not between tries.

## At a glance
- **Decision:** a short ladder on every model call. Haiku with a 30 second timeout and usually 1 retry, all inside 60 seconds. If that fails, Sonnet once. If that fails too, the candidate gets a canned "give me a moment" and the turn is retried later, then flagged if those tries fail as well.
- **Why:** gate 6 says no crash on an LLM timeout or bad output. The SDK default is a 10 minute timeout with 2 retries, far past anything a chat can wait (Evidence, [Claude API note](../investigations/claude-api-for-extraction.md)).
- **Basis:** Evidence for the SDK defaults, Judgment for the timeouts and the ladder.
- **What would change it:** traces showing healthy answers cut off, or people waiting too long.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Short timeout, one retry, Sonnet, canned message** | Bounded wait; always replies; fallback has a different failure profile | Sonnet costs about 20x more (still cents); cache starts cold on the fallback | Live chat, where silence is the worst outcome |
| B. SDK defaults | Nothing to build | A hung call can take minutes, candidate sees nothing | Batch jobs |
| C. Queue and retry later | Survives long outages | Candidate waits with no feedback; more moving parts | Back-office processing |

## Chosen and why
**A.** The ladder as first agreed (the timeout is now 30 seconds, see Byron's direction below):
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

**Byron's direction in the review (28 Dec), replacing the 5 second timeout:**
- **Conservative, not tight.** The aim is that nobody waits so long it feels broken, not the exact average. 5 seconds was a guess (no official latency figures exist) and could cut off a healthy answer, since Haiku's thinking counts toward its output budget.

| Setting | Default | Why |
|---|---|---|
| `llm_connect_timeout_seconds` | 5 | Connection problems show in a second or two: fail fast and retry |
| `llm_timeout_seconds` | 30 (was 5) | Room for a slow but healthy answer |
| `turn_budget_seconds` | 60 | Hard cap on the whole ladder, because 30 s per try times retries and two calls would otherwise reach minutes |
| `holding_message_after_seconds` | 10 | "Un segundo…" once, so a slow turn never feels like silence |

- **Time every step.** The [turn trace](turn-traces-and-event-log.md) records the time of each step and attempt in the turn, except sending, with model, attempt and result. A report command that shows typical and slow-case times per step is not built yet ([roadmap](../roadmap.md)).
- **Retries by kind of failure,** all in our code and inside `turn_budget_seconds` (`llm_max_retries` and `llm_bad_output_retries` set the counts). The SDK's own retries are off.

| Failure | Retry same model | Then |
|---|---|---|
| Connection error or connect timeout | 1 | Sonnet |
| Slow answer (timeout) | 1, with half the time that's left | Sonnet |
| 429 rate limit | 1, after the wait the API asks for, if it fits | Sonnet, which has its own limit |
| 529 overloaded or 5xx | 0 | Sonnet straight away |
| Bad output (schema or Pydantic) | 1, telling it what was wrong | Sonnet |
| Ran out of output tokens | 1, with `llm_retry_max_tokens` | Sonnet |
| Refusal | 0 | Sonnet once, then canned and flagged |
| 400, 401, 402, 403, 404 | 0, a retry fails the same way | Canned plus an alert, no fallback |

- **Stalled conversations.** A pre-written fallback doesn't stop a chat: the candidate answers and the next turn calls the model again. Only an unrecoverable extraction failure does.

| Setting | Default | When it's used |
|---|---|---|
| `stalled_turn_retry_minutes` | 1, 5, 15 | Extraction failed on every attempt. The saved turn is retried on these delays; the agent resumes with "perdona la espera". If all fail, the candidate gets a `system_stalled` flag (not a status), shown as a badge in the portal, with time left in their 24 h window |
| `stall_suspect_hours` | 2 | **[Not built yet](../roadmap.md).** The candidate went quiet this long after a fallback. Flagged "suspected", since a stiff reply may have lost them. Normal nudges still run |
| `outage_stall_threshold` | 3 in an hour | **[Not built yet](../roadmap.md).** Several stalls at once means a system problem. A portal banner first, an admin alert later |

- **Gate fit:** part of gate item 6. Failures, stalls and recoveries are in the traces and events. Hosted tracing and alerts are for the pilot: Sentry for errors and alerts, Langfuse for prompts and evals ([observability tools](../investigations/observability-tools.md)).
- **Cold cache on the fallback: accepted (Byron, 28 Dec).** Prompt caches belong to one model, so Sonnet's first fallback call processes the fixed prompt part (tone guide, examples, rules) from scratch: a fraction of a second slower and a fraction of a cent dearer. After that it stays warm for about 5 minutes, so in an outage only the first fallback is cold. Fallbacks are rare, so we build nothing for it. Rejected: warming Sonnet's cache when Haiku first fails (saves under a second, once), keeping it warm all day (costs money to save almost nothing), a 1-hour cache (only worth it if fallbacks are common). What would change it: traces showing fallbacks are frequent, then warm on first failure.
- **Still to do:** our own latency test (about 60 calls, under $1).
- Every rung is recorded in the [turn trace](turn-traces-and-event-log.md).

## Risks
- Claude outage or a low rate-limit tier during the demo: top up and test limits early, the canned reply covers the rest. See [risks](../risks.md).
