# Technical design

**TL;DR:** one FastAPI service on one always-on Railway service in Amsterdam. Our code runs the conversation as a state machine. Claude only reads messages into fields and words the replies. Twilio's webhook gets a 200 at once and the reply goes out through the REST API afterwards. SQLite and document photos live on a Railway volume. Templates the sandbox can't send go through a simulated sender behind the same interface.

Status: proposed, pending Byron's review. Each choice links to its decision record in [decisions/](decisions/README.md). The conversation itself is in [design.md](design.md), the risks in [risks.md](risks.md).

## Architecture

```mermaid
flowchart LR
  C[Candidate on WhatsApp] <--> T[Twilio WhatsApp sandbox]
  R[Recruiter on phone] --> P
  C --> U

  subgraph Host[Railway service, Amsterdam, always on]
    W[Webhook route<br>signature check, store, 200]
    A[Agent state machine<br>fields, gates, outcomes]
    L[Claude client<br>Haiku 5.5, Sonnet 5.6 fallback]
    S[Sender interface]
    ST[TwilioSender<br>in-window messages]
    SS[SimulatedTemplateSender<br>logs template, category, cost]
    K[Scheduler<br>one-minute tick, test clock]
    U[Upload page<br>single-use link]
    P[Recruiter portal<br>Jinja + HTMX, login]
    CFG[Settings<br>config/*.yaml + Pydantic]
    subgraph Vol[Railway volume]
      DB[(SQLite, WAL)]
      F[Uploaded photos]
    end
  end

  T -- inbound webhook, status callbacks --> W
  W --> DB
  W --> A
  A <--> L
  A --> S
  K --> DB
  K --> S
  S --> ST
  S --> SS
  ST -- REST send --> T
  U --> F
  U --> DB
  P --> DB
  P --> S
  CFG -.-> A
  CFG -.-> K
```

Basis: Judgment, built on the research in [Claude API](investigations/claude-api-for-extraction.md), [Twilio sandbox](investigations/twilio-sandbox-limits.md), [hosting](investigations/hosting.md) and [portal stack](investigations/portal-stack.md) (all 2026-12-27).

## How a message flows

TL;DR: store first, answer Twilio at once, then do the slow work in the background with a per-candidate lock.

1. **Twilio posts the inbound message** to `/webhooks/twilio`.
2. **Signature check.** `RequestValidator` against the exact public URL. A bad signature gets a 403 and nothing else.
3. **Store the message** in `message`, with the Twilio `MessageSid` as a unique key so a retried webhook is ignored.
4. **Return 200 at once,** well inside Twilio's 15 s limit. Everything below runs as a background task.
5. **Take the per-candidate lock,** so two quick messages from one person are handled in order.
6. **Photo or ID number?** Not read, not stored. The reply is the upload link and a short reason ([WhatsApp boundary](decisions/whatsapp-boundary.md)).
7. **Extract call.** A Pydantic model: every field required and nullable, with value, confidence and source text. Haiku gets the schema in its prompt and code validates the reply, since Haiku 5.5 can't enforce a schema this big; the Sonnet fallback gets it enforced by the API. The text is only read if the model finished normally. Candidate text is wrapped as untrusted data.
8. **Validate in code.** Normalise enum casing, check each value against the field rules. The model never decides what is accepted.
9. **State machine picks the next step:** re-ask, ask the next missing field, plan-to-fix, read-back, outcome, upload link or booking list.
10. **Reply call.** A second short call words the chosen step in the candidate's language, under about 300 characters.
11. **Send via REST** through the sender interface. Buttons or lists if `interactive_messages_enabled`, otherwise numbered text.
12. **Status callback** updates the message row (sent, delivered, read, failed). Due items for nudges are created or cleared.

**The failure ladder** for steps 7 and 10 ([timeouts and fallback](decisions/model-timeouts-and-fallback.md)):

```
Haiku 5.5, short timeout ─► fails ─► one retry ─► fails ─► Sonnet 5.6 once ─► fails ─► canned reply
                                                                                       "give me a moment"
                                                                                       turn saved for retry
```
A refusal, a non `end_turn` stop or JSON that fails validation counts as a failure. The canned reply means the candidate never sees silence.

## Other flows

