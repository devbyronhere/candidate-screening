---
title: Settings live in config, admin panel comes after the gate
status: agreed
date: 2026-12-26
basis: Judgment
backed_by: [../investigations/sqladmin-vs-django-admin.md]
settings: all, listed below
---
# Settings live in config, admin panel comes after the gate

## At a glance
- **Decision:** The core reads every setting from `config/*.yaml`, validated with Pydantic ([settings as YAML](settings-yaml-pydantic.md)). There's no settings screen: the admin panel isn't built yet ([roadmap](../roadmap.md)).
- **Why:** A real admin panel is needed in the end, but it isn't on the gate. Config keeps the behaviour switchable now without the UI cost.
- **Basis:** Judgment.
- **What would change it:** The gate passing early.

**Updated 28 Dec (Byron):** `config/defaults.py` became `config/*.yaml`. Settings are **never edited in the app**: no database overrides, no live tuning. A change is an edit to the YAML and a push, so the repo is always the truth. When the admin panel gets built, it may *show* settings with their reasons, read-only. Detail and reasons: [settings as YAML](settings-yaml-pydantic.md).

## Decision

**Rule:** where a choice rests on an assumption, or on how recruiters and candidates will really behave, it's a setting with a sensible default, not hard-coded. That way the client can tune it, and A/B tests or real use can inform it later.

Every setting in `config/` today. The ones we designed but didn't build are in [the second table](#designed-not-built-yet).

