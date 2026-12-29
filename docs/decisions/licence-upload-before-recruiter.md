---
title: Licence photo upload before recruiter contact
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: [../investigations/document-upload-drop-off.md, ../investigations/document-check-confidence.md]
settings: [require_licence_upload, require_insurance_upload, require_registration_upload, require_dgt_proof_upload, require_work_permit_upload]
---
# Licence photo upload before recruiter contact

**Built (29 Dec):** the page asks for exactly what these settings require, and the last photo makes the candidate "verified". With nothing required, a qualified person is verified at once and books straight away. The work permit slot shows when someone says they work on a permit. A bare "yes" to right to work doesn't say which it is, so it asks for no permit photo (default taken, Byron to review). Nor does "not sure": that goes to a recruiter with a flag, as [right to work and age](right-to-work-and-age.md) says. If someone changes an answer and nothing is missing any more, they're verified in that same message.

## At a glance
- **Decision:** In the main flow, a candidate must upload a licence photo before booking or talking to a recruiter. This is a setting, on by default.
- **Why:** It filters out people who claim a licence they don't have, before a recruiter spends time on them.
- **Basis:** Judgment. No public drop-off data for this exact step was found.
- **What would change it:** Pilot data showing the upload loses too many good candidates.

## Decision
- Uploads happen on the upload page, never in the chat (see [documents via upload page](documents-via-upload-page.md)).
- Settings say what's required before recruiter contact (changed by a push, there's no admin panel):

| Item | Setting | Default |
|---|---|---|
| Licence photo | `require_licence_upload` | On |
| Insurance | `require_insurance_upload` | Off |
| Registration | `require_registration_upload` | Off |
| Spain DGT proof | `require_dgt_proof_upload` | Off |
| Proof of work authorisation (residence card) | `require_work_permit_upload` | On in both countries, only for people who say they work on a permit ([right to work and age](right-to-work-and-age.md)) |

- The upload is required and stored. Nothing checks it automatically: a recruiter looks at it.
- **Not built yet** ([roadmap](../roadmap.md)): cheap AI checks on the photo, labelled "assistive, not proof" ([document checks](onboarding-document-checks.md)), and a support sign-up path, where a person signs someone up by hand and skips this.
- Candidates who pass every gate but haven't uploaded are "qualified". After upload they're "verified" and can book a call (see [outcomes and statuses](outcomes-and-statuses.md)).
- Reminders to upload go at 24 h and 72 h.

## Why
- One photo is a small ask once someone has already passed screening.
- It gives the recruiter something real to look at before the call.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| Licence required, others optional (chosen) | Filters false claims, small ask | Some drop-off |
| Nothing required before recruiter | Lowest friction | Recruiters chase unlicensed people |
| Everything required | Strongest filter | Heavy ask, more drop-off |

## What would change it
- If pilot drop-off at the upload step is high, turn the setting off. Ranking verified people higher could then nudge uploads instead ([not built yet](verification-in-ranking.md)).
