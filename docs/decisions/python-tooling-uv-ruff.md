---
title: Python 3.13 with uv, ruff, pytest and a src layout
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: none
settings: none
---
# Python 3.13 with uv, ruff, pytest and a src layout

Status: agreed by Byron on 28 Dec 2026, as recommended, so the build could start. It was the only proposed decision the first build steps needed.

## At a glance
- **Decision:** Python 3.13, uv for install and the lockfile, ruff for lint and format, pytest for tests, and a `src/` package with `tests/`, `evals/` and `config/` beside it.
- **Why:** modern, fast, and one command to set up, which keeps the README short.
- **Basis:** Judgment.
- **What would change it:** the client's own Python standard.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Python 3.13, uv, ruff, pytest, src layout** | One-command setup; fast; current standard | uv is newer than pip for some reviewers | New Python projects |
| B. Poetry | Well known | Slower | Existing Poetry repos |
| C. pip and requirements.txt | Universal | No lockfile by default | Tiny scripts |

## Chosen and why
**A.** Reviewers judge a repo in its first minute.
- The README gives `uv sync`, then one command each for run, test and eval. They go in the Commands section of the [project instructions](../../CLAUDE.md) once the code exists.
- A one-line pip fallback in the README covers reviewers without uv.

**Added by later decisions (28 Dec), all enforced through the [coding rules](../coding-rules.md):**
- Libraries: Alembic for migrations ([database](database-sqlite-sqlmodel.md)), SQLAdmin pinned ([web framework](web-framework-fastapi.md)), a CSRF middleware library ([portal login](portal-login-password-session.md)), lingua and dateparser ([reply checks](reply-checks-and-allowed-facts.md)).
- ruff's banned-imports rule keeps FastAPI and the models out of the agent ([agent logic](agent-logic-independent-of-framework.md)).
- CI: tests, `alembic check`, and one job that runs the suite on Postgres (before the pilot at the latest).
- Deploys ([hosting](hosting-railway-always-on.md)): Railway builds our Dockerfile on every push to `main` only, and waits for CI to pass first (Railway's "wait for CI" option). No deploy job in GitHub Actions. Feature branches never deploy, since a deploy restarts the single server.

## Risks
- Low. See [risks](../risks.md).
