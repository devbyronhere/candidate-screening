---
title: Python 3.14 with uv, ruff, pytest and a src layout
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: none
settings: none
---
# Python 3.14 with uv, ruff, pytest and a src layout

Status: agreed by Byron on 28 Dec 2026. First agreed as Python 3.13 so the build could start, then moved to 3.14 the same day (see "How we got here").

## At a glance
- **Decision:** Python 3.14, uv for install and the lockfile, ruff for lint and format, pytest for tests, and a `src/` package with `tests/`, `evals/` and `config/` beside it.
- **Why:** the newest Python with over a year of library support, and a toolchain that sets up in one command, which keeps the README short.
- **Basis:** Evidence for the Python release dates ([Python 3.15 release](https://blog.python.org/2026/10/python-3150-final-is-here/), [version status](https://devguide.python.org/versions/), read 28 Dec 2026). Judgment for the tools.
- **What would change it:** the client's own Python standard.

## How we got here (28 Dec)
- The build started on 3.13, agreed as recommended so the first steps weren't blocked.
- **Byron's question:** what's the latest Python, and is 3.13 about stability? The latest is 3.15 (final on 9 Oct 2026, 3.15.3 on 8 Dec). Stability is a fair reason against 3.15: it's about 2.5 months old, and several of our libraries have compiled parts (pydantic, uvloop, argon2) whose ready-built packages can lag a new Python by a few months (Judgment, not checked library by library). It isn't a good reason against 3.14, out since Oct 2025.
- **Tested before switching:** the full suite, ruff and `alembic check` all pass on 3.14.7 with no code changes. The only diff is ruff's formatter using 3.14's new `except A, B:` form (no brackets).
- **Agreed:** 3.14. The reason to give: the newest Python with a year of library support behind it.
- **Type checker gap:** the code had type hints throughout but nothing checked them. A trial run on 28 Dec found 13 issues in src with pyright and 17 with mypy, mostly loose types rather than live bugs (the tests passed). **Byron chose pyright** in standard mode and asked for every finding fixed and the check added to CI.

## Type checking: pyright (agreed 28 Dec)
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **Pyright, standard mode** | Checks code with or without hints; no stub packages; same engine as VS Code, so editor and CI agree; fast | No plugins; SQLModel's `__tablename__` needs a named ignore | New projects. Ours |
| mypy | The original; plugins (Django) | Skips unhinted functions by default; wants stub packages per library; slower | Large codebases already on it, heavy Django use |
| None | No setup | Type hints go unchecked, like TypeScript without `tsc` | Never for code others review |

- Covers src, tests, evals and migrations. Configured in `pyproject.toml`, run by `uv run pyright` and in CI.
- An ignore must name its rule and give a reason. Most are SQLModel's table names, which it types as `declared_attr`. A few others still lack their reason.
- **What would change it:** the Django move, if pyright with the Django type packages proves weaker than mypy's plugin (Judgment).

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Python 3.14, uv, ruff, pytest, src layout** | One-command setup; fast; current standard; a year of library support | uv is newer than pip for some reviewers | New Python projects |
| A2. Same, on Python 3.15 | Newest | About 2.5 months old; compiled libraries may lag | Projects with few compiled dependencies |
| A3. Same, on Python 3.13 | Longest track record | Two versions behind, with no gain over 3.14 for us | Teams standardised on it |
| B. Poetry | Well known | Slower | Existing Poetry repos |
| C. pip and requirements.txt | Universal | No lockfile by default | Tiny scripts |

## Chosen and why
**A.** Reviewers judge a repo in its first minute.
- The README gives `uv sync`, then one command each for run, test and eval, also in the Commands section of the [project instructions](../../CLAUDE.md).
- uv reads `.python-version` and installs Python 3.14 itself, so a reviewer needs only uv.

**Added by later decisions (28 Dec), all enforced through the [coding rules](../coding-rules.md):**
- Libraries: Alembic for migrations ([database](database-sqlite-sqlmodel.md)), and dateparser for dates. The CSRF check is our own code ([portal login](portal-login-password-session.md)). SQLAdmin comes with the admin panel, not built yet ([roadmap](../roadmap.md)).
- A test (`tests/test_architecture.py`) keeps web and database code out of the agent ([agent logic](agent-logic-independent-of-framework.md)).
- CI: lint, format, types, tests and `alembic check`. A job that runs the suite on Postgres is not built yet, and is due before the pilot at the latest.
- Deploys ([hosting](hosting-railway-always-on.md)): Railway builds our Dockerfile on every push to `main` only, and waits for CI to pass first (Railway's "wait for CI" option). No deploy job in GitHub Actions. Feature branches never deploy, since a deploy restarts the single server.

## Risks
- Low. A library that stops supporting 3.14 shows up as a failed install in CI. See [risks](../risks.md).
