---
title: A person signs off on every negative outcome
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: [send_rejection_notices, rejection_confirm_target_hours, recruiter_nudges, recruiter_nudge_recipients]
---
# A person signs off on every negative outcome

## At a glance
- **Decision:** A recruiter confirms every "not eligible" before the candidate is told. "Not now" outcomes go to a batch review. The first message says the chat is with an AI.
- **Why:** GDPR art. 22 limits decisions made only by a machine that affect people a lot, and hiring tools are high-risk under the EU AI Act.
- **Basis:** Evidence, from GDPR, the AI Act and Mexico's data law.
- **What would change it:** Legal advice for the client's exact setup.

## Decision
- **First message.** Says plainly that the candidate is chatting with an AI assistant for Grupo Sazón, and that a person reviews decisions.
- **Not eligible.** The AI drafts the outcome. A recruiter confirms. Only then is the candidate told: "not eligible at this time", plus a human contact for questions. Until then they get one fixed message, "a recruiter will review your application", which the model never rewords (29 Dec, build default, Byron to review). No other message may say "we can't go ahead" either, except a not now.
- **A tip in that message** (agreed 29 Dec 2026 by Byron). When the only thing missing is one they can fix (licence, vehicle or insurance), it also says what the job needs and what to do next. See [the tip](#the-tip-in-the-not-eligible-message).
- **Not now.** Recruiters review these in a batch. The candidate is told what's missing and asked the plan-to-fix question.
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
- **End of chat:** "Thanks! A recruiter will review your answers and get back to you as soon as possible." No promised number of days and no setting, so there's no promise to break and nothing extra to build.
- **Daily batch:** recruiters confirm not-eligible drafts in one list, and can confirm several at once.
- **Daily WhatsApp nudge to recruiters** (default 09:00 local): "12 candidates to review, 3 waiting over 24 h. Open queue ›" The aim is to confirm while each candidate's 24 h window is still open, so the notice is free.
  - Sent as a paid template to every recruiter in `recruiter_nudge_recipients` (all by default), since recruiters work in the portal and rarely message the company number. Nudge types and times are the `recruiter_nudges` list ([recruiter portal and WhatsApp](recruiter-portal-and-whatsapp.md)).
  - Replaces an earlier draft that nudged only recruiters active in the last 24 h, with a fallback group.
- **Sending:** once confirmed, the notice goes straight away. Inside the window it's a normal message. After it, a paid utility template (about USD 0.02 in Spain, 0.01 in Mexico, so roughly USD 4 a week at about 200 rejections).
- **Setting:** `send_rejection_notices`, on by default. Drafts older than `rejection_confirm_target_hours` (24) are flagged in the nudge.

## Why
- GDPR art. 22: a person must be able to step in on decisions with a big effect.
- EU AI Act: hiring systems are high-risk. Those rules apply from 2 Dec 2027 under the 2026 omnibus. Building to them now avoids a redesign.
- Mexico's 2025 data protection law (LFPDPPP) also expects a clear notice and a way to reach a person.

## What would change it
- Client legal advice that a batch review is enough for "not eligible" too.
