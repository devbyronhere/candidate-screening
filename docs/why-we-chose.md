# Why we chose it

**TL;DR:** one block per decision, grouped like the [decisions index](decisions/README.md). Each block says what we chose, why, what we didn't pick, and what would change our mind.

**How to use:** read the "Because" lines aloud. Open the linked decision for detail. Lines marked **Not built yet** are designs: say so, and point at the [roadmap](roadmap.md).

## Process

### Core first, behind a 9-point gate · Agreed
- **I chose:** nothing outside the core gets built until all 9 gate points pass. Ideas go on the [roadmap](roadmap.md).
- **Because:**
  - The rubric weights the build at 40%, process design and presentation at 25% each, bonus at 10%.
  - A reviewer tries the demo first. If the core breaks, the docs don't save it.
  - A gate makes "done" concrete, so scope creep is visible.
- **Not:** building features in parallel. More to show, but high risk of a flaky core and a rushed video.
- **Would change if:** the gate passes with more than a day to spare, then take on a second extra.
- **Detail:** [Build the core first, behind a 9-point gate](decisions/core-first-gate.md)

### Claim now, prove later · Agreed
- **I chose:** candidates self-declare in chat. Proof comes later as uploads, checked by a person.
- **Because:**
  - The chat stays short and conversational.
  - No ID numbers or document photos land in WhatsApp, which the policy forbids.
  - Recruiter time goes to people who already pass the gates on their own answers.
- **Not:** proving everything during screening. Slow, more drop-off, policy risk.
- **Would change if:** pilot data shows false claims are common. Then move more proof before recruiter contact via settings.
- **Detail:** [Claim now, prove later](decisions/claim-now-prove-later.md)

## Channel

### Design around the WhatsApp 24 hour window · Agreed
- **I chose:** the candidate starts the chat (link or QR). The AI collects everything in the 24 h window and hands off before it closes.
- **Because:**
  - Inside the window, free-form messages are allowed and cheap: no Meta fee up to 1,000 a month per number, plus Twilio's $0.005. Outside it, only paid, pre-approved templates.
  - Delivery drivers apply to several platforms at once, and the first to answer often wins.
  - WhatsApp is the main channel for the target candidates in Spain and Mexico.
- **Not:** business-initiated outreach via templates. Paid, needs opt-in, feels spammy.
- **Would change if:** Grupo Sazón has a large opted-in list, or a market uses another app more.
- **Detail:** [Design the flow around the WhatsApp 24 hour window](decisions/whatsapp-first-24h-window.md)

### Web chat for the demo, WhatsApp for production · Agreed
- **I chose:** a web chat page for the demo, with WhatsApp kept as the production channel and switched off for now.
- **Because:**
  - Replies from our WhatsApp number were blocked. Messages arrived, the app answered, Twilio accepted the replies, then marked them undelivered (error 63051, sender or account locked).
  - Nothing in our code fixes that, and Meta gave no reason or date.
  - The brief asks for a screening conversation and doesn't name WhatsApp. The same agent, checks and portal sit behind both.
- **What to say:** "WhatsApp is still the right channel for these candidates, and the code for it is built. Our replies got blocked, probably because the business is made up, though Meta never said why. So I'm showing the same agent on a web page."
- **Not:** waiting on Meta on hand-in day, or the Twilio sandbox, which our account doesn't have.
- **Would change if:** there's a verified business number whose replies arrive.
- **Detail:** [Web chat for the demo, WhatsApp for production](decisions/web-chat-for-the-demo.md)

### What stays in WhatsApp and what leaves it · Agreed
- **I chose:** the conversation stays in WhatsApp. Document photos and ID numbers never go through it.
- **Because:**
  - The WhatsApp Business Policy says "Don't share or ask people to share ... personal ID card numbers".
  - The enforcement ladder runs up to a permanent ban. Losing the number stops all screening for the client.
  - WhatsApp Flows don't get around it, they still run inside WhatsApp.
- **When someone types an ID number anyway (agreed 29 Dec, Byron reviewing):** I chose to take the number out before the message is stored or sent to Claude, and keep the rest, because the same message usually answers the question too. The reply says ID numbers stay out of the chat. Someone who qualified gets the secure link with it, everyone else hears that the link comes later.
- **When someone sends a photo or voice note (built 29 Dec, Byron to review):** I chose to always answer it, with a line that fits its type and then the question again, because silence loses the candidate. It's never opened, and never counts as a failed try, since not reading it is our limit.
- **Not:** dropping the whole message, which makes them repeat a good answer.
- **Would change if:** written guidance from Meta or the provider that a document type is allowed.
- **Detail:** [What stays in WhatsApp and what leaves it](decisions/whatsapp-boundary.md)

## Screening flow

### What the screening asks · Agreed
- **I chose:** the 7 brief fields plus age, right to work, vehicle type, insured for you, and one plan-to-fix follow-up per fixable fail. "Is the vehicle in your name?" and the hours they'd like come after the call is booked, as optional questions.
- **Because:**
  - Licence rules depend on the vehicle, so we have to know the vehicle.
  - Insurance that only covers the owner, or excludes delivery work, is a known hidden blocker.
  - Availability goes into a days-by-shifts grid, read back to confirm, so it can be matched to real shifts.
- **An answer that fits two options (agreed 29 Dec, Byron reviewing):** I chose to ask "part time or weekends?" because "part-time, only weekends" is both, and a guess goes unnoticed until the recruiter's call. The read-back at the end is the confirmation, so nobody gets an extra question.
- **Checking shifts against the store (agreed 29 Dec, Byron reviewing):** I chose to collect days and shifts but not reject on them because we have no real store shifts, and made-up ones would turn good people away.
- **Not:** the brief's availability categories alone (too coarse to match shifts), or a button per day or shift (7 to 14 taps).
- **Would change if:** every store supplies vehicles (drop "in your name" and insurance), or a fleet policy covers all riders.
- **Detail:** [What the screening asks](decisions/screening-questions.md)

### Licence class must match the vehicle, per country · Agreed
- **I chose:** a per-country table that checks licence class against vehicle type. Bicycles off by default.
- **Because:**
  - "Has a licence" isn't enough. A car licence doesn't cover a motorbike in Mexico City.
  - 125cc in Spain needs A1, or B held 3+ years.
  - Delivering on the wrong licence is a legal and insurance risk for the client, and the table is small enough to unit test.
- **An A2 counts for a car in Mexico City (corrected 29 Dec):** I chose to accept A or A2 because our research says an A2 covers motorbikes and cars. The first table had only A, which turned away drivers who were allowed.
- **"Ciclomotor", not "scooter", in Spain (29 Dec, Byron to review):** I chose to ask which one it is because many Spanish scooters are 125cc, and reading one as a 50cc moped would pass a licence that doesn't cover it.
- **Would change if:** DGT or SEMOVI rules change, or Grupo Sazón allows bicycles.
- **Detail:** [Licence class must match the vehicle, per country](decisions/licence-gate-by-vehicle.md)

### Outcomes and statuses · Agreed
- **I chose:** five statuses: in progress, qualified, verified, not now, not eligible. Only verified people can book a call. The portal lists everyone, with a filter per status.
- **Because:**
  - Splitting "fixable later" from "won't fit" keeps good future riders, a cheap pipeline in low-supply cities.
  - Splitting qualified from verified shows who still owes an upload.
  - A human confirms every rejection, as GDPR art. 22 expects.
