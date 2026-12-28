---
title: PostHog for tracing model calls, errors and timeouts after the MVP
question: What would a hosted observability tool add on top of our own turn traces, and could PostHog do it for model calls?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/model-timeouts-and-fallback.md, ../decisions/turn-traces-and-event-log.md, ../decisions/logging-security-privacy.md]
supersedes: none
superseded_by: observability-tools.md
---
# PostHog for tracing model calls, errors and timeouts after the MVP

## At a glance
- **Conclusion:** PostHog's AI observability can capture every Claude call automatically, with latency, tokens, cost, errors and stop reason, grouped by turn and conversation, on an EU cloud, with alerts on thresholds. It fits as a pilot add-on, not the MVP, because it's another processor of candidate data and needs a data agreement.
- **Strength:** Moderate. Read from PostHog's public docs on 28 Dec 2026; not tried.
- **Our own `turn_trace` stays the source of truth.** PostHog would add dashboards and alerts we'd otherwise build ourselves (the v2 report page).

## What the docs say (28 Dec 2026)
- **Automatic capture:** a wrapped Anthropic client (`from posthog.ai.anthropic import Anthropic`) sends an `$ai_generation` event per call, with model, latency in seconds, input and output tokens and total cost ([Anthropic install](https://posthog.com/docs/ai-observability/installation/anthropic)).
- **Errors and stop reasons:** the event schema has `$ai_http_status`, `$ai_is_error`, `$ai_error` and `$ai_stop_reason` ([generations](https://posthog.com/docs/ai-observability/generations)). The Anthropic page doesn't confirm every field for its wrapper. Check in a proof of concept.
- **Traces:** pass `posthog_trace_id` per call (one per turn) and `$ai_session_id` (one per conversation). Our own steps (reply checks, regenerate, fallback, stall) can be sent as `$ai_span` events under the same trace.
- **Privacy:** `posthog_privacy_mode` stops message inputs and outputs being sent ([generations](https://posthog.com/docs/ai-observability/generations)).
- **EU hosting:** EU Cloud ingestion at `eu.i.posthog.com` ([Anthropic install](https://posthog.com/docs/ai-observability/installation/anthropic)).
- **Alerts:** threshold ("more than" or "less than"), relative and anomaly alerts on saved insights, sent to email, Slack, Teams or a webhook. Real-time checks need a paid plan; hourly works on lower plans; free orgs get 5 alerts ([alerts](https://posthog.com/docs/alerts)).
- **Error tracking:** a separate product that turns exceptions into issues ([error tracking](https://posthog.com/docs/error-tracking)). Python setup not checked.

## How it would work with our timeouts and retries
| What we'd watch | Built from | Alert, for example | What we'd do |
|---|---|---|---|
| Slow-case latency per step (extraction, reply) | `$ai_latency` by span | Slow-case extraction above 20 s, close to the 30 s timeout | Raise `llm_timeout_seconds`, or lower effort |
| Errors by type (timeout, 429, 529, bad output, refusal) | `$ai_is_error`, `$ai_http_status`, `$ai_stop_reason` | 529s up 50% in an hour | Check Anthropic status; Sonnet fallback is already doing its job |
| Fallback and regenerate rate | Our `$ai_span` events | Fallback rate above 2% | A reply check is too strict, or a prompt regressed |
| Stalled conversations | Our stall events | 3 or more in an hour | Replaces the portal banner with a Slack or email alert to an admin |
| Cost per conversation | `$ai_total_cost_usd` by session | Above 3 cents | Look for prompt growth or retry loops |

## Why not in the MVP
- Another processor of personal data. Under GDPR it needs a data agreement with the client, the same reason the [logging decision](../decisions/logging-security-privacy.md) holds back Sentry and Logfire.
- Our `turn_trace` and the report command already answer the same questions for the demo.

Searched and found nothing: an official Anthropic latency benchmark to set alert thresholds from. Our own latency test and traces would set them.
