---
title: Redacted logs, signed webhooks, secrets in env, candidate text as data
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md, ../investigations/claude-api-for-extraction.md, ../investigations/observability-tools.md, ../investigations/observability-posthog.md]
settings: [public_base_url, max_request_body_bytes, missed_message_max_tries]
---
# Redacted logs, signed webhooks, secrets in env, candidate text as data

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended.

**Signature check built (29 Dec):** Twilio's documented HMAC-SHA1 over the full URL plus the sorted POST fields, in `twilio_api.py`, tested against Twilio's own published example. Written out rather than taken from the `twilio` package's `RequestValidator`: it's a few lines, and the package was only needed for this. The URL is the one the proxy forwarded (uvicorn's proxy headers), or `public_base_url` when set. A failed check returns 403, stores nothing and logs only the URL without its query, never the fields. The account SID and auth token come only from `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`.

**Tightened after the security review (29 Dec, Byron to review):**
- **No access log.** A portal search puts the candidate's name in the URL, and uvicorn logs every URL. Railway keeps its own request log, so check what it shows before real candidates use the portal.
- **httpx logs warnings only.** Its info lines hold Twilio URLs, with the account SID and phone numbers in them.
- **Request bodies stop at `max_request_body_bytes` (64 KB).** Anyone can post to the webhook and the login, and the signature can only be checked once the body is read, so a huge body could fill the server's memory. The bytes are counted as they arrive, since the length header can be missing or wrong.

## STOP works without Claude (29 Dec)
**TL;DR:** a clear "stop messaging me" is read by code, so it holds when Claude is down or misreads it. Compliance fix on 29 Dec 2026, Byron to review.

| What they send | What happens |
|---|---|
| A clear form as the whole message: "STOP", "baja", "dame de baja", "unsubscribe" and the others under `any_step` in [config/common_answers.yaml](../../config/common_answers.yaml) | Saved in the same step as the message itself, at any point in the chat and after any outcome. No Claude call. Nudges and retries are cancelled, consent to keep their details goes to no, and they get one goodbye |
| A longer one ("ya tengo trabajo, no me escribáis más") | Claude reads it. If Claude is down, they get "one moment", the message is retried, and no nudge goes out in between |
| Claude still down after the last retry | A recruiter is flagged to read it. Still no nudges |
| Anything after STOP | Read and saved, never answered |

- **Saved with the message, not by its turn,** so it holds if the turn crashes, the app restarts, or the message is found too late to answer.
- **A reply already being written is dropped** when STOP arrives, so the goodbye is the last thing they get.
- **Left off the list** because it can be an answer or mean less than "stop everything": "no", "para", "alto", "cancelar", "ya no", "no me interesa".
- **No unread message is skipped.** If they send a longer opt-out while Claude is down and then write again, every message nobody could read is read when Claude is back, oldest first, for an opt-out only, even if what they send next is a tap on an old button. Until all are read, no nudge or call reminder goes out and the candidate is flagged `message_not_read`.
- **A message Claude can never read is left to a recruiter** after `missed_message_max_tries` (3) more turns (default taken, Byron to review). The flag stays, we stop trying, and the chat carries on. It may have been an opt-out, so no nudge, call reminder or template goes out until they write something we can read.
- **STOP while an outcome is being worked out again** keeps the last outcome they heard ([outcomes](outcomes-and-statuses.md)).
- **The portal shows it.** The list and the candidate page say "Asked us to stop" with the date, and the page says the app won't message them again. Where a rejection notice would go, it says why it can't. So a recruiter can spot a STOP sent by mistake.
- **No way back in by chat yet.** Someone who said STOP by mistake has to be picked up by a recruiter. A way back in is on the [roadmap](../roadmap.md#2-next-features).

## How we got here (28 Dec)
- **Byron's question:** start with plain logs (B) to make debugging easier, then move to A?
- **Answer:** no need. Everything worth debugging is already in the database: the transcript, each turn's trace and every event. The portal shows the transcript; traces and events are read in the database. Logs only add errors.
- **Agreed:** A from the start, so there's never a moment where personal data sits in logs.
- **No switch for message text (29 Dec, Byron to review):** the plan had a `log_message_bodies` setting for local debugging. No code ever read it, so it's removed: the transcript already answers those questions, and a switch like that can end up on in a deploy.

## At a glance
- **Decision:** plain text logs with no message text and no candidate's name or number. Twilio's signature checked on every webhook. Secrets in Railway variables and an ignored `.env`. Candidate text wrapped as untrusted data in prompts.
- **Why:** GDPR, the AEPD's record on fines and our [WhatsApp boundary](whatsapp-boundary.md) rule. Reviewers will ask, and these controls are cheap.
- **Basis:** Evidence for the signature check and prompt-injection advice ([Twilio sandbox](../investigations/twilio-sandbox-limits.md), [Claude API note](../investigations/claude-api-for-extraction.md)), Judgment for the logging rules.
- **What would change it:** a client data agreement allowing an observability service.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Redacted logs, signature check, secrets in env** | Covers the common review questions; no extra service | Debugging needs the database, not logs | Ours |
| B. Plain logs | Easy debugging | Personal data in logs | Never with real data |
| C. Add a hosted tool | Great visibility | Another processor of personal data | The pilot, with a data agreement: Sentry plus Langfuse, chosen 28 Dec ([observability tools](../investigations/observability-tools.md)) |

## Chosen and why
**A.**
- Message text is never logged, and no setting turns it on. The transcript lives in the database, behind login, not in logs.
- Candidates' phone numbers are never logged. The database keeps a hash beside each one, made with the secret `PHONE_HASH_KEY`, which upload links use too. The app won't start without it (29 Dec): the old fallback key was in the repo, so anyone could have reversed a hash. No document file names or ID numbers in logs, ever.
- The signature is checked against the exact public URL (Evidence). A failed check returns 403 and stores nothing.
- Prompt injection: candidate text goes inside a clearly marked data block, the model has no tools, and every field is validated in code (Evidence). Angle brackets in the message, the history and the memory are escaped, so nobody can type a closing tag and write outside the block (29 Dec).
- No real candidate data anywhere in the repo, per the working rules.

**For production:** suggest an observability service only if the client signs a data agreement with it and it processes in the EU. We assumed no agreement, so we chose logs only.

**Analysis lives in the database, not logs:** per-turn reasoning and every event are recorded in `turn_trace` and `event`, to be deleted with the transcript (deletion isn't built yet). See [turn traces and event log](turn-traces-and-event-log.md) (agreed 28 Dec).

## Risks
- Low. Webhook tests check that the test number and message never show up in the logs. Nothing scans every log line for phone numbers. See [risks](../risks.md).
