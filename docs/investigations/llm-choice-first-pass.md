---
title: LLM choice, first pass
question: Which LLM should run the screening agent?
date: 2026-12-26
strength: Weak
status: superseded
feeds_decisions: [../decisions/llm-choice.md]
supersedes: none
superseded_by: llm-neutral-comparison.md
---
# LLM choice, first pass

> Superseded by [llm-neutral-comparison.md](llm-neutral-comparison.md). Kept so the change of mind is visible.

## At a glance
- **Question:** Which model should run the agent?
- **Answer:** This pass picked Claude Haiku 5.5, but the brief given to the research agent leaned toward Anthropic, so the result isn't neutral.
- **Changed in the build:** nothing directly. It led to the neutral re-run, which feeds [llm-choice.md](../decisions/llm-choice.md).
- **Confidence:** Weak. A biased brief, and OpenAI and Gemini structured output docs weren't read.
- **Open on site:** none. Handled in the neutral comparison.

## Why it was superseded
- The brief to the research agent framed the question around Claude, so it compared alternatives to a pick already made.
- It went deep on Anthropic docs and only skimmed the others.
- It flagged the EU data problem but didn't weigh it against vendors that do offer EU processing.
- A neutral comparison was run with the same questions for every vendor.

## Conclusions that still hold
- Cost doesn't decide it. Small-tier models cost a few dollars a week at 1K candidates. (Strong, [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing), [OpenAI pricing](https://developers.openai.com/api/docs/pricing))
- Anthropic's own API has no EU inference region, only "us" and "global". (Strong, [Claude data residency](https://platform.claude.com/docs/en/manage-claude/data-residency))
- Schema-enforced output can still miss in rare cases and doesn't enforce string lengths, so we validate in code. (Strong, [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs))
- No credible independent benchmark covers Spain or Mexico Spanish in chat. Our own eval is the evidence. (Moderate, search came up empty)

## Reasoning
- The useful parts were the cost sizing and the EU gap. Both carried over to the neutral note.
- The pick itself wasn't trusted because of how the question was framed.

## Assumptions
- **Assumption:** about 12 turns and a few thousand tokens per conversation. Why: short WhatsApp messages, plus extra for Spanish. On-site: count real tokens from the eval scripts. Carried into the neutral note.

## Sources
- [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing), accessed 2026-12-26, Haiku and Sonnet prices.
- [Claude models overview](https://platform.claude.com/docs/en/models/overview), accessed 2026-12-26, latency tiers and retirement dates.
- [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), accessed 2026-12-26, schema enforcement and its limits.
- [Claude data residency](https://platform.claude.com/docs/en/manage-claude/data-residency), accessed 2026-12-26, no EU region on the direct API.
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing), accessed 2026-12-26, GPT-6 Luna prices.
- [Gemini pricing](https://aistudio.google.com/docs/pricing), accessed 2026-12-26, Flash-Lite prices.
