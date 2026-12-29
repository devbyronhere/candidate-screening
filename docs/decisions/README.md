# Decisions

**TL;DR:** every choice behind the product, 46 in all, one short file each. Open any of them and the "At a glance" block gives you the decision, the reason, what it rests on and what would change it.

## Start with these six
| The choice | Why |
|---|---|
| [Code runs the conversation, not the AI](agent-architecture-state-machine.md) | Every rule can be tested and explained |
| [A person signs off every "not eligible"](human-sign-off-on-outcomes.md) | It's fair, and GDPR limits decisions made only by a machine |
| [The candidate messages first](whatsapp-first-24h-window.md) | No cold calls that nobody answers |
| [No ID numbers or document photos in the chat](whatsapp-boundary.md) | WhatsApp forbids it, and a secure page is safer |
| [Code checks every reply before it goes out](reply-checks-and-allowed-facts.md) | The AI can't invent pay, dates or links |
| [A small, cheap model, with a bigger one behind it](llm-choice.md) | Code does the reasoning, so a screening costs under 2 cents |

## How to read the list
- **Basis** is what a choice rests on: **Evidence** (a linked source), **Judgment** (our call) or **Assumption** (a guess to check with the client). The research is in [investigations](../investigations/).
- **Status** is **Agreed** or **Proposed**. "Under review" means it's built as recommended, and Byron may still change it.
- **Not built yet** marks a design kept for later. Those are on the [roadmap](../roadmap.md).

**Jump to:** [Process](#process) · [Channel](#channel) · [Screening flow](#screening-flow) · [Documents](#documents) · [Ranking](#ranking) · [Legal and consent](#legal-and-consent) · [LLM and evals](#llm-and-evals) · [Settings](#settings) · [Technical](#technical-decisions)

## Process

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Build the core first, behind a 9-point gate](core-first-gate.md) | Nothing extra gets built until the 9 gate points pass | Judgment | Agreed |
| [Claim now, prove later](claim-now-prove-later.md) | Self-declared answers in chat, documents proven later by a person | Judgment | Agreed |

## Channel

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Design the flow around the WhatsApp 24 hour window](whatsapp-first-24h-window.md) | Candidate starts the chat, AI collects everything and aims to have the call booked inside the window | Evidence + Judgment | Agreed |
| [Web chat for the demo, WhatsApp for production](web-chat-for-the-demo.md) | The demo runs on a labelled web chat with the same agent behind it, because replies from our WhatsApp number were blocked. Both are built, and WhatsApp is switched off for the demo | Evidence + Judgment | Agreed 29 Dec 2026 by Byron |
| [What stays in WhatsApp and what leaves it](whatsapp-boundary.md) | Conversation in chat, document photos and ID numbers never; media sent in chat is deleted from Twilio unread, and always gets a short reply. A typed ID number is taken out before it's stored or read by Claude | Evidence | Agreed; typed ID numbers 29 Dec 2026 (under review) |

