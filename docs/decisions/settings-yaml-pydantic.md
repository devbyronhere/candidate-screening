---
title: Settings as YAML in config, validated with Pydantic, changed only by a push
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: none
settings: none
---
# Settings as YAML in config, validated with Pydantic, changed only by a push

Status: agreed by Byron on 28 Dec 2026. Option A without the database overrides: no live tuning.

**One exception (29 Dec, default taken, Byron to review):** the environment variable `PUBLIC_BASE_URL` wins over the `public_base_url` setting. It's the address of one deployment, so it differs between a laptop, a tunnel and Railway, and a tunnel's changes every time.

## At a glance
- **Decision:** defaults and their one-line reasons live in YAML files in `config/`. They load into typed Pydantic models at start-up. **There are no database overrides and no live tuning.** To change a setting, edit the YAML and push; Railway redeploys in a few minutes.
- **Why:** the repo is always the truth. What git says is what the app runs, so there is no drift between the two.
- **Basis:** Judgment.
- **What would change it:** a client who needs non-developers to tune settings themselves. That's the planned Django move, where Django admin makes settings tunable with history and permissions (see How we got here).

This replaces `config/defaults.py` in the [settings in config](settings-in-config-admin-panel-after-gate.md) decision. The rule there stays: every tunable value is a setting.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. YAML in config/, Pydantic validation, changed only by a push** | Repo is always the truth, no drift; defaults and reasons readable in git; typos caught at start-up; change history is git history | Only a developer can change a setting, and a change takes a redeploy | Our case |
| A with database overrides (the first proposal) | Non-developers tune live, no deploy | Two layers: the live value can differ from the repo; debugging checks two places | A client whose ops team tunes settings |
| B. Python defaults file (`config/defaults.py`) | No loader; types from code | Reasons sit in comments, less readable for a non-developer | Small apps |
| C. Environment variables only | 12-factor simple | Lists and per-store tables don't fit; no reasons beside values; drift between environments | Secrets and a few flags |
| D. Database only | Admin-ready | Defaults hidden from the repo; needs seeding | Multi-tenant SaaS |

## How we got here (28 Dec)
- **Proposed:** YAML defaults, with database overrides an admin could edit in SQLAdmin, so the client could tune behaviour live.
- **The con, explained:** two layers. The YAML could say 1 h while the app uses 2 h; debugging means checking two places; tests must ignore the overrides. Safeguards were offered (default shown beside each override, one-click reset, settings recorded per trace).
- **Byron's call:** "I would rather not have live tuning and have to push up if that means no drift." Live tuning isn't worth the drift.
- **Chosen:** A without overrides.
- **Byron's follow-up: it fits the later Django admin, where settings become tunable.** Agreed, with one caveat:
  - **Live tuning waits for the tool built for it.** Django admin brings change history per record, fine-grained permissions and a Spanish UI ([SQLAdmin vs Django admin](../investigations/sqladmin-vs-django-admin.md)). SQLAdmin has no history page and no Spanish UI, so tuning built on it now would be a half-version that Django replaces.
  - **YAML now doesn't block it.** The same Pydantic models keep validating, the YAML becomes the defaults Django's settings start from, and the agent is unchanged because it only reads settings ([agent logic](agent-logic-independent-of-framework.md)).
  - **Nothing is thrown away:** no override table, edit forms or reset button built on SQLAdmin only to be replaced.
  - **No drift in Django either (Byron, 28 Dec):** at the move, a one-off migration imports the YAML into the database and the YAML files are deleted. The Django admin is then the single source of truth, so there's only one layer and nothing to drift from. Business settings live in database models edited in the admin, not in Django's `settings.py`, which still needs a deploy.
  - **What we trade then:** settings are no longer reviewed in git pull requests. Django admin's history per record (or django-simple-history) becomes the change log, and an export command dumps the live settings to a file for tests, evals and backups.

## Chosen and why
**A, changed only by a push.**
- Each entry holds the value, the reason and a link to its decision, which is exactly what the [working rules](../../CLAUDE.md) ask for.
- Lists and tables (`in_window_nudges`, `stores`, `max_distance_km_by_vehicle`) fit YAML naturally.
- **No drift from env either:** environment variables hold secrets only (see [logging and privacy](logging-security-privacy.md)), never settings, except what the host decides: `PUBLIC_BASE_URL` (explained at the top) and Railway's `PORT`. Otherwise Railway variables would become a hidden second layer.
- **Anything in `config/` is read-only in the app.** The admin panel ([not built yet](../roadmap.md)) would show settings, stores and recruiters with their reasons, but not edit them ([web framework](web-framework-fastapi.md)).
- **Not built yet:** every turn trace records the config version (the git commit the app runs), so any conversation can be matched to the exact settings it ran on ([turn traces](turn-traces-and-event-log.md)).
- Evals load a test YAML on top of the defaults to switch settings per scenario. That layer exists only in tests.

## Risks
- Low. A bad value stops the app at start-up, which is the point. A change needs a developer and a redeploy of a few minutes, accepted for no drift. See [risks](../risks.md).
