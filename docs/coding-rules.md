# Coding rules

**Status: in progress.** The core build enforces the rules marked **checked** below; the rest still need a check. Every rule comes from an agreed decision, says how it's enforced, and links its source. CLAUDE.md points here.

## Checked today
| Rule | Check |
|---|---|
| `agent/` and `llm/` never import FastAPI, SQLModel, `models.py`, `db.py` or `store/` | `tests/test_architecture.py` |
| Only `llm/` imports the Anthropic SDK | `tests/test_architecture.py` |
| Every setting has a reason and a decision link that exists, and config matches the settings model | `tests/test_architecture.py`, plus the loader refuses unknown keys |
| No `datetime.now()`, `utcnow()`, `today()` or `time.time()` outside `clock.py` | ruff banned-API rule (TID251) in CI |
| Naive datetimes can't reach the database | `UTCDateTime` column type refuses them; `tests/test_store.py` |
| Migrations match the models | `alembic check` in CI and in `tests/test_store.py` |
| Inbound stored once per Twilio `MessageSid`, so a webhook retry or the catch-up job never runs a turn twice | unique column plus `tests/test_store.py`, `tests/test_twilio.py` ([webhook](decisions/twilio-webhook-ack-then-reply.md)) |
| The webhook checks Twilio's signature against the public URL; a bad one gets 403, stores nothing and logs no body | `tests/test_twilio.py` ([logging and privacy](decisions/logging-security-privacy.md)) |
| The webhook answers before the turn runs; the turn is a plain function on a stored message id that does nothing the second time | `tests/test_twilio.py` ([webhook](decisions/twilio-webhook-ack-then-reply.md)) |
| Media sent in chat is counted, never stored, deleted from Twilio, and always answered | `tests/test_twilio.py` ([WhatsApp boundary](decisions/whatsapp-boundary.md)) |
| Every message to a candidate leaves through `send_safely`, which swaps one with an unfilled placeholder for safe wording | `tests/test_sending.py` ([reply checks](decisions/reply-checks-and-allowed-facts.md)) |
| Twilio's account SID and auth token come only from env vars; tests always use the recording sender | `tests/test_twilio.py` ([sender](decisions/sender-interface-and-simulated-templates.md)) |
| Lists, labels and links built by code; candidate text wrapped as data in prompts | `agent/wording.py`, `llm/prompts.py`, reply checks in `tests/test_checks.py` |
| Lint and format | `ruff check` and `ruff format --check` in CI |
| Types add up, in src, tests, evals and migrations. An ignore names its rule and says why | `pyright` in standard mode, in CI ([tooling](decisions/python-tooling-uv-ruff.md)) |
| A made-up sample candidate is never messaged, and only `send_safely` calls a sender | `tests/test_samples.py` ([sender interface](decisions/sender-interface-and-simulated-templates.md)) |
| Each round of a sign-off gets one decision and at most one notice, however often or by whoever it's clicked, and the notice is the text the page showed. Only the portal's Confirm can send it, or a recruiter sending it again when that failed or was cut off: no bulk or automatic path | `tests/test_sign_off.py` ([human sign-off](decisions/human-sign-off-on-outcomes.md)) |
| Portal login locks a username after repeated wrong passwords; every response sends HSTS | `tests/test_web.py` ([portal login](decisions/portal-login-password-session.md)) |
| Portal sessions live on the server: the cookie holds only a random id, the database only its sha256, and logout, "log out everywhere" and expiry end a session even for a copied cookie | `tests/test_web.py` ([portal login](decisions/portal-login-password-session.md)) |

**TL;DR:** these are the rules that keep the hand-in simple *and* keep the planned moves cheap (Postgres for the pilot, Django later). A rule nobody checks is a wish, so each one names its check.

## Portability: database and framework
| Rule | How it's enforced | Source |
|---|---|---|
| Migrations from day one with Alembic. No `create_all()` outside tests | CI fails if models and migrations differ (`alembic check`) | [database](decisions/database-sqlite-sqlmodel.md) |
| No SQLite-only habits: every column typed with a length, SQLAlchemy types not raw SQLite SQL, timezone-aware UTC times, SQLAlchemy's JSON type, a real primary key on every table | Code review; the Postgres test run below | [database](decisions/database-sqlite-sqlmodel.md) |
| Tests take the database URL from a setting, so the suite can run on Postgres. One CI job on Postgres before the pilot at the latest | CI job | [database](decisions/database-sqlite-sqlmodel.md) |
| `agent/` and `llm/` never import FastAPI, SQLModel or `models.py`; they work on Pydantic objects | ruff banned-imports rule, or a test that fails on the import | [agent logic](decisions/agent-logic-independent-of-framework.md) |
| Only `store/` touches SQLModel: the scheduler, the turns and the portal ask it for rows. The eval runner is the one exception, since it checks what was really saved | `tests/test_architecture.py` fails on the import or a direct session call | [agent logic](decisions/agent-logic-independent-of-framework.md) |
| Scheduled jobs are plain functions that take a row id, keep no in-memory state, and mark the row done in the same transaction as the send, so a rerun sends nothing. Due items live in the database, never only in APScheduler | A test that runs each job twice and checks one send (the stalled-turn retry: `tests/test_stall_retry.py`) | [scheduler](decisions/scheduler-in-app-due-items.md) |
| Every upload read, write and delete goes through one storage module, never direct file paths, so moving photos from the volume to a bucket is swapping one module. This move blocks the pilot worker | Code review; a test that the module is the only code touching the uploads folder | [uploads](decisions/document-upload-storage.md) |

## Other agreed rules
From other decisions, still to be sorted into the tables above with their check:
- Every tunable value is a setting in config/, with its default, reason and decision link. No magic numbers in src/ ([settings](decisions/settings-in-config-admin-panel-after-gate.md)).
- Settings come only from `config/*.yaml`: no database overrides, and environment variables hold secrets only, never settings. The one exception is `PUBLIC_BASE_URL`, the address of this deployment. Nothing in the app writes to config-owned data; the admin shows it read-only ([settings as YAML](decisions/settings-yaml-pydantic.md)).
- One CSRF layer on every form: portal, admin and upload page ([portal login](decisions/portal-login-password-session.md)).
- Passwords stored only as argon2 hashes; the session cookie is signed, Secure, HttpOnly and SameSite=Lax; the signing key comes from a Railway variable, and no password is in the repo, only argon2 hashes in `config/portal.yaml`. A route test checks every portal page, admin page and upload file needs a session ([portal login](decisions/portal-login-password-session.md)).
- No message bodies or phone numbers in logs; candidate text wrapped as untrusted data in prompts ([logging and privacy](decisions/logging-security-privacy.md)).
- Buttons, lists and links built by code, never by the model ([reply checks](decisions/reply-checks-and-allowed-facts.md)).
- No ID numbers or document photos in WhatsApp ([WhatsApp boundary](decisions/whatsapp-boundary.md)).
- Pin SQLAdmin, since it's still 0.x ([web framework](decisions/web-framework-fastapi.md)).
- Synthetic data only.
- Time comes from the `Clock`, never `datetime.now()` or `time.time()` outside the clock module; in-turn timers use a monotonic stopwatch. Enforce with ruff's banned-API rule ([test clock](decisions/sender-interface-and-simulated-templates.md)).
