# Technical design

**TL;DR:** one FastAPI service on one always-on Railway service in Amsterdam. Our code runs the conversation as a state machine. Claude only reads messages into fields and words the replies. Twilio's webhook gets a 200 at once and the reply goes out through the REST API afterwards. SQLite lives on a Railway volume. Templates the sandbox can't send go through a simulated sender behind the same interface.

**Built, except** recruiter nudges, Twilio's status callback and tappable list messages. Those are marked "designed only" below and sit on the [roadmap](roadmap.md). The Railway deploy is prepared, not run.

Status: agreed, with later changes noted in each decision. Each choice links to its decision record in [decisions/](decisions/README.md). The conversation itself is in [design.md](design.md), the risks in [risks.md](risks.md).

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
    U[Upload page<br>secret link, no login]
    P[Recruiter portal<br>Jinja + HTMX, login]
    CFG[Settings<br>config/*.yaml + Pydantic]
    subgraph Vol[Railway volume]
      DB[(SQLite, WAL)]
      F[Uploaded photos]
    end
  end

  T -- inbound webhook --> W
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

1. **Twilio posts the inbound message** to `/twilio/whatsapp`.
2. **Signature check** against the exact public URL. A bad signature gets a 403 and nothing else.
3. **Store the message** in `message`, with the Twilio `MessageSid` as a unique key so a retried webhook is ignored.
4. **Return 200 at once,** well inside Twilio's 15 s limit. Everything below runs as a background task.
5. **Take the per-candidate lock,** so two quick messages from one person are handled in order.
6. **Photo or ID number?** A file is never opened, and is deleted from Twilio. A typed ID number is cut out before the message is stored. The reply says why, and that documents go through a secure link later ([WhatsApp boundary](decisions/whatsapp-boundary.md)).
7. **Extract call.** A Pydantic model: every field required and nullable, with value, confidence and source text. Haiku gets the schema in its prompt and code validates the reply, since Haiku 5.5 can't enforce a schema this big; the Sonnet fallback gets it enforced by the API. The text is only read if the model finished normally. Candidate text is wrapped as untrusted data.
8. **Validate in code.** Normalise enum casing, check each value against the field rules. The model never decides what is accepted.
9. **State machine picks the next step:** re-ask, ask the next missing field, plan-to-fix, read-back or outcome.
10. **Reply call.** A second short call words the chosen step in the candidate's language, under about 300 characters. Code checks it before it goes out ([reply checks](decisions/reply-checks-and-allowed-facts.md)).
11. **Send via REST** through the sender interface. Up to 3 buttons if `interactive_messages_enabled`, otherwise text.
12. **Save** the state, the reply, the trace and the summary, and plan the next nudges. Designed only: Twilio's status callback (delivered, read, failed later).

**The failure ladder** for steps 7 and 10 ([timeouts and fallback](decisions/model-timeouts-and-fallback.md)):

```
Haiku 5.5, short timeout ─► fails ─► one retry ─► fails ─► Sonnet 5.6 once ─► fails ─► canned reply
                                                                                       "give me a moment"
                                                                                       turn saved for retry
```
A refusal, a non `end_turn` stop or JSON that fails validation counts as a failure. The canned reply means the candidate never sees silence.

## Other flows

**Upload, verified, booking (built)**
- Qualified ─► WhatsApp sends a secret upload link, when `PUBLIC_BASE_URL` is set. It closes once every document is in.
- Upload page: one slot per document, native camera input, size checked, then every photo is redrawn as a new JPEG, which drops EXIF and anything hidden in the file. Saved on the volume outside the static folder.
- All required documents in ─► an `uploads_done` due item in the same transaction ─► status verified ─► agent sends "now let's book your call" with the next free times from `call_slots`. A restart in between loses nothing.
- Candidate answers in their own words ─► the extract call says which row they mean ─► code checks it against their words, and asks again if they disagree ─► `booking` row, call reminder due item, booking shown in the portal. A unique constraint on country and time decides who gets it.

**Candidate nudges (built)**
- Every turn rewrites the candidate's due items (silence nudge, window-closing nudge, after-window template). Uploads, booking and the optional questions are chased the same way, each switched per stage in `reprompt_enabled_by_stage`.
- The scheduler ticks every minute, sends what is due through the sender interface and marks it done. A restart loses nothing.
- Every message goes out through `send_safely`. For a made-up sample candidate (`is_sample`) it stops there: the message is stored as "Sample, not sent" and no sender is called.
- In-window nudges go through `TwilioSender`. After-window templates go through `SimulatedTemplateSender` and show as "simulated" in the portal.
- A test clock lets evals and the demo jump "25 hours later" in seconds.

**Recruiter nudges (designed only)**
- `recruiter_nudges` become due items too: daily review at 09:00 local, call reminder 15 min before, overdue alert past `rejection_confirm_target_hours`.
- For the demo the recruiter joins the sandbox, so nudges go as free text. Otherwise they use the simulated template sender.

**Recruiter sign-off (built, one draft at a time)**
- Not eligible outcomes are saved as drafts. The candidate is told a recruiter will review. The portal's **To review** tab lists them, longest wait first ([human sign-off](decisions/human-sign-off-on-outcomes.md)).
- Confirm ─► `sign_off` row saved ─► notice sent (free in the window, simulated template after it) ─► the row says how it went.
- Overturn ─► `sign_off` row and the new status saved together. Nothing is sent.
- An answer changed after a decision puts them back on the list. Keep, overturn or confirm ─► a new `sign_off` row for the next round, and the flag clears.
- A failed notice keeps them on the list. Try again ─► sent once more, same decision. I've told them ─► settled, nothing sent. Both go in `event` with who and when.
- Someone who writes after the notice goes back on the list too. `follow_up` in `after_outcome.py` does it at the end of the turn, and picks what they hear.
- A notice that was cut off stays on the list too. Send again ─► look in Twilio's log ─► a page with the answer ─► the recruiter sends it, or marks that it arrived.
- One decision per round: it takes the same per-candidate lock as a turn, and candidate plus round is unique. A page opened before the candidate's latest message or answers can't decide.

## Data model

The tables that exist, in [`models.py`](../src/screening/models.py):

| Table | What it holds |
|---|---|
| `candidate` | One person: phone, status, reason, ready-by, flags, and the agent's full state as JSON. The filter columns are copies of that state |
| `message` | Every message in and out, unique per Twilio id, with how it was sent |
| `candidate_store` | Stores in reach, distance, chosen or not |
| `summary` | The recruiter summary, as text and JSON |
| `turn_trace` | One row per turn: step before and after, model attempts with tokens and timings, checks that failed |
| `event` | Status changes, logins, skipped nudges, cost alerts |
| `due_item` | Nudges and retries waiting for the scheduler |
| `sign_off` | A row per recruiter decision: who, when, why, the answers they saw, and what happened to the notice |
| `portal_session` | Recruiter logins, so a session can be ended on the server |
| `job_checkpoint`, `test_clock` | Last catch-up run, and the demo clock's offset |

- Stores and recruiters live in `config/`, not in tables.
- `upload_link`: a random nonce and the hash of the token, never the link itself. `document`: which document, and the photo's random stored name. `booking`: one call per candidate, unique per country and time.
- SQLModel tables, so the same models move to Postgres for the pilot ([database](decisions/database-sqlite-sqlmodel.md)). Basis: Judgment.

## Project layout

```
src/screening/
  run.py           one command: migrations, then the app
  seed.py          seven made-up candidates for an empty database
  agent/           state machine, gates, extraction and reply schemas, reply checks, wording, summary
  llm/             prompts, the Claude calls and the failure ladder
  conversation.py  one message from stored to answered
  inbound.py       reads Twilio's webhook, and catches up on missed messages
  sending.py       the sender interface and the simulated templates
  twilio_api.py    signature check and the real Twilio sender
  scheduler.py     due-items tick (nudges); stall_retry.py retries stalled turns
  sign_off.py      a recruiter confirms or overturns a not eligible draft
  clock.py         real clock and test clock; the only place that reads system time
  web/             FastAPI app, webhook route, recruiter portal, login, templates/, static/
  store/           load and save functions; the only code that queries the database
  db.py, models.py engine and tables
  settings.py      loads and validates config/*.yaml
  evals/           the scenario runner
config/            one YAML file per area (value, reason and decision link per setting), messages/
migrations/        Alembic
tests/             unit tests, route tests with TestClient
evals/             scenarios/ (one YAML file each), booking_phrases.yaml (how people answer about
                   the call) and cassettes/ (recorded model calls)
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

## Built to extend
The core is small, and these seams let the [roadmap](roadmap.md) plug in without a rewrite:
- Every tunable value is a setting in `config/`.
- Every turn is traced, so hosted monitoring and reports can sit on top.
- One sender interface, so a real WhatsApp number replaces the simulated templates.
- The agent has no web or database code, so the framework and the database can change under it.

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
