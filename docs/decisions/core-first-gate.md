---
title: Build the core first, behind a 9-point gate
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: none
settings: none
---
# Build the core first, behind a 9-point gate

## At a glance
- **Decision:** Nothing outside the core gets built until all 9 gate points pass. Ideas go on [the roadmap](../roadmap.md), not into the code.
- **Why:** Technical build is 40% of the score. A thin app with thick docs loses more than a slick core with a short roadmap.
- **Basis:** Judgment, from the rubric weights in [the brief](../brief.md).
- **What would change it:** The gate passing early, with time to spare before hand-in.

## Decision

The core is done when all of these pass:

| # | Gate point |
|---|---|
| 1 | All 7 fields extracted to JSON, several per message |
| 2 | Invalid or ambiguous answers re-asked; outcomes work |
| 3 | Spanish and English, including a switch mid-chat |
| 4 | Silent candidate nudged and resumes |
| 5 | Conversation and data saved, summary generated |
| 6 | No crash on junk input, LLM timeout or bad output |
| 7 | Recruiter tool: list, filter, open, summary, transcript |
| 8 | Messages short and on tone |
| 9 | About 15 eval scenarios pass, sample conversations exported |

Rules that go with it:
- New ideas go on [the roadmap](../roadmap.md) with the client problem they solve. They don't get built yet.
- Research never blocks the build. If a fact is missing, write it down as an assumption in [the assumptions list](../assumptions.md) and keep going.
- Research agents are cheap, so spawn them freely. Byron's time is the scarce thing and goes to the core.
- Once the gate passes, build the first four next features on the [roadmap](../roadmap.md) in rank order, as time allows: peak-shift fit score, masked calls, the live queue and callbacks, then the report command (agreed 28 Dec, replacing the live queue as first pick). **None of the four is built yet.** The upload page, call booking and recruiter sign-off came first (29 Dec).

## Why
- The rubric weights the build at 40%, process design and presentation at 25% each, bonus at 10%.
- A reviewer tries the demo first. If the core breaks or reads badly, the docs don't save it.
- A gate makes "done" concrete, so scope creep is visible.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| Core first, gate, then extras (chosen) | Reliable demo, clear stop point | Fewer visible features |
| Build features in parallel | More to show | High risk of a flaky core and a rushed video |

## What would change it
- If the gate passes with more than a day to spare, take on a second extra.
- If a gate point proves too costly (for example the mid-chat language switch), cut it to a narrower test and record why.