**Upload, verified, booking**
- Qualified ─► WhatsApp sends a single-use signed upload link.
- Upload page: one slot per document, native camera input, type and size checked, EXIF stripped, saved on the volume outside the static folder.
- All required documents in ─► status verified ─► agent sends "now let's book your call" with a list of the next free slots from `call_slots`.
- Candidate taps a slot ─► `booking` row, call reminder due item, booking shown in the portal.

**Candidate nudges**
- Every send or receive rewrites the candidate's due items (silence nudge, window-closing nudge, after-window template, upload reminders).
- The scheduler ticks every minute, sends what is due through the sender interface and marks it done. A restart loses nothing.
- In-window nudges go through `TwilioSender`. After-window templates go through `SimulatedTemplateSender` and show as "simulated" in the portal.
- A test clock lets evals and the demo jump "25 hours later" in seconds.

**Recruiter nudges**
- `recruiter_nudges` become due items too: daily review at 09:00 local, call reminder 15 min before, overdue alert past `rejection_confirm_target_hours`.
- For the demo the recruiter joins the sandbox, so nudges go as free text. Otherwise they use the simulated template sender.

**Rejection batch confirm**
- Not eligible outcomes are saved as drafts. The candidate is told a recruiter will review.
- The portal lists drafts in one batch. The recruiter confirms one or several at once ([human sign-off](decisions/human-sign-off-on-outcomes.md)).
- Confirm ─► notice sent (free in the window, simulated template after it) ─► audit row.

## Data model sketch

```
candidate      id, phone_hash, wa_id, name, country, language, status, stage,
               window_opens_at, keep_me, ready_by, score, created_at
message        id, candidate_id, direction, body, twilio_sid (unique), status, sent_via, created_at
field_value    candidate_id, field, value, confidence, source_text, attempts, flagged
store          id, country, name, lat, lng, supplies_vehicle, shifts
candidate_store candidate_id, store_id, distance_km
booking        id, candidate_id, recruiter_id, slot_start, status
document       id, candidate_id, kind, path, mime, size, uploaded_at, reviewed_by, delete_after
upload_token   token_hash, candidate_id, expires_at, used_at
due_item       id, kind, candidate_id or recruiter_id, due_at, payload, done_at
recruiter      id, name, email, password_hash, phone, muted
portal_session id_hash (sha256 of the cookie's id), username, created_at, revoked_at
memory_item    id, candidate_id, words or message_id, asked, interpretation, field, time_frame,
               status, pinned, flag, created_at, updated_at
turn_trace     id, candidate_id, message_id, step_before, step_after, prompt_version, model,
               fallback, extraction, validation, memory_changes, allowed_facts, reply,
               checks, regenerated, fallback_text, tokens, cost, ms, created_at
event          id, actor, kind, candidate_id, detail, created_at   (replaces audit)
summary        candidate_id, text, flags, generated_at
```
SQLModel tables, so the same models move to Postgres for the pilot ([database](decisions/database-sqlite-sqlmodel.md)). Basis: Judgment.

## Project layout

```
src/screening/
  app.py           FastAPI app, routes wired up, scheduler start
  webhook.py       Twilio webhook and status callbacks
  agent/           state machine, fields, gates, outcomes, summary
  llm/             Claude client, prompts, extraction and reply schemas, failure ladder
  senders/         Sender interface, TwilioSender, SimulatedTemplateSender, render helpers
  scheduler.py     due-items tick
  clock.py         Clock interface: real clock, test clock (stored offset); the only place that reads system time
  portal/          recruiter routes, login, templates/, static/
  uploads/         upload page, token check, image handling
  store/           load and save functions; the only code that touches SQLModel
  db.py, models.py SQLModel engine and tables
  settings.py      loads and validates config/*.yaml
config/            defaults.yaml, stores.yaml, licences.yaml (default, reason, decision link per value)
tests/             unit tests, route tests with TestClient
evals/scenarios/   one YAML file per scenario, plus the simulated-candidate personas
samples/           exported conversations
```
Basis: Judgment ([tooling](decisions/python-tooling-uv-ruff.md)). `agent/` and `llm/` never import FastAPI or the models; they work on Pydantic objects, and a lint check enforces it ([agent logic independent of the framework](decisions/agent-logic-independent-of-framework.md)).

## Decisions behind this design

