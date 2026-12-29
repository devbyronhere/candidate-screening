---
title: A person signs off on every negative outcome
status: agreed
date: 2026-12-29
basis: Evidence
backed_by: [../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: [send_rejection_notices, rejection_confirm_target_hours, rejection_contact_email, acknowledgement_words, notice_lookup_slack_seconds]
---
# A person signs off on every negative outcome

## At a glance
- **Decision:** A recruiter confirms every "not eligible" before the candidate is told. "Not now" outcomes go to a batch review ([not built yet](../roadmap.md)). The first message says the chat is with an AI.
- **Why:** GDPR art. 22 limits decisions made only by a machine that affect people a lot, and hiring tools are high-risk under the EU AI Act.
- **Basis:** Evidence, from GDPR, the AI Act and Mexico's data law.
- **What would change it:** Legal advice for the client's exact setup.

## Decision
- **First message.** Says plainly that the candidate is chatting with an AI assistant for Grupo Sazón. Anyone who isn't eligible is told a recruiter will review their application.
- **Not eligible.** The AI drafts the outcome. A recruiter confirms. Only then is the candidate told: "not eligible at this time", plus a human contact for questions. Until then they get one fixed message, "a recruiter will review your application", which the model never rewords (29 Dec, build default, Byron to review). No other message may say "we can't go ahead" either, except a not now.
- **A tip in that message** (agreed 29 Dec 2026 by Byron). When the only thing missing is one they can fix (licence, vehicle or insurance), it also says what the job needs and what to do next. See [the tip](#the-tip-in-the-not-eligible-message).
- **Not now.** The candidate gets the plan-to-fix question, then hears what's missing. **Not built yet:** recruiters reviewing these in a batch ([roadmap](../roadmap.md)). Today they're in the candidate list like anyone else.
- **Qualified and verified.** No sign-off needed to move forward, a person meets them at interview.
- The AI never rejects on its own.

## The tip in the not eligible message
**TL;DR:** the AI must not reject anyone, so the message states a requirement and a next step, never a decision. Agreed 29 Dec 2026 by Byron.

> Thanks for your answers, Bruno. A recruiter will review your application and get back to you. This job needs a motorbike licence (A1, A2 or A). If you get one, message us and we'll add it to your application.

- **Pre-written, never worded by the model.** The wording is in `config/messages/fallbacks.yaml`, in Spain Spanish, Mexico Spanish and English.
- **The licence classes are the ones for their own vehicle and country,** from the [licence table](licence-gate-by-vehicle.md).
- **It has to be true.** It says the licence is needed. It doesn't say it would "improve their chances", since it's a hard requirement.
- **No tip** for age, right to work, incomplete answers, or more than one reason. Those keep the plain message.
- **The keep-me question still follows,** so this message has its own length limit, 420 characters (`outcome_with_tip` in `reply_max_chars_by_step`).
- **The vehicle tip isn't reached today.** With no vehicle, or only a bicycle, the outcome is always not now, and that message already says what's needed. The wording is there in case that changes.

## How rejection notices reach the candidate
- **End of chat:** "Thanks for your answers, Bruno. A recruiter will review your application and get back to you." No promised number of days and no setting, so there's no promise to break and nothing extra to build.
- **One at a time:** recruiters work through not-eligible drafts from one list, opening each candidate before confirming.
- **Daily WhatsApp nudge to recruiters** ([not built yet](../roadmap.md), planned for 09:00 local): "12 candidates to review, 3 waiting over 24 h. Open queue ›" The aim is to confirm while each candidate's 24 h window is still open, so the notice is free.
  - A paid template to every recruiter by default, since they work in the portal and rarely message the company number. Who gets it, which nudges and when would be settings ([recruiter portal and WhatsApp](recruiter-portal-and-whatsapp.md)).
  - Replaces an earlier draft that nudged only recruiters active in the last 24 h, with a fallback group.
- **Sending:** once confirmed, the notice goes straight away. Inside the window it's a normal message. After it, a paid utility template, simulated for now (about USD 0.02 in Spain, 0.01 in Mexico, so roughly USD 4 a week at about 200 rejections).
- **Setting:** `send_rejection_notices`, on by default. Drafts older than `rejection_confirm_target_hours` (24) are marked overdue in the portal.

## Added on 29 Dec 2026, agreed by Byron
**TL;DR:** the notice only goes after a recruiter opened the candidate and confirmed. It says why when it's something they can fix. A changed answer brings a decided candidate back for a new decision.

**The notice only follows a person's click**
- No bulk confirm and no automatic confirm. This replaces the first version, which let recruiters confirm several at once.
- Why: a click on a list isn't a person looking at the case, which is what GDPR art. 22 asks for.
- Tests check that nothing else in the code can send it.

**The reason, when they can fix it**

| Why they're not eligible | What the notice says |
|---|---|
| Licence, vehicle or insurance, and only that | What they need, and "if you get one, message us and we'll look again". Licence classes come from their own vehicle and country |
| Age, right to work, incomplete answers, or several reasons | No reason. The recruiter sees a line saying so |

- Every notice keeps the contact address, for questions or a second look by a person.
- Notices use the first name only, and leave it out when the text would pass `reply_max_chars` (default taken, Byron to confirm).
- Why: a reason they can act on may bring back a good rider. The others are sensitive, or need a conversation.
- **A lawyer should check the wording before real use,** in Spain and in Mexico.

**Deciding again**
- When someone changes an answer after a decision and it would change the outcome, they go back to **To review**, marked "Changed their answers", with the old and new values.
- The recruiter keeps the decision or makes a new one. Keeping it, or moving them to qualified or not now, sends nothing. A new not eligible shows and sends the notice as usual.
- Every decision stays in the history: who, when and why.
- Why: people do get a licence or find out their insurance doesn't cover deliveries, and a person made the last call, so a person makes the next one.

**When the notice fails to send**
- The candidate stays in **To review**, marked "Not told", until a recruiter sends it again or marks that they told them another way.
- **Try again** shows the exact text and how it goes now, then sends it once. The decision doesn't change. The page shows who tried, when and how it went.
- **Known gap:** "Sent on WhatsApp" means Twilio accepted it, on a notice or any other message. If WhatsApp fails to deliver it later, nobody is told until Twilio's status callback is built ([roadmap](../roadmap.md)).
- Refused after a STOP, with notices off, if they wrote since the page opened, or once a newer decision replaced this one.
- Why: someone who was rejected should always hear it, and nothing goes without a person's click, so there are no automatic retries.

**When the send was cut off ("Not known")**
- This is a restart, or a connection that dropped, halfway through a send. The message may have arrived, so sending it again could reject them twice.
- The candidate stays in **To review**, marked "May not have been told", until a recruiter sends it again, marks **It arrived** or marks **I've told them**. Otherwise nobody would know to look. A send still in progress isn't listed.
- The transcript can't settle it: a message is stored there after the send, so one that was cut off may not be there even if it arrived. **Twilio's message log can,** and recruiters usually have no Twilio login.
- So **Send again** sends nothing. It opens a page that looks in Twilio's log for that message and shows the answer, the exact text and the choices.

| Twilio's log says | What the recruiter can do |
|---|---|
| Delivered, or accepted and on its way | **It arrived**. Sending again isn't offered |
| Failed, or it never got it | **Yes, I checked and it didn't arrive. Send it** |
| No clear answer on any try (Twilio is down, or no account is connected) | Either one, after asking whoever has the Twilio login. The page says where to look and for which number |

- **It arrived** counts the notice as sent, sends nothing and takes them off To review.
- Twilio is asked again on the click, and the same refusals apply as for Try again. The page shows who did what and when.
- The lookup covers every try of that notice, not only the last one, since an earlier one may have got there unseen. A clear failure after a cut-off try stays "Not known" for the same reason.
- How we got here: at first "Not known" had no button and said to check the transcript. Byron chose a button with a check in between, since a recruiter needs a way to finish the case.

**When they write back after the notice** (defaults taken, Byron to confirm the wording)

| They write | What they hear | What the recruiter sees |
|---|---|---|
| Anything new, such as "I have an A2 now" | Once: a recruiter will look at your application again | Back in To review, "Wrote after the message" or "Changed their answers" |
| A question, such as "why?" | Every time: the contact address, where a person replies | Back in To review, "Asked about the decision" |
| STOP, or only "ok", "no" or "thanks" (`acknowledgement_words`) | The usual short reply | Nothing |
| Anything the model can't read, because it's down | "Give me a moment", then that a recruiter will look again | Back in To review straight away |

- "No, look again" answers the keep-me question and asks for a second look, so it counts as a request.
- **The same rejection never goes twice.** If neither their answers nor the reasons have changed since the notice, there's no Confirm. The page says "They already got this message", and the recruiter keeps the decision or moves them on.
- Someone who replied to a notice that was cut off stays in To review after **It arrived** or **I've told them**, and the check page says they've written.
- Why: the notice says "message us and we'll look again", so that has to be true whatever they write. The chat can't explain a decision, so it never says a recruiter will answer there.

**When a draft's answers change before anyone decides**
- The latest answer wins ([outcomes](outcomes-and-statuses.md)), so the chat opens again and the draft leaves To review. A new outcome that's still not eligible is a new draft, with the reason that applies now. Confirming from a page opened before does nothing.
- **Two cases stay in To review**, showing the old and new value: what they say now contradicts a document we hold, or they said STOP before the new outcome. If nothing rules them out any more, there's no Confirm. The recruiter moves them on.

**Where a decision meets the upload page and the call** (defaults taken 29 Dec, Byron to confirm)
- **Moved to qualified:** nothing goes until they write. Their next message gets the upload link, then "verified" and the call follow as for anyone else.
- **Not eligible after they'd booked:** the upload link stops working, times offered earlier book nothing, and no call reminder goes. The booked call itself stays on their page and keeps its time, since the chat can't cancel one yet.
- **An answer changes once they're verified:** they stay verified and the call stays booked, with a flag. If a recruiter had moved them on, they're in To review again. The choices are keep, not now, or not eligible.
- **Why:** nobody should get "remember your call" after a rejection, and only a person changes a decision.

## What's built (29 Dec)
**TL;DR:** everything in the section above, plus confirming and overturning each not eligible draft in the portal. The daily nudge and the not now batch aren't built.

- **To review tab:** a count, every waiting draft, everyone who changed an answer or wrote back after a decision and everyone whose notice failed or was cut off, longest wait first, marked overdue after `rejection_confirm_target_hours`.
- **Confirm** shows the exact message and how it will go, then sends it. With `send_rejection_notices` off, or after a STOP, the decision is saved and nothing goes.
- **Overturn** moves them to qualified or not now, needs a reason, and sends nothing.
- **Who decided, when, what and why** is saved in the `sign_off` table, a row per decision, and shown on the page. One decision per round, whoever clicks.
- Defaults taken along the way, for Byron to review: [open questions](../open-questions.md#recruiter-sign-off-29-dec). Code: `sign_off.py`, `web/review.py`. Tests: `tests/test_sign_off.py`.

## Why
- GDPR art. 22: a person must be able to step in on decisions with a big effect.
- EU AI Act: hiring systems are high-risk. Those rules apply from 2 Dec 2027 under the 2026 omnibus. Building to them now avoids a redesign.
- Mexico's 2025 data protection law (LFPDPPP) also expects a clear notice and a way to reach a person.

## What would change it
- Client legal advice that a batch review is enough for "not eligible" too, or that the notice should say more or less about the reason.
