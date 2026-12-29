---
title: Which one hosted observability tool to add for the pilot, Sentry, Logfire or PostHog
question: For a WhatsApp screening agent on FastAPI and the Anthropic SDK, which single hosted tool best covers errors, model call tracing, step latency and alerts for the pilot, and could one replace the others?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/logging-security-privacy.md, ../decisions/turn-traces-and-event-log.md, ../decisions/model-timeouts-and-fallback.md, ../decisions/evals-pytest-yaml-scenarios.md]
supersedes: none
superseded_by: none
---
# Which one hosted observability tool to add for the pilot

## At a glance
- **Suggest Sentry if** the biggest pilot risk is a silent failure (a background turn crashes and a candidate gets no reply) and we want to hear about it in Slack within minutes. **Suggest Logfire if** the main pilot work is tuning (timeouts, cost, prompts) and someone will write SQL over spans. **Suggest PostHog only if** the client already uses it or wants product analytics on the recruiter portal.
- **We assumed** silent failures matter more than ad hoc analysis, and that our own `turn_trace` and `event` tables already give us the funnel and the tuning numbers. **So we chose Sentry** (Team plan, EU region in Frankfurt), with message text never sent.
- **One of these three is enough.** All three cover errors, traces and alerts well enough for a pilot. Running two or three would duplicate the same spans to more processors of candidate data. The owner's view holds.
- **Plus Langfuse, chosen by Byron on 28 Dec.** Langfuse does a different job (prompt versions, scores, eval runs) and has no error tracking, so it joins Sentry rather than replacing it. Split the spans so nothing is stored twice: Sentry gets errors, our own step timings and alerts; Langfuse gets the Claude calls and scores. Message text off in both, EU regions, a data agreement for each. About $29 plus about $143 a month at pilot volume. See [also considered: Langfuse](#also-considered-langfuse) and [evals in pytest](../decisions/evals-pytest-yaml-scenarios.md). Judgment.
- **Not in the MVP.** Any hosted tool is another processor of candidate data and needs a data agreement with the client.
- **Strength:** Moderate. Read from public docs and pricing pages on 28 Dec 2026, none tried. Volumes are our estimate.

## Why observability at all, and why not now
**TL;DR:** once real candidates use it, failures happen in a background task nobody is watching. Our trace tables record them, but nobody gets told.

### Why it's needed once real candidates use it
- **Silent failures.** The reply runs after the webhook has already answered Twilio ([webhook decision](../decisions/twilio-webhook-ack-then-reply.md)). A crash there leaves the candidate with no reply and no error anyone sees. Judgment.
- **Timeout tuning.** `llm_timeout_seconds` (30) and `turn_budget_seconds` (60) were set conservatively without official latency figures ([timeouts decision](../decisions/model-timeouts-and-fallback.md)). Real slow-case times per step should set them. Judgment.
- **Cost.** About 400,000 model calls a month at pilot scale. Retry loops or prompt growth show up as cost per conversation. Judgment.
- **Drop-off.** Which step loses candidates. Our event table already answers this; see the funnel row below.

### Why it's not in the MVP
- **Assignment scope.** The brief asks for a working agent and recruiter tool, not an ops stack.
- **Data agreement.** Any hosted tool processes candidate data under GDPR and LFPDPPP and needs a client DPA ([logging decision](../decisions/logging-security-privacy.md)).
- **Our own traces cover the demo.** `turn_trace` and `event` hold per-step timings, errors, fallbacks, tokens and cost ([trace decision](../decisions/turn-traces-and-event-log.md)).

### Built so it can be added without changing the core
- The trace tables and per-step timings already exist. A hosted tool reads the same steps as spans.
- **The Anthropic SDK now emits OpenTelemetry spans itself**, one per request, with model, tokens, `stop_reason`, `error.type` and request id, and **no prompt or reply text by default** (`metadata_only`). It also takes a `conversation_id` (Evidence, [Anthropic SDK OTel](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk), [span reference](https://platform.claude.com/docs/en/api/opentelemetry/spans), 28 Dec 2026).
- So adding a tool is mostly one `init` call plus an exporter, and switching tools later is cheap. Judgment.

## Comparison
**TL;DR:** Sentry wins on errors and price, Logfire on querying spans, PostHog on product analytics we mostly don't need.

| Criterion | Sentry | Logfire | PostHog |
|---|---|---|---|
| 1. Python and FastAPI errors | Best in class: grouping, releases, stack traces | Good: exceptions grouped into issues, reopen on recurrence | Works: ASGI middleware, issues, younger product |
| 2. Anthropic call tracing | Auto integration: model, tokens, cost, prompts optional; Conversations view by conversation id. OTLP ingest in development | `instrument_anthropic` captures full text, no off switch. Use the SDK's own OTel spans instead (metadata only). OTel native | Wrapped client: latency, tokens, cost, trace and session ids, privacy mode. OTel endpoint too |
| 3. Our own step spans | Yes, custom spans in traces | Yes, best fit: OTel spans, SQL over everything | Yes, as `$ai_span` events, less natural for non-model steps |
| 4. Alerts | Issue and metric alerts; free plan email only; Team adds Slack, webhook, limited anomaly | SQL query alerts; free plan email only, 10 alerts, every 10 min; Team adds Slack, webhook, every 5 min | Threshold, relative and anomaly; email, Slack, webhook; free 5 alerts; real time needs Scale |
| 5. Funnels and portal analytics | No product analytics. Has session replay (not checked) | None | Best: server-side events, funnels, session replay |
| 6. Privacy | EU region Frankfurt; self-serve DPA with SCCs; inputs and outputs off switch; self-host heavy (16 GB RAM, FSL licence) | EU region Netherlands; DPA in the terms on every plan; client-side scrubbing; self-host Enterprise only | EU Cloud Frankfurt; DPA on request via generator; privacy mode; self-host MIT hobby, no support |
| 7. Cost, demo and pilot | $0 and about $29 a month | $0 and about $49 a month | $0 and about $105 to $450 a month |
| 8. Setup and lock-in | `sentry_sdk.init`, under an hour; medium lock-in (own SDK, OTLP option) | `logfire.configure`, under an hour; low lock-in (plain OTel) | `posthog` client plus wrapper, about an hour; medium lock-in (own event schema) |

Sources for each cell are listed under [Evidence](#evidence-by-tool). Setup times are Judgment.

### Cost workings
**TL;DR:** at pilot scale every tool's free span allowance nearly fits; the real price is the plan that unlocks Slack alerts.

- **Our volume (Assumption):** 10,000 candidates x 20 turns = 200,000 turns, 400,000 model calls a month. About 10 spans per turn (webhook, turn, extract, model call, validate, reply, model call, checks, Twilio send, database) = about 2 million spans. Database auto-instrumentation could triple that.
- **Sentry:** 5M spans included on every plan, so 2M to 6M spans costs $0 to about $2 extra. Developer is free but 1 user and email alerts. Team $29 a month ($26 annual) for Slack and more users (Evidence, [Sentry pricing](https://sentry.io/pricing/)).
- **Logfire:** 10M records included. Personal is free but hard-capped, 1 seat, email alerts only. Team $49 a month, then $2 per extra million (Evidence, [Pydantic pricing](https://pydantic.dev/pricing)).
- **PostHog:** 100,000 AI events free, then $0.00035 each. 400,000 generations = about $105. If our step spans also bill as AI events (not confirmed), add up to about $350. Funnel events (about 100,000) fit the free 1M (Evidence for prices, [PostHog pricing](https://posthog.com/pricing); Assumption for span billing).
- **Demo scale:** a few hundred turns. All three are free.

## Pros, cons and best for
**TL;DR:** all three are capable. The difference is what each is best at.

| Tool | Pros | Cons | Best for |
|---|---|---|---|
| **Sentry** | Strongest error tracking; Anthropic auto-instrumented with text off; spans included free up to 5M; EU in Frankfurt, same city as our Fly machine; self-serve DPA | Custom metric alerts less flexible than SQL; anomaly detection limited on Team; free plan is 1 user | Knowing fast when something breaks |
| **Logfire** | OTel native, Python first, made by the Pydantic team; SQL over every span makes "slow-case extraction time last hour" one query; DPA already in the terms | Its Anthropic integration can't drop message text, so we'd use the SDK's spans; error tracking less mature; Slack alerts need $49 Team; no self-host below Enterprise | Tuning and ad hoc questions over traces |
| **PostHog** | Funnels, cohorts and session replay; good AI observability; anomaly alerts; MIT self-host | Costliest at pilot scale for model events; error tracking younger; real-time alerts need a $750 add-on; product analytics duplicates our event table | Product analytics, if the client wants it |

## Can one replace the others?
**Yes. One tool covers what the pilot needs.**
- **Errors, traces, latency and alerts:** Sentry or Logfire alone covers all four. They overlap on most of it (Judgment).
- **Funnels:** our `event` table and report command already give drop-off by step, Spain vs Mexico and time to qualify, from exact state rather than inferred events ([trace decision](../decisions/turn-traces-and-event-log.md)). So PostHog's main strength is mostly a duplicate here (Judgment).
- **Is a funnel tool useful for a WhatsApp flow?** Drop-off by step is genuinely useful (which question or the upload step loses people). But there's no browser, no clicks and no pages, so a product analytics tool adds charts, not new data (Judgment).
- **Portal analytics and replay:** a handful of recruiters, so little to learn. Replay would also record candidate data on screen and need masking. Skip for the pilot (Judgment).
- **Running all three:** three processors, three DPAs, the same spans sent three times. Redundant, as the owner said.

## How Sentry would plug into our design
**TL;DR:** one trace per turn, ids that point back to our tables, no message text, alerts set from our existing settings.

### Traces and ids
```
turn (root span)  attrs: turn_id, conversation_id, step_before, step_after, prompt_version, country, lang
 |- extract        -> anthropic.messages.create (SDK span: model, tokens, stop_reason, error.type)
 |- validate
 |- reply          -> anthropic.messages.create
 |- checks         (one attr per check fired, shadow fires included)
 |- regenerate / fallback  (only when they run)
 '- twilio_send
scheduler jobs (nudge, stalled retry) = their own traces, tagged with conversation_id
```
- **Ids:** `conversation_id` and `turn_id` are our opaque UUIDs, never phone numbers. Pass `conversation_id` to the SDK, which writes `gen_ai.conversation.id` (Evidence, [Anthropic SDK OTel](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk)).
- **Both ways:** store the trace id on the `turn_trace` row, so a Sentry trace and our row point at each other.
- **One source of model spans:** use either Sentry's Anthropic integration or the SDK's own spans, not both, or each call shows twice.

### Privacy mode
- `send_default_pii=False`, gen AI inputs and outputs off (`data_collection` in SDK 3.x, `include_prompts=False` before) (Evidence, [Sentry Anthropic](https://docs.sentry.io/platforms/python/integrations/anthropic/)).
- Anthropic SDK left at `metadata_only`. No request bodies from the Twilio webhook. A `before_send` hook drops anything matching a phone pattern, reusing the log redaction test.
- EU org on `de.sentry.io`. DPA accepted and listed in the client's processor register before any real data flows.

### Settings we'd add (proposal, needs a decision)
`observability_enabled` (off), `observability_dsn` (secret), `observability_trace_sample_rate` (1.0 at pilot volume), `observability_send_content` (off, and not switchable without a new decision).

### Alerts tied to our settings
| Alert | Threshold | Tied to |
|---|---|---|
| New or reopened exception | Any, to Slack | Gate 6, no crash |
| Slow-case extraction or reply time | Above 20 s over an hour | `llm_timeout_seconds` 30 |
| Whole turn time | Above 45 s | `turn_budget_seconds` 60 |
| Stalled conversations | 3 or more in an hour | `outage_stall_threshold` |
| Fallback or regenerate rate | Above 2% over an hour | Sonnet fallback, reply checks |
| 400, 401, 402 or 403 from Anthropic | Any, at once | The "canned plus an alert" row in the timeouts decision |
| Twilio send failures | Any 5 in 10 min | Candidate gets no reply |
| Cost per conversation | Above 3 cents | Retry loops, prompt growth |

Thresholds are starting points (Judgment). Our own latency test and pilot traces would set them.

## Also considered: Langfuse
- **What it is:** open-source LLM observability, OTel based. Takes the Anthropic SDK through OpenTelemetry instrumentation (Evidence, [Langfuse Anthropic](https://langfuse.com/integrations/model-providers/anthropic)).
- **Licence and hosting:** MIT except the `ee` folders (Evidence, [LICENSE](https://github.com/langfuse/langfuse/blob/main/LICENSE)). Self-host needs Postgres, ClickHouse, Redis and S3 storage, a lot for one Fly machine (Evidence, [self-hosting](https://langfuse.com/self-hosting)). EU cloud region.
- **Cost:** a unit is each trace, observation or score. About 8 units a turn = 1.6M units, about $143 a month on Core ($29 plus overage) (Evidence for prices, [Langfuse pricing](https://langfuse.com/pricing); Assumption for units per turn).
- **Verdict:** better than all three for prompt work (evals, prompt versions, scores), but no error tracking. It would be a second tool, not the one (Judgment).
- **Update, 28 Dec:** Byron chose it as that second tool, beside Sentry, once Langfuse was planned for the pilot evals. The pair splits by job, so it doesn't go against "one of the three is enough".

## Evidence by tool
All read on 28 Dec 2026.
- **Sentry:** [pricing](https://sentry.io/pricing/), [Anthropic integration](https://docs.sentry.io/platforms/python/integrations/anthropic/), [AI agent monitoring](https://docs.sentry.io/product/insights/ai/agents/), [data storage location](https://docs.sentry.io/organization/data-storage-location/), [EU region GA](https://docs.sentry.io/changelog/data-storage-location-in-germany-is-generally-available/), [DPA](https://sentry.io/legal/dpa/), [OTLP](https://docs.sentry.io/concepts/otlp/), [alerts](https://docs.sentry.io/product/alerts/), [self-hosted](https://develop.sentry.dev/self-hosted/).
- **Logfire:** [pricing](https://pydantic.dev/pricing), [Anthropic integration](https://pydantic.dev/docs/logfire/integrations/llms/anthropic/), [keeping content out](https://pydantic.dev/docs/logfire/instrument/python/llm-content-capture/), [scrubbing](https://pydantic.dev/docs/logfire/how-to-guides/scrubbing/), [data regions](https://pydantic.dev/docs/logfire/manage/data-regions/), [alerts](https://pydantic.dev/docs/logfire/observe/alerts/), [issues](https://pydantic.dev/docs/logfire/observe/issues/), [compliance and DPA](https://pydantic.dev/docs/logfire/deploy/compliance/).
- **PostHog:** [pricing](https://posthog.com/pricing), [Anthropic install](https://posthog.com/docs/ai-observability/installation/anthropic), [error tracking](https://posthog.com/docs/error-tracking), [Python errors](https://posthog.com/docs/error-tracking/installation/python), [error alerts](https://posthog.com/docs/error-tracking/alerts), [alerts](https://posthog.com/docs/alerts), [server-side events](https://posthog.com/docs/product-analytics/capture-events), [GDPR](https://posthog.com/docs/privacy/gdpr-compliance), [self-host](https://posthog.com/docs/self-host). Earlier lean note: [PostHog for tracing](observability-posthog.md).
- **Anthropic SDK:** [OTel setup](https://platform.claude.com/docs/en/manage-claude/opentelemetry/sdk), [span reference](https://platform.claude.com/docs/en/api/opentelemetry/spans).

## Searched and found nothing
- Whether Sentry's Anthropic integration records `stop_reason`. The SDK's own span does.
- Whether Sentry's free Developer plan can accept the DPA.
- Whether Sentry metric alerts can fire on a custom span attribute (for example check fire rate). The alerts page doesn't say.
- Whether Logfire prices or shows cost for Anthropic calls from the SDK's own spans.
- Whether PostHog bills `$ai_span` events at the AI observability rate.
- Which alert channels PostHog's free plan allows.
- Sentry session replay limits on the free plan (not checked, since we'd skip replay).
- An official Anthropic latency benchmark to set thresholds from (same gap as the [PostHog note](observability-posthog.md)).
