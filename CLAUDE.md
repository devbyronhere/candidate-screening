# candidate-screening

WhatsApp screening agent plus a recruiter tool for Grupo Sazón (fictional client), hiring delivery drivers in Spain and Mexico. WhatsApp is the production channel; the demo runs on a web chat. Take-home for Orbio. Python. Hand-in Tue 29 Dec 2026.

## Read first, in this order
1. [docs/brief.md](docs/brief.md): the assignment. It is the requirements.
2. [docs/design.md](docs/design.md): the Phase 1 design. The build follows it.
3. [docs/technical-design.md](docs/technical-design.md): architecture, message flow, data model, layout. Risks in [docs/risks.md](docs/risks.md).
4. [docs/decisions/README.md](docs/decisions/README.md): index of every decision. Open a decision only when your task touches it.

Don't read docs/investigations/ unless a task needs the evidence behind a decision. Start from its README.

## Working rules
- **Core first.** Nothing from the [roadmap](docs/roadmap.md)'s next features or later sections gets built until every gate item below passes. New ideas go on the roadmap, not into the code.
- **Decisions live in docs/decisions/.** If the code needs a choice that isn't recorded, stop and ask. Don't decide silently.
- **When Byron agrees or changes a decision** (in chat or on the review page, whose picks are in its `reviews` collection), in the same change: set the decision file's status and date, record the reason and any "How we got here" turning points, update the [decisions index](docs/decisions/README.md), and update its block in [why we chose it](docs/why-we-chose.md). The sheet is what he revises from before being questioned, so every block says "I chose X because Y".
- **Every tunable value is a setting** in config/, with its default, a one-line reason and a link to its decision. No magic numbers in src/. Where a choice rests on an assumption or on how people will really behave, make it a setting rather than hard-coding it.
- **Open questions and to-dos** live in [docs/open-questions.md](docs/open-questions.md). Check it before starting work.
- **Assumptions are labelled.** Anything not backed by evidence goes in [docs/assumptions.md](docs/assumptions.md).
- **No ID numbers or document photos in WhatsApp.** See [docs/decisions/whatsapp-boundary.md](docs/decisions/whatsapp-boundary.md).
- **Synthetic data only.** No real candidate data anywhere in the repo.
- **Edit files with the Edit and Write tools,** not scripts.

## The gate (core is done when all pass)
1. All 7 brief fields extracted to JSON, including several in one message
2. Invalid or ambiguous answers re-asked; the three outcomes (qualified, not now, not eligible) work
3. Spanish and English, including a switch mid-chat
4. Silent candidate nudged, resumes where they stopped
5. Conversation and data saved, summary generated
6. No crash on junk input, LLM timeout or bad model output
7. Recruiter tool: list, filter, open a candidate, see summary and transcript
8. Messages short and on tone
9. About 15 eval scenarios pass, sample conversations exported. Met 29 Dec: 143 of 144 runs ([scorecard](docs/eval-scorecard.md))

## Statuses
in progress, qualified, verified, not now, not eligible. Defined in [docs/decisions/outcomes-and-statuses.md](docs/decisions/outcomes-and-statuses.md).

## Layout
- docs/: brief, design, requirements map, decisions, investigations, assumptions, roadmap, on-site checks
- config/: settings and defaults, each with a reason and decision link; config/messages/ holds pre-written wording
- src/screening/: agent/ (state machine, no framework code), llm/ (Claude calls), store/ + models.py + db.py (database only), web/ (portal, webhook, upload page, demo chat), data/ (place names, postcodes, seed candidates), evals/ (scenario runner), and top-level files for the scheduler, sending, Twilio, sign-off and settings
- migrations/: Alembic. tests/: unit tests with a fake model
- evals/scenarios/, evals/cassettes/, samples/: scenario evals, recorded model calls, exported conversations. Runner in src/screening/evals/

## Commands
- Install: `uv sync`
- Test: `uv run pytest` (no network; the model is faked)
- Lint and format: `uv run ruff check .` and `uv run ruff format --check .`
- Types: `uv run pyright` (standard mode, covers src, tests, evals and migrations)
- Migrations: `uv run alembic upgrade head`, `uv run alembic check`; new one with `uv run alembic revision --autogenerate -m "<what>"`
- Evals (replay, offline): `uv run pytest evals`; one file with `-k <scenario>`
- Evals live (real Claude calls, costs money, never in CI): `uv run pytest evals --live -k <scenario>`; add `--record-cassettes` to save them for replay, `--export-samples` to write samples/
- Sample data: `uv run screening-seed` (seven made-up candidates, empty database only, needs `PHONE_HASH_KEY`)
- Run: `uv run screening-serve` (migrations, then the portal, webhook, scheduler and catch-up on port 8000). Needs `SESSION_SECRET` and `PHONE_HASH_KEY` (any long random values locally); with no Twilio account WhatsApp is off, which is how the demo runs ([why](docs/decisions/web-chat-for-the-demo.md)). WhatsApp and Railway setup: [docs/setup-twilio-and-deploy.md](docs/setup-twilio-and-deploy.md)

Coding rules and how each is checked: [docs/coding-rules.md](docs/coding-rules.md).