- **Unanswered gates (29 Dec, Byron reviewing):** I chose a not eligible draft, flagged `incomplete:<field>`, because qualified means every gate passed and a gate nobody answered wasn't. A recruiter decides, and the candidate only hears that a recruiter will review it. A one-word name is kept and flagged, because a first name is better than none.
- **The latest answer wins, after the outcome too (agreed 29 Dec):** I chose to work the outcome out again because the most recent thing they tell us is the truth, and a recruiter calling someone with no licence wastes both their time. A document we hold or a recruiter's decision outweighs it, so then it's only flagged, even when the new answers would give the same outcome as before. The first build only flagged every change.
- **Compared with what they were told (29 Dec, Byron to review):** I chose to compare a change with the outcome they heard, not one worked out again today, because "I can start now" weeks later deserves an answer. If they say STOP halfway, they keep the last outcome they heard, because half-asked questions can't decide a new one. When a message could be a change or only a question, nothing changes and a recruiter reads it, because reopening a qualified chat by mistake is worse.
- **Silence never becomes "not now":** I chose to leave a quiet candidate in the status they had, because not answering isn't an answer. The nudges stop, and they can carry on whenever they write.
- **Would change if:** the client wants unverified people to book calls too. Then turn `require_licence_upload` off.
- **Detail:** [Outcomes and statuses](decisions/outcomes-and-statuses.md)

### Match to stores by straight-line distance · Agreed
- **I chose:** neighbourhood, postcode or pin, then every store within a max straight-line distance per vehicle. Offer a commute if none are close.
- **Because:**
  - A chain with its own riders hires per store, so the store is the zone.
  - Postcodes and pins need no zone names. Pins are turned into a postcode and the coordinates are dropped.
  - Lookup data ships in the repo, so nothing the candidate types goes to a third party.
- **Not:** city only (too coarse in Madrid and Mexico City), named zones (confusing near borders), or radius from home (keeps the home location).
- **A city with no store (29 Dec, Byron to review):** I chose to take "Barcelona" as an answer and offer the nearest store because asking again got them marked as missing answers, when they had told us clearly.
- **No distance limit on the commute offer (agreed 29 Dec):** I chose to ask however far the nearest store is because they might relocate for the job, or have family near it to stay with, and we can't know. I passed on a 50 km limit.
- **Would change if:** the client has real store delivery areas, or hires per city.
- **Detail:** [Match candidates to stores by straight-line distance](decisions/store-matching-by-distance.md)

### Recruiter portal first, WhatsApp for nudges · Agreed
- **I chose:** all recruiter work in a mobile web portal: the list, summaries, photos, call times and sign-off. Candidates only ever hear from the company number.
- **Not built yet:** the WhatsApp nudges to recruiters, with counts, times and links only ([roadmap](roadmap.md)). A recruiter also can't type a message to a candidate from the portal, they phone.
- **Because:**
  - Recruiters use personal phones, and candidate chats on personal WhatsApp are a GDPR risk. The AEPD fined LVMH Iberia (€70k cut to €42k).
  - A shared WhatsApp Business app allows 4 linked devices, 10 with Meta Verified. Too few for 13 recruiters.
  - Nudges to all 13 recruiters would cost roughly USD 6 a month.
- **Not:** a WhatsApp assistant only. Can't show documents, a second agent to build, candidate data in chats.
- **Would change if:** the client issues work phones, or Meta business verification makes WhatsApp calls easy.
- **Detail:** [Recruiter portal first, WhatsApp for nudges](decisions/recruiter-portal-and-whatsapp.md)

### Journey order, call booking and re-prompts · Agreed
- **I chose:** required questions, then uploads, then book a call, then optional questions, then the keep-me question. Every step up to the optional questions is chased by tunable nudges. The keep-me question never is, because silence means no.
- **Because:**
  - What matters most is the required information and a booked call. The recruiter can ask the rest on the call.
  - No call can be booked before uploads, so recruiters never call an unverified candidate.
  - In the window nudges are free. After it, one template (about USD 0.02), and the reply opens a new window.
- **The silence nudge (agreed 29 Dec):** I chose to open with a statement and ask the pending question again ("Let's carry on, Lucía! Are you 18 or older?") because the next message is read as its answer, and a "yes" to "shall we carry on?" would have been saved as "yes, I'm 18". The last nudge and the after-window template now do the same, for the same reason.
- **How booking reads an answer (built 29 Dec, Byron reviewing):** I chose Claude to read what they mean and code to decide, because people answer in too many ways for word patterns, and a call booked at the wrong time costs a recruiter and a candidate their afternoon. Code books only a row that agrees with every day and time in their words, and asks again otherwise. A database constraint decides who gets a time, so it's never booked twice.
- **When no time fits, or they can't make the call (29 Dec, default taken, Byron to confirm):** I chose to hand it to a recruiter with a flag and tell the candidate so, because rebooking in the chat isn't built, and offering much the same list again, or saving "I can't at that time" as an answer to another question, is worse. The booked call stays, marked as needing a change.
- **Known limit, one call at a time per country:** I chose one shared slot list per country because we don't know which recruiter covers what. Several calls at once, and cancelling in the chat, are on the [roadmap](roadmap.md).
- **Would change if:** pilot data shows heavy drop-off at the upload. Then let people book first, confirmed once uploads are done.
- **Detail:** [Journey order, call booking and re-prompts](decisions/journey-order-booking-and-reprompts.md)

### Right to work and age, with proof where it matters · Agreed
- **I chose:** ask "18 or over?" and a right-to-work question in both countries. People who say they work on a permit upload proof before a recruiter calls, in both.
- **Because:**
  - In Spain a missing permit carries fines of EUR 10,001 to 100,000 per worker.
  - About 3 in 10 platform riders in Mexico are migrants, and under 18s can't legally drive for work there.
  - The step only reaches people on a permit, so it costs citizens nothing. A bare "yes" is checked on the call instead.
  - An under 18 with no licence is asked about each separately, and the ready date is the later one. Turning 18 isn't having a licence, so one date would have the recruiter call back too early.
- **Added 29 Dec, a default for Byron to confirm:** "soy mexicano" in a chat about Spain gets asked again: citizen there too, or a permit? After that, a yes that names no citizenship means the permit photo is asked for. I chose that because the model read it as "citizen", 3 times out of 3, which skipped the photo. One extra question costs less than a permit nobody saw.
- **Not:** proof in Spain only (the first draft). Letting the birthday stand in for the licence date. The idea that Mexico sees fewer had no evidence.
- **Would change if:** a lawyer's view, or pilot data showing heavy drop-off (then "checked at contract").
- **Detail:** [Ask about right to work and age](decisions/right-to-work-and-age.md)

### Each store says whether it supplies the vehicle · Agreed (v1)
- **I chose:** each store is "vehicle supplied" or "not supplied", a yes or no in the store list. A third option, "mixed", is **not built yet** ([roadmap](roadmap.md)).
- **Because:**
  - Comparable chains differ: Telepizza and Burger King Spain supply motos, many Mexican stores expect your own.
  - Hard-coding "own vehicle" would wrongly turn away good riders.
- **Not:** mixed fleets now. Needs live inventory, recruiter routing and softer wording.
- **Would change if:** Grupo Sazón confirms one policy for all stores, which makes it a single setting.
- **Detail:** [Each store says whether it supplies the vehicle](decisions/vehicle-supply-per-store.md)

### Country from the phone number, said out loud · Agreed
- **I chose:** the country code picks Spain or Mexico, and the agent names the country so the candidate can correct it.
- **Because:**
  - Licence rules and everyday words (coche vs carro, móvil vs celular) differ by country.
  - The number is free, early information.
  - Migrants keep home numbers, so naming the country catches a wrong guess in one message.
