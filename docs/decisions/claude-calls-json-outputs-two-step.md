---
title: Call Claude with JSON outputs, in two steps per turn
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/claude-api-for-extraction.md]
settings: [llm_max_tokens, llm_schema_in_prompt_calls, llm_price_usd_per_million_tokens, max_cost_per_screening_usd]
---
# Call Claude with JSON outputs, in two steps per turn

Status: agreed by Byron on 28 Dec 2026, option A, in the technical decisions review. Updated 28 Dec 2026, Byron's call after the first live run: the extraction schema goes to Haiku in the prompt and code checks it (see [Update: extraction schema in the prompt](#update-extraction-schema-in-the-prompt)).

## At a glance
- **Decision:** each turn makes two calls. First a call with a Pydantic model as its JSON schema extracts fields. (Since 29 Dec we send the schema with `messages.create()` and check the reply ourselves: the SDK's `messages.parse()` reads the text before we can see it was cut off or refused, see [timeouts and fallback](model-timeouts-and-fallback.md).) Code then decides the next step. A second short call words the reply for that step.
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
- Every schema field required and nullable. A value outside the allowed list counts as bad output and is tried again.
- Parse only when `stop_reason` is `end_turn`. Anything else counts as a failure.
- Thinking is on by default and counts toward `max_tokens`, so `llm_max_tokens` defaults to 2,048 (raised from 1,024 on 29 Dec: 5.6% of recorded extraction tries were cut off).
- Don't change `temperature` (400 on Haiku), no prefill, read content blocks by type.
- Candidate text is wrapped as untrusted data and the model gets no tools (see [logging and privacy](logging-security-privacy.md)).
- Prompt caching on the system prompt. Caches are per model, so a fallback starts cold. Cost stays in cents either way.

**Updated after the [agent architecture](agent-architecture-state-machine.md) was agreed (28 Dec):**
- **Call 1, extract** also returns side remarks (notes and questions) and memory updates (add, update or resolve by item id).
- **Call 2, reply** gets the cached tone guide, the memory, the chat, the [allowed facts](reply-checks-and-allowed-facts.md) and the step, and returns `text`, `asks`, `language` and `acknowledges`. Code runs the reply checks; on an enforced fail, one regenerate (a rare third call).
- **Why two calls matters more now:** code picks the step between the calls, so the reply can be given exactly the right facts and checked against that step. One call (option B) couldn't.
- **Watch in evals:** the bigger extraction schema may lower Haiku accuracy, and thinking counts toward `llm_max_tokens`. It did need raising, from 1,024 to 2,048 (29 Dec).
- **Cost:** about 1.6 cents per conversation on Haiku FINAL-RUN, measured in live runs. The $0.008 in the options table was the estimate before that.

## Update: extraction schema in the prompt
**TL;DR:** Haiku 5.5 can't enforce a schema as big as ours, so for the extract call the main model gets the schema written into its instructions, and our Pydantic model checks the reply. The reply call and the Sonnet fallback still get it enforced. Agreed by Byron on 28 Dec 2026.

**What happened (Evidence, live calls on 28 Dec):**
- The first live eval run got a 400 on every extract call: "too many parameters with union types (28 ... limit: 16)". The reply call worked.
- Why: enforced JSON outputs compile the schema into a grammar. On Haiku 5.5 and older models that grammar is capped at 16 fields that can be null, plus a size limit ([structured outputs docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/earlier-models.md)). Every extraction field can be null on purpose, because one message answers only one or two of them.
- Grouping the fields into small sub-objects got past the 16 limit but hit the size limit: "The compiled grammar is too large". Dropping whole groups still failed.
- Sonnet 5.6 accepts the full schema enforced.
- The unit tests never caught it, because they fake the model.

**Options measured on 4 real messages (Evidence):**

| Option | Valid | Speed | Cost per call | Per screening (about 20 turns) |
|---|---|---|---|---|
| **A. Schema in Haiku's prompt, checked by our code** | 4 of 4 | About 2.3 s | About $0.0007 | About 1.6 cents FINAL-RUN |
| B. Sonnet 5.6 for extraction, enforced | 4 of 4 | About 3.1 s | About $0.016 | About 32 cents |
| C. Cut the schema to fit | Not tried in full | n/a | n/a | n/a. It loses fields we need, and still failed on size |

**Chosen: A.** I chose it because it keeps the agreed model, cost and speed, and the safety net we already built covers the one new risk (a malformed reply).
- How it works: `llm_schema_in_prompt_calls` lists the calls that send their schema in the prompt (default: extract). Only the main model does this. The reply is checked with the same Pydantic `Extraction`, so a bad shape counts as bad output.
- Bad output: one retry on Haiku, told what was wrong, then Sonnet 5.6 with the schema enforced.
- First live call through the real gateway: ok on the first try, 3.2 s, every field read correctly.
- Each attempt now records its input and output tokens, so a live run can add up its own cost.

**What would change it:** if the live evals show Haiku's bad-output rate is high (retries slow turns down), move extraction to Sonnet (option B), or wait for a Haiku that enforces bigger schemas.

**How we got here:**
- Planned fix: group the fields under the 16 limit. The live probe showed a second, size limit.
- Shrinking the schema in other ways also failed, so the choice became "who enforces the shape": the API on Sonnet, or our code on Haiku.

## Cost limit per screening

Status: Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).

**TL;DR:** a screening may spend up to $1 on Claude calls (`max_cost_per_screening_usd`). Past that, evals fail the run, and a live chat carries on but logs `cost_limit_reached` and flags the candidate for a recruiter.

- **I chose a $1 limit because** a screening measures about 1.6 cents FINAL-RUN (the table above), so $1 never touches a normal chat and only catches runaway retry loops or prompt growth. Byron's call. Basis: Judgment on Evidence (the measured cost).
- **How spend is counted:** each attempt records input, output, cache read and cache write tokens. `agent/cost.py` turns them into dollars with `llm_price_usd_per_million_tokens` (Claude API list prices, Dec 2026: Haiku 5.5 $0.10 in, $0.50 out; Sonnet 5.6 $2.00 in, $10.00 out; cache reads 0.1 times input, cache writes 1.25 times). A model missing from the table pays the dearest listed price, so spend can only be overstated.
- **In evals:** every scorecard line shows the run's spend, and a run over the limit fails even when every check passes. Replayed calls recorded without token counts count as zero.
- **At runtime:** after each turn, spend is summed from the candidate's stored turn traces. The first time it passes the limit, the candidate gets the `cost_limit_reached` flag (shown in the portal) and a `cost_limit_reached` event with the spend and the limit, no message text. It fires once, never on later turns.
- **Not:** stopping the conversation at the limit. A candidate must never hit a dead end because of our costs. A recruiter decides what to do.
- **Would change if:** real traffic shows normal screenings near the limit (raise it), or a loop runs up real money before a recruiter looks (add an alert, or stop model calls and hand over to canned wording).

**How we got here:**
- Byron set the $1 limit. The runtime behaviour (flag, don't stop) started as a Judgment and he agreed it on 29 Dec, provisionally, while he reviews it on the decisions page.

## Risks
- Haiku returns JSON that doesn't match (schema not enforced on the main model for extract): Pydantic check, one retry with feedback, then Sonnet enforced. The rate shows in each attempt's result code.
- Model misreads a field: Pydantic validation, a read-back confirm and a re-ask, plus [wording variants](evals-with-claude-as-baseline.md) in evals. See [risks](../risks.md).