| Setting | Default | Basis | What it does |
|---|---|---|---|
| `bicycles_allowed` | Off | Judgment | Bicycles pass the vehicle gate |
| `insurance_reask_enabled` | On | Judgment | Explicit re-ask on insurance cover |
| `require_licence_upload` | On | Judgment | Licence photo needed before recruiter contact |
| `require_insurance_upload` | Off | Judgment | Insurance proof needed before recruiter contact |
| `require_registration_upload` | Off | Judgment | Registration needed before recruiter contact |
| `require_dgt_proof_upload` | Off | Judgment | Spain DGT proof needed before recruiter contact |
| `upload_reminder_hours` | 24, 72 | Judgment | When upload reminders go |
| `retention_months` | 12 | Assumption | How long we say we keep their details, confirmed by the client's DPO. Nothing deletes by it yet: that must be built before any real candidate uses this (Byron, 29 Dec 2026, [roadmap](../roadmap.md#compliance-must-be-done-before-launch)) |
| `whatsapp_window_hours` | 24 | Evidence | Meta's customer service window, after the candidate's last message ([24 h window](whatsapp-first-24h-window.md)) |
| `recap_after_silence_minutes` | 60 | Judgment | A candidate back after this long gets a one-line recap first ([journey](journey-order-booking-and-reprompts.md)) |
| `template_cost_usd` | utility: 0.02 | Evidence | Rough price per template, shown beside each simulated send ([24 h window](whatsapp-first-24h-window.md)) |
| `in_window_nudges` | After 60 min of silence; 2 h before the window closes | Judgment | List of free nudges inside the 24 h window, each "after X of silence" or "X before close" ([journey](journey-order-booking-and-reprompts.md)) |
| `outside_window_nudges` | One utility template after the window closes | Judgment | List of paid template nudges after the window, each "X after close" |
| `reprompt_enabled_by_stage` | Required, uploads, booking: on. Optional: inside window only. Consent: off | Judgment | Which stages get chased |
| `call_slots` | 30 min, 10:00 to 18:00, Monday to Friday, per country | Assumption | Recruiter call slots offered for booking |
| `call_slots_offered`, `call_slots_offered_per_day` | 10, 5 | Evidence + Judgment | Times in one message (a tappable WhatsApp list, if we add one, allows 10), and how many from one day ([journey](journey-order-booking-and-reprompts.md)) |
| `call_slots_days_ahead`, `call_min_notice_minutes` | 14, 60 | Judgment | How far ahead a call can be, and how soon |
| `call_reminder_enabled`, `call_reminder_minutes_before` | On, 60 | Judgment | One reminder before the booked call |
| `optional_questions` | Vehicle in own name, hours a week | Judgment | Asked once each after booking |
| `shift_length_hours` | 3.5 | Assumption | Turns the shifts they picked into hours a week for the summary |
| `llm_model` | Claude Haiku 5.5 | Evidence + Judgment | Main model |
| `llm_fallback_model` | Claude Sonnet 5.6 | Judgment | Gets one try when the main model has failed, straight away on a 5xx or a refusal ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `start_date_max_days` | 30 | Assumption | A start date later than this means not now |
| `stores` | 16 synthetic stores at real neighbourhoods in Madrid and Mexico City | Assumption | Store list used for matching ([store matching](store-matching-by-distance.md)). Each store has name, city, postcode, coordinates, open or closed, and whether it supplies the vehicle (yes or no, all no today, [vehicle supply](vehicle-supply-per-store.md)) |
| `supplied_vehicle_type` | Moped | Assumption | What a store's own vehicle counts as in the licence check ([vehicle supply](vehicle-supply-per-store.md)) |
| `licence_rules` | Spain: moped AM, A1, A2, A or B; motorbike A1, A2 or A, or B held 3 years; car B. Mexico: moped or motorbike A1 or A2; car A or A2. Bicycles and e-bikes need none | Evidence | Which licence covers which vehicle ([licence gate](licence-gate-by-vehicle.md)) |
| `supplied_vehicle_max_distance_km` | 5 | Assumption | Distance limit to a store that supplies the vehicle, since the rider only has to get there. Default from [comparable chains](../investigations/comparable-chains-rider-ops.md) |
| `max_distance_km_by_vehicle` | Moped 10, motorbike 10, car 12. Bicycle and e-bike 4, used only if `bicycles_allowed` is switched on. Defaults from [comparable chains](../investigations/comparable-chains-rider-ops.md) | Assumption | Straight-line distance limit from candidate to store |
| `max_stores_shown` | No limit | Judgment | How many matching stores to list |
| `location_fuzzy_cutoff` | 0.88 | Judgment | How alike a misspelt neighbourhood must be to a known one, 1 being identical (moved out of the code 29 Dec, [store matching](store-matching-by-distance.md)) |
| `location_pin_allowed` | On | Judgment | Accept a WhatsApp location pin |
| `offer_commute_when_none_nearby` | On | Judgment | Ask about commuting to the nearest store when none are in reach |
| `country_from_phone_prefix` | On | Judgment | Starting country from the number's country code |
| `prefix_country_map` | +34 Spain, +52 Mexico, other Europe Spain, Latin America and +1 Mexico | Assumption | How country codes map to a country |
| `default_country` | Spain | Judgment | Used when the code doesn't map |
| `shift_slots` | Lunch, dinner | Evidence | Slots in the availability grid ([comparable chains](../investigations/comparable-chains-rider-ops.md)) |
| `min_age` | 18, per country | Judgment (Spain), Evidence (Mexico) | Age knockout ([right to work and age](right-to-work-and-age.md)) |
| `require_work_permit_upload` | On in both countries, only for people who say they work on a permit | Judgment | Proof of work authorisation before recruiter contact |
| `nationality_words` | Spanish, EU, EEA and Swiss, and Mexican, in both languages | Judgment | A nationality that needs a permit where the job is doesn't count as citizenship, and one that does only counts when it's clearly their own ([right to work and age](right-to-work-and-age.md)) |
| `dual_nationality_words` | "doble nacionalidad", "dual nationality" and similar | Judgment | Someone with two nationalities still counts as a citizen. If they name the other country's straight after, they have to name the second one too |
| `send_rejection_notices` | On | Judgment | Confirmed not-eligible candidates get a notice. Off means no notice is sent |
| `rejection_confirm_target_hours` | 24 | Judgment | Not-eligible drafts older than this are marked overdue in the portal |
| `rejection_contact_email` | A made-up address | Assumption | The way to reach a person, named in every rejection notice |
| `acknowledgement_words` | ok, no, vale, gracias, thanks and similar | Judgment | A message of only these after a rejection notice doesn't bring the candidate back to a recruiter |
| `notice_lookup_slack_seconds` | 60 | Judgment | How much before a cut-off send a message in Twilio's log still counts as that one, to cover clock skew |
| `default_language` | Spanish | Judgment | Used when the first message doesn't show a language |
| `llm_connect_timeout_seconds` | 5 | Judgment | Connection problems fail fast and retry ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `llm_timeout_seconds` | 30 | Judgment | Time per try; conservative so a slow healthy answer isn't cut off ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `turn_budget_seconds` | 60 | Judgment | Cap on the whole fallback ladder for one turn ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `holding_message_after_seconds` | 10 | Judgment | Send "Un segundo…" once if a reply is slow ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `llm_max_retries` | 1 | Judgment | Our own retries after a network error, a timeout or a 429. A 5xx goes straight to the fallback model ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `stalled_turn_retry_minutes` | 1, 5, 15 | Judgment | Delays for retrying a turn whose extraction failed ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `missed_message_max_tries` | 3 | Judgment | Later turns that try again to read a message nobody could, before a recruiter does (added 29 Dec, [STOP](logging-security-privacy.md#stop-works-without-claude-29-dec)) |
| `chat_history_max_messages` | 40 | Judgment | Messages sent to the reply call; a screening is about 20 to 30, the memory covers older ones ([agent architecture](agent-architecture-state-machine.md)) |
| `memory_max_items` | 20 | Judgment | Free-form memory items sent to the model, newest kept; never-drop items sit outside it ([agent architecture](agent-architecture-state-machine.md)) |
| `memory_note_max_chars` | 300 | Judgment | Where one stored note, question or memory item is cut (moved out of the code 29 Dec, [agent architecture](agent-architecture-state-machine.md)) |
| `max_questions_per_message` | 1 | Judgment | Up to 2 pairs short, closed questions; kept at 1 for v1, A/B test later ([agent architecture](agent-architecture-state-machine.md)) |
| `reply_max_chars` | 300 | Judgment | Default length limit checked on every reply ([agent architecture](agent-architecture-state-machine.md)) |
| `reply_max_chars_by_step` | Read-back 500, store lists 500, call times 500, a not eligible message with a tip 420, others use `reply_max_chars` | Judgment | Some steps are naturally longer; counts the whole message, lists included, links not ([reply checks](reply-checks-and-allowed-facts.md)) |
| `reply_checks` | Enforce: schema, asks, length, ID requests, ID numbers, outcome before sign-off, invented money, times, dates and URLs, upload link, names the country, other country, language. Shadow: step words, other numbers | Judgment | Mode per reply check: off, shadow (log only) or enforce ([reply checks](reply-checks-and-allowed-facts.md)) |
| `language_check_min_chars`, `language_check_min_words`, `language_check_min_ratio` | 40, 3, 2 | Judgment | When a reply counts as being in the wrong language: long enough to tell, with at least 3 common words of the other language and more than twice as many as the right one (moved out of the code 29 Dec, [reply checks](reply-checks-and-allowed-facts.md)) |
| `language_check_sentence_min_words` | 2 | Judgment | The same count for one sentence, with the same ratio, so a short one in the wrong language is caught inside a longer message (added 29 Dec, [reply checks](reply-checks-and-allowed-facts.md)) |
| `public_job_facts` | Empty | Judgment | Client-approved facts the agent may state (pay range, contract hours, shift times); empty means "a recruiter will tell you" ([reply checks](reply-checks-and-allowed-facts.md)) |
| `llm_max_tokens` | 2,048 | Evidence | Output budget per call; Haiku 5.5 thinking counts toward it. Raised from 1,024 on 29 Dec, which cut off 5.6% of recorded extraction tries ([Claude calls](claude-calls-json-outputs-two-step.md)) |
| `llm_effort` | Medium | Evidence + Judgment | Effort sent on every call. Medium is Haiku 5.5's own default, sent explicitly so it's visible; the latency test decides whether low is enough (added in the build, [Claude calls](claude-calls-json-outputs-two-step.md)) |
| `llm_bad_output_retries` | 1 | Judgment | Retries on the same model after bad JSON or a schema miss, told what was wrong. The retry counts for other failures are fixed in code (added in the build, [timeouts and fallback](model-timeouts-and-fallback.md)) |
| `llm_schema_in_prompt_calls` | `[extract]` | Evidence | Calls whose schema goes to the main model in the prompt, checked by code, because Haiku 5.5 can't enforce it (a live 400); the fallback always gets it enforced ([Claude calls](claude-calls-json-outputs-two-step.md)) |
| `llm_retry_max_tokens` | 4,096 | Judgment | Output budget for the one retry after a call runs out of tokens, and for the fallback model's single try ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `llm_fallback_budget_share` | 0.5 | Judgment | Part of the time left that each main-model try keeps back for the fallback model (added 29 Dec, [timeouts and fallback](model-timeouts-and-fallback.md)) |
| `llm_price_usd_per_million_tokens` | Haiku 5.5 $0.10 in, $0.50 out; Sonnet 5.6 $2.00 in, $10.00 out; cache reads 0.1 times input, writes 1.25 times | Evidence (Claude API list prices, Dec 2026) | Turns each call's token counts into dollars; an unlisted model pays the dearest price (added 29 Dec, [Claude calls](claude-calls-json-outputs-two-step.md#cost-limit-per-screening)) |
| `max_cost_per_screening_usd` | 1.00 | Judgment (Byron's call) | Spend limit per screening. A screening measures about 1.6 cents, so it only catches runaway loops. Evals fail over it; a live chat carries on and is flagged for a recruiter (agreed 29 Dec, Byron reviewing, [Claude calls](claude-calls-json-outputs-two-step.md#cost-limit-per-screening)) |
| `country_timezones` | Spain Europe/Madrid, Mexico America/Mexico_City | Evidence | Which local date "today" and "next Monday" mean (added in the build, [start date](start-date-and-ready-soon.md)) |
| `max_field_attempts` | 2 | Assumption | Failed tries on one field before the agent moves on and flags it (added in the build, [open questions](../open-questions.md#build-assumptions-28-dec)) |
| `max_redirects_per_field` | 1 | Judgment | Polite redirects for rude or off-topic input before it counts as a failed try (added 29 Dec, [open questions](../open-questions.md#build-assumptions-28-dec)) |
| `example_date_days_ahead` | 14 | Judgment | How far off the date in an example is, never past `start_date_max_days` (added 29 Dec, [reply checks](reply-checks-and-allowed-facts.md)) |
| `month_part_days` | Start 1, middle 15, end 25 | Assumption | The day a month with no day stands for, like "early March" (added 29 Dec, [start date](start-date-and-ready-soon.md)) |
| `experience_platforms` | Each platform with the names people use for it: Glovo, Uber Eats, Just Eat, Rappi, DiDi Food, Deliveroo | Evidence | Delivery apps recognised in the experience answer; anything else is stored as "other" (added in the build, [screening questions](screening-questions.md)) |
| `database_url` | `sqlite:///data/screening.db` | Judgment | Where the data lives: one SQLite file on the volume ([database](database-sqlite-sqlmodel.md)) |
| `sqlite_busy_timeout_ms` | 5,000 | Judgment | How long a second writer waits for SQLite's single write lock before failing (added in the build, [database](database-sqlite-sqlmodel.md)) |
| `text_sender` | `twilio` | Judgment | Who sends free text: Twilio, or `recorded`, which tests and evals use ([sender interface](sender-interface-and-simulated-templates.md)) |
| `twilio_whatsapp_from` | Our own WhatsApp number | Evidence | The number we send from. It has to be the one candidates write to ([webhook](twilio-webhook-ack-then-reply.md)) |
| `public_base_url` | Not set | Judgment | This deployment's own https address, for upload links. The `PUBLIC_BASE_URL` environment variable wins over it. Without either, no upload link goes out ([upload storage](document-upload-storage.md)) |
| `twilio_http_timeout_seconds` | 10 | Judgment | A Twilio call slower than this counts as failed ([webhook](twilio-webhook-ack-then-reply.md)) |
| `delete_inbound_media` | On | Judgment | Photos and voice notes sent in the chat are deleted from Twilio unread ([WhatsApp boundary](whatsapp-boundary.md)) |
| `send_min_interval_seconds` | 3 | Evidence | Gap between outbound messages. Set for the sandbox limit, kept as a safe default ([webhook](twilio-webhook-ack-then-reply.md)) |
| `inbound_reconcile_enabled` | On | Judgment | Runs the catch-up job below ([webhook](twilio-webhook-ack-then-reply.md)) |
| `inbound_reconcile_minutes` | 5 | Judgment | How often the catch-up job lists inbound messages from Twilio to find any missed while our server was down; also runs on start-up ([webhook](twilio-webhook-ack-then-reply.md)) |
| `inbound_reconcile_overlap_minutes` | 10 | Judgment | How far behind its last run each catch-up looks, to cover clock skew ([webhook](twilio-webhook-ack-then-reply.md)) |
| `inbound_reconcile_page_size` | 100 | Judgment | Messages per page when listing from Twilio; every page is read ([webhook](twilio-webhook-ack-then-reply.md)) |
| `server_host`, `server_port` | 0.0.0.0, 8000 | Judgment | Where the app listens. Railway's `PORT` variable wins over the port ([hosting](hosting-railway-always-on.md)) |
| `simulated_templates` | On | Evidence | Templates after the window are logged and labelled simulated, not delivered. Off stops the app at start-up, since no real template sender exists yet ([sender interface](sender-interface-and-simulated-templates.md)) |
| `web_chats_per_day` | 50 | Judgment | New demo web chats allowed in any 24 hours, since each one costs Claude credit. 0 stops new ones ([web chat](web-chat-for-the-demo.md)) |
| `web_chat_message_max_chars` | 4096 | Judgment | Longest message the web chat takes, the same as WhatsApp's own limit ([web chat](web-chat-for-the-demo.md)) |
| `web_chat_poll_seconds` | 1.5 | Judgment | How often an open chat page looks for new messages ([web chat](web-chat-for-the-demo.md)) |
| `test_clock_enabled` | On (evals and the hand-in demo). Production sets it to off in config | Judgment | Lets the 24 h window and nudges be fast-forwarded; shows the admin Test clock panel in the portal (agreed, [sender interface](sender-interface-and-simulated-templates.md)) |
| `test_clock_presets` | +1 h, +24 h, +25 h | Judgment | Preset jump buttons on the Test clock panel, beside Next event and a custom amount ([sender interface](sender-interface-and-simulated-templates.md)) |
| `test_clock_max_jump_hours` | 168 | Judgment | Largest custom jump allowed, so a typo can't jump the demo months ahead ([sender interface](sender-interface-and-simulated-templates.md)) |
| `interactive_messages_enabled` | On | Assumption | Buttons for up to 3 fixed choices; off puts the choices in the text instead ([buttons and lists](interactive-messages-with-text-fallback.md)) |
| `scheduler_tick_seconds` | 60 | Judgment | How often the scheduler sends due nudges and reminders ([scheduler](scheduler-in-app-due-items.md)) |
| `upload_max_mb` | 10 | Judgment | Largest upload accepted per file ([upload storage](document-upload-storage.md)) |
| `upload_allowed_types` | JPEG, PNG (HEIC and PDF later) | Judgment | File types the upload page accepts, checked on the server ([upload storage](document-upload-storage.md)) |
| `uploads_dir` | `data/uploads` | Judgment | Where the photos are kept: on the data volume, outside the static folder (added in the build, [upload storage](document-upload-storage.md)) |
| `upload_max_megapixels` | 50 | Evidence | Largest picture accepted; the biggest iPhone photo is 48 megapixels (added in the build, [upload storage](document-upload-storage.md)) |
| `upload_max_megapixels_whole` | 16 | Evidence (measured 29 Dec) | The lower limit for a PNG or progressive JPEG, which can't be shrunk while it's opened and so fills the memory (added in the build, [upload storage](document-upload-storage.md)) |
| `upload_photo_max_side_px` | 2,400 | Judgment | Longest side of the saved copy (added in the build, [upload storage](document-upload-storage.md)) |
| `upload_jpeg_quality` | 85 | Judgment | Quality of the saved copy (added in the build, [upload storage](document-upload-storage.md)) |
| `upload_max_parallel` | 1 | Evidence (measured 29 Dec) | Photos opened at once, the rest wait; the worst one takes 215 MB (added in the build, [upload storage](document-upload-storage.md)) |
| `uploads_done_max_attempts` | 3 | Judgment | Tries at carrying the chat on after the last photo, about a minute apart and the upload page's own included, before a recruiter gets a flag (added in the build, [scheduler](scheduler-in-app-due-items.md)) |
| `upload_link_valid_days` | 7 | Assumption | Upload link expiry; covers the 24 h and 72 h reminders ([upload storage](document-upload-storage.md)) |
| `upload_link_single_use` | On | Judgment | Link closes once every required slot is in; reopens with saved progress until then ([upload storage](document-upload-storage.md)) |
| `session_cookie_days` | 7 | Judgment | How long a recruiter stays logged in: the cookie's max-age, and since 28 Dec also the server-side session's lifetime from login. Revoking sessions added no new setting (agreed, [portal login](portal-login-password-session.md)) |
| `login_max_failures` | 5 | Judgment | Wrong passwords in a row before a username is locked (agreed, [portal login](portal-login-password-session.md)) |
| `login_lockout_minutes` | 15 | Judgment | How long the lockout lasts, and how far back failures count (agreed, [portal login](portal-login-password-session.md)) |
| `login_max_parallel_checks` | 2 | Judgment | Logins checked at once, the rest wait; each check takes 64 MiB of memory (added 29 Dec, [portal login](portal-login-password-session.md)) |
| `max_request_body_bytes` | 65,536 | Judgment | A bigger request gets a 413 before it's read in full (added 29 Dec, [logging and privacy](logging-security-privacy.md)) |
| `shutdown_drain_seconds` | 20 | Judgment | On a redeploy, how long running turns get to finish (added 29 Dec, [webhook](twilio-webhook-ack-then-reply.md)) |
| `quick_reply_keep_seconds` | 60 | Assumption | How long a message with buttons stays as a content item in Twilio before it's deleted (added 29 Dec, [buttons and lists](interactive-messages-with-text-fallback.md)) |
| `hsts_max_age_days` | 365 | Evidence (common recommendation) | How long browsers keep to HTTPS only (agreed, [portal login](portal-login-password-session.md)) |
| `recruiters` | One synthetic admin, `demo` | Judgment | Portal logins: username, name, argon2id hash and admin flag. Hashes made with `uv run python -m screening.web.hash_password`; passwords never in the repo (added in the build, [portal login](portal-login-password-session.md)) |
| `portal_list_limit` | 200 | Judgment | Most candidates the list shows at once, latest activity first; the page says when the cap is hit (added in the build, [recruiter portal](recruiter-portal-and-whatsapp.md)) |
| `eval_turn_gap_seconds` | 30 | Judgment | How far the eval clock moves before a scenario turn that sets no gap ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `eval_max_message_chars` | 300 | Judgment | Longest agent message an eval accepts ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `eval_max_list_message_chars` | 500 | Judgment | The same for a store list or the read-back ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `eval_max_tip_message_chars` | 420 | Judgment | The same for a not eligible message that says what the job needs (added 29 Dec, [sign-off](human-sign-off-on-outcomes.md)) |
| `eval_max_emoji` | 1 | Judgment | Most emoji in the hello or an outcome message; none anywhere else ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `eval_max_fallback_replies` | 1 | Judgment | Most pre-written replies in a live or recorded eval run before it fails, since past that it says little about the model (added 29 Dec, [eval runner](evals-pytest-yaml-scenarios.md)) |
| `eval_min_replayed_runs` | 144 | Judgment | The suite fails if fewer runs have a cassette. Every run that can run has one since the final live round on 29 Dec. Raise it with each recording round ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `trace_store_allowed_facts` | On | Judgment | Save the allowed facts with each trace, to see why a reply was blocked ([turn traces](turn-traces-and-event-log.md)) |

## Designed, not built yet
None of these are in `config/`, and no code reads them. They come with their features ([roadmap](../roadmap.md)).

| Setting | Planned default | Basis | What it would do |
|---|---|---|---|
| `verification_score_weight` | To be set | Judgment | Score boost for uploads ([ranking](verification-in-ranking.md)) |
| `verified_first_default` | On | Judgment | "Verified first" in the queue starts on ([ranking](verification-in-ranking.md)) |
| `start_date_auto_promote` | On | Judgment | Move not-now candidates back to qualified near their start date ([start date](start-date-and-ready-soon.md)) |
| `contract_sizes_by_country` | Spain 12, 16, 20, 30 h; Mexico 24, 32, 40 h | Evidence | Contract sizes the hours answer is matched to ([comparable chains](../investigations/comparable-chains-rider-ops.md)) |
| `ai_document_checks_enabled` | Off | Judgment | AI pre-checks on uploads ([document checks](onboarding-document-checks.md)) |
| `recruiter_nudges` | Daily review 09:00 local; call reminder 15 min before; overdue alert past `rejection_confirm_target_hours` | Judgment | Recruiter WhatsApp nudges, counts and links only ([recruiter portal](recruiter-portal-and-whatsapp.md)) |
| `recruiter_nudge_recipients` | All recruiters, each can mute | Judgment | Who gets them ([recruiter portal](recruiter-portal-and-whatsapp.md)) |
| `llm_retries_by_failure` | See the table in the decision | Judgment | One setting for the retry count per kind of failure. Today two counts are settings and the rest is code ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `stall_suspect_hours` | 2 | Judgment | Silence after a fallback that flags a suspected stall ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `outage_stall_threshold` | 3 in an hour | Judgment | Stalls that trigger an outage banner ([timeouts and fallback](model-timeouts-and-fallback.md)) |
| `twilio_webhook_overrides` | Retry up to 3 times on connect failure, timeout or 5xx, within 15 s | Evidence + Judgment | Twilio's webhook retry settings, set on the URL ([inbound delivery](../investigations/twilio-inbound-delivery.md)) |
| `twilio_send_retry_schedule` | 10 s, 1 min, 5 min, 30 min, 2 h | Judgment | Retries for a Twilio 429 or 5xx on send, never past the 24 hour window ([webhook](twilio-webhook-ack-then-reply.md)) |
| `sim_evals_enabled` | Off | Judgment | Runs the simulated-candidate evals ([eval runner](evals-pytest-yaml-scenarios.md)) |
| `sim_model` | Claude Haiku 5.5, then a non-Claude model | Judgment | Model that plays the candidate ([simulated candidate](../investigations/simulated-candidate-evals.md)) |
| `sim_runs_per_persona` | 5 | Judgment | Simulated runs per persona ([simulated candidate](../investigations/simulated-candidate-evals.md)) |
| `sim_pass_bar` | 80% | Judgment | Share of runs a persona must pass ([simulated candidate](../investigations/simulated-candidate-evals.md)) |
| `report_default_days` | 7 | Judgment | Date range for the report command ([turn traces](turn-traces-and-event-log.md)) |
| `aggregate_retention` | Keep | Judgment | Anonymised totals survive candidate deletion ([turn traces](turn-traces-and-event-log.md)) |

## Why
- Settings in one folder are easy to test and easy to show in the video.
- The admin panel, with an AI-readable change log, is on [the roadmap](../roadmap.md), under production ready, read-only.

## What would change it
- Time left after the gate. The panel is a strong extra for the demo.