- **"Which country do you want to work in?" (agreed 29 Dec):** I chose to ask when they give a place only the other country has because insisting on our guess is wrong, and switching on a typo would wipe their answers.
- **The model reads the country, code only a bare place name (29 Dec, Byron to review):** I chose this because "Mi hermano vive en España" isn't a move. When the two disagree we ask again, because moving wipes answers. After two unclear answers we keep the country from their number, because the chat has to go on.
- **Code writes the first question after a switch (agreed 29 Dec):** I chose pre-written wording because a live chat moved to Spain and then asked if they could work in Mexico. The model was following its own earlier messages, so it's also told about the change, and a check blocks the old country.
- **Once verified, nobody is moved by a message (29 Dec, default taken, Byron to confirm):** I chose to keep everything and flag a recruiter because their photos prove their answers for the country they applied in, and a move would wipe those answers.
- **Would change if:** one WhatsApp number per country, or country-specific ad links.
- **Detail:** [Infer the country from the phone number](decisions/country-from-phone-number.md)

### Start date decides "ready soon" · Agreed
- **I chose:** start within 30 days passes. Later is not now, with a ready-by date.
- **Not built yet:** moving them back to qualified by itself 30 days before the date ([roadmap](roadmap.md)). Today they come back when they write, or a recruiter picks them up.
- **Because:**
  - A good candidate starting in two months shouldn't be lost, or called too early.
  - Only time-based blockers should move by themselves. "I'll have my A1 by March" would get a check-in, because it has to be proven.
- **"Whenever" means as soon as possible (agreed 29 Dec):** I chose to take it as today, "whenever lol" included, because someone who says it is free to start, and asking again only slows them down.
- **Would change if:** the client hires further ahead, for example for a new store opening.
- **Detail:** [Start date decides "ready soon"](decisions/start-date-and-ready-soon.md)

### A list of common short answers, read by code · Agreed
- **I chose:** one config list of short answers and what they mean, per question and language. A whole-message match beats the model.
- **Because:**
  - The model read "None" and "cuando sea" differently from run to run. A fixed phrase should always mean the same thing.
  - It only covers the question just asked, and only phrases with one possible meaning, so it can't guess.
  - Anyone can read it and add to it without touching code.
- **A second group, matched anywhere (29 Dec, Byron to review):** I chose to look for "no sé", "gracias" and "bastante" inside a message because they only decide how we ask again, never an answer, so a wrong match does no harm.
- **Not:** examples in the prompt alone (the model can still vary), or matching a phrase inside a longer message ("no, tengo dos años" contains "no").
- **Would change if:** real chats show a listed phrase being used to mean something else.
- **Detail:** [A list of common short answers](decisions/common-answers-list.md)

## Documents

### One secure upload page · Agreed
- **I chose:** one link, one mobile page, a slot per document, progress saved, no login.
- **Because:**
  - The WhatsApp policy forbids asking for ID in chat.
  - One page with all slots is less work than several links or chat steps.
  - No public drop-off data was found, so the design follows general form advice: fewer steps, save progress, no forced login.
