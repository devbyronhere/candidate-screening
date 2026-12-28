# candidate-screening

A WhatsApp screening agent and a recruiter tool for Grupo Sazón, a (fictional) restaurant chain hiring about 1,000 delivery drivers a week across Spain and Mexico.

**Status:** core agent, scheduler, recruiter portal, eval runner and the Twilio webhook built and tested offline. Next: a live test on the Twilio WhatsApp sandbox ([setup checklist](docs/setup-twilio-and-deploy.md)).

## The problem in one line
60% of candidates don't answer recruiters' calls, and 80% of recruiter time goes on people who were never going to qualify.

## The approach in one line
The candidate messages first on WhatsApp, the agent collects everything inside the free 24-hour window, and only qualified candidates reach a recruiter, ranked, with a summary.

## Built to extend
The aim is to meet the client's need as fast as possible with a small, sound core, then add the rest on top without rebuilding it.
- **The core** is what the [9-point gate](docs/decisions/core-first-gate.md) checks: screening on WhatsApp, the three outcomes, nudges, the recruiter portal and evals.
- **The seams are built in from day one**, so later features plug in rather than force a rewrite: every tunable value is a setting, every turn is traced, there's one sender interface, the store and vehicle data model already allows mixed fleets, and hosted observability can be added on top of the traces.
- **Everything else is on the [roadmap](docs/roadmap.md)**, in three tiers: production ready (before a pilot with real candidates), next features, and later options. Each item says why it matters, links the decision it builds on and has a rough size.

## Where to look
| You want | Go to |
|---|---|
| The assignment | [docs/brief.md](docs/brief.md) |
| How the conversation works | [docs/design.md](docs/design.md) (Phase 1 design) |
| How the system is built | [docs/technical-design.md](docs/technical-design.md) (architecture, flows, data model) |
| What could go wrong, and the fallback | [docs/risks.md](docs/risks.md) |
| Why we chose what we chose | [docs/decisions/](docs/decisions/README.md) |
| The research behind it | [docs/investigations/](docs/investigations/README.md) |
| What we assumed, and how to check it | [docs/assumptions.md](docs/assumptions.md), [docs/on-site-checks.md](docs/on-site-checks.md) |
| What's needed for production, and what comes next | [docs/roadmap.md](docs/roadmap.md) |
| Which requirement is built where | [docs/requirements.md](docs/requirements.md) |
| Every decision as a likely review question, with the answer | [docs/interview-prep.md](docs/interview-prep.md) |
| Run it on WhatsApp: Twilio sandbox, tunnel or Railway | [docs/setup-twilio-and-deploy.md](docs/setup-twilio-and-deploy.md) |

## Setup
Needs [uv](https://docs.astral.sh/uv/). It installs Python 3.14 for you.

```bash
uv sync                      # install
uv run pytest                # tests (no network, the model is faked)
uv run ruff check . && uv run ruff format --check .
uv run pyright               # type check
uv run alembic upgrade head  # create or update data/screening.db
```

Real Claude calls need credentials: `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`. Nothing in the tests uses them.

## Run the evals
**TL;DR:** the scenario files in `evals/scenarios/` replay through the real agent inside `uv run pytest`. Replay is the default and needs no key.

| You want | Command |
|---|---|
| Replay every scenario that has a cassette (offline, free) | `uv run pytest evals` |
| One scenario | `uv run pytest evals -k under-18` |
| Live run against Claude (real calls, **costs money**) | `uv run pytest evals --live -k <scenario>` |
| Live run that also records cassettes for replay | `uv run pytest evals --live --record-cassettes -k <scenario>` |
| Write passing conversations to `samples/` | add `--export-samples` |

- Live runs need `ant auth login` or `ANTHROPIC_API_KEY`. Keep them narrow with `-k`: the full suite is about 160 runs.
- A cassette holds the model's recorded outputs for one scenario, path and wording, in `evals/cassettes/<scenario>/<path>--<variant>.json`. A run with no cassette, or one using something the runner can't drive yet, is skipped with the reason.
- After each run pytest prints a scorecard: checks passed, failed and not checked yet. A check the runner can't do yet is listed, never counted as a pass.

## Run it locally
**TL;DR:** `uv run screening-serve` applies migrations, then starts the portal, the WhatsApp webhook, the scheduler and the inbound catch-up in one process, on port 8000.

```bash
# Once per terminal: a throwaway key for hashing phone numbers
export PHONE_HASH_KEY=$(openssl rand -hex 32)

# Portal only, no Twilio: replies are recorded, not sent
PORTAL_LOCAL_DEV=1 uv run screening-serve

# The whole thing, talking to Twilio: set the variables below first
uv run screening-serve
```

Then open http://localhost:8000 and log in as `demo`. The demo password is given separately, in the hand-in notes, never in the repo.

To talk to it on WhatsApp, follow the [Twilio and deploy checklist](docs/setup-twilio-and-deploy.md): join the sandbox, start a tunnel (or deploy to Railway), paste the webhook URL.

| Variable | What it does |
|---|---|
| `SESSION_SECRET` | Signs the session cookie. Required: the app refuses to start without it (32 characters at least) |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | The Twilio account: checks the webhook signature, sends replies, lists missed messages. Required unless `PORTAL_LOCAL_DEV=1` |
| `ANTHROPIC_API_KEY` | Claude, for the turns the webhook runs |
| `PHONE_HASH_KEY` | Key for hashing phone numbers in logs and traces. Any long random value. Required: the app refuses to start without it |
| `PORT` | Set by Railway; wins over `server_port` (8000) |
| `PORTAL_LOCAL_DEV=1` | Local runs only: a throwaway session key, and with no Twilio account the webhook is off and replies are only recorded |

Run only one copy against a Twilio account at a time: each copy's catch-up job would answer messages the other one got.

## Try the portal
The recruiter portal lists candidates, filters them by status, country and name, and opens one candidate's summary and full transcript. Start it as in [Run it locally](#run-it-locally).

- The cookie is Secure, so use HTTPS in any deploy. Chrome and Firefox accept it on plain `http://localhost`; Safari may not, so use one of those locally.
- The `demo` account is an admin, so it also sees the **Test clock panel** while `test_clock_enabled` is on.
- To add a recruiter: `uv run python -m screening.web.hash_password`, then paste the hash into `recruiters` in `config/portal.yaml`.
- Login is demo-grade (password plus signed cookie). SSO is the upgrade for a real client ([portal login](docs/decisions/portal-login-password-session.md)).

## Architecture
**TL;DR:** code runs the conversation; Claude reads each message and words each reply.

```
message ─► extract (Claude, JSON) ─► apply + decide (code) ─► reply (Claude, JSON) ─► checks ─► send
              │ fails                                            │ fails         │ fail twice
              ▼                                                  ▼               ▼
        "give me a moment"                               pre-written wording for the step
```

| Folder | What's in it |
|---|---|
| `src/screening/agent/` | State machine, gates and outcomes, reply checks, wording, the turn. No web or database code |
| `src/screening/llm/` | Prompts, the call ladder (retry, Sonnet fallback, budget), the real gateway |
| `src/screening/store/`, `models.py`, `db.py` | The only code that touches the database |
| `config/` | Every setting, with its reason and decision link; pre-written messages |
| `migrations/` | Alembic migrations |
| `tests/` | Unit tests, with a fake model |

More in [docs/technical-design.md](docs/technical-design.md).

## Potential improvements
See the [roadmap](docs/roadmap.md): what must exist before a pilot, the next features, and later options.
