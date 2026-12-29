# Risks

**TL;DR:** the risks that could sink the demo are a slow model call against Twilio's 15 s limit, the model misreading fields, and running out of time. Each has a fallback already in the design. One has already happened: WhatsApp blocked the replies from our number, so the demo runs on a web chat. Claude's rate limits still need a quick test, and Railway is live with a few checks left (list at the bottom).

Likelihood and impact are Judgment. The basis column says what the risk itself rests on. The design they protect is in [technical-design.md](technical-design.md).

## Risk list

| Risk | Likelihood | Impact | Fallback | Decision | Basis |
|---|---|---|---|---|---|
| Model call too slow for Twilio's 15 s webhook limit | Medium | High | Return 200 at once, reply via REST | [Webhook](decisions/twilio-webhook-ack-then-reply.md) | Evidence, [Twilio sandbox](investigations/twilio-sandbox-limits.md) |
| Model misreads fields | Medium | High | Pydantic validation, read-back confirm, re-ask; evals with wording variants | [Claude calls](decisions/claude-calls-json-outputs-two-step.md) | Judgment |
| Haiku 5.5 returns enums in the wrong case or breaks the schema (the extraction schema is too big for it to enforce, so it is sent in the prompt) | Medium | Medium | Every field required and nullable, read only on `end_turn`, Pydantic check, one retry, then Sonnet with the schema enforced | [Claude calls](decisions/claude-calls-json-outputs-two-step.md) | Evidence, [Claude API](investigations/claude-api-for-extraction.md) |
| Claude outage or rate limit during the demo | Low | High | Sonnet fallback, canned reply; top up and test limits early | [Fallback](decisions/model-timeouts-and-fallback.md) | Evidence, [Claude API](investigations/claude-api-for-extraction.md) |
| New account sits on an unpublished evaluation-tier rate limit | Medium | Medium | Top up early, run a burst test on day one | [Fallback](decisions/model-timeouts-and-fallback.md) | Evidence, [Claude API](investigations/claude-api-for-extraction.md) |
| Prompt cache is per model, so the Sonnet fallback starts cold and slower | Certain | Low | Accept it; fallback is rare and still cents | [Fallback](decisions/model-timeouts-and-fallback.md) | Evidence, [Claude API](investigations/claude-api-for-extraction.md) |
| Twilio refuses our quick-reply buttons | Low | Medium | The same question goes out as plain text; `interactive_messages_enabled` turns buttons off; test when WhatsApp goes live | [Buttons and lists](decisions/interactive-messages-with-text-fallback.md) | Judgment |
| WhatsApp blocks replies from our number: Twilio accepts them, and they never arrive. **Happened on 29 Dec** (error 63051) | Certain | High | The demo runs on a web chat with the same agent. A real client needs a verified business and number | [Web chat for the demo](decisions/web-chat-for-the-demo.md) | Evidence, our live test |
| A client's WhatsApp number gets blocked too, which stops all screening | Low | High | Verify the business first, follow the policy (no ID numbers or photos in chat), build delivery status callbacks so we'd notice | [Going live](decisions/web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs) | Judgment |
| Templates after the window can't really send: none are approved, and no template sender is built | Certain | Medium | Simulated sender, labelled in the portal; test clock | [Sender](decisions/sender-interface-and-simulated-templates.md) | Evidence, [Twilio sandbox](investigations/twilio-sandbox-limits.md) |
| Server asleep or restarted | Low | High | Always-on Railway service (Hobby, sleeping off); messages stored before processing; restart-safe scheduler; catch-up job for messages missed while down | [Hosting](decisions/hosting-railway-always-on.md) | Evidence, [hosting](investigations/hosting.md) |
| Restart mid-turn kills the background task | Low | Low | Message is already stored; replay unanswered messages on start-up | [Webhook](decisions/twilio-webhook-ack-then-reply.md) | Judgment |
| Single volume is lost | Low | Low | Only synthetic test data lives there; production moves the database to managed Postgres and photos to a bucket, off the volume (Byron, 28 Dec). Turn on Railway's volume backups if the plan has them. `uv run screening-seed` brings back seven sample candidates, but real demo chats would need running again | [Database](decisions/database-sqlite-sqlmodel.md) | Evidence, [hosting](investigations/hosting.md) |
| Railway platform outage during review (8 h on 19 May 2026) | Low | Medium | Twilio stores messages and the catch-up job processes them; Fly.io as a straight swap | [Hosting](decisions/hosting-railway-always-on.md) | Evidence (third-party), [Railway vs Fly](investigations/hosting-railway-vs-fly.md) |
| Phone camera capture varies; some browsers ignore `capture` | Medium | Low | Falls back to the file picker; test on a real iPhone and Android | [Uploads](decisions/document-upload-storage.md) | Evidence, [portal stack](investigations/portal-stack.md) |
| Licence photos leak (most sensitive data we hold) | Low | High | Links that close once the required photos are in, photos seen only behind login, EXIF stripped, outside static, deleted after `retention_months` (not built yet, see the next row) | [Uploads](decisions/document-upload-storage.md) | Judgment |
| We launch before deletion works, so photos and records are kept longer than the "up to 12 months" we promise | High if skipped | High | Must be done before any real candidate uses this, first on the [roadmap's compliance list](roadmap.md#compliance-must-be-done-before-launch) (Byron, 29 Dec). Until then, synthetic data only | [Keep-me question](decisions/talent-pool-keep-me-question.md) | Judgment |
| Portal looks plain to a reviewer | Medium | Medium | Design pass on the queue and candidate card | [Portal UI](decisions/portal-ui-htmx.md) | Judgment |
| Running out of time before hand-in | Medium | High | Core-first gate; the [roadmap](roadmap.md) stays parked | [Architecture](decisions/agent-architecture-state-machine.md), [core first](decisions/core-first-gate.md) | Judgment |
| Demo video runs long or a live step fails on camera | Medium | Medium | Script it to about 5 min, record against the test clock, keep a backup recording | [Sender](decisions/sender-interface-and-simulated-templates.md) | Judgment |

## Day-one checks

Each takes under an hour and turns a weak-evidence risk into a known.

1. **Claude rate limits.** Top up, then fire a burst of parallel calls on Haiku 5.5 and Sonnet 5.6. Note the tier and any 429s.
2. **Railway setup.** The checks are in [open questions](open-questions.md#live-checks-still-to-do).

**When WhatsApp goes live:** get to a yes or no question on a real phone, tap a button, and check the answer is read right. Then time a message's round trip from send to 200.