- **Not:** photos in chat (breaks the policy), WhatsApp Flows (same rule), or email (slow, riders don't check it).
- **Would change if:** pilot data shows high drop-off at the page.
- **Detail:** [Documents arrive through one secure upload page](decisions/documents-via-upload-page.md)

### Licence photo before recruiter contact · Agreed
- **I chose:** a licence photo is required before booking or talking to a recruiter, on by default. Insurance, registration and the DGT proof are settings, off by default.
- **Because:**
  - It filters out people claiming a licence they don't have, before a recruiter spends time.
  - One photo is a small ask once someone has passed screening.
  - It gives the recruiter something real to look at before the call.
- **Not:** everything required (heavy ask, more drop-off) or nothing required (recruiters chase unlicensed people).
- **Would change if:** pilot drop-off is high. Then turn `require_licence_upload` off.
- **Detail:** [Licence photo upload before recruiter contact](decisions/licence-upload-before-recruiter.md)

### Document and background checks · Agreed
- **I chose:** a recruiter looks at every document before the first shift. The portal shows the photos, there's no sign-off button for them. No criminal, social or credit checks.
- **Not built yet:** AI checks that help the recruiter, labelled assistive ([roadmap](roadmap.md)).
- **Because:**
  - AI reading a photo can be fooled and can't prove a licence is real.
  - There's no public employer lookup in Spain. Mexico City has the SEMOVI lookup.
  - Criminal, social and credit checks are out of proportion and legally risky. Selfie matching adds biometric data for little gain.
- **Would change if:** an official Spanish employer lookup opens up, or legal advice says a check is required.
- **Detail:** [Document and background checks](decisions/onboarding-document-checks.md)

## Ranking

### Verified candidates rank higher · Agreed, not built yet
- **Today:** the list shows the latest activity first, with a filter per status. There's no score.
- **I chose, for the ranked queue on the [roadmap](roadmap.md):** uploads boost the lead score, plus a "verified first" toggle.
- **Because:**
  - The score keeps ranking honest, the toggle lets a recruiter cut straight to ready people.
  - Candidates would be told up front, which turns the penalty into an incentive.
- **Not:** toggle only (unverified mixed in by default) or score only (can't filter fast).
- **Would change if:** pilot data shows verified status doesn't predict who shows up.
- **Detail:** [Verified candidates rank higher](decisions/verification-in-ranking.md)

## Legal and consent

### A person signs off every negative outcome · Agreed
- **I chose:** the AI never rejects. It saves a draft, and a recruiter confirms every "not eligible" in the portal before the candidate is told. The first message says it's an AI.
- **Not built yet:** the batch review of "not now", and the recruiters' morning nudge ([roadmap](roadmap.md)). "Not now" people hear what's missing straight away.
- **Because:**
  - GDPR art. 22 limits decisions made only by a machine that affect people a lot.
  - The EU AI Act treats hiring as high-risk, applying from 2 Dec 2027. Building to it now avoids a redesign.
  - Mexico's 2025 data law expects a clear notice and a way to reach a person.
- **One fixed message for a draft (29 Dec, Byron to review):** I chose pre-written words because a live run had the model say "we can't go ahead" before anyone had signed off.
- **A tip in that message (agreed 29 Dec):** I chose to say what the job needs and what to do ("This job needs a motorbike licence. If you get one, message us") because it's useful and it's true, and it isn't a decision. Only for a licence, vehicle or insurance, since those are things they can fix.
- **One at a time, never in bulk (29 Dec):** I chose to send the notice only after a recruiter opened the candidate and saw the exact message, because a click on a list isn't a person looking at the case. The notice names an email address because the bot answers the WhatsApp number.
- **The reason in the notice (29 Dec):** I chose to say why only for a licence, vehicle or insurance, because they can fix those and come back. Age, right to work and mixed cases are sensitive or need a conversation, so a person explains. A lawyer should check the wording before real use.
- **Deciding again (29 Dec):** I chose to send someone who changes an answer after a decision back to the recruiter because a person made the last call, so a person makes the next one. Every decision stays in the history.
- **A notice that fails (29 Dec):** I chose a Try again button over automatic retries because every notice should follow a person's click. They stay in To review until they've been told, so nobody is forgotten.
- **Writing back after the notice (29 Dec, Byron to confirm):** I chose to send them back to a recruiter whatever they write, because the notice promises we'll look again. Only STOP, "ok", "no" and "thanks" don't. I chose never to offer the same rejection twice, because asking "why?" isn't new information.
- **A notice that was cut off (29 Dec):** I chose a check before sending again because it may have arrived, and nobody should be rejected twice. We ask Twilio's log because our own transcript can't show it.
- **A rejection after a call was booked (29 Dec, default taken, Byron to confirm):** I chose to stop the reminder and the upload link because nobody should hear "remember your call" after a no. The call itself stays for the recruiter to take out, because cancelling isn't built.
- **Would change if:** client legal advice that batch review is enough for "not eligible" too.
- **Detail:** [A person signs off on every negative outcome](decisions/human-sign-off-on-outcomes.md)

### The keep-me question at the end · Agreed
- **I chose:** ask everyone who reaches the end a separate yes or no about keeping their details for future roles. Silence is no. Qualified people get it last, after their call is booked.
- **Because:**
  - The AEPD says a talent pool needs its own consent, free, specific and separate.
  - Asking at the end means they already know their outcome, so the choice is fairer.
  - Asking everyone gives the biggest legal pool for a later "message everyone" campaign.
- **Not:** asking up front (feels bundled, lower trust) or only "not now" (loses qualified people who later drop out).
- **Code writes it, not the model (29 Dec, Byron to review):** I chose to add the agreed words in code because the model kept rewording them, and a yes to "shall we keep you in mind?" isn't consent to keep data for 12 months.
- **Deleting on time is a launch requirement (Byron, 29 Dec 2026):** I chose to build it after the demo but before any real candidate because ID document photos are personal data and we promise "up to 12 months". The demo only holds made-up data.
- **Would change if:** the client's DPO sets a different retention period (default 12 months) or wording.
- **Detail:** [Ask everyone the keep-me question at the end](decisions/talent-pool-keep-me-question.md)

## LLM and evals

### Which LLM · Agreed (demo), Proposed (production)
- **I chose:** Claude Haiku 5.5 on the direct API for the demo. Production defaults to Haiku on Bedrock EU, gated on a DPA and the eval.
- **Because:**
  - Haiku is fast and cheap for short chats.
  - Production needs a signed DPA, retention terms and EU hosting, which only the client can settle.
  - The model name and its price are config lines, so swapping to another Claude model is easy. Another vendor needs a new adapter behind the same gateway.
- **Not:** GPT-6 Luna on Azure or Gemini 3.5 Flash-Lite on Vertex, which would win if the client already runs on that cloud.
- **Would change if:** the client's cloud, DPA terms, or another model beating Haiku on our eval at similar cost.
- **Detail:** [Which LLM](decisions/llm-choice.md)

### Evals, with Claude as the baseline · Agreed
- **I chose:** unit tests for the rules, scripted chats for the whole flow, expected answers written by us, and Claude as the baseline other models are compared against.
- **Not built yet:** the simulated candidate and the tone judge ([roadmap](roadmap.md)). Today a person reads the [samples](../samples/README.md) for tone.
- **Because:**
  - If the model writes the answers, the eval just checks the model agrees with itself.
  - Hard checks (fields, outcome, status) are code, not a judge, since Claude grading Claude is kind to itself.
  - The eval is how we prove the core works and how a client would pick a production model.
- **Would change if:** the client supplies real, labelled conversations.
- **Detail:** [Evals, with Claude as the baseline](decisions/evals-with-claude-as-baseline.md)

## Settings

### Settings in config, admin panel after the gate · Agreed
- **I chose:** every setting read from `config/*.yaml`, and never any live editing. A page that shows them read-only is **not built yet** ([roadmap](roadmap.md)).
- **Because:**
  - Anything resting on an assumption or real behaviour is a setting, so the client can tune it later.
  - Settings in one folder, each with its reason, are easy to test and show in the video.
  - A real admin panel isn't on the gate.
- **Settled 28 Dec:** YAML with a Pydantic loader, changed only by a push. It replaced a Python defaults file.
- **Would change if:** the client's ops team needs to see or tune settings without a developer.
- **Detail:** [Settings live in config, admin panel after the gate](decisions/settings-in-config-admin-panel-after-gate.md)

## Technical decisions

### Reply checks and allowed facts · Agreed
- **I chose:** code checks every reply before it's sent. Each check is off, shadow or enforce. Invented facts are caught against a set rebuilt every turn.
- **Because:**
  - The model writes freely so replies feel natural. The checks keep that safe.
  - Checks that are too strict block good replies, so 14 checks are enforced and 2 only log. The enforced ones cover real harm (invented money, times, dates or links, asking for ID, an outcome before sign-off) and the basics (asks the right question, right length, right language, right country).
  - Allowed facts are rebuilt from stored data each turn, so a corrected date or closed store can never leave a stale fact.
- **Not:** A/B tests for guards. They'd let real bad replies reach half the candidates. Shadow mode runs on everyone and changes nothing.
- **How it evolved:** Byron's example "¿Tienes carnet? ¿De qué tipo?" showed the question-mark count was too strict, and a sweep found the ID-photo block would have stopped the licence upload ask. Then asking whether both the language detector and word lists were needed led to the off, shadow and enforce modes.
- **Guaranteed by code, 29 Dec (Byron to review):** I chose to have code add the AI notice when the model forgets it, and to stop any message with an unfilled placeholder at the one place every message leaves from, because a check that only asks the model to try again can still miss.
- **Language check, moved to enforce 29 Dec (Byron to review):** I chose to block a reply in the wrong language because recorded chats sent Spanish questions to an English candidate, which is the evidence the decision asked for. It now reads each sentence as well as the whole message, because "Son puestos en España" got through in the middle of an English one.
- **Country named and whole-message limits, 29 Dec (Byron to review):** I chose to enforce naming the country once, and to count lists towards the length limit, because live evals caught the model leaving the country out and sending messages over the design's 300 characters.
- **Only the approved amount, 29 Dec (Byron to review):** I chose to allow just the amounts in an approved pay fact because one approved "9 €/hora" used to let any other amount through. The word "sueldo" alone passes, because blocking it left pay questions with no answer.
- **Saying "I didn't understand" (agreed 29 Dec):** I chose a pre-written line plus an example because a candidate who gets the same question twice should know why, and the model often skipped it.
- **Only when it's true, with an example that works (29 Dec, Byron to review):** I chose "No problem" for "I don't know yet" because we did understand. Example dates are worked out from today, because people copy examples and a fixed date would one day be too far off.
- **Saying when we skip a question (agreed 29 Dec):** I chose a fixed line, "No problem, a recruiter will ask you about that", because moving on without a word looks like we ignored them.
- **Two questions in one message (agreed 29 Dec):** I chose not to block it because it's rare, and counting question marks also blocks natural replies.
- **Would change if:** shadow data shows a shadow check catches real problems, or an enforced check fires on good replies.
- **Detail:** [Reply checks and allowed facts](decisions/reply-checks-and-allowed-facts.md)

### Agent architecture, a state machine in code · Agreed
- **I chose:** code owns stages, gates and outcomes. The model reads messages into fields and memory, and words the reply for the step code picked.
- **Because:**
  - Every rule becomes plain, testable code.
  - The model never sets a status. An answer it can't produce properly is asked again. If it misreads one, the read-back lets the candidate fix it, and a recruiter checks every "not eligible".
  - Five add-ons help the one weak spot, wording: the recent chat goes to the reply call, a candidate memory, side remarks answered, a tone guide, and a check on every reply. The sixth, a tone judge, is **not built yet**. It still costs about 1.6 cents per conversation on Haiku.
- **Not:** a model-driven agent with tools. Rules in a prompt can be skipped, evals are fuzzy, and a wrong `set_outcome` is a wrong rejection.
- **How it evolved:** Byron chose A for testable rules, then its "can feel scripted" con became six add-ons. His worry that something said in message 11 gets lost became the candidate memory: four typed fields plus a model-kept list.
- **Would change if:** evals show replies still feel scripted after the add-ons.
- **Detail:** [Agent architecture, a state machine in code](decisions/agent-architecture-state-machine.md)

### How we call Claude · Agreed
- **I chose:** two calls per turn. A call with a Pydantic schema extracts fields, code decides the step, a second call words the reply.
- **Because:**
  - JSON outputs work on both Haiku 5.5 and Sonnet 5.6. Forced tool use returns a 400 on Sonnet and would break the fallback.
  - Code picks the step between the calls, so the reply gets exactly the right facts and is checked against that step.
  - It's cheap: about 1.6 cents a screening on Haiku, measured in live runs.
- **Not:** one call for fields plus reply. The reply is written before code decides, so it can promise the wrong next step.
- **Updated after the first live run:** for extraction, Haiku gets the schema written into its prompt and our Pydantic model checks the reply. I chose that because Haiku 5.5 can't enforce a schema this big (it caps it at 16 fields that can be empty, plus a grammar size limit, and ours has 28), and it keeps Haiku's cost and speed. A bad reply gets one retry, then Sonnet with the schema enforced.
  - **Not Sonnet for every extraction:** it works, but it's about 20 times the cost (32 cents a screening instead of 1.6) and slower.
  - **Not a smaller schema:** we'd lose fields, and even a grouped version failed on grammar size.
- **What to say:** "The live run caught something the fakes couldn't: the API caps how complex an enforced schema can be on Haiku. Rather than pay about 20 times more for Sonnet, I send the schema in the prompt and validate it myself, with Sonnet enforced as the backup."
- **Would change if:** eval latency is too high for chat (try one call), or Haiku's bad-output rate is high in live evals (move extraction to Sonnet).
- **Cost limit, added 29 Dec (agreed, Byron is reviewing it):** I chose a $1 limit per screening because a screening measures about 1.6 cents, so $1 never touches a normal chat and only catches runaway retry loops.
  - Evals fail a run over the limit and every scorecard shows its spend.
  - A live chat over it carries on, logs `cost_limit_reached` and flags the candidate for a recruiter, once. **Not** stopping the chat: a candidate must never hit a dead end because of our costs.
  - Spend comes from each call's input, output and cache tokens at list prices, which are settings.
- **Detail:** [Call Claude with JSON outputs, in two steps](decisions/claude-calls-json-outputs-two-step.md)

### Model timeouts and fallback · Agreed
- **I chose:** conservative timeouts (5 s to connect, 30 s per try, 60 s cap per turn, "Un segundo…" after 10 s), retries that depend on the kind of failure, then Sonnet, then pre-written or canned wording. Turns that can't be recovered are retried and, if still stuck, flagged for a recruiter.
- **Because:**
  - Gate 6 says no crash on an LLM timeout or bad output, and in live chat silence is the worst outcome.
  - The aim is "never feels broken", not the tightest average. 5 s was a guess and could cut off a healthy answer, since Haiku's thinking counts toward its output budget.
  - Different failures need different handling: a network blip is worth a retry, an overload goes straight to Sonnet, our own bug isn't retried at all.
  - Every step is timed in the trace, so timeouts are tuned from data, not guesses.
- **Retries in our own code (agreed 29 Dec, Byron reviewing):** I chose to switch the SDK's retry off because it got a fresh 30 seconds each time, so two slow Haiku tries used the whole minute and Sonnet never ran. Now half the time left is always kept for Sonnet, which gets one try.
- **More output tokens:** I chose 2,048 over 1,024 because 5.6% of our recorded extraction tries were cut off, and the limit itself costs nothing.
- **Any error ends in a reply (29 Dec, Byron to review):** I chose to send unexpected errors and a missing API key down the same ladder, and to time each whole try, because both used to leave the candidate with silence.
- **Tell the candidate when we give up (Byron's call, final):** after the last retry fails I send one short "a recruiter will message you" line, because they were told "give me a moment" and silence after that is worse. Only inside the free 24 hours, and never twice.
- **Not:** SDK defaults (a hung call can take minutes). Not one retry for everything (wastes the turn budget on failures a retry can't fix).
- **Accepted trade-off:** Sonnet's first fallback call has no prompt cache, so it's a fraction of a second slower and a fraction of a cent dearer. Rare and tiny, so we build nothing for it.
- **Would change if:** traces show slow-case latency near the timeout (raise it), or frequent fallbacks (warm Sonnet's cache on the first Haiku failure).
- **How it evolved:** started at 5 s and one retry; Byron pushed for conservative timeouts, per-step timings, retries by failure type and a way to rescue stalled candidates.
- **Detail:** [Model timeouts and fallback](decisions/model-timeouts-and-fallback.md)

### Answer Twilio's webhook at once, reply via REST · Agreed
- **I chose:** check the signature, store the message, return 200. A background task runs the turn and replies via the Twilio API.
- **Because:**
  - Twilio gives up after 15 seconds total and retries only on connect failures.
  - Two model calls plus a fallback can pass that, and then the reply is lost.
  - Messages are stored first, so a restart picks up anything unanswered.
  - It's what makes the holding message ("Un segundo…" at 10 s) possible, since the reply goes out separately.
- **Recovered messages keep their real time (29 Dec, Byron to review):** I chose the time Twilio got the message because the 24 hour window runs from then. Timed from when we found it, we'd send free text WhatsApp refuses. If the window has closed, a recruiter gets it instead.
- **Redeploys wait for running turns (29 Dec, Byron to review):** I chose up to 20 seconds because a turn cut off after sending but before saving would send its reply twice.
- **Not:** replying inside the webhook (TwiML). Slow turns hit the 15 s limit.
- **Not built yet:** retrying a failed send ([roadmap](roadmap.md)). Today it's recorded and shown as "Not sent". I'd retry at growing gaps (10 s up to 2 h), because one quick retry doesn't outlast an outage. I'd drop the old reply if they've written since, and never send after the window closes.
- **Note for questions:** the timeouts didn't create this problem. Even with 5 s timeouts a turn could pass Twilio's 15 s.
- **Would change if:** pilot volume, or restarts mid-turn becoming common. Then a separate queue and worker.
- **Detail:** [Answer Twilio's webhook at once, reply via REST](decisions/twilio-webhook-ack-then-reply.md)

### One FastAPI service · Agreed
- **I chose:** one FastAPI app for the webhook, upload page, booking and portal. An admin panel with SQLAdmin was part of the pick, and is **not built yet** ([roadmap](roadmap.md)).
- **Because:**
  - Async by default. The background turn (two Claude calls, up to 60 s, holding message, lock per candidate) is the riskiest part of the build, and in FastAPI it's a plain asyncio task.
  - Pydantic is built in, so the same models serve extraction, settings and routes.
  - One service is simpler to host, test and explain than two.
  - SQLAdmin could add an admin over our own tables for little work, if we need one before a Django move.
- **Not:** Django. I looked at it seriously because its admin and login would help with tuning settings. But it makes the async turn harder, and switching a day before hand-in meant reworking three decisions.
- **What I gave up:** Django's ready-made admin, with a Spanish UI and password reset. Settings, stores and recruiters are edited in YAML instead.
- **Would change if:** the client wants many admin users with fine-grained roles, a Spanish self-serve back office, or mandates another stack.
- **Long term, I'd likely go Django:** "For a one-day MVP I picked FastAPI because the risky part is the async chat turn. If this became a long-term product, I'd expect to move turns to a queue and worker anyway. At that point Django's admin, auth and Spanish UI would pay for themselves, so I'd seriously consider Django for the web and back office, with the agent logic in plain Python modules that either framework can call."
- **What keeps that switch cheap:** the agent logic has no framework imports, so a switch rewrites routes and admin, not the agent.
- **Detail:** [One FastAPI service](decisions/web-framework-fastapi.md)

### Recruiter portal in Jinja and HTMX · Agreed
- **I chose:** server-rendered Jinja pages, HTMX for filters and actions, one small CSS layer.
- **Because:**
  - Gate 7 is the first thing a reviewer clicks, and recruiters use phones.
  - Real mobile HTML and native camera upload (`capture="environment"`), with plain HTTP tests.
  - One codebase, so my time went into the agent, where the brief puts the weight.
  - It ports to Django almost as-is: Django templates are nearly Jinja, and HTMX is widely used with Django. Only the routes change.
- **Not:** Streamlit (weak on phones, and a dead end in a Django move), NiceGUI or Reflex (fewer examples, also dead ends), or React plus an API (two codebases in one day, though it's the upgrade path with a front-end team).
- **Django admin isn't the portal:** after a move it would be for ops staff. Recruiters keep this portal.
- **Would change if:** the client wants a long-lived product with its own front-end team.
- **Detail:** [Recruiter portal in Jinja and HTMX](decisions/portal-ui-htmx.md)

### Agent logic independent of the framework · Agreed
- **I chose:** the agent works on plain Pydantic objects and never imports FastAPI or the database models. A few storage functions load and save.
- **Because:**
  - If this becomes a product, I expect to move the web and back office to Django. With this rule the move rewrites routes, admin and storage, never the agent.
  - It costs nothing today, and the agent can be unit tested with no database or web app.
- **What to say:** "I chose the pieces that survive a move. The agent is framework-free, the portal is server-rendered templates that port almost as-is to Django, and settings live in YAML until Django admin takes them over. So moving later is a series of small steps, not a rewrite."
- **Not:** letting the agent read and write SQLModel objects directly. Fewer files today, but a Django move would rewrite the agent too.
- **Would change if:** never. Even if we stay on FastAPI, the testing benefit keeps it worth having.
- **Detail:** [Agent logic independent of the framework](decisions/agent-logic-independent-of-framework.md)

### SQLite on a volume, through SQLModel · Agreed
- **I chose:** one SQLite file on the always-on Railway server, WAL mode, SQLModel for the models. Managed Postgres in the EU for the pilot, Supabase by default.
- **Because:**
  - Zero setup, can't pause, trivial to seed and reset with synthetic data. Reviewers reach it over the internet like any website.
  - SQLModel keeps the move to Postgres a connection string change plus copying data, and only `store/` touches the database.
  - Postgres is also what a later Django move wants.
- **Not:** Supabase Free now (pauses if the app stops, no backups, more setup). Not Neon Free at all: our 60 s scheduler would use up its compute in about 16.7 days.
- **Name search (agreed 29 Dec, Byron reviewing):** I chose a stored copy of the name with no accents or capitals because recruiters type "alvaro" for "Álvaro", and neither SQLite nor plain Postgres matches the two.
- **Rules that keep the move cheap:** Alembic migrations from day one, no SQLite-only habits. CI runs on SQLite only today, a Postgres run is on the [roadmap](roadmap.md). Enforced through [coding rules](coding-rules.md).
- **What to say:** "SQLite on the server's disk for the hand-in, because it's zero setup and can't pause. SQLModel and migrations keep it portable, and the pilot moves to Postgres in Frankfurt, likely Supabase on a paid plan, which is also what a later Django move wants."
- **Would change if:** the pilot, needing more than one server, or a client cloud (then their managed Postgres instead of Supabase).
- **Detail:** [SQLite on a volume, through SQLModel](decisions/database-sqlite-sqlmodel.md)

### Host on one always-on Railway service · Agreed
- **I chose:** one always-on Railway Hobby service in Amsterdam with a volume, deployed on git push. Fly.io in Frankfurt as the fallback. Live since 29 Dec, on the free trial for now.
- **Not Vercel,** because it's serverless and our design needs a server that keeps running:
  - no disk, so the SQLite file disappears
  - no scheduler between requests, so no nudges or retries
  - the turn can freeze after we answer Twilio, so no reply
- **Railway over Fly,** because it deploys on git push, much like Vercel, which I like.
- **What to say:** "I didn't go for Vercel because it's serverless: no disk for the database, no scheduler for nudges, and the reply could freeze after we answer Twilio. I picked Railway over Fly because it deploys on git push, much like Vercel, which I like."
- **Service settings by hand in the dashboard (29 Dec, Byron to review):** I chose this over a `railway.json` because Railway ignores that file for new services, and its replacement needs an npm toolchain in a Python repo. The cost is that those few settings aren't in git, so the setup checklist lists them.
- **The container runs as root (29 Dec, Byron to review):** I chose to keep it because Railway mounts the volume as root, so another user can't write the database. For the pilot it should start as root, then drop to an app user.
- **Would change if:** Railway outages during review, or the client names a cloud.
- **Detail:** [Host on one always-on Railway service](decisions/hosting-railway-always-on.md)

### One sender interface, simulated templates, test clock · Agreed
- **I chose:** all outbound messages go through one interface. In production, in-window messages go through Twilio on WhatsApp. Templates after the window are simulated and labelled, and a clock fast-forwards the 24 h window.
- **For the demo (29 Dec):** WhatsApp is switched off and a web chat stands in ([why](decisions/web-chat-for-the-demo.md)).
- **Because:**
  - After the window only templates Meta has approved can go, and ours haven't been submitted. Twilio's shared sandbox can't send our own at all.
  - The sending code for real templates isn't built either, so turning `simulated_templates` off stops the app at start-up instead of failing quietly.
  - The test clock lets "25 hours later" run in seconds in evals and the demo. In the demo it's an admin panel in the portal: **Next event** jumps to whatever is due next and fires it, plus presets and a custom amount.
  - I left the test clock on in config because the hand-in is the demo. Production sets `test_clock_enabled` to false (29 Dec, agreed, Byron is reviewing it).
- **What to say:** "Inside 24 hours WhatsApp lets us message freely, so that nudge is a normal message. After 24 hours only Meta-approved templates are allowed, and ours aren't approved yet, so the app shows exactly what it would have sent. The timing logic is real; only the delivery is mocked."
- **Not:** showing only in-window behaviour. It hides nudges and reminders, which are gate item 4.
- **Would change if:** Meta approves our templates. Then build the real template sender behind the same interface ([roadmap](roadmap.md)).
- **Detail:** [One sender interface, simulated templates, test clock](decisions/sender-interface-and-simulated-templates.md)

### Buttons and lists with a text fallback · Agreed
- **I chose:** quick replies (up to 3 buttons), with a setting that switches to plain text options ("Sí / No"). The first design also had list pickers (up to 10 rows), **not built yet**.
- **As built (29 Dec, Byron reviewing):** call times are numbered text, because Twilio doesn't document what a list tap sends back and we couldn't test one.
- **Because:**
  - Tapping is easier than typing, and the store and yes or no questions suit it.
  - If Twilio refuses a message with buttons, the same question goes out as text, so a refusal costs nothing. Typed answers always work too.
- **Buttons leave nothing in Twilio's content store (29 Dec, Byron to review):** I chose to delete each content item a minute after its send because its text can hold a candidate's name, and Twilio keeps it until someone deletes it.
- **Not:** buttons only. One refusal would stop the chat.
- **Would change if:** buttons cause trouble in real chats. Then the setting goes off.
- **Detail:** [Buttons and lists with a text fallback](decisions/interactive-messages-with-text-fallback.md)

### In-app scheduler over a due-items table · Agreed
- **I chose:** APScheduler in the app ticks every minute over a table of rows with due times. A worker with a queue for the pilot.
- **Because:**
  - Nothing extra to host, and state lives in the database, so a restart loses nothing.
  - One minute is fine because the shortest rule is about an hour of silence. Replies don't wait for the tick.
  - Not much to port when we need to scale. Job logic, the due-items table, the clock and the tests all carry over; only the ~50-line tick is replaced. The rest of the move is infrastructure a worker needs whenever it's built.
  - Starting with a worker would force Postgres, a queue and a second service on hand-in day (a Railway volume can't be shared by two services), about 1 to 1.5 extra days for one server that doesn't need it.
  - **Blocked later by two moves:** the worker can't reach the web app's volume, so Postgres and the photo bucket must come first. Order: Postgres, then the bucket, then the worker.
- **Not:** external cron, which is no more restart-safe than the table. Not a worker with a queue yet: it's for more than one server, which the demo doesn't have.
- **What to say:** "A for now, a worker with a queue later for scaling. For this demo the in-app tick is enough: it's restart-safe because the due items are in the database. Jobs are plain, idempotent functions, so moving them onto a queue is a day or two. Starting with a worker would have meant Postgres, a queue and a second service on day one, for a single server that doesn't need them. I wrote the jobs queue-ready instead, so the later move is setting up infrastructure, not rewriting logic."
- **Would change if:** more than one app instance, which would double-send.
- **Detail:** [In-app scheduler over a due-items table](decisions/scheduler-in-app-due-items.md)

### Store uploads on our own volume · Agreed
- **I chose:** licence and permit photos as files on the volume, served only to logged-in recruiters. They're to be deleted after `retention_months`, which isn't built yet.
- **Because:**
  - These are the most sensitive data we hold.
  - Type and size checked on the server (max 10 MB), EXIF stripped, random file names.
  - The link lasts 7 days, which covers the 24 h and 72 h reminders.
- **Not:** Supabase Storage now. On the free plan the project can pause, with no backups, and we're not using Supabase for the hand-in database.
- **Every photo is redrawn (built 29 Dec, Byron reviewing):** I chose to open each photo and save a fresh JPEG, because that drops the location data and anything hidden in the file, and proves it's a real picture. The cost is no HEIC or PDF yet.
- **One photo at a time, with a size limit (29 Dec, Byron reviewing):** I chose this because a 190 KB file could unpack to 674 MB and take the whole server down. Now the worst one takes 215 MB, and a normal phone photo about 95 MB.
- **Would change if:** the pilot. Then a private EU bucket with signed links: Supabase Storage if Supabase is the pilot database (one vendor), otherwise S3 or R2.
- **Blocks the pilot worker:** a Railway volume attaches to one service only, so a worker (a second service) can't reach the photos, and the planned deletion job couldn't delete them. So the photos move to the bucket before any worker is added. All file access goes through one storage module, so the move is one module swap.
- **Detail:** [Store document uploads on our own volume](decisions/document-upload-storage.md)

### Portal login with password and session cookie · Agreed
- **I chose:** recruiters seeded with argon2 hashes, a Secure HttpOnly session cookie for 7 days, CSRF tokens on every form.
- **Because:**
  - Secure enough for synthetic data, with no email provider.
  - Reviewers can log in with a demo account.
  - Three standard guards, each against a different attack: argon2 (a leaked hash is very slow to crack), the cookie flags (the session can't be sniffed, stolen by injected code, or sent by another site), CSRF tokens (another site can't submit our forms).
  - One session with two roles. Only an admin sees the test clock panel.
- **What to say:** "For the demo, a standard password login: argon2 hashes, a locked-down session cookie, and CSRF tokens on every portal form. For a real client I'd switch to their Microsoft or Google sign-in."
- **Not:** magic links. Need an email provider and are awkward for reviewers.
- **One CSRF layer (agreed 28 Dec):** I chose one middleware for every form because a check per page gets forgotten on the next page. Twilio's webhook is left out, since its signature is checked instead.
- **Sessions can be revoked (built 28 Dec, my call):** I chose a small `portal_session` table because a copied cookie working for 7 days isn't acceptable, even on a demo, and a cookie alone can't be taken back. Now the cookie holds only a random id, the table keeps its sha256, and every click checks the row. Logout, "Log out everywhere" and the 7 days from login really end a session. Timed on real time, so the demo's test clock can't log everyone out.
- **Where the secrets live (29 Dec, agreed, Byron is reviewing it):** I chose to keep the demo account's argon2 hash in config because recruiters are seeded from there and the password is long and random, so the hash is no use to anyone. The signing key is always an environment variable. I dropped the local-dev switch because a switch that loosens security can end up on in a deploy.
- **Two password checks at a time (29 Dec, Byron to review):** I chose a limit because each argon2 check takes 64 MB, so a flood of logins could run the server out of memory. The rest wait their turn.
- **What to say about revoking:** "The cookie only carries a session id. The server keeps a hashed copy, so logging out, or logging out everywhere, kills even a stolen cookie, and a database leak gives no live sessions."
- **Would change if:** a real client with an identity provider. Then SSO.
- **Detail:** [Portal login with password and session cookie](decisions/portal-login-password-session.md)

### Settings as YAML, validated with Pydantic · Agreed
- **I chose:** defaults and reasons in `config/*.yaml`, loaded into Pydantic models at start-up, changed only by a push. No database overrides, no live tuning.
- **Because:**
  - The repo is always the truth: what git says is what the app runs, so there's no drift.
  - Live tuning wasn't worth the drift. A change is a YAML edit and a push, a few minutes on Railway, and git history is the change log.
  - Each entry holds the value, the reason and a link to its decision, readable in git. Typos are caught at start-up.
  - Lists and tables like `stores` and `max_distance_km_by_vehicle` fit YAML naturally.
  - It fits the planned Django move. Live tuning waits for Django admin, which has the change history, permissions and Spanish UI to do it well. The YAML is imported into the database once and then deleted, so the Django admin becomes the single source of truth: still one layer, still no drift. Nothing built now is thrown away. The trade then is that git review gives way to Django's change history.
- **Not:** database overrides, which let the live value differ from the repo. Not a Python defaults file, where reasons sit in comments. Not env vars for settings, which would be a hidden second layer.
- **Two exceptions (29 Dec, default taken, Byron to review):** I chose to let `PUBLIC_BASE_URL` and `PORT` win over the settings because they belong to one deployment, so they differ between a laptop, a tunnel and Railway.
- **What to say:** "Settings live in YAML in the repo and change only by a push. I chose that over live tuning so the repo is always the truth: no drift, and git history is the change log. Every turn's trace records the prompt version. Recording the commit too is a small next step. Live tuning comes with the planned Django admin, which has the history and permissions to do it properly, and the YAML becomes its starting defaults."
- **Would change if:** a client needs non-developers to tune settings themselves. That's the Django move.
- **Detail:** [Settings as YAML, validated with Pydantic](decisions/settings-yaml-pydantic.md)

### Evals in pytest from YAML scenarios · Agreed
- **I chose:** one pytest runner now. Each YAML scenario drives the real agent with exact checks on fields and status. A simulated candidate is **not built yet**, and Langfuse is planned for the pilot, beside it.
- **Because:**
  - Gate 9 is the most convincing thing to show a reviewer. One command, repeatable checks.
  - The Batch API suits only single-turn tests, so multi-turn runs use the async client.
  - Recorded model calls replay, so CI runs without an API key.
  - It works well with adding Langfuse later. Langfuse traces and scores real conversations and compares eval runs, but it doesn't drive a multi-turn flow or check fields and statuses. So the scenarios stay, and Langfuse adds the reporting on top. Nothing is thrown away.
- **What a pass means (agreed 29 Dec, Byron reviewing):** I chose to never edit a recorded model answer by hand, to label hand-written ones on the scorecard, and to name every check that didn't run, because a green eval nobody can trust is worse than a red one.
- **Hard to fool (29 Dec, Byron to review):** I chose to read what a reply asks from its words, and to fail a model run with more than one pre-written reply, because runs with nonsense replies, or with no model replies at all, were passing.
- **Not:** promptfoo or similar, built for single prompts, not stateful multi-turn flows. Not Langfuse for the hand-in: a second hosted service (about $143 a month at pilot volume), heavy to self-host, and message text would leave our database unless turned off.
- **What to say:** "I wrote the evals as pytest scenarios because our flow is multi-turn and stateful, and I want exact checks on fields, statuses and nudge timing. That's the part no off-the-shelf tool gives you. For the pilot I'd add Langfuse beside it, to trace and score real conversations and compare eval runs across prompt versions, with message text kept out."
- **Would change if:** a client-supplied eval tool or labelled real conversations.
- **Detail:** [Evals in pytest from YAML scenarios](decisions/evals-pytest-yaml-scenarios.md)

### Turn traces and event log · Agreed
- **I chose:** record why the agent did what it did every turn (`turn_trace`), and everything else (`event`), in the database from day one. A trace holds the step before and after, which checks fired, the allowed facts, each Claude try with its cost and time, and the prompt version. Not the raw extraction or a copy of the reply, so it explains a turn but can't replay it exactly.
- **Because:**
  - A conversation we didn't trace can never be analysed later.
  - It's about half a day of work, and debugging and evals need it anyway.
  - Reports and suggestions only mean something at volume, so they wait.
- **How it evolved:** while agreeing which reply checks only log, Byron asked if we log everything to see results and data used. The logging decision covered privacy, not analysis, so this added the trace layer.
- **Would change if:** the client's DPO refuses service-improvement use. Then traces are for debugging only.
- **Detail:** [Turn traces and event log](decisions/turn-traces-and-event-log.md)

### Redacted logs, signed webhooks, secrets in env · Agreed
- **I chose:** plain text logs with no message bodies, names or phone numbers, Twilio signature check on every webhook, secrets in env, candidate text wrapped as untrusted data.
- **Because:**
  - GDPR, the AEPD's record on fines and our WhatsApp boundary rule.
  - Reviewers will ask, and these controls are cheap.
  - A failed signature check returns 403 and stores nothing.
- **Tightened after a security review (29 Dec, Byron to review):** I turned the access log off because a portal search puts a candidate's name in the URL. I capped request bodies at 64 KB because the signature can only be checked once the body is read, so a huge one could fill the memory. I removed the planned switch for message text in logs because nothing used it, and the transcript is in the portal anyway.
- **STOP read by code (29 Dec, Byron to review):** I chose a list of clear forms ("STOP", "dame de baja", "unsubscribe") that code reads without Claude because someone who asks us to stop has to be heard even when the model is down. It's saved with the message, gets one goodbye, and nothing goes out after it. A longer opt-out needs Claude, so any message missed while it was down is read once it's back, because writing again shouldn't cancel a "stop". After three more tries a recruiter reads it instead, because one bad message shouldn't cost a call every turn, and we stay quiet until they write again.
- **Not:** a hosted tool in the MVP. Another processor of personal data, so it waits for the pilot (Sentry plus Langfuse, next block).
- **Would change if:** a client data agreement allowing an observability service.
- **Detail:** [Redacted logs, signed webhooks, secrets in env](decisions/logging-security-privacy.md)

### Observability for the pilot: Sentry plus Langfuse · Agreed, not built yet
- **I chose:** two hosted tools for the pilot, split by job. Sentry for errors, our own step timings and Slack alerts. Langfuse for the Claude calls, scores on real conversations, prompt versions and comparing eval runs. Neither in the MVP.
- **Because:**
  - The biggest pilot risk is a silent failure: a background turn crashes and the candidate gets no reply. Sentry is best at catching that and telling us within minutes, for about $29 a month in its EU region.
  - Langfuse covers what Sentry doesn't: how real conversations score over time, and which prompt version did better. It sits beside the pytest evals, not instead of them.
  - They don't overlap if the spans are split: model calls go to Langfuse only, so nothing is stored twice.
  - Both build on what exists: our trace tables, and the Anthropic SDK's own spans, which carry no message text.
- **Not:** Logfire or PostHog. Logfire overlaps Sentry, and its Anthropic tracing can't drop message text. PostHog's funnels duplicate our own event table, and it costs the most. Not three tools, since Sentry, Logfire and PostHog do the same job.
- **What to say:** "For the pilot I'd add Sentry for crashes and alerts, and Langfuse for prompts and evals. Each does what it's best at, and I'd split the spans so nothing's stored twice. Message text stays off in both, in EU regions, under a data agreement with the client. Not in the MVP, because any hosted tool is another processor of candidate data."
- **Would change if:** the client already uses one of these tools, or won't sign a second data agreement. Then Sentry alone.
- **Detail:** [observability tools](investigations/observability-tools.md), [evals in pytest](decisions/evals-pytest-yaml-scenarios.md)

### ATS integration, design only · Proposed
- **I'd choose:** Fountain, behind one small `AtsClient` interface, fed by a new outbox table that our existing scheduler would work through. Not built: the brief asks for the design.
- **Because:**
  - It's the only one of the seven I compared that's built for this hire: riders, high volume, a funnel per location.
  - Its public API covers every write we need, and it sends signed webhooks for stage changes.
  - The outbox row is saved with the status change, so a crash never loses a push. A nightly reconcile catches missed webhooks.
  - Our tool owns the status until handoff and Fountain after, so the two never disagree about who decides.
- **The catch:** it needs an email, which the chat never asks for, so the upload page would have to ask and the push would wait. There's no self-serve account and no confirmed sandbox.
- **Not:** Workable, the easiest to connect to but not built for riders at volume. It's the pick if we need a working connection this week. Not SmartRecruiters, the runner-up on fit.
- **What to say:** "I'd push verified candidates to Fountain through an outbox, so nothing is lost if either side is down. Photos and ID numbers never leave our system. The adapter is one file, so if you already have an ATS, we use yours."
- **Would change if:** the client already has an ATS (use it), or needs EU hosting that Fountain can't confirm (SmartRecruiters).
- **Detail:** [ATS integration](decisions/ats-integration.md)

### Python 3.14 with uv, ruff and pytest · Agreed
- **I chose:** Python 3.14, uv, ruff, pytest and a `src/` layout.
- **Because:**
  - 3.14 is the newest Python with over a year of library support. 3.15 is only about 2.5 months old, and libraries with compiled parts (pydantic, uvloop, argon2) can lag a new Python by a few months.
  - I tested before switching: the whole suite passed on 3.14 with no code changes.
  - uv is like pnpm plus nvm in one: it installs Python itself, makes the environment and keeps a lockfile, so setup is one command.
  - ruff is linter and formatter in one, and its rules do real work here: they ban `datetime.now()` outside the clock module and flag security and timezone mistakes.
  - pyright checks the types in CI, in standard mode. It's stricter out of the box than mypy (it checks functions even without type hints), needs less setup (no extra type packages per library), and it's the engine VS Code runs, so the editor and CI agree. Its first run found 13 loose types, all fixed.
  - Reviewers judge a repo in its first minute.
- **Not:** Poetry, well known but slower. pip with requirements.txt, no lockfile by default. Python 3.15, too new. Python 3.13, no gain over 3.14. mypy, more setup and it skips unhinted code by default.
- **What to say:** "I'm on Python 3.14: the newest version with a year of library support. 3.15 is only a couple of months old, and libraries with compiled code can lag. I ran the suite on 3.14 before switching. uv gives one-command setup with a lockfile, and ruff enforces rules that matter here, like no system clock outside the clock module. Pyright checks the types in CI: stricter out of the box than mypy, less setup, and the same engine as my editor."
- **Would change if:** the client's own Python standard.
- **Detail:** [Python 3.14 with uv, ruff and pytest](decisions/python-tooling-uv-ruff.md)
