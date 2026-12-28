---
title: Store document uploads on our own volume, behind login
status: proposed
date: 2026-12-27
basis: Judgment + Evidence
backed_by: [../investigations/portal-stack.md, ../investigations/hosting.md, ../investigations/hosted-postgres-free-tiers.md]
settings: [upload_max_mb, upload_allowed_types, upload_link_valid_days, upload_link_single_use]
---
# Store document uploads on our own volume, behind login

Status: proposed, waiting on Byron's review in the technical decisions review page.

## At a glance
- **Decision:** licence and permit photos are stored as files on the volume, outside the static folder, served only to logged-in recruiters, and deleted at retention end. The [upload page](documents-via-upload-page.md) opens with a signed token per candidate.
- **Why:** these are the most sensitive data we hold, and they never go through WhatsApp ([WhatsApp boundary](whatsapp-boundary.md)). This keeps them on our disk with the controls that matter.
- **Basis:** Judgment for the design, Evidence for camera input and cookie rules ([portal stack](../investigations/portal-stack.md)).
- **What would change it:** the pilot. Then a private EU bucket with signed links.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Files on the volume, behind login, signed upload links** | No extra service; strong controls; simple to demo | Tied to one machine; back up with the database | Demo and single-instance apps |
| B. Private bucket (Cloudflare R2 or S3) with signed URLs | Production pattern, durable | More setup | The pilot |
| C. Supabase Storage | One vendor with the database | Free projects pause if inactive and have no backups ([free tiers](../investigations/hosted-postgres-free-tiers.md)) | The pilot, since Supabase is the default pilot database ([database](database-sqlite-sqlmodel.md)) |

## Chosen and why
**A.** Controls:
- Type and size checked on the server (`upload_allowed_types` JPEG, PNG, HEIC, PDF; `upload_max_mb` 10). EXIF data stripped from images.
- Random file names, never the candidate's name or ID number.
- The link expires after `upload_link_valid_days` (7), which covers the 24 h and 72 h reminders.
- `upload_link_single_use` (on) closes the link once every required slot is in. Until then it reopens with progress saved, as the [upload page decision](documents-via-upload-page.md) needs.
- Files are purged with the candidate record at `retention_months`.

**Since the hosting decision (28 Dec):** files go on the [Railway](hosting-railway-always-on.md) volume (5 GB on Hobby, plenty for a demo) and are in the volume backups. Railway publishes no request size cap, only that an upload must finish within 5 minutes, so 10 MB should pass (Assumption, checked on day one). Vercel's 4.5 MB cap was one reason it was ruled out.

**Since the scheduler decision (28 Dec):** the retention purge deletes these files, so once purge jobs run in a separate worker, the files must already be in the private bucket. A worker on another Railway service can't reach this volume. So the bucket move comes before the worker move.

**For production:** suggest the client's own EU bucket if they have a cloud, Cloudflare R2 if not ([hosting](../investigations/hosting.md)). We assumed no stated cloud, so we chose the volume for the demo.

## Risks
- Volume lost: back up uploads with the database before hand-in. See [risks](../risks.md).
