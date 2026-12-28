---
title: Redacted logs, signed webhooks, secrets in env, candidate text as data
status: proposed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md, ../investigations/claude-api-for-extraction.md, ../investigations/observability-tools.md]
settings: [log_message_bodies]
---
# Redacted logs, signed webhooks, secrets in env, candidate text as data

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** structured JSON logs with hashed phone numbers and no message bodies at info level. Twilio's `RequestValidator` on every webhook. Secrets in Railway variables and an ignored `.env`. Candidate text wrapped as untrusted data in prompts.
- **Why:** GDPR, the AEPD's record on fines and our [WhatsApp boundary](whatsapp-boundary.md) rule. Reviewers will ask, and these controls are cheap.
- **Basis:** Evidence for the signature check and prompt-injection advice ([Twilio sandbox](../investigations/twilio-sandbox-limits.md), [Claude API note](../investigations/claude-api-for-extraction.md)), Judgment for the logging rules.
- **What would change it:** a client data agreement allowing an observability service.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Redacted structured logs, signature check, secrets in env** | Covers the common review questions; no extra service | Debugging needs the database, not logs | Ours |
| B. Plain logs | Easy debugging | Personal data in logs | Never with real data |
| C. Add a hosted tool | Great visibility | Another processor of personal data | The pilot, with a data agreement: Sentry plus Langfuse, chosen 28 Dec ([observability tools](../investigations/observability-tools.md)) |

## Chosen and why
**A.**
- `log_message_bodies` is off. The transcript lives in the database, behind login, not in logs.
- Phone numbers are hashed in logs. No document file names or ID numbers in logs, ever.
- The signature is checked against the exact public URL (Evidence). A failed check returns 403 and stores nothing.
- Prompt injection: candidate text goes inside a clearly marked data block, the model has no tools, and every field is validated in code (Evidence).
- No real candidate data anywhere in the repo, per the working rules.

**For production:** suggest an observability service only if the client signs a data agreement with it and it processes in the EU. We assumed no agreement, so we chose logs only.

**Analysis lives in the database, not logs:** per-turn reasoning and every event are recorded in `turn_trace` and `event`, under the transcript's login and retention. See [turn traces and event log](turn-traces-and-event-log.md) (agreed 28 Dec).

## Risks
- Low. A missed redaction is caught by a unit test that scans log output for phone-number patterns. See [risks](../risks.md).
