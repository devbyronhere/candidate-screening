# Interview prep: every decision, and how to defend it

**TL;DR:** the calls below are what a reviewer will poke at. Each answer gives the reason, the evidence, the main alternative and why not, plus links. Numbers come from repo docs only. Where something rests on a guess, it says so.

## At a glance

**What's built today:**
- The whole chat, the upload page, "verified", call booking with a reminder, and the nudges to candidates.
- A portal to list, filter and read candidates, see their photos and call times, and see who asked us to stop.
- Confirming or overturning each not eligible draft, and deciding again if an answer changes.
- STOP read by code, so it works even when Claude is down.

**Not built yet, so say so** ([roadmap](roadmap.md)):
- automatic data deletion, which must come before any real candidate
- the ranked queue and score, and the recruiters' daily nudge
- real WhatsApp templates, retrying a failed send, and showing when a sent message never arrived
- the simulated candidate, the tone judge and the report command
- an admin panel, and moving "not now" people back by themselves near their date

**The six biggest calls, one line each**
1. **The candidate starts the chat on WhatsApp,** so the 24 h window is open and we collect everything in one sitting. Fixes "60% don't answer calls" by not calling at all. ([24 h window](decisions/whatsapp-first-24h-window.md))
2. **Code runs the conversation, the model doesn't.** A state machine owns stages, gates and outcomes. Claude only reads messages into fields and words replies. ([technical design](technical-design.md))
3. **No ID numbers or document photos in WhatsApp.** The Business Policy forbids it and the penalty can be a permanent ban, so documents go to our own upload page. ([WhatsApp boundary](decisions/whatsapp-boundary.md))
4. **Only verified candidates can book a call.** Qualified people upload a licence photo first, then pick their own time. Fixes "80% of recruiter time on unqualified people". ([outcomes](decisions/outcomes-and-statuses.md), [licence upload](decisions/licence-upload-before-recruiter.md))
5. **A person confirms every rejection,** and fixable fails become "not now" with a ready-by date instead of a dead end. GDPR art. 22 and the AI Act. ([human sign-off](decisions/human-sign-off-on-outcomes.md))
6. **The store is the zone.** Postcode, neighbourhood or pin, straight-line distance to every store within a per-vehicle limit, coordinates dropped. ([store matching](decisions/store-matching-by-distance.md))

**The three weakest spots, be ready for these**
1. **The upload gate has no drop-off data behind it.** We added a step before the recruiter call with zero public evidence on how many people it loses. Defence: it's a setting, and pilot drop-off is the first thing to measure. ([upload drop-off](investigations/document-upload-drop-off.md))
2. **The demo isn't on WhatsApp.** A web chat stands in, because replies from our number were blocked. Messages after the 24 h window (nudges, reminders, late rejection notices) are simulated too: Meta hasn't approved any templates of ours, and the code to send them isn't built. Defence: the agent, rules and portal are the same ones, the timing is real, and everything simulated is labelled. Full answer: ["Why isn't this on WhatsApp?"](#compliance-and-whatsapp)
3. **Accuracy is proven only by our own scenarios.** No real conversations yet, and we wrote both sides of the scripts. Defence: we wrote the expected answers, not a model, and code does the checking. ([evals](decisions/evals-with-claude-as-baseline.md))

---

## The two-minute pitch

**TL;DR:** recruiters waste their day on calls nobody answers and people who were never going to qualify. Flip it: the candidate messages us, an AI screens them in the chat, and recruiters only call people who are ready.

**The problem.** Grupo Sazón gets about 1,000 applications a week. 13 recruiters each make about 15 calls a day. 60% of candidates don't pick up, and 80% of recruiter time goes on people who don't qualify ([brief](brief.md)).

**The product, in plain words.**
- A job ad has a WhatsApp link or QR code. The candidate taps it and sends "Hola, quiero ser repartidor".
- A friendly AI dispatcher asks the screening questions, one idea per message, in Spanish or English. Several answers in one message are fine.
- It sorts them into **qualified**, **not now** (fixable, with a date) or **not eligible** (a recruiter confirms first).
- Recruiters open a portal: a list they can filter and search, each person with a summary and full transcript.
- Qualified people upload a licence photo on a secure page, become **verified**, and book a recruiter call by typing the number of a time. Not built yet: turning the list into a ranked queue.

**How it flows.**
```
ad link ─► WhatsApp chat (24 h window open)
   ─► basics, location, vehicle and licence, work fit, read-back
   ─► outcome
        qualified ─► upload page ─► verified ─► book a call ─► 2 optional questions
        not now   ─► what's missing + ready-by date
        not eligible ─► saved as a draft ─► recruiter confirms ─► notice + human contact
   ─► "can we keep your details?" (separate yes or no)
```

**Why it's built this way.**
- **WhatsApp, candidate first:** reach is 91 to 95% in both countries, and a chat they start skips the cold call that 60% ignore ([channels](investigations/channels-whatsapp-vs-sms.md)).
- **Code owns the rules:** every gate and outcome is plain, testable code, so the model never decides an outcome, and nobody is rejected without a recruiter ([technical design](technical-design.md)).
- **Compliance designed in, not bolted on:** no IDs in chat, a human on every rejection, separate consent for the talent pool.
- **Guesses are settings:** distances, timings, the keep period and thresholds live in config with a reason, so tuning one is a one-line YAML change and a push, never a code change. No live tuning, so the repo is always the truth ([settings](decisions/settings-in-config-admin-panel-after-gate.md), [YAML and Pydantic](decisions/settings-yaml-pydantic.md)).
- **A small core built to extend:** meet the client's need fast, then add features without a rewrite. Traces, settings, one sender interface and a roomy data model are the seams; the [roadmap](roadmap.md) shows what plugs in next (for example hosted observability on top of the traces) ([built to extend](technical-design.md#built-to-extend)).

---

## Product and flow

**TL;DR:** the order is required questions, uploads, a booked call, optional questions, then consent. Fail fast on gates, but always offer one plan-to-fix question.

**"Why did you add questions the brief didn't ask for: age, right to work, vehicle, insurance?"**
- Because "has a licence" isn't enough to be hireable. A car licence doesn't cover a motorbike in Mexico City, and a rider insured only as a named driver can't do a first shift.
- Right to work matters most in Spain: hiring without it is a fine of EUR 10,001 to 100,000 per worker. Under 18s legally can't drive for work in Mexico.
- Every extra question kills a recruiter call that would have been wasted, which is the client's 80% problem.
- **Alternative:** only the 7 brief fields. **Why not:** recruiters would still call people who can't legally start.
- Links: [screening questions](decisions/screening-questions.md), [right to work and age](decisions/right-to-work-and-age.md), research: [vehicle and licence rules](investigations/vehicle-and-licence-rules.md), [right to work](investigations/right-to-work-and-age.md).

**"What's the plan-to-fix question and why bother?"**
- When someone fails a fixable gate, we ask once: "Are you planning to get the A1, or a vehicle that matches your licence? Roughly when?" A date makes them "not now" with a ready-by date. "No" makes them a "not eligible" draft for a recruiter. No vehicle, or only a bicycle, is always "not now".
- Where you live and your start date don't get that question: we offer the nearest store, or note the date.
- Riders who are not now are a cheap future pipeline, especially in cities short of riders. We still collect the rest of their fields.
- **Alternative:** a hard no on any fail. **Why not:** you throw away people who'll be ready in six weeks.
- Links: [screening questions](decisions/screening-questions.md), [outcomes](decisions/outcomes-and-statuses.md).