| Decision | Choice | Link |
|---|---|---|
| Agent architecture | State machine in code, model extracts and words replies | [agent-architecture-state-machine.md](decisions/agent-architecture-state-machine.md) |
| How we call Claude | JSON outputs, two calls per turn | [claude-calls-json-outputs-two-step.md](decisions/claude-calls-json-outputs-two-step.md) |
| Timeouts and fallback | Short timeout, one retry, Sonnet, canned reply | [model-timeouts-and-fallback.md](decisions/model-timeouts-and-fallback.md) |
| Twilio webhooks | Acknowledge at once, reply via REST | [twilio-webhook-ack-then-reply.md](decisions/twilio-webhook-ack-then-reply.md) |
| Web framework | FastAPI | [web-framework-fastapi.md](decisions/web-framework-fastapi.md) |
| Recruiter portal UI | Jinja templates + HTMX, one CSS layer | [portal-ui-htmx.md](decisions/portal-ui-htmx.md) |
| Database | SQLite on the volume, via SQLModel | [database-sqlite-sqlmodel.md](decisions/database-sqlite-sqlmodel.md) |
| Hosting | One always-on Railway service in Amsterdam, Fly.io as fallback | [hosting-railway-always-on.md](decisions/hosting-railway-always-on.md) |
| Sending and the sandbox gap | One sender interface, simulated templates, test clock | [sender-interface-and-simulated-templates.md](decisions/sender-interface-and-simulated-templates.md) |
| Buttons and lists | Interactive, numbered text fallback behind a setting | [interactive-messages-with-text-fallback.md](decisions/interactive-messages-with-text-fallback.md) |
| Scheduler | In-app tick over a due-items table | [scheduler-in-app-due-items.md](decisions/scheduler-in-app-due-items.md) |
| Document uploads | Files on the volume, behind login, single-use links | [document-upload-storage.md](decisions/document-upload-storage.md) |
| Portal login | Password plus signed session cookie | [portal-login-password-session.md](decisions/portal-login-password-session.md) |
| Settings | YAML in config/ with Pydantic, changed only by a push (no database overrides) | [settings-yaml-pydantic.md](decisions/settings-yaml-pydantic.md) |
| Evals and tests | pytest with YAML scenarios, simulated candidate opt-in | [evals-pytest-yaml-scenarios.md](decisions/evals-pytest-yaml-scenarios.md) |
| Logging, security, privacy | Redacted structured logs, signature check, secrets in env | [logging-security-privacy.md](decisions/logging-security-privacy.md) |
| Python tooling | Python 3.14, uv, ruff, pytest, src layout | [python-tooling-uv-ruff.md](decisions/python-tooling-uv-ruff.md) |

## Pilot upgrade path
**Future stack, as planned:** Django on managed Postgres in the EU (Supabase by default, or the client's cloud), the same Jinja and HTMX portal, the agent unchanged, turns in a worker, uploads in a private bucket, Sentry for errors and alerts, Langfuse for prompts and evals. Full table in the [database decision](decisions/database-sqlite-sqlmodel.md#future-stack-as-planned). The rules that keep these moves cheap are in [coding rules](coding-rules.md).

**The order is fixed, because the first two block the third:**
```mermaid
flowchart LR
  P[1. Postgres in the EU] --> W[3. Queue and worker]
  B[2. Photos to a private bucket] --> W
  V[Railway volume attaches to one service only] -.blocks.-> W
```
- Postgres in the EU, photos in a private bucket with signed links. **These come first:** a worker is a second Railway service, and a Railway volume attaches to one service only, so the worker can't reach the SQLite file or the uploaded photos on the web service's volume.
- Then a queue and worker for turns and nudges, so a web restart drops nothing. Both moves happen together, about 1 to 2 days for the scheduler side: job logic, the due-items table, the clock and tests carry over, only the in-app tick is replaced ([scheduler](decisions/scheduler-in-app-due-items.md#moving-to-c-later)).
- Then consider Django for the web and back office (admin, auth, Spanish UI), with turns in the worker. The agent logic has no framework imports, so only routes and admin change ([web framework](decisions/web-framework-fastapi.md#long-term-path-django-becomes-the-likely-pick-byron-28-dec)). Step by step: Django alongside FastAPI on the same database, Django admin replaces SQLAdmin, the portal's templates and HTMX port to Django views, then the webhook, then the storage functions ([agent logic independent of the framework](decisions/agent-logic-independent-of-framework.md)).
- A production WhatsApp sender with real templates, after Meta business verification.
- SSO for recruiters.