## Screening flow

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [What the screening asks](screening-questions.md) | 7 brief fields plus age, right to work, vehicle, insurance and plan-to-fix follow-ups. "In your name" and hours a week are optional, after the call is booked. Availability that fits two options gets a choice question. Matching shifts to each store isn't built | Evidence + Judgment | Agreed; the availability choice and leaving out the shift gate 29 Dec 2026 (under review) |
| [Licence class must match the vehicle, per country](licence-gate-by-vehicle.md) | Per-country licence and vehicle table, bicycles off by default. In Mexico City an A2 covers motorbikes and cars. In Spain "scooter" is asked about, and a country switch asks the licence again | Evidence | Agreed; the 29 Dec additions are build defaults for Byron to review |
| [Outcomes and statuses](outcomes-and-statuses.md) | In progress, qualified, verified, not now, not eligible. An unanswered gate is a not eligible draft for a recruiter. A one-word name is kept and flagged. The latest answer wins after the outcome too, unless a document or a recruiter decision contradicts it, and STOP keeps the last outcome they heard | Judgment + Evidence | Agreed; the latest answer wins, 29 Dec 2026 by Byron; unanswered gates and one-word names 29 Dec 2026 (under review) |
| [Match candidates to stores by straight-line distance](store-matching-by-distance.md) | Neighbourhood, postcode or pin, every store within a max distance per vehicle, offer a commute if none, however far the nearest store is | Evidence + Judgment + Assumption | Agreed; no distance limit 29 Dec 2026 by Byron |
| [Recruiter portal first, WhatsApp for nudges](recruiter-portal-and-whatsapp.md) | All recruiter work in a mobile web portal; candidate contact from the company number. Not built yet: WhatsApp nudges to recruiters (counts and links only) and masked calls | Evidence + Judgment | Agreed |
| [Journey order, call booking and re-prompts](journey-order-booking-and-reprompts.md) | Required questions, uploads, book a call, optional questions, consent; tunable nudges inside and after the window. Every nudge asks the pending question again, and the silence nudge opens with a statement. Built | Judgment + Evidence | Agreed; the silence nudge wording 29 Dec 2026 by Byron |
| [Ask about right to work and age, with proof where it matters](right-to-work-and-age.md) | 18+ and right to work asked in both countries; people who say they work on a permit upload proof before a recruiter calls, in both. A nationality from the other country ("soy mexicano" in Spain) isn't citizenship, so we ask again | Evidence + Judgment + Assumption | Agreed; the nationality rule (29 Dec 2026) is a default for Byron to confirm |
| [Each store says whether it supplies the vehicle](vehicle-supply-per-store.md) | v1 supplied or not per store, always ask about own vehicle. Mixed fleets not built yet | Evidence + Judgment + Assumption | Agreed (v1), proposed (v2 mixed fleet) |
| [Infer the country from the phone number, and say it out loud](country-from-phone-number.md) | +34 Spain, +52 Mexico, foreign codes mapped, country stated so it can be corrected. A place only the other country has gets "which country do you want to work in?", and code writes the first question after a switch. The model reads the country, code only a bare place name. Once we hold a document or a recruiter has decided, naming the other country only flags a recruiter | Judgment + Assumption | Agreed; the which country question and the switch wording 29 Dec 2026 by Byron; the verified rule is a default for Byron to confirm |
| [Start date decides "ready soon"](start-date-and-ready-soon.md) | Within 30 days passes, later is not now with a ready-by date. Moving them back automatically is not built yet. "Whenever" means as soon as possible | Judgment | Agreed; "whenever" 29 Dec 2026 by Byron |
| [A list of common short answers, read by code](common-answers-list.md) | "None", "cuando sea", "me da igual": one config list per question and language, matched on the whole message, beats the model | Judgment | Agreed 29 Dec 2026 by Byron |

## Documents

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Documents arrive through one secure upload page](documents-via-upload-page.md) | One link, one mobile page, a slot per document, no login. Built | Evidence + Judgment | Agreed |
| [Licence photo upload before recruiter contact](licence-upload-before-recruiter.md) | Licence photo required by default, plus the residence card for people on a permit; other documents are settings. Built | Judgment | Agreed |
| [Document and background checks](onboarding-document-checks.md) | Recruiter signs off every document, no criminal or social checks. AI checks to help them are not built yet | Evidence + Judgment | Agreed |

## Ranking

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Verified candidates rank higher](verification-in-ranking.md) | Score boost for uploads plus a "verified first" toggle. Not built yet: the portal lists the latest activity first | Judgment | Agreed |

