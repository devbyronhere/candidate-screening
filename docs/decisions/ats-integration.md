---
title: ATS integration (design only)
status: proposed
date: 2026-12-29
basis: Evidence + Judgment + Assumption
backed_by: []
settings: []
---
# ATS integration (design only)

**TL;DR:** connect to **Fountain**, the ATS built for high-volume hourly and gig hiring. Fountain's create call needs an **email**, which our chat never asks for, so we ask for it on the document upload page after screening and hold the push until it's there. We push verified candidates with the 7 fields, the summary as a note and the transcript as a file. Fountain sends stage changes back by signed webhook, and a nightly reconcile catches anything a webhook missed. Our tool owns status until handoff, Fountain owns it after. Every push goes through an outbox table that our scheduler checks every minute. Document photos, ID numbers and special-category data never leave our system. Fountain wins on fit but loses on easy access (no self-serve account, no confirmed sandbox). If Byron wants to connect and test this week, **Workable** is the pick. Runner-up on fit: **SmartRecruiters**. Nothing gets built today: the brief asks for design only.

Status: Proposed 29 Dec 2026 (chosen by Claude, Byron is reviewing it).

The evidence is vendor docs, listed under [Sources](#sources), not a note in investigations/. The `ats_*` settings named below don't exist in `config/` yet. They come with the build.

## At a glance
- **Decision:** Fountain, behind a small `AtsClient` interface so a second adapter (Workable, SmartRecruiters, Teamtailor) is one file, not a redesign.
- **Why:** it is the only option on the list built for exactly this hire (riders, high volume, mobile first, stage-based funnels per location), with public API docs, signed webhooks for stage changes, and endpoints for every write we need.
- **The catch:** Byron asked for "ideally one you know how to connect to easily and has great docs". Fountain's docs are public and good, but access isn't easy: no self-serve account, no published price, no confirmed sandbox. Workable is the only one with public pricing and a 15-day self-serve trial.
- **Basis:** Evidence for the API facts (sources below), Judgment for the fit, Assumption for EU hosting and price (not published).
- **What would change it:** Byron wants something he can connect to this week (Workable); Fountain can't offer EU hosting or a DPA the client's lawyers accept (SmartRecruiters); the client already runs another ATS (theirs); or Fountain's own conversational screening makes our agent redundant in the client's eyes.

## Suggest X if Y

| If this is true | Suggest |
|---|---|
| The client has no ATS yet and hires mostly hourly riders at volume | **Fountain** (our pick) |
| Byron wants to connect and test this week, without a sales call | **Workable** (public pricing, 15-day self-serve trial, API on all plans) |
| EU data residency is a hard legal requirement, signed off by the client's lawyers | **SmartRecruiters** (Frankfurt hosting, per a search snippet of its subprocessor list) or **Teamtailor** (AWS Ireland region, per a search snippet) |
| The client wants a cheap start and mostly Spain | **Teamtailor** |
| The client already has an ATS | **Use theirs.** Write a second adapter behind the same interface |
| The client might switch ATS within a year, or runs different ATSs per country | A **unified ATS API** (Kombo or Merge) behind the same interface (parked as later) |
| The client is a tech-style employer hiring salaried staff | Greenhouse, Ashby or Lever. Not our case |

## Assumed J, so chose K
- **Assumed the client has no ATS today** (the brief says screening is manual phone calls by 13 recruiters), **so chose** the ATS that fits the hire best rather than the one they already use.
- **Assumed a US-hosted ATS is acceptable under a DPA with standard contractual clauses** (legal under GDPR, but a client may still insist on EU hosting), **so chose** Fountain and made EU hosting a "what would change it".
- **Assumed recruiters keep using our portal for screening and sign-off,** and use the ATS for everything after (interview, offer, onboarding), **so chose** a split source of truth: ours until handoff, the ATS's after.
- **Assumed most riders have an email address and will type it on the upload page,** **so chose** to ask for it there rather than add an eighth chat question. Riders with no email are held and flagged for a recruiter.
- **Assumed about 5 API calls per handed-off candidate** (create, then update custom data if create won't take it, note, file, stage), **so chose** a simple client-side rate limit (100 a minute) rather than batching.
- **Assumed the client only wants people who can move forward in their ATS,** **so chose** not to push not-eligible or not-now candidates. Data minimisation agrees.

## Options compared

UNCONFIRMED means I couldn't find it in the vendor's own docs. "Snippet" means I only saw it in a search result, not on the page itself. "Third-party" means a guide, not the vendor.

| | Fountain | SmartRecruiters | Teamtailor | Workable | Greenhouse | Lever | Ashby |
|---|---|---|---|---|---|---|---|
| Built for high-volume hourly or gig | **Yes, its core market** | Yes, "High Volume" tier | Partly (employer branding first) | Partly (SMB, all roles) | No (salaried, structured hiring) | No (salaried, CRM style) | No (tech, salaried) |
| Spanish UI | Hire Go release notes list Spanish (snippet); not in the developer docs | UNCONFIRMED (third parties say yes) | Yes, 50 languages (snippet) | UNCONFIRMED | UNCONFIRMED | UNCONFIRMED | UNCONFIRMED |
| EU hosting | **UNCONFIRMED** | Frankfurt by default (snippet) | AWS Ireland region (snippet) | UNCONFIRMED | Germany listed as extra processing country (snippet); EU-only UNCONFIRMED | UNCONFIRMED | No, US hosting with SCCs and DPF (snippet) |
| API style and auth | REST v2, OAuth client credentials, 60 min tokens | REST, API key or OAuth | REST (JSON:API), API key (third-party) | REST, bearer token with scopes | Harvest v3 only (v1/v2 removed 31 Aug 2026) | REST, API key or OAuth | RPC-style POST, basic auth key |
| Rate limit | 120 a minute, 429 `exceeded_rate`, doubles with a second key | 10 a second, 8 concurrent, 1 concurrent on GET /candidates | 50 per 10 s (third-party) | UNCONFIRMED (third-party: 10 per 10 s on account tokens) | v3 UNCONFIRMED (v1 was 50 per 10 s) | 10 a second, burst 20 | UNCONFIRMED (third-party: 1,000 a minute) |
| Webhooks for stage changes | Yes, on stage arrival; **only 2 retries, disabled after more than 10 failures in 24 h** | Yes, reply 202 within 5 s; stage-move event UNCONFIRMED | `job_application.update` (third-party) | Yes, `candidate_moved` | `candidate_stage_change`, 7 retries over about 15 h | `candidateStageChange`, 5 retries | `candidateStageChange` |
| Webhook signature | HMAC-SHA256 of body with the private API token, `X-OBIQ-SIGNATURE-V2`, no timestamp | HMAC-SHA256 per subscription secret, plus a timestamp | HMAC, header name differs between pages (third-party) | HMAC-SHA256, `X-Workable-Signature` | HMAC-SHA256 of raw body | HMAC-SHA256 of token plus triggeredAt | HMAC-SHA256, `Ashby-Signature` |
| Create candidate | `POST /v2/applicants`, **name, email and phone required**; whether `data` (custom data) and `funnel_id` are accepted on create is **UNCONFIRMED** (the page's text and schema disagree) | `POST /jobs/{jobId}/candidates`, **email required**, then up to 100 properties in one PUT | One call per custom field value (third-party) | Answers by question key; 422 on duplicate email | Custom fields on applications are Enterprise only | Custom fields UNCONFIRMED | `candidate.create` then `customField.setValues` |
| Note, file, move stage | Notes, `upload_and_link`, `PUT /v2/applicants/{id}/advance` | Attachments and status yes, notes UNCONFIRMED | Third-party only | Comments with one attachment, move; no file upload after create | v3: notes, attachments, move | Notes, files up to 30 MB, stage | Note, file, change stage |
| Delete candidate (erasure) | Delete, plus GDPR anonymise endpoints | `candidate.deleted` event; delete call UNCONFIRMED | UNCONFIRMED | UNCONFIRMED | Anonymise | UNCONFIRMED | UNCONFIRMED |
| Sandbox for developers | **UNCONFIRMED** | A sandbox exists; how to get one UNCONFIRMED | UNCONFIRMED | **15-day self-serve trial** | UNCONFIRMED | UNCONFIRMED | Sandbox instance listed |
| Price and access | **Demo request only.** Third-party median about USD 27,600 a year | Quote only. Third-party: High Volume USD 80K to 250K a year | Quote only. Third-party from about USD 2,400 a year | **Published: USD 299, 599 or 719 a month; API on all plans** | Quote only | Quote only | From USD 400 a month |

### Pros and cons of the top four

**Fountain (chosen on fit)**
- Pros: built for this exact hire; funnels per location and stage map onto our stores and statuses; signed webhooks per trigger; delete and GDPR anonymise endpoints; phone filter on list for dedupe; 120 a minute covers 10K a week with room.
- Cons: **needs an email we don't collect;** custom data on create not confirmed; **hard to get into:** demo request only, no self-serve account, no confirmed sandbox; EU hosting not confirmed; webhooks only retry twice and get disabled after more than 10 failures in 24 h; the signing key is the main API token; Fountain has its own AI chat screening, which overlaps with ours.
- Best when: the client has no ATS and hires hourly riders at volume. Our case.

**Workable (pick for easy access)**
- Pros: the only one with public pricing and a 15-day self-serve trial, so a developer can connect today; API on all plans; HMAC-signed webhooks with a `candidate_moved` event; move stage and comments in the API.
- Cons: not built for hourly volume funnels; no file upload after create (the transcript must go with the create call or as a comment attachment); 422 on duplicate email, so it needs an email too; rate limit, EU hosting and Spanish UI not confirmed.
- Best when: Byron wants to show a working connection this week.

**SmartRecruiters (runner-up on fit)**
- Pros: EU hosting in Frankfurt (snippet); a High Volume tier; 10 a second; webhooks signed with a timestamp.
- Cons: enterprise price (third-party); email required on create too; notes endpoint not confirmed; built for corporate hiring first.
- Best when: EU hosting is a legal must.

**Teamtailor**
- Pros: EU region (snippet); Spanish career sites; cheaper.
- Cons: its API docs couldn't be read, so every API fact is third-party; one call per custom field value (third-party); not built for hourly volume.
- Best when: mostly Spain, small budget, employer brand matters.

## Decision
- **ATS:** Fountain on fit. **For a working connection this week:** Workable. **Runner-up on fit:** SmartRecruiters.
- **Shape:** one `AtsClient` protocol in `src/screening/ats/`, one `FountainClient` adapter, one `FakeAts` for tests. The agent never imports it; only the sync code does.
- **Off by default:** `ats_enabled: false`, so the demo runs exactly as today.

## Design

### 1. Direction of sync
TL;DR: we push, Fountain tells us about stage changes by webhook, and a nightly reconcile catches what webhooks miss.

```mermaid
flowchart LR
  A[Agent sets status] --> O[(ats_sync rows, same transaction)]
  K[Scheduler tick, every minute] --> O
  K --> F[Fountain API]
  F -- signed webhook: stage changed, applicant deleted --> W[/webhooks/ats/]
  W --> DB[(candidate.ats_stage, event log)]
  N[Nightly reconcile] --> F
  N --> DB
  P[Recruiter portal] --> DB
```

- **Push from us:** create the applicant, set custom data, add the summary note, attach the transcript, move the stage.
- **Webhooks back:** stage changes and deletions made in Fountain. We store them as a read-only `ats_stage` on the candidate and an event row.
- **Nightly reconcile (in the design, not later):** Fountain retries a webhook only twice, then disables it after more than 10 failures in 24 hours. So once a night (`ats_reconcile_time`, default 03:00) we read back every pushed candidate who isn't in a final stage and fix any stage we missed. That's a few thousand reads at most, about 30 minutes under our own 100 a minute cap, at a time nobody is screening.

### 2. Email: Fountain needs one, the chat never asks
TL;DR: ask for it on the upload page after screening, and hold the push until it's there.

- **The gap:** `POST /v2/applicants` requires name, email and phone number. Our chat collects the 7 brief fields and a phone, no email. As first written, the design fails on the first call.
- **No placeholder addresses.** A made-up address could bounce or reach a real person.
- **Our pick:** an email box on the document upload page, which every verified candidate already uses for their licence. The chat stays at 7 fields.
- **Hold the push:** a verified candidate's create row waits until the email is in. A short check on the page (format only) and a confirm step.
- **No email at all:** after `ats_email_wait_hours` (48) the candidate is flagged "no email, can't send to Fountain" in the portal. A recruiter can add one from the call, or keep them in our tool only. Setting `ats_require_email` (on).
- **Not-now talent pool candidates** never reach the upload page, so they are **not pushed.** They stay in our tool's talent pool. If they come back and get verified, they go through the upload page and are pushed then, like anyone else.
- **What would change it:** the client wants email in every record from the start (then ask it in the chat's optional tier), or the client picks an ATS that doesn't need one.

### 3. When we push
| Our event | ATS action |
|---|---|
| Status is **verified** and the email is in | Create applicant in the store's funnel, at stage "Screened by WhatsApp" |
| Booking made or changed for a pushed candidate | Update custom data (call slot), add a short note |
| A not-now candidate later becomes verified and gives an email | Create, as above |
| Candidate asks for erasure | Anonymise in Fountain (if pushed) |
| In progress, qualified, not now, not eligible | Nothing. Never pushed |

Setting: `ats_push_statuses: [verified]`.

### 4. Source of truth for status, and sign-off
TL;DR: our tool decides screening outcomes, the ATS decides everything after handoff.

| Phase | Owner | Where recruiters act |
|---|---|---|
| In progress to verified, not now, not eligible | **Our tool** | Our portal: a recruiter confirms each not-eligible draft |
| After handoff (interview, offer, hire, reject) | **Fountain** | Fountain |

- **Conflict rule:** once `ats_id` is set, the ATS stage wins. Our portal shows it read-only and stops changing that candidate's status. Our agent stops nudging them.
- **Rejected in Fountain:** we record `ats_stage = rejected` and send nothing. The candidate hears from the client's ATS, so they never get two messages.
- **Not eligible never reaches the ATS,** so the GDPR art. 22 human sign-off stays where it is today, in our portal.

### 5. Field mapping
TL;DR: the 7 brief fields go into Fountain custom data, the summary into a note, the transcript in as a text file.

**Custom data on create is not confirmed.** The create page's text and its schema disagree on whether `data` and `funnel_id` are accepted. **Fallback:** create with name, email and phone only, then update the applicant with custom data and funnel in a second call. The outbox runs these as two ordered rows, so either way works.

| Our field | Fountain field | Notes |
|---|---|---|
| `full_name` | `name` | Required on create |
| email from the upload page | `email` | Required on create; see section 2 |
| `phone` (E.164) | `phone_number` | Required on create; used for dedupe |
| store chosen | `funnel_id` (one funnel per store or city) | On create if accepted, else on update |
| `country`, `language` | `data.country`, `data.language` | |
| 18 or over | `data.over_18` | Never the birth date |
| right to work | `data.right_to_work` (yes, not sure) | Never nationality or permit number |
| `postcode` | `data.postcode` | Never a full address |
| vehicle type, own vehicle, licence class, years held, insured | `data.vehicle_type`, `data.own_vehicle`, `data.licence_class`, `data.licence_years`, `data.insured` | |
| licence checked | `data.licence_verified_at`, `data.licence_verified_by` | The fact, not the photo |
| availability, schedule | `data.availability`, `data.schedule` | |
| experience | `data.experience_years`, `data.experience_platforms` | |
| start date | `data.start_date` | ISO date |
| booking | `data.call_slot` | |
| our id | `data.screening_id` | For dedupe and support |
| summary | note | Status, reason, flags, fields |
| transcript | `upload_and_link`, `transcript.txt` | Redacted copy; setting `ats_send_transcript` |

The custom data request shape and limits are UNCONFIRMED until we see the client's account.

### 6. Stage mapping
| Our status | Fountain stage | Pushed? |
|---|---|---|
| In progress | none | No |
| Qualified | none | No |
| Verified, email in | "Screened by WhatsApp" (first stage of each store funnel) | Yes |
| Verified, no email | none, flagged in our portal | Held |
| Not now | none, stays in our talent pool | No |
| Not eligible | none | No |

Back from Fountain: any stage name is stored as `ats_stage`. No mapping needed in that direction.

### 7. What we never send
An **allowlist**: only the keys in `ats_field_map` leave our system. Anything else is dropped by the payload builder, and a unit test fails if a payload has a key outside it.
- Document photos (licence, work permit). Fountain gets "licence verified on date, by recruiter", never the image.
- ID numbers (DNI, NIE, INE, CURP, passport). These are already redacted before storage.
- Special-category data: health, religion, ethnicity. Memory items and the transcript go as redacted copies. Today's redaction only takes out ID numbers, so the push needs this added first.
- Birth date, nationality, permit numbers, full address, insurance policy numbers.
- Internal traces, prompts, model output, scores.

### 8. Retries and the outbox
TL;DR: write an `ats_sync` row in the same transaction as the status change; the scheduler tick sends due rows.

```
ats_sync  id, candidate_id, op (create, update, note, file, stage, anonymise),
          payload, idempotency_key (unique), status (pending, held, done, dead),
          attempts, next_attempt_at, last_error, ats_ref, created_at, done_at
candidate + ats_id, ats_stage, ats_synced_at, email
```
- **Same transaction:** status change and outbox row commit together, so a crash never loses a push.
- **Held:** a create row waits in `held` until the email is in.
- **Order per candidate:** one candidate's rows go in id order; a create must finish before its update, note, file or stage rows.
- **Idempotency:** `idempotency_key = candidate_id + op + status version`, unique, so the same change is never queued twice.
- **Create is the risky one** (Fountain has no idempotency key). Before a retried create, list applicants by phone and check `data.screening_id`. If found, store that `ats_id` and skip.
- **Backoff:** 1, 5, 30, 120, 720 minutes (`ats_retry_schedule_minutes`), then `dead` after `ats_max_attempts` (6).
- **What retries:** timeouts, 429, 5xx. Other 4xx go straight to `dead`, since repeating a bad request won't fix it.
- Why a new table and not `due_item`: we need attempts, last error, a held state and a unique key. The same scheduler tick runs it, so no new process.

### 9. Webhook auth and dedupe
- **Signature:** HMAC-SHA256 of the raw body, keyed with the Fountain private API token, compared in constant time with `X-OBIQ-SIGNATURE-V2`. Bad signature: 401, nothing stored.
- **Replay:** Fountain signs no timestamp, so we store a hash of each body and ignore repeats.
- **Fast answer:** store, return 200, process in the background, the same pattern as the Twilio webhook.
- **Never fail a good webhook:** any request with a valid signature gets a 200, even if we can't match it or our processing fails later (logged and retried on our side). Each failure counts towards Fountain disabling the webhook.
- **Matching:** find our candidate by `ats_id`, then by `data.screening_id`. Unknown applicants (added in Fountain by hand) are logged and ignored.
- **Candidate dedupe on push:** before create, look up by `phone` on our side (already unique) and by phone in Fountain. An existing applicant is updated, not duplicated, and the recruiter sees a "returning applicant" flag.

### 10. Consent, deletion and retention
- **Lawful basis to push:** taking steps before a contract, for verified candidates only.
- **Erasure through us:** delete ours, queue a Fountain anonymise (it removes the person but keeps funnel counts); full delete is the fallback. **Erasure through Fountain:** its delete webhook, or the nightly reconcile finding the applicant gone, triggers ours.
- **Retention:** before handoff, our `retention_months` applies. After handoff, the client's ATS policy applies to their copy; our copy follows our retention. The deletion itself is [not built yet](../roadmap.md#compliance-must-be-done-before-launch).

### 11. Auth and secrets
- Env vars only: `FOUNTAIN_API_KEY`, `FOUNTAIN_API_SECRET` (OAuth client credentials, token cached for its 60 minute life), `FOUNTAIN_WEBHOOK_KEY` (the private token used to sign).
- Everything else is a setting in `config/ats.yaml`: base URL, funnel and stage ids, field map, retry schedule, rate limit, reconcile time.

### 12. Risks, errors and monitoring
| Risk | What we do |
|---|---|
| **Fountain disables our webhook** (only 2 retries, off after more than 10 failures in 24 h) | Always 200 on a valid signature; nightly reconcile fills the gap; alert if no webhook for `ats_webhook_silence_alert_hours` (24) while pushes are going out; re-enabling is a manual step in Fountain's settings |
| Riders don't give an email | Push held, flagged after 48 h, recruiter can add one |
| Custom data rejected on create | Create, then update (section 5) |
| Push keeps failing | `dead` row shows a "not in Fountain yet" badge, an event row, and a count in the recruiters' daily nudge, once that's built |
| Duplicate applicants | Phone lookup before create, screening id in custom data |

Logs: op, status code, duration and candidate id only. No names, phones, emails or bodies, as today. Later: Sentry alert when dead rows pass a threshold.

### 13. Rate limits at 10K a week
- About 5 calls per pushed candidate (create, update, note, file, stage or booking update).
- 10K a week is about 1,430 a day. **If as many as 60% get pushed** (an upper bound for this sum, not an expectation: only verified candidates with an email are pushed), that's about 4,300 calls a day, about 20 a minute at a busy hour.
- The nightly reconcile adds a few thousand reads, spread over about 30 minutes.
- Fountain allows 120 a minute. We self-limit to `ats_requests_per_minute: 100` and honour 429 with its reset header. A second key doubles the limit if ever needed.

### 14. Testing
| Layer | What | Where |
|---|---|---|
| Unit | Payload builder (allowlist, mapping), outbox ordering, held state and backoff, signature check with known vectors | `tests/`, `FakeAts` |
| Adapter | `FountainClient` against recorded responses (create, create rejected with data, 429, 500, timeout, anonymise) | recorded HTTP fixtures, no network |
| Contract | One run against a test funnel in the client's Fountain account (no confirmed sandbox) | manual, before pilot |
| Shadow | `ats_shadow_mode: true` builds and logs payloads, sends nothing | staging, one week |

### 15. Rollout and effort
| Step | What | Effort |
|---|---|---|
| 1 | `AtsClient` protocol, `FakeAts`, `ats_sync` table and migration, scheduler hook | 1 day |
| 2 | Payload builder with allowlist and field map, unit tests | 0.5 day |
| 3 | Email box on the upload page, held rows, no-email flag | 0.5 day |
| 4 | `FountainClient`: OAuth, create, update, note, file, stage, anonymise, rate limit; recorded tests | 1.5 days |
| 5 | Webhook route (signature, replay guard, stage and delete) and nightly reconcile | 1 day |
| 6 | Portal: read-only ATS stage, sync-failed and no-email badges, nudge count | 0.5 day |
| 7 | Shadow mode for a week, then contract test in the client's test funnel | 0.5 day plus a week waiting |
| 8 | Pilot one city's funnels, then all | 0.5 day |
| | **Total** | **about 6 days of work** |

### Later (parked)
- Push not-now talent pool candidates, if the client wants them in Fountain (needs an email from them some other way).
- Push qualified candidates before upload, if recruiters want them earlier.
- Push not-eligible candidates as rejected, if the client wants full funnel reporting.
- A unified ATS API (Kombo or Merge) if the client changes ATS or runs one per country.
- Use Fountain's own scheduling instead of our booking list.

## What would change it
- **Byron wants a working connection this week:** Workable, on a self-serve trial. Same interface, different adapter.
- **Fountain can't host in the EU or the client's lawyers reject a US DPA:** SmartRecruiters (Frankfurt).
- **The client already has an ATS:** use it.
- **The client prefers Fountain's own AI chat screening:** our agent becomes a front door that only hands off, or the integration isn't needed.
- **The client wants email in every record:** ask for it in the chat's optional tier instead of on the upload page.

## How we got here
- 29 Dec: Byron asked for an ATS integration design, ideally with "one you know how to connect to easily and has great docs". Design only, with every decision made by Claude and checked by Byron afterwards.
- Compared seven ATSs on fit, Spanish, EU hosting, API, webhooks, writes, GDPR and access. Fountain was the only one built for riders at volume; SmartRecruiters and Teamtailor were the only ones with EU hosting (search snippets); Workable was the only one with public pricing and a self-serve trial.
- Chose fit over easy access, and said so plainly, with Workable as the pick for a quick connection.
- A closer read of Fountain's create page showed email is required. The first draft used a placeholder address; that was dropped because a made-up address could bounce or reach a real person. Email is now asked on the upload page, and not-now candidates are no longer pushed.
- Fountain's webhook rules (2 retries, disabled after more than 10 failures in 24 h) moved the nightly reconcile from "later" into the design.

## Could not confirm from public docs
- Fountain: EU hosting, a sandbox or developer test account, price (third-party estimate only), whether `data` and `funnel_id` are accepted on create, custom data limits and request shape, the exact phone filter parameter, Spanish UI beyond release notes, presence in Spain and Mexico.
- Teamtailor: all API facts (its API docs couldn't be read).
- SmartRecruiters: notes endpoint, whether a stage move fires a webhook, how to get a sandbox.
- Workable: rate limits, EU hosting, Spanish UI.
- Greenhouse: Harvest v3 auth, rate limits and webhooks.
- Lever: EU hosting and custom fields.
- Spanish UI for SmartRecruiters, Workable, Greenhouse, Lever and Ashby.

## Sources
Labels: **(snippet)** means only seen in a search result, not read on the page. **(third-party)** means a guide or estimate, not the vendor.

Fountain
- Rate limits: https://developer.fountain.com/docs/rate-limitations
- Second key doubles the limit: https://developer.fountain.com/docs/frequently-asked-questions
- Webhooks, signature and retry rules: https://developer.fountain.com/reference/webhooks
- OAuth upgrade: https://developer.fountain.com/reference/hire-api-overview
- Create an applicant (name, email, phone required): https://developer.fountain.com/reference/post_v2-applicants.md
- Secure document upload: https://developer.fountain.com/reference/post_v2-applicants-id-secure-documents-upload
- List applicants: https://developer.fountain.com/reference/get_v2-applicants
- Delete an applicant: https://developer.fountain.com/reference/delete_v2-applicants-id
- Worker language support (snippet): https://help.fountain.com/en/articles/10844049-worker-experience-language-translations
- Webhook guide (third-party): https://hookdeck.com/webhooks/platforms/guide-to-fountain-webhooks-features-and-best-practices
- Price estimate (third-party, a competitor's blog): https://www.joinhomebase.com/blog/fountain-alternatives

SmartRecruiters
- Rate limits: https://developers.smartrecruiters.com/docs/customer-overview
- Webhook signature: https://developers.smartrecruiters.com/docs/receiving-webhook-notifications
- Application API: https://developers.smartrecruiters.com/docs/application-api-1
- Hosting, Frankfurt default (snippet): https://assets.smartrecruiters.com/legal/subprocessors
- Pricing: https://smartrecruiters.com/pricing

Teamtailor
- Security and EU region (snippet): https://teamtailor.com/en/security
- Data protection (snippet): https://support.teamtailor.com/en/collections/11905651-data-protection-privacy
- Webhooks (snippet): https://partner.teamtailor.com/company_webhooks
- Languages (snippet): https://www.teamtailor.com/en/productnews/teamtailor-available-in-50-languages/
- Pricing: https://www.teamtailor.com/en/pricing
- API guide (third-party): https://100hires.com/teamtailor-api.html

Workable
- Rate limit headers: https://workable.readme.io/reference/rate-limits
- Webhook subscriptions: https://workable.readme.io/reference/webhook-subscriptions-candidates-employees
- Pricing: https://workable.com/pricing
- Trial: https://help.workable.com/hc/en-us/articles/115011955988

Greenhouse
- Harvest API and v1/v2 removal: https://developers.greenhouse.io/harvest.html
- v3 migration (third-party): https://docs.workato.com/connectors/greenhouse/migration
- Subprocessors (snippet): https://greenhouse.com/subprocessors-in-use

Lever
- Developer docs: https://hire.lever.co/developer/documentation
- Webhooks: https://help.lever.co/hc/en-us/articles/20087284427677

Ashby
- Webhook signature: https://developers.ashbyhq.com/docs/authenticating-webhooks
- GDPR and US hosting (snippet): https://www.ashbyhq.com/gdpr
- Rate limits (third-party): https://www.activepieces.com/blog/ashby-api-keys-rate-limits-and-errors-2026-guide

Unified API
- Kombo Fountain connector (third-party): https://docs.kombo.dev/ats/connectors/fountain.md
