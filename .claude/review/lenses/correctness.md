# Lens: correctness

Does the changed code do what it says, on every path a real candidate, recruiter or scheduler tick can take?

**Rules to read:**
- [agent-architecture-state-machine.md](../../../docs/decisions/agent-architecture-state-machine.md), [outcomes-and-statuses.md](../../../docs/decisions/outcomes-and-statuses.md), [screening-questions.md](../../../docs/decisions/screening-questions.md)
- [start-date-and-ready-soon.md](../../../docs/decisions/start-date-and-ready-soon.md), [scheduler-in-app-due-items.md](../../../docs/decisions/scheduler-in-app-due-items.md), [twilio-webhook-ack-then-reply.md](../../../docs/decisions/twilio-webhook-ack-then-reply.md)
- [design.md](../../../docs/design.md) sections 1, 3, 4 and 5, and the gate in [CLAUDE.md](../../../CLAUDE.md)

## Mandate

- **State machine.** `agent/machine.py`, `agent/steps.py` and `agent/state.py` own the steps. A new step or status added in one place and not in every map, guard or switch that reads it (`agent/turn.py`, `agent/nudges.py`, `store/portal.py`, portal labels in `web/labels.py`) either vanishes from a queue or shows as a raw string. Walk each changed transition: can a candidate get stuck, skip a required field, or loop?
- **Outcomes and gates.** `agent/gates.py` and `agent/rules.py` decide qualified, not now and not eligible. Check each branch against the table in [outcomes-and-statuses.md](../../../docs/decisions/outcomes-and-statuses.md): "fails a gate, plans to fix it" is not now; "no plan to fix it" is not eligible. A missing field must never count as a pass.
- **Re-asks.** An invalid or ambiguous answer is re-asked, up to `max_field_attempts`. Check what happens on the last attempt and that a re-ask doesn't overwrite a field already confirmed.
- **Several fields in one message.** Extraction can fill more than one field per turn (gate item 1). A change that only reads the first field, or that advances the step past a field it didn't store, is a finding.
- **Dates are code, never the model.** `agent/dates.py` resolves the candidate's words against the `Clock` in the candidate's country timezone (`country_timezones`). Look for a date computed in UTC when it should be local, "today" taken from the server's zone, or a model-supplied date used without passing through `dates.py`. Name the date and country it breaks on (for example 23:30 in Mexico City is already tomorrow in UTC).
- **Scheduler jobs are idempotent.** [coding-rules.md, Portability](../../../docs/coding-rules.md): a job takes a row id, keeps no in-memory state, and marks the row done in the same transaction as the send. A job that sends, then commits separately, double-sends on a crash or a rerun. Check `scheduler.py`, `store/due.py`, `agent/nudges.py` and `sending.py`.
- **Nudges resume where the candidate stopped** (gate item 4). A nudge for a step the candidate already answered, or one sent after they replied, is a bug.
- **One turn per candidate at a time.** The webhook decision needs a per-candidate lock for the whole turn. Two quick messages must be answered in order, one after the other, not race.
- **A failure that looks like success.** `except Exception: pass`, a bare `except` that returns a default, a failed read shown as an empty list, a failed send marked as sent. A caught error must reach the trace, the event log or a flag for review.
- **Never crash on junk input** (gate item 6). Empty text, only emoji, a 5,000 character message, a media message with no text, an unknown button id. Trace each through `conversation.py` and `agent/turn.py`.

## Report

State the input and the wrong output.

Good:
```
- **bug** `src/screening/agent/dates.py:88` - start-date-and-ready-soon.md: "mañana" is resolved in UTC, not the candidate's timezone. A Mexico candidate writing at 19:00 local on 1 March gets a start date of 3 March, because UTC has already rolled to 2 March.
```

Not a finding: "this date logic looks fragile".
