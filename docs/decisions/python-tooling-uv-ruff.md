---
title: Python 3.13 with uv, ruff, pytest and a src layout
status: proposed
date: 2026-12-27
basis: Judgment
backed_by: none
settings: none
---
# Python 3.13 with uv, ruff, pytest and a src layout

Status: proposed, waiting on Byron's review in the technical decisions review page.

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

## Risks
- Low. See [risks](../risks.md).
