---
title: Document and background checks
status: agreed
date: 2026-12-26
basis: Evidence + Judgment
backed_by: [../investigations/document-check-confidence.md, ../investigations/spain-background-checks.md, ../investigations/mexico-background-checks.md, ../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: none
---
# Document and background checks

## At a glance
- **Decision:** A recruiter signs off every document before the first shift. Today the app shows them the photos and checks nothing itself. **[Not built yet](../roadmap.md):** cheap AI checks to help the recruiter, labelled "assistive, not proof".
- **Why:** AI reading a photo can't prove a licence is real, and there's no public employer lookup in Spain.
- **Basis:** Evidence for what lookups exist and what the law allows, Judgment for where AI helps.
- **What would change it:** An official verification API opening up for employers.

## Decision

| Ref | Check | Decision |
|---|---|---|
| B | Licence verification | Recruiter signs off every time. **Not built yet:** AI vision checks on photo quality, readable fields, expiry, class against vehicle, and name match, labelled "assistive, not proof". |
| C | Official lookup | Done by hand, nothing in the app does it. Mexico City and Mexico State: SEMOVI public lookup by folio or QR code. Spain: candidate uploads their own DGT proof, since no employer lookup exists. |
| D | Fines | Dropped |
| E | Spain licence points | Optional upload, never scored |
| F | Criminal records | Never |
| G | Social media and credit checks | Never |
| H | Selfie matching | No. The recruiter compares the face in person. |

Recruiter checklist before the first shift: licence seen and matches the vehicle, insurance covers them for delivery, face matches.

## Why
- A model reading a photo can be fooled and can misread. It speeds up the human, it doesn't replace them.
- Criminal, social media and credit checks are out of proportion for this role and legally risky in both countries.
- Selfie matching adds biometric data and its legal burden for little gain over an in-person check.

## Suggest X if Y

| If | Then |
|---|---|
| The client already pays a verification vendor | Plug it in where the AI check would go |
| Mexico expansion is a priority | Build the SEMOVI lookup first |

## What would change it
- An official Spanish employer lookup, or legal advice that a check is required for this role.
