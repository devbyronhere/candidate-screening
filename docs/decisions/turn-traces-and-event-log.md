---
title: A trace of every turn and an event log, for debugging, evals, reports and improvement
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/observability-tools.md, ../investigations/observability-posthog.md]
settings: [trace_store_allowed_facts, report_default_days, aggregate_retention]
---
# A trace of every turn and an event log, for debugging, evals, reports and improvement

## At a glance
- **Decision:** record why the agent did what it did on every turn (`turn_trace`) and everything else that happens (`event`), in the database. Build both in the core, as part of gate item 5. Both tables are built. A report command is not built yet ([roadmap](../roadmap.md)). A report page and model-written improvement suggestions are v2. Automatic tuning is for the pilot.
- **Why:** a conversation we didn't trace can never be analysed later, so recording has to start on day one. It's about half a day of work, and debugging and evals need it anyway. Reports and suggestions only mean something once there's volume, so they can wait.
- **Basis:** Judgment.
- **What would change it:** the client's data protection officer refusing service-improvement use, in which case traces are kept for debugging only and dropped with the transcript.
- **Agreed:** by Byron on 28 Dec 2026.

## What existed before
- **Logs:** plain text lines, no message text and no phone numbers ([logging and privacy](logging-security-privacy.md)). For keeping the service running, not for analysis.
- **Database:** transcripts, fields, and an `audit` table of recruiter actions.
- **The gap:** nothing recorded the agent's reasoning per turn: the step it picked, what the model returned, which checks fired, which facts it had, cost and time.

## The two tables
| Table | One row per | Holds |
|---|---|---|
| `turn_trace` | Agent turn | message id; step before and after; prompt version; every model try with its model, result, tokens and time; whether the fallback ran or the turn stalled; time per step; which fields were learned; allowed facts snapshot ([reply checks](reply-checks-and-allowed-facts.md)); which checks fired, shadow ones included. Cost is worked out from the tokens |
| `event` | Anything else that happens | status changes, nudges and templates sent, uploads, bookings, recruiter actions, logins, test clock jumps, stalls. Replaces the `audit` table |

## Design rules
- **In the database, not the logs.** To be deleted with the transcript, though [nothing deletes yet](../roadmap.md#compliance-must-be-done-before-launch). The portal has no page for traces or events: you read them in the database. Message text never goes in the logs.
- **Point to messages, don't copy them,** so personal data isn't duplicated.
- **Store prompt versions, not full prompts.**
- **Store the config version** (the git commit the app runs) on every trace, so it says which settings a turn ran on. **Not built yet** ([roadmap](../roadmap.md)).
- **Anonymised totals outlive retention.** Counts and rates survive deletion (`aggregate_retention`), personal rows don't. **Not built yet,** like the deletion itself.
- **Clock time on every row,** so a test clock jump shows up as time passing ([test clock](sender-interface-and-simulated-templates.md)).
- **Privacy notice** gets a line on service improvement, for the client's data protection officer to agree.

## What it gives us
- **Debugging:** see what each turn did and why. Not an exact replay: the extraction and the settings aren't stored.
- **Evals:** a real failure becomes a new scenario.
- **Reports (not built yet):** drop-off funnel by step, time to qualify, fire rate per check and fallback rate, cost and time per conversation, nudge response rates, Spain vs Mexico.
- **Improvement (not built yet):** a model reads the traces of the worst conversations and proposes prompt or setting changes. A person approves, evals test them.

## When each part comes
| Part | When | Why |
|---|---|---|
| `turn_trace` and `event` tables | Gate, item 5 | Half a day, and untraced conversations are lost for good |
| Report command: totals for a date range to a Markdown file | After the gate, not built yet | Cheap once traces exist; good demo ("what 30 eval runs tell us") |
| Report page in the portal, sent on a schedule | v2 | The Analytics idea, now with trace data behind it |
| Model-written improvement suggestions every N conversations or weekly | v2 | Needs real volume and a human review step |
| Tuning settings automatically from the data | Pilot | Needs real data and client sign-off; any change arrives as a pull request to `config/`, never a live edit |

## Settings
`trace_store_allowed_facts` (on). `report_default_days` (7) and `aggregate_retention` (keep) are planned, not built. See the [settings table](settings-in-config-admin-panel-after-gate.md).

Traces can't be switched off. A `trace_enabled` setting existed but nothing read it, and turning traces off would break the app: a message with no trace counts as unanswered, so every restart would answer it again. Removed on 29 Dec 2026.

## How we got here
While agreeing which reply checks only log, Byron asked whether we log everything so we can later see results, process and data used, and turn that into regular reports with improvement suggestions. The existing logging decision covered privacy but not analysis, so this decision adds the trace layer and places each part by effort and by when it becomes useful.
