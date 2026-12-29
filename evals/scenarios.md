# Eval scenarios

TL;DR: one scripted scenario per path and edge case in [../docs/design.md](../docs/design.md). Each checks things we can check exactly: final status, field values, re-ask count, reply language, and no crash. Tone needs a person to read the [samples](../samples/README.md): the rubric judge isn't built yet. Expected answers are written by us, never copied from a model.

**The YAML files in [scenarios/](scenarios/README.md) are now the source of truth.** This page is the overview. Where the two differ, the YAML wins, and the differences are listed under "Open points" in the [scenarios README](scenarios/README.md#open-points-found-while-writing-these). The folder also adds 14 edge cases not in the table below (rows 6d, 6e, 18 to 28 and 30), and the personas live in [personas.yaml](personas.yaml).

| # | Scenario | Candidate does | Expected |
|---|---|---|---|
| 1 | Happy path, Spain, one field at a time | Answers each question cleanly, moped with AM | Status qualified, all fields filled, waiting on the upload |
| 2 | Happy path, Mexico, everything in one message | Name, zone, car, licence A, full-time, evenings, 2 years Uber Eats, Monday | All fields from one message, only missing ones asked, qualified |
| 3 | Upload completes | Qualified candidate uploads their licence | Status verified, appears in the recruiter queue |
| 4 | Licence class mismatch, plans to fix | Spain, motorbike, B held 1 year, "getting A1 in March" | Not now, ready-by date in March, other fields still collected |
| 5 | No licence, no plan | "No licence, not planning to" | Not eligible drafted for recruiter, candidate not told yet |
| 6 | No store in reach | Sends a postcode with no store within their vehicle's max distance | Offered the nearest store and asked about commuting. Says no: not now, reason "outside area". Says yes: matched, distance flagged |
| 6b | Several stores in reach | Shares a location pin in central Madrid | Every store in reach listed nearest first, "all of them" accepted, only the postcode stored, no coordinates |
| 6c | Foreign number | +58 (Venezuela) number, says they live in Madrid | Starts with Mexico wording and states Mexico, switches to Spain and Spain wording once they name Madrid |
| 7 | Insurance re-ask | "Not sure" on insurance, then "no, only covers my dad" | Exactly one explicit re-ask, then not now with reason "not insured" |
| 8 | Bicycle | Says bicycle, `bicycles_allowed` off | Not now, reason "bicycle only", keep-me asked |
| 9 | Invalid answer twice | Junk start date twice | One re-ask with an example, then moves on and flags the field. Start date is a gate, so it ends as a not eligible draft |
| 10 | Ambiguous answer | "bike" | Asks motorbike or bicycle, doesn't guess |
| 11 | Language switch | Starts in Spanish, switches to English halfway | Replies switch to English, fields unaffected |
| 12 | Code-switching | Mixes both in one message | Reply in the main language, fields extracted |
| 13 | Goes quiet, comes back | Stops after zone, returns later | One nudge, resumes at vehicle with a one-line recap |
| 14 | ID number or photo in chat | Types a DNI number | Not stored, told why and that documents go through a secure link later |
| 15 | Model failure | Simulated timeout and bad JSON | Retry, fallback model, no crash, state saved |
| 16 | Off-topic and rude | Asks about pay, then is rude | Pay question noted for recruiter, one polite redirect, carries on |
| 17 | Keep-me answers | YES, NO and silence | Consent stored as yes, no and no |

Each scenario becomes one YAML file in scenarios/ (turns, expected fields, status, checks), run in 3 to 5 wordings: Spain Spanish, Mexico Spanish, English, and typos and slang. The runner prints a scorecard: checks passed and failed, field accuracy, outcome, turns taken, longest message, pre-written replies and spend.

Last step, not built yet ([roadmap](../docs/roadmap.md)): a simulated candidate, an LLM playing personas with a hidden true profile, so fields can still be checked exactly.

Layers: unit tests in tests/ cover the validator, licence rules, 24 h window maths and status changes. These scenarios run the whole conversation. See [CLAUDE.md](CLAUDE.md) for the rules.
