# Roadmap

**TL;DR:** the hand-in is the [9-point gate](decisions/core-first-gate.md), plus the upload page, call booking and recruiter sign-off. Everything below isn't built yet. It comes in three tiers: what must exist before real candidates use it, the next features worth building, and far-off options.

```
 Built for the hand-in      1. Production ready         2. Next features        3. Later, optional
 ─────────────────────  ──► (before a pilot with   ──► (soon after the    ──► (far down the line,
 gate, uploads, booking,    real candidates)            pilot starts)           needs data or partners)
 recruiter sign-off
```

**How to read it:**
- Each item says what it is, why it matters, where it was decided, and a rough size.
- Sizes are T-shirt sizes and always Judgment: **XS** an hour or two, **S** hours, **M** a day, **L** several days, **XL** weeks (usually waiting on someone else).
- Items marked **(Judgment)** in the "What" column come only from our judgment, not from a decision or the ideas we wrote down earlier.
- The platform is built so each item plugs in without a rewrite: settings for every tunable value, a trace of every turn, one sender interface, and a data model with room to grow. See [built to extend](technical-design.md#built-to-extend).

## 1. Production ready (before a pilot with real candidates)

**TL;DR:** compliance first (deleting old data, the model's data agreement, the lawyer's check), then the moves off the demo setup: Postgres, a private bucket for photos, a worker, WhatsApp on the client's own number with approved templates, monitoring and SSO.

### Compliance: must be done before launch
**TL;DR:** no real candidate uses this until the first three are done. The fourth is a known limit for the client to accept or close. The demo is fine without them, because its data is made up.

| What | Why it matters | Decided in | Size |
|---|---|---|---|
| **Delete photos and records after `retention_months` (12).** Required, not built (Byron, 29 Dec 2026) | ID document photos are personal data, and GDPR says keep it no longer than needed. We tell candidates "up to 12 months", and today nothing deletes | [keep-me question](decisions/talent-pool-keep-me-question.md), [uploads](decisions/document-upload-storage.md), [turn traces](decisions/turn-traces-and-event-log.md) | M |
| **A signed data agreement and EU processing for the model,** with its own retention terms, then the evals run again on that setup | Candidate messages go to the model, and only the client can settle these terms | [which LLM](decisions/llm-choice.md) | S (XL lead time) |
| **A lawyer's check of the rejection wording,** in Spain and Mexico | It tells someone they didn't get a job, so it has to be fair, accurate and give them a person to contact | [human sign-off](decisions/human-sign-off-on-outcomes.md) | S (waiting on the lawyer) |
| **Proof of work for people who only say "yes" or "not sure"** (default taken, Byron to review) | Only someone who says they work on a permit uploads proof. A bare "yes" or a "not sure" uploads nothing, so the recruiter checks it with them on the call. In Spain, hiring without a permit means a heavy fine | [licence upload](decisions/licence-upload-before-recruiter.md), [right to work and age](decisions/right-to-work-and-age.md) | S |

**How the deletion should work:**
- **Goes:** the candidate's record, transcript, traces and photos.
- **Stays:** anonymised totals, like how many people qualified in a month.
- **Dry run first:** it lists what it would delete, and someone checks the list. Deleting can't be undone.
- **A log of every deletion:** when, how many and which rule. No personal details in it.
- **The client's data protection lead confirms the 12 months.** It's our assumption today. They also set the period for people who say no to being kept or never answer, which isn't decided.

### Moving off the demo setup
**Order that matters:** Postgres, then photos to a bucket, then the worker. Both earlier steps block the worker ([scheduler](decisions/scheduler-in-app-due-items.md)). The deletion job doesn't wait for any of them: it can run on the app's own scheduler, and moves to the worker with the other jobs.

| What | Why it matters | Decided in | Size |
|---|---|---|---|
| **Managed Postgres** in Frankfurt (Supabase by default, paid plan) | More than one server, no pause, and real backups | [database](decisions/database-sqlite-sqlmodel.md) | M |
| **A CI job running the tests on Postgres** | Catches SQLite-only habits before the move, not after | [database](decisions/database-sqlite-sqlmodel.md), [coding rules](coding-rules.md) | S |
| **Backups with a tested restore** (database and photos) | A volume or database lost with no restore loses every candidate | [hosting](decisions/hosting-railway-always-on.md), [free tiers](investigations/hosted-postgres-free-tiers.md) | S |
| **Photos in a private EU bucket** with signed links | The worker can't reach a volume, so the purge and the portal need a shared store | [uploads](decisions/document-upload-storage.md) | M |
| **A worker with a queue** for turns, nudges and the purge | Survives restarts and scales past one server | [scheduler](decisions/scheduler-in-app-due-items.md), [webhook](decisions/twilio-webhook-ack-then-reply.md) | L |
| **Turning WhatsApp on,** with the client's own verified number and approved display name | It's built but off: replies from our number were blocked, so the demo uses a web chat. The [going-live list](decisions/web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs) has every step | [web chat for the demo](decisions/web-chat-for-the-demo.md) | S (XL lead time) |
| **Approved WhatsApp templates, and a sender for them,** on that same number | Templates are only simulated today, so a silent candidate can't really be nudged after 24 hours. Turning `simulated_templates` off stops the app at start-up | [sender interface](decisions/sender-interface-and-simulated-templates.md), [24 h window](decisions/whatsapp-first-24h-window.md) | M (XL lead time) |
| **Twilio send retries, the status callback and webhook retry settings.** Decided, not built | Today a failed send is stored as failed and not retried. And any message Twilio accepts but WhatsApp never delivers still reads "Sent on WhatsApp". Our live test showed it with ordinary replies. With a rejection notice, nobody would know the candidate wasn't told | [webhook](decisions/twilio-webhook-ack-then-reply.md) | M |
| **Monitoring: Sentry plus Langfuse** (agreed pick), EU region, no message text, with a data agreement | Failed turns are logged, retried and flagged, but nobody gets an alert, and timeouts are tuned by guesswork | [observability tools](investigations/observability-tools.md), [logging](decisions/logging-security-privacy.md), [evals](decisions/evals-pytest-yaml-scenarios.md) | M |
| **Suspected-stall flag and outage banner.** Decided, not built | Several stalls at once mean a system problem a recruiter should see | [timeouts and fallback](decisions/model-timeouts-and-fallback.md) | S |
| **The rest of the recruiter sign-off:** WhatsApp nudges to recruiters (daily review, overdue drafts, calls coming up), undoing a decision, and the batch review for not now. Confirming, overturning and deciding again after a changed answer are built | Notices are free only while the 24 hour window is open, so reviews need to be quick | [human sign-off](decisions/human-sign-off-on-outcomes.md), [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | M |
| **A message when a recruiter moves someone to qualified** | Nothing goes out today. They get the upload link only when they next write, so the recruiter has to contact them | [human sign-off](decisions/human-sign-off-on-outcomes.md) | S |
| **Clearing the "message not read" flag** in the portal | It stays on the candidate for good, even after a recruiter has read the message | [STOP](decisions/logging-security-privacy.md#stop-works-without-claude-29-dec) | XS |
| **Keeping answers when someone with photos already in switches country.** Known limit | Someone qualified but not verified, with some photos uploaded, still moves country in the chat and loses their postcode, right to work and licence answers. A verified person is safe: nothing changes and a recruiter gets a flag | [country](decisions/country-from-phone-number.md), [outcomes](decisions/outcomes-and-statuses.md) | S |
| **Reading several quick messages together.** Decided, not built | Each message gets its own turn, so three in a row get three replies | [webhook](decisions/twilio-webhook-ack-then-reply.md) | S |
| **Messaging a candidate from the portal,** sent from the company number. Decided, not built | A recruiter can only phone today, or send the rejection notice | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | M |
| **The config version (git commit) on every trace.** Decided, not built | A trace holds the prompt version only, so it can't say which settings a turn ran on | [turn traces](decisions/turn-traces-and-event-log.md) | XS |
| **Admin panel showing every setting read-only,** with its reason and decision link | Ops can see why the bot behaves as it does; changes still go through a pull request | [settings](decisions/settings-in-config-admin-panel-after-gate.md), [settings as YAML](decisions/settings-yaml-pydantic.md) | S |
| **Portal SSO** (Google or Microsoft) | Real recruiters shouldn't share demo passwords | [portal login](decisions/portal-login-password-session.md) | M |
| **Small things:** a sticky action bar on the candidate page, Playwright checks at phone size, and reading "3 pm" as 15:00 when the reply checks compare times | Nice to have, none of them blocks a pilot | [portal UI](decisions/portal-ui-htmx.md), [reply checks](decisions/reply-checks-and-allowed-facts.md) | S |

## 2. Next features

**TL;DR:** features worth building soon after the pilot starts. The first four were the "after the gate" picks, in rank order. The rest come from the brief's bonus list, parts of agreed decisions we didn't build, or our earlier ideas.

| What | Why it matters | Decided in | Size |
|---|---|---|---|
| **Peak-shift fit score:** each store sets its busy slots, the recruiter sees "covers 4 of 5 peak shifts", and it lifts ranking | Recruiters call the people who cover the shifts the store struggles to fill | [screening questions](decisions/screening-questions.md) | M |
| **Masked calls:** "Call" rings the recruiter, then bridges to the candidate from a company number | Recruiters on personal phones don't expose their own number | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | M |
| **Live queue and callbacks** | Qualified people wait and drift off before a recruiter calls | [queue and callbacks](investigations/queue-and-callbacks.md) | M |
| **Report command:** totals for a date range from the turn traces (funnel, check fire rates, fallback rate, cost, time) | Nobody can see how the agent is doing without reading chats | [turn traces](decisions/turn-traces-and-event-log.md) | S |
| **Likely outcome so far** (`provisional_outcome`): while a chat is in progress, show the outcome the answers point to | Recruiters can't tell "in progress, looks qualified" from "in progress, will be not now". Nine scenarios already check it, worked out by the eval runner | [outcomes and statuses](decisions/outcomes-and-statuses.md) | S |
| **Moving people back to qualified near their start date,** when timing was the only blocker (`start_date_auto_promote`). Decided, not built | Someone who can start in two months stays not now until a recruiter remembers them | [start date](decisions/start-date-and-ready-soon.md) | S |
| **Building the ATS integration:** push verified candidates and their summary to the client's ATS. The design the brief asks for is written | Recruiters live in their ATS | [ATS integration](decisions/ats-integration.md) | L |
| **Sentiment and frustration detection:** notice a frustrated or confused candidate, soften the tone or hand over to a recruiter | A brief bonus item; frustrated people drop off silently | [brief](brief.md) (bonus list) | M |
| **Recruiter morning digest on WhatsApp:** counts and links for the day (new qualified, calls booked, drafts to confirm) | Points the team at the day's work without opening the portal | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | S |
| **Weekly recruiter digest on WhatsApp** (sign-ups, calls done, conversion versus last week) | Keeps the team pointed at the numbers | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | S |
| **A way back in after STOP:** a clear "start again" from the candidate reopens the chat, with fresh consent | Someone who said STOP by mistake, or changed their mind, gets silence today. Only a recruiter can pick them up | [STOP](decisions/logging-security-privacy.md#stop-works-without-claude-29-dec) | S |
| **Interview scheduling beyond the slot list:** recruiter calendar sync, several calls at the same time per country, changing or cancelling a call in the chat and the portal, times as a tappable WhatsApp list (Judgment) | Only one call fits in each time per country today, and a booked call can't be cancelled | [journey](decisions/journey-order-booking-and-reprompts.md) | L |
| **A tone judge** in the evals, with a non-Claude model, calibrated against people's ratings | Nothing checks tone today, a person has to read the samples | [agent architecture](decisions/agent-architecture-state-machine.md) | M |
| **Simulated candidates** in the evals: a model plays 6 to 10 personas, each with a hidden true profile | Our scripts only cover the paths we thought of | [evals](decisions/evals-with-claude-as-baseline.md), [simulated candidates](investigations/simulated-candidate-evals.md) | M |
| **Two short questions per message,** as an A/B test (`max_questions_per_message` 2) | Fewer turns to finish a screening | [agent architecture](decisions/agent-architecture-state-machine.md) | S |
| **Model-based reply checker** for outcome and plan-to-fix messages, only if evals show leaks | Word checks can't catch a paraphrased rejection | [reply checks](decisions/reply-checks-and-allowed-facts.md) | S |
| **Read-only recruiter WhatsApp assistant** ("who's next?", "my calls today") | Quick answers on the go; every action stays in the portal | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) | M |
| **Mixed vehicle fleets per store** | Stores with a few company motos can't say so today: each store is a plain supplied or not supplied | [vehicle supply](decisions/vehicle-supply-per-store.md) | M |
| **AI document pre-checks,** labelled assistive, not proof | Recruiters spend time on blurry, expired or wrong-class licences | [document checks](decisions/onboarding-document-checks.md), [check confidence](investigations/document-check-confidence.md) | M |
| **Ranked queue:** a score boost for uploads (`verification_score_weight`) and a "verified first" toggle. Decided, not built | Recruiters want ready people first; candidates want to be seen sooner | [verification in ranking](decisions/verification-in-ranking.md) | S |
| **WhatsApp Flows for fixed choices** (vehicle, licence class, availability), never the only path, rolled out as an A/B test | Tapping is faster than typing; needs a full WhatsApp Business account first | [Flows reliability](investigations/whatsapp-flows-reliability.md), [screening questions](decisions/screening-questions.md) | M |
| **Match availability to each store's real shifts,** with a gate when nothing overlaps. We already collect and confirm days and shifts. Needs the client's shift data | Answers match real demand, so recruiters can book straight away | [screening questions](decisions/screening-questions.md) | M |
| **Matching people to a contract size** (12, 16, 20 or 30 hours in Spain) from the hours they want and the shifts they ticked | The summary shows both numbers, but names no contract because the rule isn't written down | [screening questions](decisions/screening-questions.md) | S |

## 3. Later, optional

**TL;DR:** far down the line. Most need real pilot data, a partner or a legal view. Three of the brief's bonus items are parked here on purpose, each with the reason.

| What | Why it matters, or why it's parked | Decided in | Size |
|---|---|---|---|
| **Voice agent** (brief bonus) | Parked: chat covers the brief's flow, and a second channel doubles the evals before chat is proven | [brief](brief.md) | L |
| **Analytics report page** in the portal, sent on a schedule (brief bonus) | Parked: needs a few weeks of real traffic to mean anything; the report command comes first | [turn traces](decisions/turn-traces-and-event-log.md) | M |
| **RAG FAQ** for pay, shifts and zones (brief bonus) | Parked: no FAQ was provided, and inventing job facts is what the reply checks block | [brief](brief.md), [reply checks](decisions/reply-checks-and-allowed-facts.md) | M |
| **Tune settings automatically from trace data,** each change as a pull request | Defaults are guesses; needs real data and client sign-off | [turn traces](decisions/turn-traces-and-event-log.md) | M |
| **Model-written improvement suggestions** from the worst conversations, approved by a person, tested by evals | Problems are found by luck, not systematically | [turn traces](decisions/turn-traces-and-event-log.md) | M |
| **WhatsApp calls on the company number** | Calls stay on the company number, free when the candidate calls; needs Meta verification | [recruiter phones](investigations/recruiter-phones-and-whatsapp.md) | L |
| **Lead score tuning** | Ranking uses guessed weights; needs pilot data | [lead scoring](investigations/lead-scoring-and-city-supply.md) | M |
| **Consent clarity A/B test,** after the client's DPO signs off | Unclear consent wording | [talent pool](decisions/talent-pool-keep-me-question.md) | S |
| **Talent pool re-engagement** | New zones or busy seasons need riders fast; needs people who said yes to keep-me | [talent pool consent](investigations/talent-pool-consent.md) | M |
| **Recruiter-picked AI re-engagement** | Good leads go cold and nobody has time to chase them | [outcomes and statuses](decisions/outcomes-and-statuses.md) | M |
| **Support calls and incentive pay** | Some candidates need a person to help them sign up; needs labour lawyers | [legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md) | M |
| **Vehicle loan partner** | Keen people with no vehicle are lost; needs a partner | [screening questions](decisions/screening-questions.md) | L |
