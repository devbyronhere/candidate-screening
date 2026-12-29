---
title: Journey order, call booking and re-prompts
status: agreed
date: 2026-12-27
basis: Judgment + Evidence
backed_by: [../investigations/channels-whatsapp-vs-sms.md, ../investigations/right-to-work-and-age.md]
settings: [in_window_nudges, outside_window_nudges, reprompt_enabled_by_stage, call_slots, call_slots_offered, call_slots_offered_per_day, call_slots_days_ahead, call_min_notice_minutes, call_reminder_enabled, call_reminder_minutes_before, optional_questions, shift_length_hours]
---
# Journey order, call booking and re-prompts

## At a glance
- **Decision:** required questions, then required uploads, then book a recruiter call, then optional questions, then the keep-me question. Every step is chased with free nudges inside the 24 h window and paid templates after it, all tunable.
- **Why:** the two things that matter most are the required information and a booked call. Everything else is nice to have, and the recruiter can ask it on the call.
- **Basis:** Judgment for the order, Evidence for the 24 h window rules.
- **What would change it:** pilot data showing people drop off at the upload before booking.

## Order
```
1 Required questions ──► outcome (qualified, not now, not eligible)
2 Required uploads: licence, plus the residence card for people who work on a permit
     upload page finishes ──► WhatsApp: "Thanks! Now let's book your call."
3 Book a recruiter call: next free slots as a numbered list, they type one
4 Optional questions: "two quick optional questions, skip if you like"
5 Keep-me question
```
- **Required tier:** the 7 brief fields plus every gate (18+, right to work, where they'll work, own vehicle, vehicle type, licence class, years held for a Spain B licence on a motorbike, insurance for own vehicles).
- **Optional tier:** vehicle in your name, preferred hours a week, and anything added later.
- **No call can be booked before the uploads,** so recruiters never call an unverified candidate.
- **Ideally all of it fits in one 24 h window.** If the candidate stops after step 3, the recruiter has what they need and asks the rest on the call.

## Booking (MVP)
- Recruiter call slots are a setting (`call_slots`, 30 minutes, 10:00 to 18:00, in the candidate's country's time).
- The agent offers the next free slots as a numbered list (up to 10) and the candidate types one.
- The booking shows in the recruiter tool with the candidate's summary.
- One reminder before the call (`call_reminder_enabled`), a paid utility template if outside the window.
- This covers the brief's "interview scheduling" bonus.
- **v2:** "a recruiter is free now, call?" is the live queue on the [roadmap](../roadmap.md). Not built yet.

**Built (29 Dec).** Defaults taken, Byron to review:
- **Ten times, five a day over two days,** spread over the day, so one busy day rules nobody out. Monday to Friday, at least an hour from now, up to 14 days ahead.
- **One call per time and country,** not per team: there are no teams in the data. With 13 recruiters that may be too few slots, so several at once is on the [roadmap](../roadmap.md).
- **The times go as numbered text, not a tappable list,** because Twilio doesn't document what a tap sends back ([buttons and lists](interactive-messages-with-text-fallback.md)).
- **Claude reads the answer, code decides.** Claude says what they mean (picks a time, any is fine, none fit, can't make it, a question, unclear) and which row. Code books only if that row is on the list, still free, and agrees with every date, day, time or part of the day in their words. If not, the list goes again. So "el 5 de enero" never books row 5.
- **A few answers don't need Claude:** a bare number, "la 3", or a row copied back. They win over what Claude read.
- **When in doubt, it asks again.** A "no" or a limit around a row ("la 3 no puedo", "a partir de las 4") sends the list again, whatever Claude read. This check can only refuse, never pick.
- **"Any is fine"** books the first free time and says which. With an exception or a limit ("any but the first", "after lunch") the list goes again. **A pick with a question** books it, and the question is answered too.
- **The last photo sends nothing while a message of theirs is unread,** since [it may ask us to stop](logging-security-privacy.md#stop-works-without-claude-29-dec). They're verified, and a recruiter gets the flag `uploads_done_failed`. It clears if the message is read and the chat carries on.
- **They can change their mind** after "none of those", up to the end of the chat, and pick one after all. A plain "sí" or "no" is always the answer to the question we've just asked, never to the old list, whatever Claude read. At the weekly hours question they have to name a row, a day or a time, because "me da igual" and "3 días a la semana" can be about their hours. **Default taken, Byron to confirm.**
- **How we got here:** the first build read the answer with word patterns, with no model. A review kept finding ordinary sentences they got wrong, such as "la primera de mañana" booking today and "any of them works" read as none. Each new pattern broke another phrase.
- **After two answers it can't match,** a recruiter arranges the call and the candidate is flagged.
- **"None of those work"** is a clear answer, so nobody hears "I didn't understand". They're told a recruiter will message them, and a recruiter gets a flag (`no_offered_time_fits`). **Default taken, Byron to confirm.**
- **"I can't make it" after booking:** they're told a recruiter will message them to find another time, and a recruiter gets a flag (`call_change_wanted`). The call stays booked, marked as needing a change in the summary, and no reminder goes. Nothing in that message is saved as an answer to the optional questions. Asking for another row ("mejor la 4") counts as the same thing. If they then say they can make it ("ah no, sí puedo"), the flag clears and the reminder goes as planned. **Default taken, Byron to confirm.**
- **No free time at all:** they hear a recruiter will arrange the call, and a recruiter gets a flag (`no_free_call_time`). It clears once times can be offered again.
- **The call time shown always comes from the booking,** in the country it was booked for, even if they move country later. Once the call has started, we stop saying "your call is on…".
- **If someone else just took the time,** they hear so and get a fresh list. That doesn't count as a failed try. The database's unique constraint decides, so it holds in a race.
- **The reminder goes an hour before** (`call_reminder_minutes_before`). None goes after STOP, though the call stays booked. Nor while a message of theirs is unread, since [it may ask us to stop](logging-security-privacy.md#stop-works-without-claude-29-dec).
- **The optional questions** are whether the vehicle is in their name and the hours they'd like (`optional_questions`). Each is asked once.
- **The hours line** in the summary sets what they want against what their shifts come to. It names no contract size, because the rule for picking one isn't written down.
- **Not built yet** ([roadmap](../roadmap.md)): changing or cancelling a call in the chat, and recruiters' own calendars.

## Re-prompts
**Default pattern:**
- **Inside the window:** a free nudge after 60 minutes of silence, and a last free nudge 2 hours before the window closes.
- **Outside the window:** one paid utility template (about USD 0.02, simulated for now), or two for an unfinished upload, inviting them to carry on. Their reply opens a new 24 h window, so everything after that is cheap again (no Meta fee up to 1,000 service messages a month per number, see the [24 h window](whatsapp-first-24h-window.md) pricing note).

**The silence nudge asks the pending question again.** Agreed 29 Dec 2026 by Byron.
- "¡Sigamos, Lucía! ¿Tienes 18 años o más?", in English "Let's carry on, Lucía! Are you 18 or older?". It opens with a statement, not "¿Seguimos?", so the message keeps to one question and a "sí" can only answer that one.
- **Why:** the next message is read as the answer to the last question. A "sí" to a bare "shall we carry on?" would have been saved as "yes, I'm over 18".
- **The last nudge before the window closes and the template do the same** (29 Dec, build default, Byron to review). They said "reply to this message", which invited the same "sí". They also no longer say "last call", since the template follows.
- If there's no question to repeat, it says "Te quedan pocas preguntas para terminar tu solicitud." No question mark either, so there's nothing to say yes to.
- **After downtime, only the latest overdue nudge goes out** (29 Dec), so nobody gets two at once.
- **How we got here:** the first version only said "¿Seguimos?", and the code review spotted that a "sí" would answer the wrong question. The next version put both questions in one message, which the evals' one-question check caught, so it opened with a statement, "Seguimos cuando quieras". Byron kept the statement and picked the warmer "¡Sigamos, Lucía!".
- **On return,** "let's pick up where we left off" only opens a message that asks something. Not on an outcome, and not when we're only waiting for them.

**Fully tunable:** `in_window_nudges` and `outside_window_nudges` are lists. Each rule is either "after X of silence" or "X before the window closes" (inside), or "X after the window closed" (outside). Add, remove or retime as many as needed in the settings.

**What gets chased, by stage** (`reprompt_enabled_by_stage`):

| They stopped at | Inside the window | After it | Why |
|---|---|---|---|
| Halfway through required questions | Yes | Yes, "pick up where you left off" | Can't be ranked without it |
| Required done, uploads not done | Yes | Yes, upload link (`upload_reminder_hours`, 24 and 72) | Uploads gate the call |
| Uploaded, call not booked | Yes | Yes, "pick a call time" | The call is the goal |
| Booked, optional questions unfinished | Yes, once | No | The recruiter asks on the call |
| Everything done except the keep-me question | No | No | Silence means no; chasing consent looks like pressure |

## What would change it
- Heavy drop-off at the upload step: let people book first, with the call confirmed only once uploads are done.
