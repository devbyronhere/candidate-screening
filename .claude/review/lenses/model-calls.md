# Lens: model-calls

How Claude is called in `src/screening/llm/`, and whether code (not the model) decides what happens next.

**Rules to read:**
- [claude-calls-json-outputs-two-step.md](../../../docs/decisions/claude-calls-json-outputs-two-step.md), including its "Update: extraction schema in the prompt"
- [model-timeouts-and-fallback.md](../../../docs/decisions/model-timeouts-and-fallback.md), [llm-choice.md](../../../docs/decisions/llm-choice.md)
- [reply-checks-and-allowed-facts.md](../../../docs/decisions/reply-checks-and-allowed-facts.md), [turn-traces-and-event-log.md](../../../docs/decisions/turn-traces-and-event-log.md)

## Mandate

- **The model reads and words. Code decides.** Call 1 extracts fields, code picks the next step, call 2 words the reply for that step. A change that lets model output pick the step, set a status, compute a date, build a button, list or link, or skip a reply check is a finding.
- **Schema shape.** Every field is required and nullable; enum casing is normalised in code. Haiku can't enforce our extraction schema, so extract sends the schema in the prompt (`llm_schema_in_prompt_calls`) and Pydantic checks the result. The reply call and the Sonnet fallback get it enforced. A schema change that pushes the reply call past the 16 nullable field grammar limit, or sends an enforced schema to Haiku for extract, fails live and never in unit tests.
- **stop_reason.** Parse only on `end_turn`. `max_tokens`, `refusal` or anything else counts as a failure and goes down the ladder. Content blocks are read by type, not by index (thinking blocks come first).
- **The failure ladder.** Per call: main model, retries by failure type (`llm_max_retries` for network and timeouts, `llm_bad_output_retries` for bad output), `llm_fallback_model` for exactly one try, then the last rung. All retries are in our code (`max_retries=0` on the SDK client), and each main-model try leaves `llm_fallback_budget_share` of the time for the fallback. Extract failing all the way gives the canned `hold` message, saves the turn for retry and flags it. Reply failing all the way sends the pre-written wording for the step from `config/messages/`. Check every rung is reachable and that a failure on one rung doesn't skip the next.
- **Budget.** The whole ladder fits inside `turn_budget_seconds`. Each try uses `llm_timeout_seconds` and `llm_connect_timeout_seconds`, never the SDK default. A new retry loop that ignores the remaining budget is a finding: name how long the worst case now takes.
- **API rules for Haiku 5.5.** No `temperature` (400 on Haiku), no prefill. Thinking counts toward `max_tokens`, so a lower `llm_max_tokens` or `llm_retry_max_tokens` can starve the answer.
- **Everything tunable is a setting.** Model ids, effort, max tokens, timeouts and retries come from `settings.py` and `config/defaults.yaml`. A literal model id or token count in `llm/` is a finding.
- **Prompt caching.** The system prompt and tone guide carry `cache_control` (see `llm/caller.py`). Anything per turn placed before the cached block (a timestamp, the candidate's name) breaks the cache on every call.
- **Tokens and cost per attempt.** Each attempt, including retries and the fallback, records model, tokens in and out, and time in the turn trace. A path that drops usage on a failed attempt undercounts cost.
- **Cost per conversation.** A change that adds a call per turn, moves a call to the fallback model by default, or grows the prompt a lot changes the cost in the decision. Say by roughly how much.
- **Only `llm/` imports the Anthropic SDK.** CI checks this, so only report a workaround (a dynamic import, a client passed in from elsewhere).

## Report

Name the model response that breaks it.

Good:
```
- **bug** `src/screening/llm/caller.py:181` - claude-calls-json-outputs-two-step.md: a `max_tokens` stop is parsed instead of treated as a failure. When Haiku's thinking uses most of `llm_max_tokens`, the truncated JSON is parsed, Pydantic fills nothing, and the turn re-asks a question the candidate already answered instead of moving to the fallback.
```

Not a finding: "consider adding more retries".
