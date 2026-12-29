---
title: Which LLM
status: agreed (demo), proposed (production)
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/llm-neutral-comparison.md, ../investigations/llm-choice-first-pass.md, ../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: [llm_model, llm_fallback_model]
---
# Which LLM

## At a glance
- **Decision:** The demo uses Claude Haiku 5.5 on the direct API with synthetic data. Production is undecided and depends on the client's data terms and the eval.
- **Why:** Haiku is fast and cheap for short chats. Production needs a signed DPA, retention terms and EU hosting, which only the client can settle.
- **Basis:** Evidence from a neutral comparison, Judgment for the demo pick.
- **What would change it:** Client preference, DPA terms, or a model scoring better on our eval.

## Decision
- Model name lives in config (`llm_model`), so swapping to another Claude model is one line, plus its price if it isn't listed yet (`llm_price_usd_per_million_tokens`).
- If a call fails twice, fall back to Sonnet 5.6 (`llm_fallback_model`). "Fail" covers failed validation, timeouts, API errors and refusals; the full ladder is in [timeouts and fallback](model-timeouts-and-fallback.md).
- Production shortlist:
  - Claude Haiku 5.5 on Bedrock EU or Vertex eu
  - GPT-6 Luna on Azure EU Data Zone
  - Gemini 3.5 Flash-Lite on Vertex eu
- With no client preference, default to Haiku on Bedrock EU.
- Any production pick is gated on a signed DPA, retention terms and passing the eval.

## Suggest X if Y

| If the client... | Suggest |
|---|---|
| Already runs on AWS | Claude Haiku 5.5 on Bedrock EU |
| Already runs on Azure or has a Microsoft deal | GPT-6 Luna on Azure EU Data Zone |
| Already runs on Google Cloud | Gemini 3.5 Flash-Lite on Vertex eu, or Haiku on Vertex eu |
| Needs zero data retention AND EU processing | Ask each EU-hosted vendor for zero retention terms |
| Needs zero retention, EU processing not required | Claude direct API with a zero data retention agreement |
| Has no preference | Haiku on Bedrock EU |

It looks like the client has no stated cloud, so we went with Haiku direct for the demo and Haiku on Bedrock EU as the production default.

## Options considered
See [the neutral comparison](../investigations/llm-neutral-comparison.md). An earlier first pass leaned toward one vendor and is superseded.

## What would change it
- The client's cloud, DPA and retention terms.
- Another model beating Haiku on our eval at similar cost.
