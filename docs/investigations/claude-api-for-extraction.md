---
title: Claude API for field extraction and replies
question: How should the agent call Claude to extract fields reliably, reply fast, and fall back safely?
date: 2026-12-27
strength: Strong
status: settled
feeds_decisions: [../decisions/agent-architecture-state-machine.md, ../decisions/claude-calls-json-outputs-two-step.md, ../decisions/model-timeouts-and-fallback.md, ../decisions/evals-pytest-yaml-scenarios.md, ../decisions/logging-security-privacy.md, ../decisions/reply-checks-and-allowed-facts.md]
supersedes: none
superseded_by: none
---
# Claude API for field extraction and replies

## At a glance
- **Question:** what call pattern gives reliable structured extraction plus a short reply, inside Twilio's limits, with a working fallback?
- **Answer:** JSON outputs (`messages.parse()` with a Pydantic model), not forced tool use. Two calls per turn: extract, then code decides, then write the reply. Short timeouts, one retry, then Sonnet, then a canned message.
- **Cost:** about $0.008 per 20-turn conversation on Haiku 5.5, about $0.15 on Sonnet 5.6.
- **Confidence:** Strong on the API facts, Moderate on one call vs two (judgment).

## Conclusions
- **JSON outputs constrain the answer to our schema,** and `parse()` validates it (Strong, [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)). On Haiku 5.5 the guarantee is weaker: make every field required and nullable, normalise enum casing in code, only parse on `stop_reason == "end_turn"` (Strong, [earlier models](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/earlier-models), [troubleshooting](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting)).
- **Forced tool use would break the fallback:** Sonnet 5.6 rejects forced `tool_choice` with a 400 (Strong, [pricing, tool table](https://platform.claude.com/docs/en/about-claude/pricing)).
- **Haiku 5.5 quirks:** thinking is on by default and counts toward `max_tokens` (give about 1,024); changing `temperature` returns a 400; no prefill; read blocks by type (Strong, [reduce latency](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-latency)).
- **SDK defaults are dangerous here:** 10 minute timeout, 2 retries. Set a few seconds and one retry (Strong, [Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python), [errors](https://platform.claude.com/docs/en/api/errors)).
- **Rate limits:** the Start tier gives 4,000 requests a minute per model; new accounts may begin on a lower, unpublished evaluation tier; $5 minimum top-up (Strong, [rate limits](https://platform.claude.com/docs/en/api/rate-limits)).
- **Spanish:** Haiku 5.5 scores 98.1% of English on Global-MMLU; set the reply language in the prompt. Nothing official on Spain vs Mexico Spanish (Moderate, [multilingual](https://platform.claude.com/docs/en/build-with-claude/multilingual-support)).
- **Prompt injection:** wrap candidate text as data, state an untrusted-input policy, give the model no tools, validate every field in code (Strong, [jailbreaks](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks)).
- **Caching:** 512 token minimum, reads at 0.1x on Haiku, 5 minute default lifetime (Strong, [caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)).
- **Evals:** the Batch API is 50% off but only suits single-turn tests and grading; simulated conversations run with the async client (Strong, [batch](https://platform.claude.com/docs/en/build-with-claude/batch-processing)).

## One call or two per turn
| | One call (extract and reply) | Two calls (extract, then reply) |
|---|---|---|
| Speed | One round trip | Two |
| Cost | Lower | About 1.5x input, still pennies |
| Reliability | The reply can run ahead of the code's decision | Code decides between them, so the reply matches the flow |
| Evals | Mixed | Extraction tested on its own |

## Cost per 20-turn conversation
| | Haiku 5.5 | Sonnet 5.6 |
|---|---|---|
| With caching | about $0.008 | about $0.15 |
| Without | about $0.014 | about $0.28 |

## Risks
- Gaps over 5 minutes expire the cache (cheap either way).
- Caches are per model, so a Sonnet fallback starts cold.
- Unpublished evaluation-tier limits could throttle a live demo: top up and test early.
- Harmless text can occasionally be refused: treat a refusal like a failure and fall back.

## Sources
All accessed 2026-12-27, linked inline above. Also [models overview](https://platform.claude.com/docs/en/models/overview).

Searched and found nothing: official latency figures, Spain vs Mexico guidance, whether caches are shared across models, official guidance on one call vs two.
