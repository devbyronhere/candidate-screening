---
title: A person signs off on every negative outcome
status: agreed
date: 2026-12-26
basis: Evidence
backed_by: [../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: [send_rejection_notices, rejection_confirm_target_hours, rejection_reply_promise_working_days, recruiter_review_reminder_time, recruiter_nudge_active_only, recruiter_nudge_fallback_enabled, recruiter_nudge_fallback_group]
---
# A person signs off on every negative outcome

## At a glance
- **Decision:** A recruiter confirms every "not eligible" before the candidate is told. "Not now" outcomes go to a batch review. The first message says the chat is with an AI.
- **Why:** GDPR art. 22 limits decisions made only by a machine that affect people a lot, and hiring tools are high-risk under the EU AI Act.
- **Basis:** Evidence, from GDPR, the AI Act and Mexico's data law.
- **What would change it:** Legal advice for the client's exact setup.

## Decision
- **First message.** Says plainly that the candidate is chatting with an AI assistant for Grupo Sazón, and that a person reviews decisions.
- **Not eligible.** The AI drafts the outcome. A recruiter confirms. Only then is the candidate told: "not eligible at this time", plus a human contact for questions.
- **Not now.** Recruiters review these in a batch. The candidate is told what's missing and asked the plan-to-fix question.
- **Qualified and verified.** No sign-off needed to move forward, a person meets them at interview.
- The AI never rejects on its own.

## How rejection notices reach the candidate
- **End of chat:** "Thanks! A recruiter will review your answers and get back to you within {rejection_reply_promise_working_days} working days." Default 2 (Judgment, not evidence): recruiters review daily, and 2 leaves room for a weekend or a busy day. Keep the promise honest; if the daily review slips, raise the number rather than break it.
- **Daily batch:** recruiters confirm not-eligible drafts in one list, and can confirm several at once.
- **Daily WhatsApp nudge to recruiters** at `recruiter_review_reminder_time` (default 09:00 local): "12 candidates to review, 3 waiting over 20 h." The aim is to confirm while each candidate's 24 h window is still open, so the notice is free.
  - **Only active recruiters** (`recruiter_nudge_active_only`, on): recruiters who messaged the business number in the last 24 h. Their window is open, so the nudge is free, and it skips people who aren't working.
  - **Fallback when nobody is active** (`recruiter_nudge_fallback_enabled`, on): the nudge goes to a chosen group, `recruiter_nudge_fallback_group`, a multi-select list of recruiters, default all. This one is a paid template.
- **Sending:** once confirmed, the notice goes straight away. Inside the window it's a normal message. After it, a paid utility template (about USD 0.02 in Spain, 0.01 in Mexico, so roughly USD 4 a week at about 200 rejections).
- **Setting:** `send_rejection_notices`, on by default. Drafts older than `rejection_confirm_target_hours` (24) are flagged in the nudge.

## Why
- GDPR art. 22: a person must be able to step in on decisions with a big effect.
- EU AI Act: hiring systems are high-risk. Those rules apply from 2 Dec 2027 under the 2026 omnibus. Building to them now avoids a redesign.
- Mexico's 2025 data protection law (LFPDPPP) also expects a clear notice and a way to reach a person.

## What would change it
- Client legal advice that a batch review is enough for "not eligible" too.