**"Why ask for days and shifts instead of the brief's full-time, part-time, morning, evening?"**
- The brief's categories are too coarse to match real shifts. Comparable chains run part-time lunch and dinner shifts, weekends expected.
- We ask in free text ("Mon and Wed dinner, Sat lunch"), build a 7-day grid, and read it back to confirm. We ask the brief's full-time, part-time or weekends as well, so both are on file.
- Honest bit: our research found schedule fit is a reasonable, untested bet for retention. The evidence is about honest job previews and employer scheduling, not screening.
- **Alternative:** a button per day and shift. **Why not:** 7 to 14 taps.
- Links: [screening questions](decisions/screening-questions.md), research: [schedule fit claim check](investigations/schedule-fit-claim-check.md), [comparable chains](investigations/comparable-chains-rider-ops.md).

**"Why upload before booking, not book first?"**
- So a recruiter never calls someone unverified. The required info plus a booked call are the two things that matter, everything else the recruiter can ask on the call.
- **Alternative:** book first, confirm the call only once uploads are in. **Why not yet:** no evidence either way, so we went with the stricter filter and wrote down what would flip it: heavy drop-off at the upload step.
- Links: [journey order](decisions/journey-order-booking-and-reprompts.md).

**"How do you handle a silent candidate?"**
- Inside the window: a free nudge after 60 minutes of silence, and a last one 2 hours before the window closes. After it: one paid utility template, about USD 0.02. Their reply opens a fresh 24 h window.
- What gets chased depends on the stage. We never chase the consent question, because chasing consent looks like pressure.
- On return, the agent picks up at the next missing field with a one-line recap.
- Silence never turns into "not now". The nudges stop and the status stays, because not answering isn't an answer.
- All of it is a list in settings, so the client can add or retime nudges.
- Links: [journey order](decisions/journey-order-booking-and-reprompts.md), [24 h window](decisions/whatsapp-first-24h-window.md).

**"How do you guess the country? What about a Venezuelan living in Madrid?"**
- The number's prefix sets the starting country: +34 Spain, +52 Mexico, other Europe to Spain, Latin America and +1 to Mexico. The agent then says it out loud ("These jobs are in Mexico") so a wrong guess is caught in one message. Naming Madrid, Mexico City or a country moves them. A place we only know in the other country gets "Spain or Mexico, which do you want to work in?", because a typo shouldn't wipe their answers.
- Once we hold one of their documents, or a recruiter has decided on them, naming the other country changes nothing by itself. A recruiter gets a flag and looks first.
- That exact case is eval scenario 6c.
- **Alternative:** ask the country. **Why not:** one more question for what I expect is the common case, a +34 or +52 number (not measured). Basis is Judgment plus an Assumption on foreign prefixes.
- Links: [country from phone](decisions/country-from-phone-number.md), [eval scenarios](../evals/scenarios.md).

**"Why 30 days for 'ready soon'?"**
- A month felt like enough notice to plan rotas. Later starters become not now, with a ready-by date. If they write "I can start now" weeks later, the outcome is worked out again.
- **Not built yet:** a daily check that moves them back to qualified near the date, if timing was the only blocker. "I'll have my A1 by March" would get a check-in question instead, because it has to be proven.
- It's Judgment, a setting (`start_date_max_days`), and the on-site check is to ask recruiters how far ahead they plan.
- Links: [start date](decisions/start-date-and-ready-soon.md).

---

## Compliance and WhatsApp

**TL;DR:** the WhatsApp number is the whole intake channel. Lose it and screening stops. So the policy is treated as a hard rule. The demo runs on a web chat, and WhatsApp stays the production channel.

**"Why isn't this on WhatsApp?"**
> "It's built for WhatsApp, and I tested it there. My number was online, messages arrived and the app answered them. Then WhatsApp blocked the replies. Twilio's error says the sender or the account is locked, and Meta didn't say why. My best guess is that the business is made up, but I can't confirm that. So the demo is a web page with the same agent behind it."
- **If pushed on the sandbox:** I looked. Twilio's link sent my account to its new console, which doesn't have one. The trial also refused a tester from another country.
- **What the web chat doesn't prove:** delivery, buttons on a real phone, or templates after 24 hours. Say so before they do.
- **Never say** it was always the plan, or that WhatsApp can't work.
- Links: [web chat for the demo](decisions/web-chat-for-the-demo.md).

