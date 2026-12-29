---
title: Store document uploads on our own volume, behind login
status: agreed
date: 2026-12-28
basis: Judgment + Evidence
backed_by: [../investigations/portal-stack.md, ../investigations/hosting.md, ../investigations/hosted-postgres-free-tiers.md, ../investigations/hosting-fly-vs-vercel.md]
settings: [uploads_dir, upload_max_mb, upload_allowed_types, upload_max_megapixels, upload_max_megapixels_whole, upload_photo_max_side_px, upload_jpeg_quality, upload_max_parallel, upload_link_valid_days, upload_link_single_use]
---
# Store document uploads on our own volume, behind login

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: synthetic demo files on our own volume, behind the same login, need no new processor or account; a private bucket is the production move.

**Built (29 Dec), in the smallest version that works.** Defaults taken, Byron to review:
- **JPEG and PNG only,** not HEIC or PDF. Every photo is opened and redrawn as a new JPEG, which is what drops EXIF and anything hidden in the file, and HEIC and PDF each need another library that reads files from strangers. The page asks for JPEG or PNG, and iPhones then usually convert HEIC themselves (Assumption, check on a real phone).
- **Memory is capped,** because a tiny file can unpack into a huge picture (a 190 KB one took 674 MB). A normal phone photo may have up to 50 megapixels (`upload_max_megapixels`), since it can be shrunk while it's opened. A PNG or a progressive JPEG can't, so it stops at 16 (`upload_max_megapixels_whole`). Photos are opened one at a time (`upload_max_parallel`). Many phones save a JPEG with a second image inside (MPO). It counts as a normal phone photo, and only the first image is read. Measured on 29 Dec: about 95 to 100 MB for a phone photo of either kind, 215 MB for the worst file let through. Someone whose photo is too big is told to upload a screenshot of it.
- **What's kept** is a copy at most 2,400 pixels on its long side (`upload_photo_max_side_px`), at JPEG quality 85 (`upload_jpeg_quality`), in `uploads_dir`.
- **No stray files:** if a photo can't be written or recorded in full, the file is deleted.
- **The link** holds a 256-bit token. We store a random nonce and the token's hash, so a stolen database alone opens nothing, yet a reminder can send the same link again. It's hidden from the transcript, the logs and the model.
- **The 7 days start again** each time the link is sent.
- **A guessed or expired link** shows the same "not valid" page, so nobody learns whether it was ever real. A closed one shows "all done" and takes no more photos. Only a working link may send more than 64 KB.
- **Not built:** the purge at `retention_months`, for photos as for everything else.

## At a glance
- **Decision:** licence and permit photos are stored as files on the volume, outside the static folder, served only to logged-in recruiters, and to be deleted after `retention_months` (not built yet). The [upload page](documents-via-upload-page.md) opens with a signed token per candidate.
- **Why:** these are the most sensitive data we hold, and they never go through WhatsApp ([WhatsApp boundary](whatsapp-boundary.md)). This keeps them on our disk with the controls that matter.
- **Basis:** Judgment for the design, Evidence for camera input and cookie rules ([portal stack](../investigations/portal-stack.md)).
- **What would change it:** the pilot. Then a private EU bucket with signed links.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. Files on the volume, behind login, signed upload links** | No extra service; strong controls; simple to demo | Only this server can reach the files, so a second server or a worker needs the bucket first; not copied elsewhere, so back up together with the database (low worry: test data only, and production moves off the volume) | Demo and single-instance apps |
| B. Private bucket (Cloudflare R2 or S3) with signed URLs | Production pattern, durable | More setup | The pilot |
| C. Supabase Storage | One vendor with the database | Free projects pause if inactive and have no backups ([free tiers](../investigations/hosted-postgres-free-tiers.md)) | The pilot, since Supabase is the default pilot database ([database](database-sqlite-sqlmodel.md)) |

## Chosen and why
**A.** Controls:
- Type and size checked on the server (`upload_allowed_types` JPEG and PNG as built, HEIC and PDF planned; `upload_max_mb` 10). EXIF data stripped from images.
- Random file names, never the candidate's name or ID number.
- The link expires after `upload_link_valid_days` (7), which covers the 24 h and 72 h reminders.
- `upload_link_single_use` (on) closes the link once every required slot is in. Until then it reopens with progress saved, as the [upload page decision](documents-via-upload-page.md) needs.
- Files are deleted with the candidate record after `retention_months`. **Not built yet.** It must be done before any real candidate uses this (Byron, 29 Dec 2026, [roadmap](../roadmap.md#compliance-must-be-done-before-launch)).

**Since the hosting decision (28 Dec):** files go on the [Railway](hosting-railway-always-on.md) volume (5 GB on Hobby, plenty for a demo). Whether volume backups come with Hobby is [still to check](../open-questions.md). Railway publishes no request size cap, only that an upload must finish within 5 minutes, so 10 MB should pass (Assumption, checked on day one). Vercel's 4.5 MB cap was one reason it was ruled out.

## Blocker: the bucket move must happen before any worker (agreed with Byron, 28 Dec)
```
Railway volume ──attaches to──▶ one service only (the web app)
        │
        ▼
Worker = a second service ──cannot reach──▶ photos (and the SQLite file)
        │
        ▼
So: move photos to a bucket  ──unblocks──▶  add the worker
```
- **What a worker is:** a separate background program, such as a Celery or RQ worker, that takes jobs off a queue: chat turns, nudges, the retention purge. It comes with the pilot ([scheduler](scheduler-in-app-due-items.md#moving-to-c-later), [webhook](twilio-webhook-ack-then-reply.md)).
- **Why it's blocked:** on Railway the worker runs as its own service, and a volume attaches to one service only. The retention purge deletes these photos, and recruiters view them, so they must be reachable from both services. Evidence: [Railway volumes](https://docs.railway.com/reference/volumes), via [Railway vs Fly](../investigations/hosting-railway-vs-fly.md).
- **Where they go:** a private EU bucket with signed links. Supabase Storage if Supabase is the pilot database, the client's own bucket if they have a cloud, otherwise Cloudflare R2.
- **The move:** swap the storage module from local disk to bucket, copy existing files across once with a script, and serve photos to recruiters through short-lived signed links.
- **Kept cheap from day one:** every file read and write goes through one storage module, never direct file paths ([coding rules](../coding-rules.md)).
- **Pilot order:** 1. Postgres, 2. photos to the bucket, 3. the worker. Steps 1 and 2 both block step 3.

**For production:** suggest the client's own EU bucket if they have a cloud, Cloudflare R2 if not ([hosting](../investigations/hosting.md)). We assumed no stated cloud, so we chose the volume for the demo.

## Risks
- Volume lost: low impact. Byron, 28 Dec: "not too much of a worry for now", because only synthetic test data lives on the volume, and production moves off Railway's volume to managed storage (Postgres such as Supabase, and a bucket). Reseeding restores the demo. See [risks](../risks.md).
