---
title: Settings as YAML in config, validated with Pydantic
status: proposed
date: 2026-12-27
basis: Judgment
backed_by: none
settings: none
---
# Settings as YAML in config, validated with Pydantic

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** defaults and their one-line reasons live in YAML files in `config/`. They load into typed Pydantic models at start-up. Later, the admin panel writes overrides to the database on top.
- **Why:** readable, reviewable defaults in git with the reasons beside them, typos caught at start-up, and a clean path to admin edits.
- **Basis:** Judgment.
- **What would change it:** Byron preferring Python defaults, as the agreed [settings decision](settings-in-config-admin-panel-after-gate.md) currently says.

**Note on the agreed decision:** [settings in config](settings-in-config-admin-panel-after-gate.md) names `config/defaults.py`. If this proposal is agreed, that file changes to `config/*.yaml` plus a Pydantic loader. The rule stays the same: every tunable value is a setting, and there's no admin panel until the gate passes.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. YAML in config/, Pydantic validation, database overrides later** | Defaults visible in the repo; typos caught at start-up; the admin panel needs no migration of defaults | Two layers once overrides exist | Config-heavy apps |
| B. Python defaults file (`config/defaults.py`) | No loader; types from code | Reasons sit in comments, less readable for a non-developer; the admin panel must copy defaults out | Small apps |
| C. Environment variables only | 12-factor simple | Lists and per-store tables don't fit; no reasons beside values | Secrets and a few flags |
| D. Database only | Admin-ready | Defaults hidden from the repo; needs seeding | Multi-tenant SaaS |

## Chosen and why
**A.**
- Each entry holds the value, the reason and a link to its decision, which is exactly what the [working rules](../../CLAUDE.md) ask for.
- Lists and tables (`in_window_nudges`, `stores`, `max_distance_km_by_vehicle`) fit YAML naturally.
- Secrets never go in YAML. They come from env (see [logging and privacy](logging-security-privacy.md)).
- Evals load a test YAML on top of the defaults to switch settings per scenario.

## Risks
- Low. A bad value stops the app at start-up, which is the point. See [risks](../risks.md).