**"What would it take to go live?"**
> "On WhatsApp, four things: a real, verified business, an approved display name, approved templates with the code to send them, and delivery receipts, so the portal shows when a message didn't arrive. Then one full chat on a real phone. The slow part is Meta's check, which can take weeks, so I'd start it on day one."
- **If the client already has a verified number,** that wait goes away.
- **WhatsApp isn't the only gate.** Before any real candidate: automatic data deletion, a signed data agreement for the model, and a lawyer's check of the rejection wording.
- Links: [going live](decisions/web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs), [roadmap](roadmap.md#1-production-ready-before-a-pilot-with-real-candidates).

**"Why not just collect the licence photo in the chat? It's easier."**
- The WhatsApp Business Policy says "Don't share or ask people to share ... personal ID card numbers, or other sensitive identifiers". A licence photo carries the number.
- The enforcement ladder ends in a permanent ban of the business number, which would stop all screening.
- WhatsApp Flows don't get around it, they still run inside WhatsApp.
- If someone types an ID number anyway, code takes it out before it's stored or sent to Claude. A photo is never opened, and it's deleted from Twilio. The reply explains why, with the secure link if they've qualified, or that it comes later if they haven't.
- **Alternative:** photos in chat. **Why not:** the risk is existential for the client.
- Honest bit: the policy names numbers, not photos. "A photo counts" is our reading, marked as an on-site check with Meta or the provider.
- Links: [WhatsApp boundary](decisions/whatsapp-boundary.md), [upload page](decisions/documents-via-upload-page.md), research: [ID document policy](investigations/whatsapp-id-document-policy.md), [document intake](investigations/whatsapp-document-intake.md).

**"Doesn't an upload page break 'screen on WhatsApp'?"**
- No. The screening happens in WhatsApp. Only documents leave it, and WhatsApp still carries the link and the reminders.
- One link, one mobile page, a slot per document, progress saved, no login.
- Links: [upload page](decisions/documents-via-upload-page.md).

**"Why should recruiters not just message candidates from their own WhatsApp?"**
- Candidate chats on personal WhatsApp back up unencrypted to personal clouds, can't be exported or deleted on request, and leave with a recruiter who quits.
- The AEPD has fined employers over work WhatsApp on staff phones (LVMH Iberia, EUR 70k cut to EUR 42k).
- A shared Business app phone allows only 4 linked devices, 10 with Meta Verified. Too few for 13 recruiters. The API has no such limit.
- So recruiters work in a portal, and candidates only ever get messages from the company number. Today a recruiter can send the rejection notice from there, but not free text, so they phone.
- **Not built yet:** WhatsApp nudges to recruiters, with counts and links, never names or answers.
- **Alternative:** a recruiter WhatsApp assistant. **Why not:** can't show documents, a second agent to test, candidate data in chats.
- Links: [recruiter portal](decisions/recruiter-portal-and-whatsapp.md), research: [recruiter phones](investigations/recruiter-phones-and-whatsapp.md).

**"Isn't 'claim now, prove later' just trusting liars?"**
- Partly, by design. Answers in the chat are what they told us, and "verified" means the photos are in, not that anyone has checked them. The licence photo is the one proof everyone needs before a call, and a person checks every document before the first shift.
- **Alternative:** prove everything during screening. **Why not:** slow, more drop-off, and pushes ID data towards the chat.
- What would change it: pilot data showing false claims are common. Then move more proof earlier with the settings.
- Links: [claim now, prove later](decisions/claim-now-prove-later.md).

**"Why ask about right to work at all? Isn't that discriminatory?"**
- We ask about authorisation, never nationality alone. "Not sure" goes to a recruiter with a flag, no knockout.
- People who say they work on a permit upload proof before a call. Citizens never see the step, so it costs them nothing. A bare "yes" or "not sure" isn't asked for a photo, a recruiter checks on the call.
- The first draft did this in Spain only. About 3 in 10 platform riders in Mexico are migrants, and "an own fleet sees fewer" had no evidence, so it became one rule for both.
- Honest bit: "asking about authorisation is lawful and minimal under GDPR" is an assumption for a Spanish lawyer.
- Links: [right to work and age](decisions/right-to-work-and-age.md), research: [right to work](investigations/right-to-work-and-age.md).

**"Why no background or criminal checks?"**
- Out of proportion for the role and legally risky in both countries. No selfie matching either: biometric data for little gain over an in-person check.
- Links: [document checks](decisions/onboarding-document-checks.md), research: [Spain checks](investigations/spain-background-checks.md), [Mexico checks](investigations/mexico-background-checks.md).

---

## Matching and location

**TL;DR:** a chain hiring its own riders hires per store, so the store is the zone. We keep the postcode and the matched stores, never the coordinates.

**"Why straight-line distance and not travel time?"**
- Travel time needs an online routing or geocoding service, which sends what the candidate types to a third party. Straight-line (haversine) from a postcode centroid runs offline on GeoNames data shipped in the repo.
- It's the same code path for a pin, a postcode or a neighbourhood, so it's easy to test.
- **Alternative:** travel time, which the first research note suggested. **Why not:** a network dependency and a privacy cost for a precision gain we can't yet justify.
- Links: [store matching](decisions/store-matching-by-distance.md), research: [location data](investigations/location-data-and-stores.md), [service areas](investigations/service-areas.md).

**"Where do 10 km and 12 km come from?"**
- Honest answer: no source gives a figure. Shifts are 3 to 4 hours and delivery promises are 23 to 30 minutes, so the commute can't eat the shift. That points to around 10 km.
- Defaults: moped 10, motorbike 10, car 12, e-bike and bicycle 4, and 5 km to a store that supplies the vehicle. All one setting, confidence Low.
- If nothing is in reach, we ask whether they'd commute to the nearest store, with the distance flagged.
- Links: [store matching](decisions/store-matching-by-distance.md), research: [comparable chains](investigations/comparable-chains-rider-ops.md).

**"Why not named zones, or just the city?"**
- City is too coarse in Madrid and Mexico City, which spills into Estado de México. Named zones confuse people near borders and need lists maintained. Radius from home keeps the home location.
- Links: [store matching](decisions/store-matching-by-distance.md).

**"Do riders bring their own vehicle?"**
- It varies. Telepizza and Burger King Spain supply motos, some Domino's franchises and many Mexican stores expect your own. So each store says "vehicle supplied" or not, and we always ask about an own vehicle because it widens the stores in reach.
- Mixed fleets aren't built: they need live inventory and smarter routing. Each store is a plain yes or no today.
- Every store's value is an Assumption until the client tells us.
- Links: [vehicle supply](decisions/vehicle-supply-per-store.md), research: [comparable chains](investigations/comparable-chains-rider-ops.md).

---

## Outcomes and human sign-off

**TL;DR:** five statuses, a human on every rejection, and a separate consent question for everyone.

**"Why five statuses and not just qualified or not?"**
- In progress, qualified, verified, not now, not eligible. Qualified versus verified shows who still owes an upload. Not now versus not eligible keeps future riders.
- Only verified candidates can book a call. The portal lists everyone, with a filter per status.
- If someone changes an answer after the outcome, the latest answer wins and it's worked out again. If we hold a document that says otherwise, or a recruiter already decided, the status stays and a recruiter sees it.
- Links: [outcomes and statuses](decisions/outcomes-and-statuses.md).

**"Why does a person have to confirm rejections? That's recruiter time again."**
- GDPR art. 22 limits decisions made only by a machine that affect people a lot, and a hard-gate reject with no human check looks like one. Hiring tools are high-risk under the EU AI Act, applying from 2 Dec 2027.
- It's cheap: one list, a page each with the reason and the exact message, about 200 a week by our estimate across 13 recruiters. A daily 09:00 nudge (designed, not built) aims to confirm inside the 24 h window, so the notice is free.
- No bulk confirm, on purpose: a click on a list isn't a person looking at the case.
- The notice says why only when they can fix it: licence, vehicle or insurance. If they write back with a new answer, a recruiter decides again.
- Until then the candidate hears that a recruiter will review their application, plus what the job needs if it's something they can fix. No promised days, so no promise to break.
- **Alternative:** auto-reject. **Why not:** legal exposure on the client's core hiring flow.
- Honest bit: a lawyer in each country should check the notice's wording before real use.
- Links: [human sign-off](decisions/human-sign-off-on-outcomes.md), research: [legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md).

**"Why ask everyone the keep-me question? Why at the end?"**
- The AEPD says a talent pool needs its own consent once selection ends. Asking everyone gives the client the biggest legal pool for an urgent "message everyone" campaign later.
- At the end, the candidate knows their outcome, so the choice is fairer and clearly separate from the application. Silence counts as no. Qualified people get it last, after their call is booked.
- **STOP:** code reads the clear forms ("STOP", "dame de baja"), so it works with Claude down. One goodbye, then nothing. The portal shows who stopped and when. There's no way back in by chat yet, that's on the roadmap.
- No A/B testing for opt-in rate: that risks a deceptive design pattern.
- 12 months is an Assumption for the client's DPO to set. Nothing deletes by it yet: that's the first compliance item on the [roadmap](roadmap.md#compliance-must-be-done-before-launch), before any real candidate.
- Links: [keep-me question](decisions/talent-pool-keep-me-question.md), research: [talent pool consent](investigations/talent-pool-consent.md).

**"How is the queue ranked?"**
- It isn't yet. Today the list shows the latest activity first, with filters, and **To review** shows the longest wait first.
- **Designed, not built:** a lead score, with uploads adding a boost, plus a "verified first" toggle. The weights would be placeholders until pilot data shows what predicts show-up.
- Candidates would be told up front that uploading helps them get seen sooner.
- Links: [verification in ranking](decisions/verification-in-ranking.md), research: [lead scoring](investigations/lead-scoring-and-city-supply.md).

---

## Evals and quality

**TL;DR:** two layers today: unit tests for the rules, and scripted chats in several wordings. A simulated candidate and a tone judge are designed, not built. Expected answers are ours, never a model's.

**"How do you test an LLM conversation?"**
- Unit tests for the licence table, status rules, settings and parsing. No LLM needed.
- 33 scripted scenarios, one YAML file each, most in several wordings (Spain Spanish, Mexico Spanish, English, typos and slang). 29 can run today, 4 wait for features or runner support.
- Latest full live round: 143 of 144 runs passed ([scorecard](eval-scorecard.md)). The first round was 39 of 122. The one failure asked two questions in one message, about the right to work.
- Booking a call: 96 ways of answering, each read live 3 times. 278 of 288 did what we wanted, 7 were asked again and 3 were misread. No wrong time was booked.
- **If pushed on the misreads:** "al final cualquiera" and "la 3 no puedo" are sometimes taken the wrong way. I know about both and left them, because nobody gets a wrong call and a recruiter is already flagged.
- Planned, not built: a simulated candidate, where an LLM plays 6 to 10 personas, each with a hidden true profile, so fields would still be checked exactly. 5 runs each, 80% pass bar.
- A scorecard line per run: fields right, outcome right, turns, longest message, pre-written replies and spend. Re-asks and language are checked too, a wrong one fails the run.
- **Alternative:** an off-the-shelf eval tool. **Why not:** built for single prompts, not stateful multi-turn flows.
- Links: [evals](decisions/evals-with-claude-as-baseline.md), [pytest and YAML scenarios](decisions/evals-pytest-yaml-scenarios.md), [scenarios](../evals/scenarios.md), research: [simulated candidates](investigations/simulated-candidate-evals.md).

**"Isn't Claude grading Claude?"**
- Not today: every check on the scorecard is exact code, and tone isn't graded at all.
- A tone judge, once built, would have that problem, and I'd say so. That's why the hard checks (fields, outcome, status) are code. I'd use another vendor's model as the judge, with a specific rubric ("asks one thing at a time"), and have a native speaker spot check the Spanish.
- The same goes for the simulated candidate: start with Claude to run on one key, then swap to another family.
- Links: [evals](decisions/evals-with-claude-as-baseline.md).

**"How do you keep messages short and on tone?"**
- Rules: one idea per message, under about 300 characters, one question at a time, buttons for fixed choices, at most one emoji, no jargon ("A1 (moto 125cc)", not just "A1").
- The evals check message length on every message. Tone needs a person to read the [samples](../samples/README.md).
- Links: [design, tone and length](design.md).

---

## Technical architecture

These come from the technical review and [technical-design.md](technical-design.md). Each answer links its decision record, and the [decisions index](decisions/README.md) has the status of each. Tooling has no question of its own: [Python 3.14, uv and ruff](decisions/python-tooling-uv-ruff.md).

**TL;DR:** one FastAPI service on one always-on machine. Code runs a state machine. Claude extracts and words replies. Twilio gets a 200 at once and the reply goes out later via REST.

**"Why FastAPI and not Django? Would you still pick it long term?"** (agreed wording, 28 Dec)
> "For a one-day MVP I picked FastAPI because the risky part is the async chat turn. If this became a long-term product, I'd expect to move turns to a queue and worker anyway. At that point Django's admin, auth and Spanish UI would pay for themselves, so I'd seriously consider Django for the web and back office, with the agent logic in plain Python modules that either framework can call."
- **Today:** the background turn (two Claude calls, up to 60 s, holding message) is a plain asyncio task in FastAPI. There's no admin panel: settings, stores and recruiters are edited in YAML and pushed. What recruiters do is saved in an event table.
- **What I gave up:** Django's ready-made admin, with a Spanish UI and password reset. Fine for the MVP.
- **Would keep FastAPI long term if:** the back office stays small, the team is a FastAPI shop, or the client wants an API-first back end.
- Links: [web framework](decisions/web-framework-fastapi.md), research: [SQLAdmin vs Django admin](investigations/sqladmin-vs-django-admin.md).

**"How would you move to Django later? Would recruiters use Django admin?"** (agreed, 28 Dec)
> "I chose the pieces that survive a move. The agent is framework-free, the portal is server-rendered templates that port almost as-is to Django, and settings live in YAML until Django admin takes them over. So moving later is a series of small steps, not a rewrite."
- **Django admin would be for ops staff** (settings, stores, recruiters). Recruiters keep the custom portal, since Django says its admin isn't meant to be an app's front end.
- **Steps:** pilot moves turns to a worker and Postgres; Django runs alongside FastAPI on the same database; Django admin takes over the settings; portal routes become Django views with the same templates and HTMX; then the webhook; then the storage functions. The agent doesn't change.
- **Why Jinja and HTMX over React here:** it ports to Django almost as-is, while Streamlit, NiceGUI and Reflex would be rewritten.
- Links: [agent logic independent of the framework](decisions/agent-logic-independent-of-framework.md), [portal UI](decisions/portal-ui-htmx.md).

**"Why SQLite? Isn't that a toy? What's the long-term stack?"** (agreed, 28 Dec)
> "SQLite on the server's disk for the hand-in, because it's zero setup and can't pause. SQLModel and migrations keep it portable, and the pilot moves to Postgres in Frankfurt, likely Supabase on a paid plan, which is also what a later Django move wants."
>
> "Long term I'd expect Django on managed Postgres in the EU. Supabase is my default host, but if the client already runs AWS or Azure I'd use their Postgres. The code doesn't care, because it's standard Postgres behind one storage layer."
- **Why not hosted now:** Neon Free would run out of compute in about 16.7 days because our scheduler keeps it awake; Supabase Free has no backups and pauses if the app ever stops.
- **How the move stays cheap, and enforced:** Alembic migrations from day one, no SQLite-only types or SQL, only `store/` touches the database. All in the [coding rules](coding-rules.md). CI runs on SQLite only today, a Postgres run is on the roadmap.
- Links: [database](decisions/database-sqlite-sqlmodel.md), research: [free tiers](investigations/hosted-postgres-free-tiers.md).

**"Who runs the conversation, your code or the model?"**
- Our code. A state machine holds the required fields and gates. Each turn: the model extracts fields, code validates and picks the next step, the model words the reply for that step.
- So every rule is testable code. Output that doesn't fit the schema is thrown away and tried again. An answer the model misreads can be fixed at the read-back, and a recruiter checks every "not eligible".
- **Alternative:** a model-driven agent loop with tools. **Why not:** rules in a prompt can be skipped, evals get fuzzy, and a wrong `set_outcome` call is a wrong rejection.
- Links: [state machine](decisions/agent-architecture-state-machine.md), [technical design](technical-design.md), research: [Claude API](investigations/claude-api-for-extraction.md).

**"Why two model calls per turn? Isn't that slow?"**
- Call one extracts fields into a Pydantic model. Code decides. Call two writes the reply for the step code chose. One call would write the reply before code decided, so it could promise the wrong next step.
- It's about 1.5x input tokens, still pennies.
- **Alternative:** forced tool use. **Why not:** Sonnet 5.6 rejects forced `tool_choice` with a 400, which breaks the fallback.
- Links: [two-step JSON calls](decisions/claude-calls-json-outputs-two-step.md), research: [Claude API](investigations/claude-api-for-extraction.md).

**"What happens when Claude is slow or returns junk?"**
- Up to 30 seconds a try and 60 for the whole turn, with "Un segundo…" after 10. One retry on Haiku for a network blip, a timeout or bad JSON. An overload goes straight to Sonnet, which gets one try.
- If neither can **read** the message: "give me a moment", then retries after 1, 5 and 15 minutes, then a recruiter is flagged and the candidate is told.
- If neither can **word** the reply: a pre-written one goes out, so the chat carries on.
- The SDK default is a 10 minute timeout with 2 retries, far too long for chat.
- Links: [timeouts and fallback](decisions/model-timeouts-and-fallback.md), [technical design](technical-design.md), research: [Claude API](investigations/claude-api-for-extraction.md).

**"How do you stay inside Twilio's 15 second webhook limit?"**
- Check the signature, store the message, return 200 straight away. A background task runs the turn and replies via the REST API. A per-candidate lock keeps two quick messages in order.
- **Alternative:** reply inside the webhook. **Why not:** a slow turn hits 15 s and the reply is lost. A Redis queue is the pilot upgrade, overkill for the demo.
- Links: [webhook ack then reply](decisions/twilio-webhook-ack-then-reply.md), [technical design](technical-design.md), research: [Twilio sandbox](investigations/twilio-sandbox-limits.md).

**"Why FastAPI plus HTMX and not Streamlit or React?"**
- One service, real mobile HTML, plain HTTP tests. Streamlit is weak on phones and its login is OIDC only. React is two codebases in two days.
- Links: [FastAPI](decisions/web-framework-fastapi.md), [portal in HTMX](decisions/portal-ui-htmx.md), [portal login](decisions/portal-login-password-session.md), research: [portal stack](investigations/portal-stack.md).

**"Why SQLite?"** See [curveballs](#curveball-questions). Short version: zero setup for a demo, SQLModel moves to Postgres. Decision: [SQLite and SQLModel](decisions/database-sqlite-sqlmodel.md).

**"Why an in-app scheduler and not a queue from the start?"** (agreed, 28 Dec)
> "A for now, a worker with a queue later for scaling. For this demo the in-app tick is enough: it's restart-safe because the due items are in the database. Starting with a worker would have meant Postgres, a queue and a second service on day one, for a single server that doesn't need them. I wrote the jobs queue-ready instead, so the later move is setting up infrastructure, not rewriting logic."
- **Follow-up, "Isn't nudging every 60 s slow?":** only timed jobs wait for the tick, at most a minute late, and the shortest rule is an hour of silence. Replies run straight away.
- Links: [scheduler](decisions/scheduler-in-app-due-items.md).

**"Why can't the client change settings in the app?"** (agreed, 28 Dec)
> "Settings live in YAML in the repo and change only by a push. I chose that over live tuning so the repo is always the truth: no drift, and git history is the change log. Every turn's trace records the prompt version. Recording the commit too is a small next step."
- **If pushed:** a change is a one-line edit and a deploy of a few minutes. If a client's ops team needs to tune settings themselves, that comes with the planned Django admin: change history, permissions and a Spanish UI. The YAML is imported once and deleted, so the database becomes the single source of truth: one layer, no drift. Django's change history replaces git review.
- Links: [settings as YAML](decisions/settings-yaml-pydantic.md).

**"How is the portal secured? Why not SSO?"** (agreed, 28 Dec)
> "For the demo, a standard password login: argon2 hashes, a locked-down session cookie, and CSRF tokens on every portal form. For a real client I'd switch to their Microsoft or Google sign-in."
- **If pushed:** argon2 means a leaked hash is very slow to crack; Secure, HttpOnly and SameSite stop the session being sniffed, stolen by injected code or sent by another site; CSRF tokens stop another site submitting our forms. Secrets live in Railway variables.
- Links: [portal login](decisions/portal-login-password-session.md).

**"Why Railway? Why not Fly.io, or Vercel which you know?"** (agreed, 28 Dec)
> "I didn't go for Vercel because it's serverless: no disk for the database, no scheduler for nudges, and the reply could freeze after we answer Twilio. I picked Railway over Fly because it deploys on git push, much like Vercel, which I like."
- Links: [hosting](decisions/hosting-railway-always-on.md), research: [Railway vs Fly](investigations/hosting-railway-vs-fly.md), [Fly vs Vercel](investigations/hosting-fly-vs-vercel.md).

**"How do you demo templates you can't send yet?"**
- One sender interface. In production, in-window messages go through Twilio. In the demo they show in the web chat. Templates go through a simulated sender that logs the rendered template, category and cost, labelled "simulated" in the portal. A test clock jumps "25 hours later" in seconds.
- I kept them simulated because Meta has to approve each template first, and the timing logic is the part worth showing.
- To go live: get the templates approved, then build the real template sender. Switching `simulated_templates` off before that stops the app at start-up, on purpose.
- Links: [sender interface and simulated templates](decisions/sender-interface-and-simulated-templates.md), [in-app scheduler](decisions/scheduler-in-app-due-items.md), [buttons with text fallback](decisions/interactive-messages-with-text-fallback.md), research: [Twilio sandbox](investigations/twilio-sandbox-limits.md).

**"Which LLM and why?"**
- Claude Haiku 5.5 on the direct API for the demo, with synthetic data. Fast and cheap for short chats. Fallback Sonnet 5.6.
- Production is undecided on purpose: it's gated on a signed DPA, retention terms, EU hosting and our eval. Shortlist: Haiku on Bedrock EU or Vertex eu, GPT-6 Luna on Azure EU Data Zone, Gemini 3.5 Flash-Lite on Vertex eu. No client preference means Haiku on Bedrock EU.
- Cost doesn't decide it: we measured about 1.6 cents a screening on Haiku, so about USD 160 a week at 10K candidates. The vendor comparison was done earlier on smaller token estimates.
- My first pass leaned towards Anthropic, so I redid it as a neutral comparison with the same questions per vendor.
- Links: [LLM choice](decisions/llm-choice.md), research: [neutral comparison](investigations/llm-neutral-comparison.md), [first pass, superseded](investigations/llm-choice-first-pass.md).

**"How do you protect candidate data?"**
- Twilio signature check on every webhook, secrets in env, plain text logs with no message text, names or phone numbers, ID numbers taken out before anything is stored, candidate text wrapped as untrusted data in prompts.
- Uploads: a secret link that closes once the required photos are in, type and size checks, every photo redrawn so location data and anything hidden is gone, stored outside the static folder, behind login.
- **Not built yet, and I'd say it first:** nothing is deleted automatically. It has to be done before any real candidate uses this ([roadmap](roadmap.md#compliance-must-be-done-before-launch)).
- Links: [logging, security and privacy](decisions/logging-security-privacy.md), [upload storage](decisions/document-upload-storage.md), [risks](risks.md).

**"Doesn't a state machine make the chat feel scripted?"**
- That's option A's one weak spot, and it's in the wording, not the logic. Five add-ons help: the last 40 messages go to the reply call, a candidate memory, side remarks answered, a tone guide, and a check on every reply. The sixth, a tone judge in the evals, isn't built, so a person reads the [samples](../samples/README.md).
- Links: [agent architecture](decisions/agent-architecture-state-machine.md).

**"What if the candidate said something important 12 messages ago?"**
- A candidate memory that never drops. Four typed fields code acts on (language and Spain or Mexico wording, contact time, preferred name, deferred questions), plus a list for everything else.
- Why the mix: typed fields for the few things that change behaviour, so they can't contradict. A list for the rest, because a field for every possible remark is over-engineered. The extraction call keeps the list up to date, so there's no extra model call.
- Each item keeps the exact words and an interpretation that makes sense on its own, because "tengo una 125 pedida" on its own is easy to misread. The agent confirms before acting on an interpretation.
- Links: [agent architecture](decisions/agent-architecture-state-machine.md).

**"Couldn't a candidate inject instructions into the memory?"**
- Only the four typed fields change behaviour, with checked values. Status never comes from memory. Orders to the system become a flag for the recruiter, not something we obey. The reply check blocks forbidden content whatever memory says.

**"How do you stop the model inventing pay or shifts?"**
- Code checks every reply against `allowed_facts`, a set rebuilt each turn from stored data. Money, times, dates or URLs not in it are blocked and the reply is regenerated, then a pre-written message is used.
- Pay is only ever sayable from `public_job_facts`, which is empty until the client approves wording. Candidate-quoted money is never echoed, since it would sound like we're confirming it.
- Rebuilt, not maintained, because a kept list drifts: a corrected date or cancelled booking would leave a stale fact behind.
- Links: [reply checks and allowed facts](decisions/reply-checks-and-allowed-facts.md).

**"Aren't all these guards going to make replies stiff?"**
- I swept for that. Three checks were dropped as too strict or not worth it (question-mark count, Spain or Mexico word lists, the acknowledgement keyword check). Two run in shadow mode, logging what they'd block without blocking. 14 are enforced: the ones against real harm, like invented pay or asking for ID, and the basics, like the right question, length, language and country.
- The worst catch: the ID-photo block would have stopped us asking for the driving licence upload, because "carnet" means both.
- Unit tests keep it honest: 10 natural replies must pass, next to a longer list that must be blocked. Shadow mode, not A/B tests, for guards, because an A/B test sends bad replies to half the candidates.
- Links: [reply checks and allowed facts](decisions/reply-checks-and-allowed-facts.md).

**"How would you know if the agent is getting worse, or what to improve?"**
- Every turn is traced in the database from day one: the step before and after, which checks fired, the facts allowed, each Claude try with its cost and time, and the prompt version. Other events are logged too. Built in the core, because an untraced conversation can't be analysed later.
- It doesn't keep the raw extraction, so a trace explains a turn but can't replay it exactly.
- The evals are how I'd catch a prompt getting worse before it ships.
- **Not built yet:** a report command that turns traces into a funnel, check fire rates, fallback rate and cost. After that a report page, and improvement suggestions a person approves.
- Privacy: in the database, not logs; messages pointed to, not copied. When deletion is built, only anonymised totals stay.
- Links: [turn traces and event log](decisions/turn-traces-and-event-log.md).

---

## Cost

**TL;DR:** the LLM is the cheap part. WhatsApp fees and templates matter more, and they're still small.

**"What does one screening cost?"**
- LLM: about 1.6 cents a screening on Haiku, measured in live runs. On Sonnet it would be about 32 cents. The early estimate was $0.008, before the schema went into the prompt ([how we call Claude](decisions/claude-calls-json-outputs-two-step.md)).
- Twilio adds $0.005 per message. My arithmetic, not a doc figure: 20 outbound replies is about $0.10, so Twilio, not the LLM, is the bigger per-chat cost. Our notes don't say whether inbound messages are charged too.
- Meta: since 1 Oct 2026, service messages in the window carry no Meta fee up to 1,000 a month per number, then a small fee our notes don't pin down. Utility templates are paid even inside the window, about USD 0.02 in Spain, 0.01 in Mexico.
- Links: research: [Claude API](investigations/claude-api-for-extraction.md), [Twilio sandbox](investigations/twilio-sandbox-limits.md), [24 h window](decisions/whatsapp-first-24h-window.md).

**"What do the templates cost the client?"**
- Rejection notices after the window: roughly USD 4 a week at about 200 rejections.
- Recruiter daily nudges, once built: about 13 recruiters × USD 0.02 × 22 working days, roughly USD 6 a month.
- Marketing templates cost about USD 0.08 in Spain, which is why every nudge is designed as utility.
- Links: [human sign-off](decisions/human-sign-off-on-outcomes.md), [recruiter portal](decisions/recruiter-portal-and-whatsapp.md), research: [channels](investigations/channels-whatsapp-vs-sms.md).

---

## What's next

**TL;DR:** the 9-point gate passed on 29 Dec, and uploads, booking and sign-off were built after it. Next is compliance, then the pilot upgrades, then features.

- **Compliance, before any real candidate:** delete data on time, sign the model's data agreement with EU processing, and have a lawyer check the rejection wording ([roadmap](roadmap.md#compliance-must-be-done-before-launch)).
- **Known limits I'd fix early:** one call at a time per country, no message when a recruiter moves someone to qualified, no cancelling a booked call in the chat, no clearing the "message not read" flag, no way back in after STOP, and someone halfway through their photos who switches country has to answer again.
- **Next features, in order:** 1. peak-shift fit score (cheap because the availability grid exists, and it ties screening to the client's staffing need), 2. masked calls so recruiters don't expose their own number, 3. live queue and callbacks. See the [roadmap](roadmap.md#2-next-features).
- **Then:** AI document pre-checks labelled "assistive, not proof", a full admin panel with a change log, weekly recruiter digest.
- **For a pilot:** approved WhatsApp templates and the code to send them, retries for failed sends, Postgres in the EU, photos in a private bucket, a queue and worker, recruiter SSO, an EU-hosted model with a signed DPA.
- **Later:** WhatsApp Flows for fixed-choice answers with a text fallback, mixed vehicle fleets, WhatsApp calls on the company number.
- Links: [roadmap](roadmap.md), [core-first gate](decisions/core-first-gate.md), [technical design, pilot path](technical-design.md).

---

## Curveball questions

**TL;DR:** questions the docs only partly answer. Each answer says where it rests on an assumption.

**"Why not let the LLM run the whole chat? It would feel more natural."**
- It would get to a first demo faster and feel looser. But the rules would live in a prompt, so they can be skipped or misapplied, evals become fuzzy, and a wrong tool call is a wrong rejection, which is exactly the GDPR art. 22 problem.
- We keep the natural feel where it matters: several answers per message are fine, order is a guide, and the model words every reply.
- Honest bit: a state machine can feel scripted if the reply wording is weak. Nothing checks tone automatically yet, so a person reads the chats.

**"What if Meta rejects your templates, or files them as marketing?"**
- The core doesn't depend on them. Screening, outcomes, upload link and booking all run inside the 24 h window.
- Templates only carry the after-window nudge, late upload and call reminders, and late rejection notices. Start-date check-ins and recruiter nudges would use them too, once built.
- If one is filed as marketing, it costs about USD 0.08 instead of 0.02 in Spain. If one is rejected, we reword and resubmit, and the portal still shows recruiters everything.
- Rests on an assumption: that the document reminder counts as utility (Medium confidence, [assumptions](assumptions.md)). We'll only know once we submit them.

**"How do you know extraction is accurate?"**
- Today, from our own scenarios: 33 scripts and 173 runs in different wordings, 144 of which can run. Every field is checked exactly, in code.
- In the product: a code validator decides what's accepted, common short answers like "None" have a fixed meaning, ambiguous gate answers get a choice question, and a read-back asks if anything's wrong before the outcome.
- Honest bit: no real conversations yet, and we wrote the scripts ourselves, which flatters the agent. The numbers we do have are on the [eval scorecard](eval-scorecard.md), from scripted chats. The first pilot week should sample real transcripts against recruiter judgement.

**"What happens at 10x volume, 10K candidates a week?"**
- LLM: still cheap. About USD 160 a week, from the measured 1.6 cents a screening.
- Rate limits: the Start tier gives 4,000 requests a minute per model. My arithmetic: 10K chats × 20 turns × 2 calls is about 400K calls a week, roughly 40 a minute on average. Peaks could be many times that, so test it.
- WhatsApp: 1,000 free service messages a month per number goes fast, so in-window messages start carrying a Meta fee. Our notes don't have that per-message rate.
- Architecture: SQLite, one machine and the in-app scheduler are single-instance. The pilot path is Postgres, a queue and worker, object storage. The state machine and settings don't change.
- People: calls only go to verified people, who book their own time. But booking takes one call at a time per country today, 16 half-hour slots a day, so that has to change first. Then the ranked queue decides who's called first.

**"Why SQLite?"**
- For a demo it's zero setup, one file to back up, and fast. WAL mode handles concurrent reads. SQLModel means the same models move to Postgres.
- Its limits are real: one writer at a time and one machine. Fine for a demo, not for a pilot.
- **Alternative:** managed Postgres. **Why not yet:** Neon Free would run out of compute in about 16.7 days because our scheduler keeps it awake, and Supabase Free has no backups and pauses if the app stops. The pilot moves to Postgres in Frankfurt, Supabase by default on a paid plan. Full answer and the agreed wording under Technical architecture.
- Links: [database](decisions/database-sqlite-sqlmodel.md), research: [hosting](investigations/hosting.md), [free tiers](investigations/hosted-postgres-free-tiers.md).

**"What did you cut, and why?"**
- Cut: voice agent, RAG (no FAQ was provided), an analytics report, admin panel, AI document checks, masked calls, ranked queue, WhatsApp Flows. The ATS link is designed, not built, which is what the brief asks for.
- Built after the core passed: the upload page, call booking and recruiter sign-off, because they finish the journey for a qualified person and make rejections safe.
- Why: the build is 40% of the score and bonuses are 10%. A slick core beats a flaky feature list. Re-engagement, multi-language, guardrails and evals are done in the core because the client's problem makes them central.
- Links: [core-first gate](decisions/core-first-gate.md), [roadmap](roadmap.md), [requirements](requirements.md).

**"Did you over-engineer this for a take-home?"**
- Fair question. I built the 9-point gate first, then only what completes the journey: uploads, booking and sign-off. Everything else is written down, not built.
- Each extra question or step maps to a real cost for the client: a wasted call, a legal fine, a lost WhatsApp number.

**"How long does a chat take?"**
- In minutes, I haven't measured it, so the first message doesn't promise a time.
- What I do know: a full chat is usually 17 or 18 candidate messages, and 10 if they say a lot at once ([scorecard](eval-scorecard.md)). A pilot gives real minutes.

**"How would you measure success with the client?"**
- Suggested, not agreed with anyone:
  - Share of applicants who finish screening (versus 60% who never answer a call).
  - Share of recruiter calls that go to verified people (versus 80% wasted).
  - Time from first message to booked call.
  - Drop-off by stage, especially at the upload page.
  - Show-up rate for booked calls and first shifts.
  - Rejection confirm time, and how often recruiters overturn a draft.
  - Day-90 retention by schedule fit, to test that hypothesis.
- All rest on pilot data we don't have yet.

**"What would you ask Grupo Sazón in week one?"**
- Do stores supply vehicles? Are bicycles used anywhere?
- What are the real shifts per store, and what commute works?
- Where do ads run, and can they carry a WhatsApp link or QR code?
- Which cloud do you run on, any LLM preference, and is there a signed DPA?
- How many recruiters, what hours, and do they have work phones?
- DPO: how long can we keep talent pool data, and sign off the keep-me wording.
- Insurer: does a personal policy cover delivery work or a non-owner driver? Is there a fleet policy?
- The real store list, and today's reply rates by channel.
- Full list: [on-site checks](on-site-checks.md).

**"Doesn't the upload step undo your speed advantage?"**
- It might. Drivers apply to several platforms and the first to answer often wins. We answer in seconds, but then ask for a photo.
- Mitigations: it's one photo, after they already passed, on a no-login page, with reminders at 24 h and 72 h. `require_licence_upload` can be switched off, and the recruiter asks for the photo on the call.
- Rests on the Low-confidence assumption that upload drop-off is acceptable.

**"Why WhatsApp and not SMS or a phone bot?"**
- WhatsApp reach is about 91 to 95% in both countries. In the one solid study it got about 27 points more replies than SMS, though not in hiring. Telegram is about 17% in Spain.
- The voice agent is a bonus I parked: the client's problem is unanswered calls.
- Links: research: [channels](investigations/channels-whatsapp-vs-sms.md).

---

## Numbers to know

**TL;DR:** every figure here comes from a repo doc. Arithmetic of mine is labelled.

**The client** ([brief](brief.md))
- 45 locations, about 1,000 applications a week, 13 recruiters at about 15 calls a day each.
- 60% don't answer calls. 80% of recruiter time goes on unqualified candidates.

**LLM** ([Claude API](investigations/claude-api-for-extraction.md), [neutral comparison](investigations/llm-neutral-comparison.md), [simulated candidates](investigations/simulated-candidate-evals.md))
- Measured: about 1.6 cents a screening on Haiku 5.5, about 32 cents if Sonnet 5.6 did every extraction.
- About USD 160 a week at 10K candidates. Claude on Bedrock or Vertex EU about 10% extra.
- SDK default 10 minute timeout and 2 retries. Start tier 4,000 requests a minute per model. $5 minimum top-up.
- Cache: 512 token minimum, reads at 0.1x on Haiku, 5 minute lifetime.
- Haiku 5.5 scores 98.1% of English on Global-MMLU in Spanish. Retirement no sooner than 7 Oct 2027.
- A full simulated-candidate run, once built, as estimated: about USD 0.30 on Haiku, USD 5 on Sonnet.

**WhatsApp and Twilio** ([Twilio sandbox](investigations/twilio-sandbox-limits.md), [channels](investigations/channels-whatsapp-vs-sms.md), [human sign-off](decisions/human-sign-off-on-outcomes.md), [recruiter portal](decisions/recruiter-portal-and-whatsapp.md))
- Twilio $0.005 per message. Trials include 100 WhatsApp messages.
- Meta: no fee for in-window service messages up to 1,000 a month per number, since 1 Oct 2026. Utility templates paid even in the window.
- Utility template about USD 0.02 in Spain, 0.01 in Mexico. Marketing about USD 0.08 in Spain.
- Rejection notices roughly USD 4 a week at about 200 rejections. Recruiter nudges roughly USD 6 a month.
- Webhook timeout 15 s total, one retry on connect failures. We space sends 3 s apart, a limit from the sandbox that we kept as a safe default.
- Quick reply: 3 buttons, 20 characters. List picker (not used yet): 10 rows, 24 character titles.
- Business app: 4 linked devices, 10 with Meta Verified.
- WhatsApp reach 91 to 95% in Spain and Mexico. Telegram about 17% in Spain.

**Timings** ([settings](decisions/settings-in-config-admin-panel-after-gate.md), [journey](decisions/journey-order-booking-and-reprompts.md))
- In-window nudges: after 60 min of silence, and 2 h before the window closes. One template after it.
- Upload reminders at 24 h and 72 h. Start date within 30 days passes.
- Rejection drafts marked overdue after 24 h. Call reminder 60 min before. The recruiters' 09:00 nudge isn't built.
- Call slots 30 min, 10:00 to 18:00, Monday to Friday, one at a time per country. Upload link lasts 7 days. Invalid answer: 2 tries, then move on and flag.

**Distances and shifts** ([store matching](decisions/store-matching-by-distance.md), [comparable chains](investigations/comparable-chains-rider-ops.md), [location data](investigations/location-data-and-stores.md))
- Max straight-line: moped 10 km, motorbike 10, car 12, e-bike and bicycle 4. Supplied vehicle store 5 km.
- Delivery promises 23 min (Domino's Spain) and 30 min (Mexico). Shifts 3 to 4 h, `shift_length_hours` 3.5.
- Contract sizes at comparable chains: Spain 12, 16, 20, 30 h. Mexico 24, 32, 40 h. The app doesn't match people to them yet.
- 16 synthetic stores, 8 Madrid area, 8 Mexico City area. GeoNames: 63 Madrid postcodes, 1,395 in CDMX.

**Legal and retention** ([legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md), [right to work](investigations/right-to-work-and-age.md), [keep-me](decisions/talent-pool-keep-me-question.md), [recruiter phones](investigations/recruiter-phones-and-whatsapp.md))
- AI Act high-risk rules for recruitment from 2 Dec 2027. Logs kept at least 6 months.
- Talent pool retention 12 months (Assumption). Nothing deletes yet. How long to keep people who say no isn't decided, our research suggested 6 months (lawyer check).
- Spain: hiring without a permit is EUR 10,001 to 100,000 per worker. About 29% of hostelería affiliates are foreign.
- Mexico: about 3 in 10 platform riders are migrants. Under 18s can't drive for work.
- AEPD fine: LVMH Iberia EUR 70k, paid EUR 42k.

**Evals** ([scorecard](eval-scorecard.md), [evals](decisions/evals-with-claude-as-baseline.md), [scenarios](../evals/scenarios.md))
- 33 scenarios, 29 can run. 173 runs written, 144 can run.
- Live: 143 of 144 passed, for $1.66. All 131 with an outcome to check reached the right one.
- Replay in CI, free and with no key: 144 recorded runs, every one that can run.
- Not built: the simulated candidate (planned as 6 to 10 personas, 5 runs each, 80% pass bar).

**Other** ([Flows](investigations/whatsapp-flows-reliability.md), [queue](investigations/queue-and-callbacks.md), [hosting](investigations/hosting.md), [design](design.md))
- Flows: about 0.5% to 2% can't render, 1% to 5% fail, 10% to 30% give up.
- Queue: about 43% of callers give up within a minute. Callback offered after about 30 s, or straight away past 5 min. Call length about 6 min (Assumption).
- Hosting: Render free sleeps after 15 min and takes about 1 min to wake. Railway Hobby $5 a month with 5 GB.
- Messages under about 300 characters.

---

## Where assumptions could be wrong

**TL;DR:** the ones a reviewer could break, and what happens if they do. Each is a row in [assumptions.md](assumptions.md). Most are a setting, so being wrong means a config change, not a rewrite.

| Assumption (row in [assumptions.md](assumptions.md)) | Confidence | If it's wrong |
|---|---|---|
| Upload drop-off is acceptable | Low | We lose good people before the call. Switch `require_licence_upload` off |
| Max distance from candidate to store | Low | Wrong people matched or good ones missed. Retune `max_distance_km_by_vehicle` with real commutes |
| Which stores supply a vehicle | Low | We turn away riders a store would equip, or promise a moto that isn't there. Load real per-store values |
| Lead score weights and verification boost | Low | Nothing today, since ranking isn't built. Tune it on pilot show-up data |
| Recruiter call length (about 6 min) | Low | Queue wait estimates are wrong. Measure in the pilot |
| Tokens per screening | Low | Cost estimate moves, still cents per chat. Measure from demo logs |
| Riders work scheduled shifts | Medium | If it's log-on-when-you-like, the availability grid is pointless. Ask operations |
| Riders can work at several stores | Medium | Default "all of them" overpromises. Set `max_stores_shown` |
| Foreign numbers map to a country | Medium | Wrong starting wording. Caught in one message because the country is said out loud |
| 30 days is "ready soon" | Medium | People called too early or too late. Retune `start_date_max_days` |
| The document reminder counts as a utility template | Medium | Costs about 4x more in Spain. Reword and resubmit |
| Talent pool keep period, 12 months | Medium | DPO sets a different figure. Change `retention_months` |
| Mexico consent is express | Medium | We ask for more than the law needs. Harmless, keep it |
| Recruiters use personal phones | Medium | If they get work phones, more options open up. Nothing breaks |
| Personal policies may exclude delivery work, borrowed vehicles can be covered | Medium | The insurance re-ask is wrong. Ask the insurer |
| Bicycles are out | Medium | We lose bicycle riders in dense zones. Turn `bicycles_allowed` on. It's one switch for everywhere, so per city needs a small change |
| A licence photo counts as personal ID under the policy | High | We've been over-careful. The upload page still works |
| An external upload page is compliant | High | Low risk, but confirm with the provider in writing |
| In-window messages are close to free | High | Volume past 1,000 a month per number adds a Meta fee |
| Candidates start the chat | High | If ads can't carry a link, we need opted-in template outreach, which is paid |

Also open, not yet in the assumptions list:
- **How long a chat takes.** Not measured. The evals count messages (17 or 18 for a full chat), not minutes.
- **Spain 18+ is client policy, not law.** Lives in [right to work and age](decisions/right-to-work-and-age.md).
- **Schedule fit predicts retention.** A hypothesis, see [schedule fit claim check](investigations/schedule-fit-claim-check.md).