## Legal and consent

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [A person signs off on every negative outcome](human-sign-off-on-outcomes.md) | Recruiter confirms or overturns each not eligible in the portal before the candidate is told, and decides again if an answer changes. Built. If a licence, vehicle or insurance is all that's missing, the message says what the job needs. Batch review for not now is not built yet | Evidence | Agreed; the tip, the notice and deciding again 29 Dec 2026 by Byron |
| [Ask everyone the keep-me question at the end](talent-pool-keep-me-question.md) | Separate yes or no consent for the talent pool, silence is no. Qualified people get it last, after the upload and booking steps. The agreed words are added by code | Evidence + Assumption | Agreed |

## LLM and evals

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Which LLM](llm-choice.md) | Haiku 5.5 for the demo, production gated on DPA and eval | Evidence + Judgment | Agreed (demo), proposed (production) |
| [Evals, with Claude as the baseline](evals-with-claude-as-baseline.md) | Three layers, expected answers written by us. The third, a simulated candidate and a tone judge, is not built yet | Judgment | Agreed |

## Settings

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Settings live in config, admin panel after the gate](settings-in-config-admin-panel-after-gate.md) | All settings in `config/*.yaml` (was `defaults.py`), never edited live. The read-only admin panel is not built yet | Judgment | Agreed |

## Technical decisions

