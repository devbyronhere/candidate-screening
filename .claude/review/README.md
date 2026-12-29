# PR review lenses

**TL;DR:** seven focused reviewers, one per concern. Run them on a PR with `/review-lenses <PR number>` from a Claude Code session in this repo. They read, verify and write up. Nothing is posted to GitHub unless you say yes.

## What this is
- [PROTOCOL.md](PROTOCOL.md): the rules every lens follows. The bar, two passes, the severity scale, the finding format.
- [lenses/](lenses/): one mandate per lens. Each says what to read and what to check.
- [/review-lenses](../commands/review-lenses.md): the slash command that picks lenses for a PR, runs them in parallel, verifies the findings and writes them up.

No GitHub Actions, no bot approvals. It runs by hand.

## How to run it
```
/review-lenses 3
```
It reads the PR and its diff, picks lenses from the routing table below, runs one read-only agent per lens, drops duplicates and anything that doesn't hold up against the code, then writes it up in plain English. It offers to post the verified findings as one PR review. It never approves, merges or comments on issues.

## Which lens covers what

| Lens | Covers |
|---|---|
| [correctness](lenses/correctness.md) | State machine, outcomes and gates, re-asks, dates against the clock, scheduler idempotency, failures that look like success, junk input |
| [security-privacy](lenses/security-privacy.md) | Portal auth, CSRF, sessions, lockout, headers, upload links and photos, Twilio signature, secrets, WhatsApp boundary, logs, prompt injection |
| [model-calls](lenses/model-calls.md) | How Claude is called: code decides, schema shape, stop_reason, the failure ladder and budget, caching, tokens and cost |
| [data](lenses/data.md) | SQLModel, Alembic migrations, Postgres portability, only `store/` touches the DB, MessageSid dedupe, what we store |
| [conversation](lenses/conversation.md) | Candidate-facing wording: short, on tone, Spanish and English, `config/messages/`, re-asks, nudges, read-backs |
| [tests-evals](lenses/tests-evals.md) | Meaningful assertions, fake model only, eval rules, cassettes, skipped tests, refusal tests |
| [conventions](lenses/conventions.md) | Settings not magic numbers, no silent decisions, docs move with code, assumptions, core first, no dashes |

## Routing: changed path to lens

**Always:** `correctness` and `conventions` on any change outside `docs/`. A docs-only PR gets `conventions` only.

| Changed path | Lenses added |
|---|---|
| `src/screening/agent/` | conversation, model-calls (if `checks.py`, `extraction.py`, `reply.py` or `gateway.py`) |
| `src/screening/llm/` | model-calls, security-privacy |
| `src/screening/store/`, `models.py`, `db.py` | data |
| `migrations/` | data |
| `src/screening/web/` | security-privacy |
| `src/screening/agent/redaction.py`, `documents.py` | security-privacy (on top of the row above) |
| `src/screening/scheduler.py`, `stall_retry.py`, `sending.py`, `conversation.py`, `clock.py`, `clock_control.py`, `call_desk.py` | data |
| `src/screening/twilio_api.py`, `inbound.py` | security-privacy, data |
| `src/screening/sign_off.py`, `after_outcome.py` | conversation, security-privacy, data |
| `src/screening/storage.py`, `photos.py`, `upload_token.py`, `after_upload.py` | security-privacy, data |
| `src/screening/seed.py`, `run.py`, `data/` | data, security-privacy (if `seed.py` or `seed_candidates.yaml`) |
| `src/screening/settings.py`, `config/*.yaml` | security-privacy (if `portal.yaml`, `uploads.yaml`, `twilio.yaml` or anything secret-shaped) |
| `config/messages/`, `config/common_answers.yaml` | conversation, security-privacy |
| `src/screening/evals/`, `evals/` | tests-evals |
| `tests/` | tests-evals |
| `samples/` | tests-evals, security-privacy |
| `docs/design.md` | conversation, tests-evals |
| `docs/decisions/`, other `docs/` | none beyond conventions |

Any PR that touches `src/` with no change under `tests/` or `evals/` also gets `tests-evals`.

## Adding a lens
Copy an existing lens file, keep it to about 30 to 60 lines, cite only rules that are written in `CLAUDE.md`, `docs/coding-rules.md` or a decision file, and add it to both tables above.
