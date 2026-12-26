---
title: LLM choice, neutral comparison
question: Which LLM should run the screening agent for the demo and in production, judged the same way across vendors?
date: 2026-12-26
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/llm-choice.md, ../decisions/evals-with-claude-as-baseline.md]
supersedes: llm-choice-first-pass.md
superseded_by: none
---
# LLM choice, neutral comparison

## At a glance
- **Question:** Which model for the demo, and which for production with real EU and Mexican candidate data?
- **Answer:** Claude Haiku 5.5 on the direct API for the demo with synthetic data. Production is open, between three EU-processing options, decided by the client's data terms and our eval.
- **Changed in the build:** model name in config, schema-enforced output plus our own validator, an eval suite that can run any shortlisted model.
- **Confidence:** Moderate. Prices and features are from vendor docs. No independent Spanish chat benchmark exists, and cloud price lists weren't fetched.
- **Open on site:** the client's hosting, DPA and retention requirements.

## Conclusions
- Cost doesn't decide it. Small tiers cost about USD 20 to 90 a week at 10K candidates. (Strong, [Claude](https://platform.claude.com/docs/en/about-claude/pricing), [OpenAI](https://developers.openai.com/api/docs/pricing), [Gemini](https://aistudio.google.com/docs/pricing))
- Data location, retention terms and a signed DPA decide production. (Moderate, judgment)
- Anthropic's own API has no EU option. Claude in the EU means Bedrock EU or Vertex `eu`, at about 10% extra. (Strong, [Claude data residency](https://platform.claude.com/docs/en/manage-claude/data-residency), [Bedrock](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock))
- OpenAI models on Azure's EU Data Zone keep processing inside the EU Data Boundary. (Strong, [Microsoft Learn](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/deployment-types))
- OpenAI keeps abuse-monitoring logs up to 30 days by default. Zero retention needs approval. (Strong, [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data))
- Claude and OpenAI enforce the output schema, but both can still fail on a refusal or token limit. Gemini silently strips length limits and rejects complex schemas. So we validate every reply in code. (Strong, [Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), [OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs), [Gemini](https://aistudio.google.com/docs/structured-output))
- No vendor is proven better at Spanish code-switching in chat. (Moderate, [Artificial Analysis Spanish](https://artificialanalysis.ai/models/multilingual/spanish), [La Leaderboard](https://arxiv.org/abs/2507.00999))

## Shortlist for production
| Option | Why it's on the list |
| --- | --- |
| Claude Haiku 5.5 on Bedrock EU or Vertex `eu` | Same model as the demo, enforced schema |
| GPT-6 Luna on Azure EU Data Zone | Same price tier, EU Data Boundary |
| Gemini 3.5 Flash-Lite on Vertex `eu` | EU multi-region, weaker schema enforcement |

## Reasoning
- Re-ran with the same questions for each vendor, after the first pass leaned toward Anthropic ([llm-choice-first-pass.md](llm-choice-first-pass.md)).
- The demo uses synthetic candidates only, so data location doesn't matter there and the existing account is quickest.
- With price this low, the things that can block a launch are legal: where data is processed, how long it's kept, and a signed DPA.
- With no trusted Spanish benchmark, the eval suite is the evidence. Claude is the baseline, and expected answers are written by us, not copied from model output.
- Searched for an independent benchmark of Spanish code-switching in chat. Found none.
- Mistral's EU endpoint is an option, but its schema enforcement couldn't be verified (docs 404).

## Assumptions
- **Assumption:** about 28,000 cached input, 5,000 fresh input and 2,500 output tokens per conversation. Why: short messages and a shared system prompt. On-site: log tokens from the eval runs.
- **Assumption:** Claude on Bedrock or Vertex EU costs list price plus 10%. Why: stated premium, cloud price lists not fetched. On-site: check the cloud price list.
- **Assumption:** vendor pages are claims, not compliance. Why: nothing here proves GDPR or Mexican law compliance. On-site: signed DPAs and legal advice in both countries.

## Sources
- [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing), accessed 2026-12-26, Haiku and Sonnet prices.
- [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), accessed 2026-12-26, schema enforcement and limits.
- [Claude data residency](https://platform.claude.com/docs/en/manage-claude/data-residency), accessed 2026-12-26, only "us" and "global".
- [Claude in Amazon Bedrock](https://platform.claude.com/docs/en/build-with-claude/claude-in-amazon-bedrock), accessed 2026-12-26, EU regions and the 10% premium.
- [Claude on Google Cloud](https://platform.claude.com/docs/en/build-with-claude/claude-models-on-google-cloud/google-managed), accessed 2026-12-26, Vertex `eu` multi-region.
- [Claude model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations), accessed 2026-12-26, Haiku 5.5 retirement no sooner than 2027-10-07.
- [OpenAI pricing](https://developers.openai.com/api/docs/pricing), accessed 2026-12-26, GPT-6 Luna and regional processing.
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), accessed 2026-12-26, strict mode limits.
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data), accessed 2026-12-26, 30-day log retention.
- [Microsoft Learn, deployment types](https://learn.microsoft.com/en-us/azure/ai-foundry/foundry-models/concepts/deployment-types), updated 2026-08-12, EU Data Zone.
- [Gemini pricing](https://aistudio.google.com/docs/pricing), accessed 2026-12-26, Flash-Lite prices and 2027 rises.
- [Gemini structured output](https://aistudio.google.com/docs/structured-output), accessed 2026-12-26, partial schema enforcement.
- [Mistral regional inference](https://docs.mistral.ai/inference/regional-inference), accessed 2026-12-26, EU endpoint.
- [Artificial Analysis, Spanish](https://artificialanalysis.ai/models/multilingual/spanish), no snapshot date, large models only.
- [La Leaderboard](https://arxiv.org/abs/2507.00999), 2025, Spanish-language benchmark.
