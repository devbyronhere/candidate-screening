---
title: Recruiter portal first, WhatsApp for nudges, contact through the company number
status: agreed
date: 2026-12-27
basis: Evidence + Judgment
backed_by: [../investigations/recruiter-phones-and-whatsapp.md, ../investigations/whatsapp-id-document-policy.md]
settings: [recruiter_nudges, recruiter_nudge_recipients]
---
# Recruiter portal first, WhatsApp for nudges, contact through the company number

**Built:** the portal, with the list, the candidate page, transcript, uploaded photos, sign-off and a phone link to call. **Not built yet** ([roadmap](../roadmap.md)): messaging candidates from the portal, every WhatsApp nudge to recruiters, and masked calls.

## At a glance
- **Decision:** every recruiter action happens in a mobile-friendly web portal. WhatsApp only nudges recruiters, with counts, times and links. Recruiters message candidates from the portal, sent from the company WhatsApp number. "Call" opens the phone dialler in v1. Masked calls are the second add-on after the gate, after the peak-shift fit score (order agreed 28 Dec, see the [roadmap](../roadmap.md#2-next-features)).
- **Why:** recruiters use personal phones, and candidate chats on personal WhatsApp are a GDPR risk the AEPD has fined employers for. The market standard is a company number with a shared inbox ([recruiter phones](../investigations/recruiter-phones-and-whatsapp.md)).
- **Basis:** Evidence for the WhatsApp rules and the legal risk, Judgment for the split between v1 and later.
- **What would change it:** the client issuing work phones, or Meta business verification making WhatsApp calls easy.

## The facts it rests on
- One number runs one WhatsApp account, and copy-paste outreach from a personal account risks a ban.
- A shared WhatsApp Business app phone allows 4 linked devices, 10 with Meta Verified. Too few for 13 recruiters.
- On the API, any number of recruiters can share the company number through our portal.
- Candidate chats on personal WhatsApp back up unencrypted to personal clouds, can't be exported or deleted on request, leave with a recruiter who quits, expose the recruiter's own number, and miss our transcript.
- The AEPD has fined employers over work WhatsApp on staff phones (LVMH Iberia, €70k cut to €42k).

## Options
| | Option | Verdict |
|---|---|---|
| A | Portal only | The base of what we chose |
| B | WhatsApp assistant only | Ruled out: can't show documents, a second agent to build and test, candidate data in chats |
| C | Portal plus WhatsApp nudges and links | **Chosen** |

**Contacting candidates in v1:**
| | Option | Verdict |
|---|---|---|
| A | Message from the portal (company number, logged); "Call" opens the phone dialler | **Chosen for the hand-in.** The phone link is built, messaging isn't yet. Low effort. Calls show the recruiter's number, but no candidate data sits in their WhatsApp |
| B | A plus masked calls: Twilio rings the recruiter, then bridges to the candidate from a company number | **Second add-on after the gate,** not built yet. Needs a Twilio voice number per country and a small bridge |
| C | Buttons open the recruiter's personal WhatsApp | Ruled out: GDPR exposure |

## What recruiters will get on WhatsApp
**None of this is built yet** ([roadmap](../roadmap.md)). "v1" means it comes first.

**Rule:** counts, times and links only. Never candidate names, answers or documents.

| Feature | Example | When |
|---|---|---|
| Daily review nudge | "9 new verified candidates, 3 rejections to confirm. Open queue ›" | v1 |
| Call reminder | "Call at 10:30 in 15 min. Open card ›" | v1 |
| Overdue alert | "2 rejections waiting over 24 h. Review ›" | v1 |
| Weekly digest | Sign-ups, calls done, conversion versus last week | after the gate |
| Read-only assistant | "Who's next?", "my calls today", answered with counts, times and a link | v2 |

Ruled out: names, answers or photos in recruiter messages; confirming rejections or recording call outcomes by WhatsApp reply.

## Who gets nudged (not built yet)
- Recruiters rarely message the company number when the portal does the work, so "active in the last 24 h" would almost never be true. Nudges are therefore paid templates sent to everyone: about 13 recruiters × USD 0.02 × 22 working days, roughly USD 6 a month.
- `recruiter_nudges`: a list. Each nudge has a type (daily review, call reminder, overdue alert), a time and an on or off switch. Admins add, remove or retime them. Default: daily review at 09:00 local, call reminder 15 minutes before, overdue alert when a rejection draft passes `rejection_confirm_target_hours`.
- `recruiter_nudge_recipients`: multi-select, all recruiters by default. Each recruiter can mute their own.
- This replaces the earlier active-only rule and fallback group in [human sign-off](human-sign-off-on-outcomes.md).

## Later
- **After the gate:** masked calls (option B), the weekly digest.
- **v2:** candidates call the company WhatsApp number (free), ringing a recruiter in the browser; business-initiated WhatsApp calls after permission. Both need Meta business verification and a proof of concept. Read-only WhatsApp assistant. See the [roadmap](../roadmap.md).
