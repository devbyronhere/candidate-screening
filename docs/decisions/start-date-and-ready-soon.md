---
title: Start date decides "ready soon", and moves people back automatically
status: agreed
date: 2026-12-27
basis: Judgment
backed_by: none
settings: [start_date_max_days, month_part_days]
---
# Start date decides "ready soon", and moves people back automatically

## At a glance
- **Decision:** someone who can start within `start_date_max_days` (30) passes this check. A later start date makes them not now, with a ready-by date of start date minus 30 days. **[Not built yet](../roadmap.md):** on that date a daily check moves them back to qualified, if timing was their only blocker, and sends a confirm message.
- **Why:** a good candidate who starts in two months shouldn't be lost, or called too early.
- **Basis:** Judgment.
- **What would change it:** the client hiring further ahead, for example for a new store opening.

## Decision
- **Check:** start date within 30 days passes. Later means not now, reason "start date too far".
- **Reading the date.** Code turns their words into a date, day first ("5/3" is 5 March). A day we worked out ("el lunes que viene", "a finales de febrero") is said back to confirm. "Now" or a named day isn't. A month with no day uses `month_part_days` (assumption, added 29 Dec).
- **"Whenever" means as soon as possible** (agreed 29 Dec 2026 by Byron). "Ya", "asap", "cuando sea" and "whenever lol" all start today, laugh or no laugh. They're on the [common answers list](common-answers-list.md). Real nonsense ("the 47th of Nevruary") is still asked again.
- **What they hear today:** "Thanks, Ana. We can't go ahead now because" and the reason, "but we could from" the ready-by date. Then the keep-me question.
- Recruiters can still contact a not-now candidate earlier, for example when the pipeline is dry. The portal shows the ready-by date.

**Moving back automatically: [not built yet](../roadmap.md).** Today a recruiter has to watch the date.
- **The move:** on the ready-by date, if start date was the only blocker, move to qualified and send "Still good to start on 15 March?". Then the normal flow carries on (upload link, recruiter).
- **The closing message would then say** "You're on our list for a 15 March start. We'll message you closer to the date to check you're still available."
- **The check-in is about their own application,** so it doesn't need the talent pool yes. It's past the 24 h window, so it's a paid utility template (about USD 0.02).
- **Only time-based blockers move automatically.** A claim like "I'll have my A1 by March" gets a check-in question, never an automatic move, because it has to be proven.

## How we got here
- **"Is 'whenever lol' an answer?" (29 Dec)** The build first took it as a joke and asked again. Byron reversed that: someone who says "whenever" is free to start, and asking twice only slows them down.

## What would change it
- If recruiters want a longer runway, raise `start_date_max_days`.