All agreed except the ATS design, which is still proposed. The one-line justification for every decision is in [why we chose it](../why-we-chose.md).

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Reply checks and allowed facts](reply-checks-and-allowed-facts.md) | Every reply checked by code; each check off, shadow or enforce; three dropped as too strict; invented facts caught against a set rebuilt every turn. An approved pay fact allows only its own amount. An answer we can't use gets a pre-written "I didn't understand" with an example that works, "I don't know yet" gets "No problem", and giving up on a question is said once. Two questions in one message isn't blocked | Judgment | Agreed; the last three and the other-country check 29 Dec 2026 by Byron |
| [Agent architecture, a state machine in code](agent-architecture-state-machine.md) | Code owns stages, gates and outcomes; the model extracts fields and memory and words replies; add-ons for natural replies; candidate memory with typed fields and a model-kept list | Judgment | Agreed |
| [Call Claude with JSON outputs, in two steps](claude-calls-json-outputs-two-step.md) | JSON outputs checked with Pydantic to extract, code decides, a second call words the reply; no forced tool use. Updated 28 Dec: the extraction schema goes to Haiku in the prompt, checked by code, since Haiku can't enforce one that big. Updated 29 Dec: a $1 cost limit per screening; evals fail over it, a live chat carries on and is flagged for a recruiter | Evidence + Judgment | Agreed; the cost limit 29 Dec 2026 (under review) |
| [Model timeouts and fallback](model-timeouts-and-fallback.md) | Conservative timeouts (30 s per try, 60 s per turn, holding message at 10 s), retries by failure type, Sonnet, then pre-written or canned wording; stalled turns retried, then flagged for a recruiter and the candidate told once. Retries run in our code, and half the time left is kept for Sonnet's one try. Unexpected errors and a missing API key go down the same ladder | Evidence + Judgment | Agreed; the give-up line is final (Byron, 29 Dec); the retry change agreed 29 Dec 2026 (under review) |
| [Answer Twilio's webhook at once, reply via REST](twilio-webhook-ack-then-reply.md) | Store, return 200, run the turn in the background, per-candidate lock; catch-up job for messages missed while down, timed from when they were sent; a redeploy waits for running turns. Built 29 Dec. In a live test messages arrived and were answered, but WhatsApp blocked the replies. Switched off for the demo. Send retries and the status callback are not built yet | Evidence + Judgment | Agreed |
| [One FastAPI service](web-framework-fastapi.md) | Webhook, upload page, booking and portal in one async app. SQLAdmin was picked for the admin panel, which is not built yet | Judgment | Agreed |
| [Recruiter portal in Jinja and HTMX](portal-ui-htmx.md) | Server-rendered mobile pages, one CSS layer, no separate front end; ports almost as-is to Django later | Evidence + Judgment | Agreed |
| [Agent logic independent of the framework](agent-logic-independent-of-framework.md) | Agent works on plain Pydantic objects; small storage functions do the saving, so a later Django move leaves the agent alone | Judgment | Agreed |
| [SQLite on a volume, through SQLModel](database-sqlite-sqlmodel.md) | SQLite on the Railway server now; managed Postgres for the pilot (Supabase by default); migrations and portable types enforced so the move stays cheap. Name search ignores accents through a stored column | Judgment | Agreed; name search 29 Dec 2026 (under review) |
| [Host on one always-on Railway service](hosting-railway-always-on.md) | Railway Hobby in Amsterdam, never sleeps, volume for data, git-push deploys; Fly.io in Frankfurt as fallback. Service settings by hand in the dashboard. Live since 29 Dec, on the free trial for now | Evidence + Judgment | Agreed |
| [One sender interface, simulated templates, test clock](sender-interface-and-simulated-templates.md) | In-window messages go through Twilio in production, labelled simulated templates after the window, fast-forward clock, on for the demo and off in production. Twilio sender built 29 Dec, off for the [demo](web-chat-for-the-demo.md) | Evidence + Judgment | Agreed; the test clock default 29 Dec 2026 (under review) |
| [Buttons with a text fallback](interactive-messages-with-text-fallback.md) | Quick replies built 29 Dec, falling back to plain text if refused or switched off, and deleted from Twilio's content store after the send. List pickers aren't built on purpose: call times go as numbered text | Evidence + Assumption | Agreed |
| [In-app scheduler over a due-items table](scheduler-in-app-due-items.md) | One-minute tick, restart-safe because state is in the database; a worker with a queue for the pilot | Judgment + Evidence | Agreed |
| [Store document uploads on our own volume](document-upload-storage.md) | Behind login, type and size checks, EXIF stripped. Built. Deleting them at the end of retention is [not built yet](../roadmap.md#compliance-must-be-done-before-launch) | Judgment + Evidence | Agreed |
| [Portal login with password and session cookie](portal-login-password-session.md) | argon2 hashes, Secure HttpOnly cookie, CSRF tokens, sessions revocable on the server; only the demo password's hash is in config; SSO for the pilot | Evidence + Judgment | Agreed; where secrets live and the reason for revoking 29 Dec 2026 (under review) |
| [Settings as YAML, validated with Pydantic](settings-yaml-pydantic.md) | Defaults and reasons in `config/*.yaml`, changed only by a push, no database overrides (no drift); replaces `config/defaults.py` | Judgment | Agreed |
| [Evals in pytest from YAML scenarios](evals-pytest-yaml-scenarios.md) | One runner, exact checks, simulated candidate not built yet; recorded answers never hand-edited, gaps and pre-written replies shown on the scorecard; Langfuse planned for the pilot beside it | Judgment + Evidence | Agreed; the rules for recorded answers 29 Dec 2026 (under review) |
| [ATS integration, design only](ats-integration.md) | Push verified candidates to Fountain through an outbox table; signed webhooks and a nightly reconcile bring stage changes back; Workable if easy access matters more. Not built | Evidence + Judgment + Assumption | Proposed |
| [Turn traces and event log](turn-traces-and-event-log.md) | Every turn's reasoning and every event recorded in the database from day one. The report command, reports and suggestions are not built yet | Judgment | Agreed |
| [Redacted logs, signed webhooks, secrets in env](logging-security-privacy.md) | No message text, names or phone numbers in logs, a cap on request size, signature check (built 29 Dec), candidate text as data. A clear STOP is read by code, so it works when Claude is down, and missed messages are read for an opt-out once it's back, or by a recruiter after three tries | Evidence + Judgment | Agreed; STOP in code 29 Dec 2026, for Byron to review |
| [Python 3.14 with uv, ruff and pytest](python-tooling-uv-ruff.md) | Newest Python with a year of library support, one-command setup, src layout, pyright in CI | Evidence + Judgment | Agreed |
