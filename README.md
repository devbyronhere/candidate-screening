# candidate-screening

A WhatsApp screening agent and a recruiter tool for Grupo Sazón, a (fictional) restaurant chain hiring about 1,000 delivery drivers a week across Spain and Mexico.

**Status:** design stage. No code yet. Setup, demo and architecture sections get filled in as the build lands.

## The problem in one line
60% of candidates don't answer recruiters' calls, and 80% of recruiter time goes on people who were never going to qualify.

## The approach in one line
The candidate messages first on WhatsApp, the agent collects everything inside the free 24-hour window, and only qualified candidates reach a recruiter, ranked, with a summary.

## Built to extend
The aim is to meet the client's need as fast as possible with a small, sound core, then add the rest on top without rebuilding it.
- **The core** is what the [9-point gate](docs/decisions/core-first-gate.md) checks: screening on WhatsApp, the three outcomes, nudges, the recruiter portal and evals.
- **The seams are built in from day one**, so later features plug in rather than force a rewrite: every tunable value is a setting, every turn is traced, there's one sender interface, the store and vehicle data model already allows mixed fleets, and hosted observability can be added on top of the traces.
- **Everything else is on the [ideas list](docs/ideas.md)**, sorted by when (after the gate, v2, pilot), each with the client problem it solves and the decision it builds on.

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
| What's parked for later | [docs/ideas.md](docs/ideas.md) |
| Which requirement is built where | [docs/requirements.md](docs/requirements.md) |
| Every decision as a likely review question, with the answer | [docs/interview-prep.md](docs/interview-prep.md) |

## Setup
Coming with the first code.

## Architecture
Coming with the first code.

## Potential improvements
See [docs/ideas.md](docs/ideas.md).
