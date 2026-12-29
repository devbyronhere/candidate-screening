# Open questions and to-dos

**TL;DR:** what's still undecided, and the work queued behind it. The hand-in steps are first, in [Now](#now-29-dec). After that: the [Twilio webhook build](#twilio-webhook-build-29-dec) gaps, when unfinished uploads turn into not now, distance defaults per vehicle or country, and the gate's scenario count.

## Now (29 Dec)
**To-dos for Byron, in order:**
- [ ] **Go through the decisions review page:** the 14 calls from the code review, each built as recommended. Mark agree, change or discuss.
- [ ] **Review the ATS choices** in [ATS integration](decisions/ats-integration.md), still marked proposed: Fountain, the outbox, asking for an email on the upload page.
- [x] **Pick the WhatsApp number** (29 Dec): our own registered sender, +1 606 755 8767, set as `twilio_whatsapp_from` in [config/twilio.yaml](../config/twilio.yaml).
- [ ] **Set the env vars and deploy** ([checklist](setup-twilio-and-deploy.md), about 30 minutes on Railway).
- [ ] **Test on WhatsApp:** the smoke test in the checklist, then one practice run of each chat in the [demo script](demo-script.md).
- [ ] **Record the video** from the [demo script](demo-script.md) and add its link to the [requirements map](requirements.md#deliverables).
- [ ] **Get the hand-in branch onto `main`,** or Orbio opens the repo on the old version. Then give Orbio access.
- [ ] **Submit:** repo link, video link, and the demo login in the hand-in notes.

**Gate item 9 is met (29 Dec):** 121 of 125 live runs passed across 25 scenario files, and six [sample conversations](../samples/README.md) are exported. See the [scorecard](eval-scorecard.md). **To record again:** `happy-path-spain-moped` in English. Its old recording had a Spanish sentence in an English reply, and its new one asked two questions in one message, so neither was kept. The other 132 recorded runs replay, 12 of them from three scenarios added since.

**Two calls to make** (two questions in one message, an answer that changes after the outcome, and how the silence nudge opens were decided on 29 Dec):

| Call | What the code does now | The other option |
|---|---|---|
| A start date nobody can read, asked twice | Ends as a draft for a recruiter, not qualified, because the start date is a must-have ([outcomes](decisions/outcomes-and-statuses.md)) | Qualified with a flag. Kinder to someone who's vague, but "qualified" stops meaning every must-have passed |
| Blocking a reply that doesn't ask its step's question | The `step_words` check only records it (shadow), and the reply still goes out ([reply checks](decisions/reply-checks-and-allowed-facts.md)) | Enforce it. Safer, but its word list is too narrow today: on the 121 recorded runs it would have flagged 52 replies in 1,547 turns, and the evals' wider list found nothing wrong with any of them. Widen the list first |

## Open questions
| Question | Options or draft | Blocks |
|---|---|---|
| Can a candidate upload optional documents after the required ones? `upload_link_single_use` closes the link once every required slot is in, but the [upload page](decisions/documents-via-upload-page.md) also has optional slots | Draft: the link closes once every slot, required and optional, is in or the candidate taps "done"; the recruiter can send a fresh link | Upload token rules |
| Which number runs the WhatsApp demo? | **Settled (29 Dec):** our own registered WhatsApp sender, +1 606 755 8767, not a sandbox. The trial account's sandbox only allowed testers from its signup country, one at a time | Nothing now |
| Do our own buttons and lists send from the sandbox? | Day-one test, record the result here ([buttons and lists](decisions/interactive-messages-with-text-fallback.md)) | Whether `interactive_messages_enabled` stays on |
| When does "qualified, uploads not done" become "not now"? [Outcomes](decisions/outcomes-and-statuses.md) lists unfinished uploads under both | Draft: stays qualified while upload reminders run (`upload_reminder_hours` 24 and 72), becomes not now after the last reminder with no upload | Status rules in the state machine, scheduler due items |
| Distance defaults: per vehicle or per country? [Store matching](decisions/store-matching-by-distance.md) sets them per vehicle (car 12 km), the [comparable chains](investigations/comparable-chains-rider-ops.md) note talks per country (moto 10 km Spain, 12 km Mexico) | Draft: keep per vehicle, add an optional per-country override | Shape of `max_distance_km_by_vehicle` in config |
| How many eval scenarios does gate item 9 need? The gate says about 15, the [evals decision](decisions/evals-with-claude-as-baseline.md) says 17, [evals/scenarios.md](../evals/scenarios.md) has 19 rows | Met on any of those counts: 25 files run, and 21 pass in every wording. Draft: change the gate to "the scenario set in evals/scenarios/ passes" | Gate item 9 wording in CLAUDE.md and the [core-first gate](decisions/core-first-gate.md) |
| About 18 flow rules the eval scenarios found unclear (store list before vehicle, re-ask count, which reason wins, keep-me timing for people who never upload, and more) | Each is listed with the assumption used in the open points table of [evals/scenarios/README.md](../evals/scenarios/README.md) | The scenarios that depend on them |
| The rules the build had to assume (28 Dec) | Listed with where they live in the code in [build assumptions](#build-assumptions-28-dec) below. Each is a setting or one small function, so a change is cheap | Nothing yet: the build runs on the drafts |

## Twilio webhook build (29 Dec)
**TL;DR:** choices the webhook, sender and catch-up build made where no decision said, each the conservative option, plus what's left out. Byron agrees or changes each.

| Question or gap | What the code does now | Where it lives |
|---|---|---|
| Which number replies come from | **Settled (29 Dec):** our own registered WhatsApp sender, +1 606 755 8767 (`twilio_whatsapp_from`). It has to be the number candidates write to, or replies fail. The webhook logs a warning when a message arrives for another number | `config/twilio.yaml`, `web/webhook.py` |
| Failed sends aren't retried | Stored as failed with Twilio's error code and logged. `twilio_send_retry_schedule` isn't built | `twilio_api.py` |
| A restart mid-turn | Built (29 Dec). At start-up, each candidate's latest message from the last 24 h with no trace gets a retry row due now, so the first tick answers it, opening with "perdona la espera". Only the latest: an older one the candidate wrote past is never answered after a newer one | `stall_retry.py` (`queue_interrupted`), `scheduler.py` (`start_scheduler`) |
| Stalled-turn retries: when the delays count from, and what the candidate hears | Built (29 Dec). Draft: `stalled_turn_retry_minutes` (1, 5, 15) are minutes after the stall, not between tries, so the last try is 15 min in. A failed try sends nothing. **Settled (Byron, 29 Dec, final):** giving up sends one "a recruiter will message you" line, inside the 24 hour window only ([timeouts and fallback](decisions/model-timeouts-and-fallback.md)). Still for Byron to agree: counting the delays from the stall | `config/stalls.yaml`, `stall_retry.py` |
| Stalled-turn retries need the model on the tick | The scheduler always gets the Claude gateway, with or without Twilio. The test clock panel's tick has none, so a jump leaves a retry for the next real tick (within a minute) | `scheduler.py`, `web/app.py` |
| Starting with no Twilio account (added 29 Dec) | Default taken: with neither Twilio variable WhatsApp is off and a warning is logged. The portal, the scheduler and the demo web chat run. With just one it refuses to start | `web/app.py` |
| Several quick messages (changed 29 Dec) | Answered as separate turns, in order. **Default taken:** one sent before a question went out can't answer that question if it's a gate, consent or a yes or no. It's still read for anything else it says. A question we only repeated keeps its first time, so a "sí" already on its way counts. A message found late counts from when it was sent | `conversation.py` (`_same_question`), `agent/machine.py` (`step_answered`) |
| A turn that crashes (added 29 Dec) | Default taken: it goes on the same retry schedule as a stalled one, instead of waiting for a restart | `conversation.py`, `stall_retry.py` (`after_crash`) |
| Someone names the other country once we hold a document of theirs, or a recruiter has decided on them. **Default taken, Byron to confirm** | Nothing changes, a recruiter gets a flag with what they wrote, and they hear a recruiter will look at it ([outcomes](decisions/outcomes-and-statuses.md)) | `agent/machine.py` (`_names_the_other_country`) |
| A verified person changes an answer and no recruiter has decided on them. **Default taken, Byron to confirm** | A flag only, not To review ([outcomes](decisions/outcomes-and-statuses.md)) | `store/sign_offs.py` |
| An answer changed after the outcome (added 29 Dec) | **Settled (Byron, 29 Dec):** the latest answer wins and the outcome is worked out again, unless a document or a recruiter decision contradicts it ([outcomes](decisions/outcomes-and-statuses.md)). **To fill in:** when uploads and sign-off land, `held_gates` should look at the real documents and decisions. Today "verified" counts as holding all of them | `agent/machine.py` (`_rework_outcome`), `store/outcome_changes.py` |
| Which media gets deleted | All of it, photos and voice notes, unread, since code can't tell an ID photo apart | setting `delete_inbound_media`, `inbound.py` |
| What a photo or voice note gets back (added 29 Dec) | Default taken: a pre-written line by file type, then the question again, and it's never a failed try ([WhatsApp boundary](decisions/whatsapp-boundary.md)). Only the type is read | `inbound.py`, `agent/turn.py` |
| With no public address there's no upload link (29 Dec) | Set `PUBLIC_BASE_URL` to turn it on. Without it, the qualified message says a recruiter will send a secure link, and recruiters have no tool for that | `agent/turn.py`, `config/messages/fallbacks.yaml` |
| How long a location pin is kept (added 29 Dec) | Default taken: the coordinates are cleared as soon as its turn is saved. Only the postcode stays | `store/candidates.py` (`forget_pins`) |
| A typed ID number stays in Twilio's own message log (added 29 Dec) | Default taken: we clean our copy only. Twilio can blank a message's text through its API, which would close the gap | `store/candidates.py` (`record_inbound`) |
| A tap recovered by the catch-up job | Twilio's list API has no `ButtonPayload`, so a missed tap is read as its label text | `inbound.py` (`catch_up`) |
| The first catch-up on a fresh database | Only sets the checkpoint, so it never replays an account's older messages. A message sent before the very first start is not recovered | `inbound.py` (`catch_up`) |
| Two copies of the app on one Twilio account | Each catch-up would answer messages the other got. The checklist says run one copy; `inbound_reconcile_enabled` turns it off | `config/twilio.yaml` |
| `PORT` is read from the environment | An exception to "env vars hold secrets only": Railway assigns the port. `server_port` is the default | `run.py` |
| The URL the signature is checked against | Rebuilt from the proxy's forwarded headers. `PUBLIC_BASE_URL` wins when set, so it must be exactly the address Twilio calls | `web/webhook.py`, `config/twilio.yaml` |
| Quick-reply content items (changed 29 Dec) | Default taken: made for each send and deleted 60 s later, since the text can hold a name. To check on the first live send: the buttons still arrive. Language is `default_language` | `twilio_api.py`, setting `quick_reply_keep_seconds` |
| A message recovered after its 24 hour window (added 29 Dec) | Default taken: no reply, since WhatsApp refuses free text by then. The candidate is flagged for a recruiter | `inbound.py` (`start`) |
| The container runs as root (added 29 Dec) | Default taken: kept, because Railway's volume is only writable by root ([hosting](decisions/hosting-railway-always-on.md)). The pilot should start as root, then drop to an app user | `Dockerfile` |
| Switching traces off (added 29 Dec) | Default taken: `trace_enabled` is removed. Nothing read it, and an untraced message would be answered again at every restart | `config/defaults.yaml` |
| `DATABASE_URL` | **Settled 29 Dec:** no longer read. Migrations and the app both use the `database_url` setting, so they can't split. A scratch database goes on the command line: `uv run alembic -x url=sqlite:///scratch.db upgrade head` | `migrations/env.py`, `db.py` |
| The Docker image | Not built locally (no Docker running); the first Railway build is its first test | `Dockerfile` |

## Upload page and booking build (29 Dec)
**TL;DR:** defaults taken where no decision said. Byron agrees or changes each. The reasons are in [journey and booking](decisions/journey-order-booking-and-reprompts.md) and [upload storage](decisions/document-upload-storage.md).

| Question or gap | What the code does now | Where it lives |
|---|---|---|
| Which files does the page take? The decision says JPEG, PNG, HEIC and PDF | JPEG and PNG only | `config/uploads.yaml`, `photos.py` |
| Who gets the link? | Qualified people only. Someone who sends a photo earlier hears that a link comes later | `agent/machine.py` |
| Someone says "yes" to right to work and nothing else | No permit photo is asked for. A recruiter checks on the call | `agent/documents.py` |
| Someone names only a nationality from the other country, like "soy mexicano" in Spain (added 29 Dec). **Default taken, Byron to confirm** | It isn't citizenship there. A permit they've told us about stays, otherwise we ask again: citizen there too, or a permit? Any yes to that which doesn't name a citizenship that counts there means the permit photo is asked for, and someone we still can't read goes to a recruiter. The wording is ours, not Byron's yet | `agent/nationality.py`, `config/defaults.yaml` (`nationality_words`), `fallbacks.yaml` (`right_to_work.other_nationality`) |
| Known misses on nationality (added 29 Dec). All need the model to read "citizen" or a plain yes too, and none has been seen live | The permit photo can still be skipped when: they only mention a relative's citizenship and never their own ("estoy casado con una ciudadana española" as a first answer); they say "soy español por parte de mi mujer"; their nationality isn't on our list; or the model reads nothing at all from "soy mexicano" and then takes a later "sí, tengo" as citizen. The other way round, "soy mexicano y español de nacimiento" gets one question too many | `agent/nationality.py`, `agent/machine.py` |
| How many calls fit in one time? | One per country. With 13 recruiters that may be too few | `config/booking.yaml` |
| Can they change or cancel a call? **Default taken, Byron to confirm** | Not in the chat. We say a recruiter will message them to find another time, and flag it. The call stays booked, marked as needing a change. The portal can't edit one either | `agent/call_reply.py`, `agent/machine.py` |
| None of the times offered work for them. **Default taken, Byron to confirm** | We say a recruiter will message them, and flag it. No second list, but they can still pick one from the first | `agent/booking.py`, `agent/call_reply.py` |
| After "none of those", can an answer to the weekly hours question book a call? **Default taken, Byron to confirm** | Only if they name a row, a day, a date or a time. "Me da igual" and "3 días a la semana" never book, and "al final cualquiera" gets the list again. The cost is one extra message for someone who really meant the call | `agent/call_reply.py` |
| Someone's "not sure" about their right to work | No permit photo is asked for, so they can book. A recruiter gets a flag | `agent/rules.py` |
| Settings come only from config, but the public address differs per deployment | The `PUBLIC_BASE_URL` environment variable wins over the setting. The only exception | [settings as YAML](decisions/settings-yaml-pydantic.md) |
| Carrying on after the last photo keeps failing | Three tries, a minute apart, then a recruiter gets a flag | `scheduler.py`, `config/uploads.yaml` |
| Someone says STOP after booking | The call stays booked. No reminder goes | `scheduler.py` |
| Which contract size does the hours line name? | None: the rule isn't written down | `agent/summary.py` |
| Which field brings a tapped list row? Twilio doesn't document it | No tappable list. Call times are numbered text, and the candidate types one. Test a tap once the Twilio account works | `agent/booking.py`, [buttons and lists](decisions/interactive-messages-with-text-fallback.md) |

## Demo web chat (29 Dec)
**TL;DR:** a page at `/chat`, behind the portal login, that stands in for WhatsApp. From the stored message on, it's the same code. Defaults taken, Byron agrees or changes each.

| Question or gap | What the code does now | Where it lives |
|---|---|---|
| How is a web candidate told apart? | `candidate.channel` is `whatsapp` or `web`. One function picks the sender from it, and refuses an address that belongs to the other channel | `sending.py` (`Senders.pick`) |
| What stands in for the phone number? | `web:` and 26 random letters, hashed like a phone number. It's also the chat's address, see the next row | `store/candidates.py` (`start_web_chat`) |
| Who can open a chat? **Known limit** | Any portal login can read and write in any web chat, and sees its upload link. Fine for one shared demo login and made-up data. Real use would tie a chat to whoever started it | `web/chat.py` (`_find`) |
| How many chats can be started? **Known limit** | 50 in 24 hours, on the app's clock, so a test clock jump of a day frees them. It counts chats, not messages: one chat can run as long as someone keeps writing | `config/web_chat.yaml` |
| Asking only to switch language. **Known rough edge** | "Can we do this in English please?" switches to English, but the reply opens with "Sorry, I didn't understand your last answer", since the question we asked wasn't answered. Left as it is for the hand-in | `agent/turn.py` |
| What does picking a country do? | It settles the country, so a postcode found in both never asks "which country?". They can still change it in the chat. Both start in Spanish, Mexico with the es-MX wording | `store/candidates.py` (`start_web_chat`) |
| Which buttons can be tapped? | Only the newest message's, until the candidate writes. A nudge that asks a question again brings its buttons, on the web chat only. After a call reminder or a rejection there are none, but a typed answer still counts. Buttons are now stored with each message, for WhatsApp too | `message.buttons`, `web/chat.py`, `scheduler.py` |
| The upload link is hidden in the saved transcript | Still is. Only the chat page puts it back, always the newest link | `_chat_thread.html` |
| Nudges after the 24 hour window | Simulated templates, as on WhatsApp, and labelled as simulated in the chat | `sending.py`, `_chat_thread.html` |
| Where does the upload page send people back to? | A web candidate gets "Back to the chat", a WhatsApp one "Back to WhatsApp". A link that isn't valid only offers WhatsApp when it's connected | `web/uploads.py`, `config/messages/upload_page.yaml` |
| How do new messages turn up? | The page asks every 1.5 seconds, only while its tab is showing | `config/web_chat.yaml`, `static/chat.js` |

## Build assumptions (28 Dec)
**TL;DR:** the core build needed answers the decisions didn't give. These are the drafts it runs on, labelled as assumptions and kept easy to change. Byron agrees or changes each; nothing here is final.

| Rule the code assumes | Why this draft | Where it lives |
|---|---|---|
| The store list comes before the vehicle question, using the largest allowed own-vehicle limit. It narrows once the vehicle is known; with no own vehicle, only stores that supply one, within `supplied_vehicle_max_distance_km` | Matches the scenario order (location, then stores, then vehicle) | `agent/reach.py` |
| A field gets one re-ask; after `max_field_attempts` (2) failed tries the agent moves on and flags `failed_twice:<field>` | Keeps the chat moving; the recruiter sees the gap | setting `max_field_attempts`, `agent/machine.py` |
| A missing field after too many tries adds `incomplete:<field>`. If it's a gate, the outcome is a not eligible draft; if not, it doesn't block qualified | **Settled 29 Dec:** an unanswered gate isn't a passed one, and a recruiter signs off the draft ([outcomes](decisions/outcomes-and-statuses.md)) | `agent/gates.py` (`decide_outcome`), `agent/machine.py` (`finalise_outcome`) |
| A clarifying question ("bike": motorbike or bicycle?) doesn't count as a failed try the first time. If they're still unclear after seeing the choices, it counts (changed 29 Dec, it used to loop forever) | The candidate answered, just vaguely | `agent/machine.py` |
| A message that asks us something is never a failed try. Rude or off-topic messages get `max_redirects_per_field` (1) free redirect, then count (added 29 Dec) | The design gives "one polite redirect", and a pay question isn't a bad answer | setting `max_redirects_per_field`, `agent/machine.py` |
| When the country changes, the right to work is asked again in the new country's form, unless they answered it in the same message. The old postcode, stores and licence are dropped (added 29 Dec) | "Can you work in Mexico?" says nothing about Spain, and "A" is a motorbike licence in Spain but a car licence in Mexico City | `agent/machine.py` (`_switch_country`) |
| A message that mixes Spanish and English counts as the language most of it is in, or the one it starts in if it's about even (added 29 Dec) | The design says "the main language" without a rule | `llm/prompts.py` |
| Naming only the city or country ("Madrid") switches the country and still asks for a postcode or neighbourhood (added 29 Dec) | Enough to know the country, too wide to match a store | `data/city_names.tsv`, `agent/geo.py` |
| A message that's only a name or only numbers never switches the language (added 29 Dec) | Live, an English speaker got the next question in Spanish after sending a Spanish name, and after a postcode | `agent/machine.py` (`_says_no_language`) |
| A vehicle they plan to get is only a plan. It isn't stored as their vehicle (added 29 Dec) | It would open the licence and insurance questions for a bike they don't have | `agent/machine.py` (`_without_planned`) |
| A date or shifts corrected at the read-back are read back again there, with no extra confirm step (added 29 Dec) | The read-back already is the confirm | `agent/machine.py` (`_reconfirm`) |
| STOP sets keep-me to no, even after an earlier yes (added 29 Dec) | STOP withdraws consent | `agent/machine.py` |
| After STOP they get one goodbye, then nothing, even if they ask something later. No way back in by chat (added 29 Dec) | We've just told them we won't message again. A recruiter still sees what they write | `agent/turn.py`, [privacy](decisions/logging-security-privacy.md#stop-works-without-claude-29-dec) |
| A message Claude couldn't read, followed by a newer one, is read later for an opt-out only. Its other answers aren't taken (changed 29 Dec) | A missed "stop writing to me" has to count. An old answer may be to a question we've since asked again | `agent/turn.py`, `store/candidates.py` (`missed_before`) |
| A message Claude can never read is tried on 3 later turns, then a recruiter is flagged and the chat carries on. No nudge or template until they write something we can read (added 29 Dec) | It could cost a call every turn for good, and it may have asked us to stop. The portal can't clear flags, so this one stays on the candidate | `config/stalls.yaml` (`missed_message_max_tries`), `agent/turn.py` (`_note_unread`) |
| After the outcome, a message that could be a change or a question changes nothing and flags a recruiter (added 29 Dec) | Reopening a qualified chat by mistake is worse than a recruiter reading one message | `agent/asking.py` |
| "I don't know yet" gets "No pasa nada." / "No problem.", then the question and an example. It still counts as a try (added 29 Dec) | We did understand them, and two tries keeps the chat moving | `config/common_answers.yaml` (`mentions`), `agent/machine.py` |
| Vague but clear experience ("bastante", "a while") just gets "roughly how long?" (added 29 Dec) | It's a real answer that needs a number | `config/common_answers.yaml` (`mentions`), `config/messages/fallbacks.yaml` (`experience.how_long`) |
| "Gracias" after the outcome never gets "I didn't understand". The open question is asked once more, then left (added 29 Dec) | They're being polite | `config/common_answers.yaml` (`mentions`) |
| "Ok" or a typed yes after "what's wrong with it?" never confirms the read-back (added 29 Dec) | It answers our question, not the read-back. A tap on Yes still confirms | `agent/machine.py` |
| After two unclear answers to "which country?" we keep the one from their number (added 29 Dec) | [Country](decisions/country-from-phone-number.md) | `agent/machine.py` |
| No vehicle and bicycle only are always not now, even with no plan; the plan question is still asked | The outcomes table lists them as not now | `agent/gates.py` (`ALWAYS_NOT_NOW`) |
| Outside the area and a start date too far get no plan-to-fix question | Nothing for the candidate to fix; the date gives the ready-by | `agent/gates.py` (`NO_PLAN_QUESTION`) |
| Start date too far: not now with ready-by = start date minus `start_date_max_days` | So the team contacts them in time for their start | `agent/gates.py` |
| A "not now" message names one reason, the main one, even when several gates failed (29 Dec) | One clear next step beats a list of problems. The recruiter sees every reason | `config/messages/fallbacks.yaml` (`outcome.not_now`, `reasons`) |
| Neighbourhood shorthand like "roma nte" is spelled out before the lookup, and well-known Mexico City areas have a small hand table (fixed 29 Dec) | Live, the shorthand matched nothing and the agent asked again | `agent/geo.py`, `data/mexico_city_places.tsv` |
| A plain "no" to the read-back asks what to change and isn't a failed try. A second one with no correction is (added 29 Dec) | The first "no" is a clear answer | `agent/machine.py` (`_apply_confirmation`) |
| Someone who says "no" to a date or their shifts, then gives the same thing again, uses up a failed try (added 29 Dec) | Without it the same confirm goes round for ever | `agent/machine.py` (`_apply_confirmation`) |
| A bicycle owner is stored as having no vehicle of their own while bicycles are off, with "bicycle" kept as the type (added 29 Dec) | The design treats bicycle only as no usable vehicle, and code sets it so runs don't differ | `agent/machine.py` (`_unusable`) |
| "Scooter" in Spain is unclear, so they're asked if it's a moped or a motorbike, unless they give the engine size (added 29 Dec) | Many scooters there are 125cc, which needs another licence | `llm/prompts.py` |
| The goodbye and the reply to STOP are pre-written, with no model call. A question after the goodbye still gets a real reply, except after STOP (added 29 Dec) | Live, the model promised a recruiter would write | `agent/turn.py` |
| Several failed gates: not eligible beats not now, the main reason is the first in journey order, all reasons are kept, ready-by is the latest date | One clear headline, nothing hidden | `agent/gates.py` (`decide_outcome`) |
| A plan answer we couldn't read counts as not now with no date, never not eligible | A rejection needs a clear "no plan" | `agent/gates.py` |
| Insurance "no" or "not sure" gets one explicit re-ask; then "no" goes to the plan question and "not sure" passes with the `insurance_not_sure` flag | Many riders don't know their policy wording; a recruiter checks | setting `insurance_reask_enabled`, `agent/gates.py` |
| A store vehicle's insurance is the store's, so store-vehicle riders aren't asked | They don't insure the store's vehicle | `agent/gates.py` (`insurance_applies`) |
| A vague month ("en marzo", "a finales de febrero") becomes the day set in `month_part_days` (1, 15 or 25) and gets a confirm | Safe early date; the confirm catches a wrong guess | setting `month_part_days`, `agent/dates.py` |
| Only dates we worked out get a confirm ("el lunes que viene"). "Ya", "now", "el 18" and "1 de febrero" don't. "Whenever" always counts as now (**settled**, Byron, 29 Dec, [start date](decisions/start-date-and-ready-soon.md)) | The design confirms relative dates only; the read-back still shows every date | `agent/dates.py`, `config/common_answers.yaml` |
| Someone in a far city is offered the nearest store like anyone else, even 500 km away (**settled**, Byron, 29 Dec: no distance limit, [store matching](decisions/store-matching-by-distance.md)) | They might relocate for the job, or have family near the store to stay with, and we can't know | `agent/geo.py`, `data/cities_without_stores.tsv` |
| Short answers like "None", "nada" or "me da igual" are read by code from a list, for the question just asked | **Settled (Byron, 29 Dec):** [common answers list](decisions/common-answers-list.md) | `agent/common_answers.py` |
| "Barcelona 08020" from a number we read as Mexican isn't matched to Mexico City's 08020. It gets "which country do you want to work in?" (**settled**, Byron, 29 Dec) | The city they name says more than five digits both countries use. A bare 08020 still reads as Mexico City | `agent/geo.py` (`_city_abroad`), `agent/machine.py` (`_apply_location`) |
| Naming Madrid, Mexico City or a country switches the candidate's country, and so does a pin. A postcode, neighbourhood or other city that we only know there gets the which country question (**settled**, Byron, 29 Dec, [country](decisions/country-from-phone-number.md)) | What they say beats the guess from the phone number, but one mistyped digit shouldn't wipe their answers | `agent/geo.py` (`lookup`), `agent/machine.py` (`_apply_location`) |
| No store in reach: offer the nearest store as a commute, once, behind `offer_commute_when_none_nearby`. A "no" is not now, outside area | Some people will travel; the recruiter sees the distance flag | `agent/machine.py` |
| The recruiter summary is built by code, not the model | Can't invent or drop a field, costs nothing, always current | `agent/summary.py` |
| Field evidence (source text and confidence) is a compact `evidence` list in the extraction, not three columns per field | Smaller schema for Haiku; the read-back confirm does the checking | `agent/extraction.py` |
| The state is stored as one JSON column, with copies of the filter fields as columns. No separate `field_value` and `memory_item` tables yet | One source of truth for the agent; the portal filters on the columns. Tables can be split out later with a migration | `models.py` |
| Phone numbers in logs and traces are HMAC-SHA256 with a key from `PHONE_HASH_KEY`. The app won't start without one (29 Dec, it used to fall back to a key in the repo) | A plain hash of a phone number, or one with a public key, is easy to reverse by brute force | `store/candidates.py` |
| No server-side `fallbacks` parameter on the Claude calls | Our own ladder already sends a refusal to Sonnet, and Haiku refusals have no server-side fallback | `llm/caller.py` |
| A bare "yes" to the right to work, with no citizen or permit, leaves the upload rule unknown; the recruiter checks | Asking "citizen or permit?" every time is one more question | `agent/rules.py` (`work_permit_upload_required`) |

New settings this added, each in `config/defaults.yaml` with its reason and decision: `llm_effort`, `llm_bad_output_retries`, `llm_retry_max_tokens`, `country_timezones`, `max_field_attempts`, `max_redirects_per_field`, `month_part_days`, `experience_platforms`, `sqlite_busy_timeout_ms`, `retention_months`.

### Scheduler and conversation service (28 Dec, second build)
**TL;DR:** nudges, the scheduler tick and the test clock needed a few more drafts. Same deal: assumptions, easy to change.

| Rule the code assumes | Why this draft | Where it lives |
|---|---|---|
| The after-window template goes 1 hour after the window closes (`outside_window_nudges`) | The decision gives no time; the scenario only checks it lands between 24 h and 30 h | `config/nudges.yaml` |
| Nudge and template wording is pre-written, not model-written | Can't invent anything, costs nothing; templates need fixed wording for Meta approval anyway | `config/messages/fallbacks.yaml` (`nudge.*`, `template.*`) |
| Which stages are chased? | **Done 29 Dec:** required questions, uploads, booking and, once, the optional questions. Nobody is chased after not now, not eligible or STOP | `agent/nudges.py` (`stage`) |
| A candidate back after `recap_after_silence_minutes` (60) gets a one-line recap before the next question | Gate 4 says "resumes where they stopped"; the scenario expects a recap | `agent/turn.py`, `llm/prompts.py` |
| The reply goes out just before the save, not inside it. If the save then fails, the message went but isn't stored | Keeps a slow send from holding the SQLite write lock. The scheduler does the opposite: it sends inside its transaction | `conversation.py` |
| A stalled turn gets no nudges, only its retries on `stalled_turn_retry_minutes` (1, 5, 15); nudges are planned again once a retry works. A newer message from the candidate supersedes a waiting retry. After the last failed try the candidate is flagged `system_stalled`, which a later working turn clears, and is told once that a recruiter will message them | The candidate is waiting on us, so "are you still there?" would be wrong. Built 29 Dec | `conversation.py`, `stall_retry.py` |
| Turns and nudges share one in-process lock per phone, and one tick runs at a time, so a nudge never lands mid-turn | Single instance by the hosting decision; more instances need the queue move | `conversation.py`, `scheduler.py` |
| A failed send or a due row that errors is marked done and logged, not retried | Send retries come with the webhook and catch-up work | `scheduler.py`, `sending.py` (`send_safely`) |
| A skipped nudge (stale, not wanted, window closed) logs a `nudge_skipped` event; other skipped rows log `due_item_skipped` | So the transcript and events explain why nothing went | `scheduler.py` |
| Next event refuses an item further away than `test_clock_max_jump_hours`, and says "nothing is due" when the queue is empty. Reset runs a tick too | Same cap as a custom jump, so a typo or a far item can't set off clean-up on demo data | `clock_control.py` |
| The first scheduler tick runs at start-up, on real time, so anything due while the app was down goes at once | Restart safety from the due-items table | `scheduler.py` (`start_scheduler`) |
| The holding message skips the window check and goes through the text sender | The candidate just wrote, so the window is open | `conversation.py` |
| Buttons are returned with the reply but not sent yet; the sender is text only | Waits on the buttons decision and the Twilio sender | `conversation.py` |
| Until Twilio is wired in, in-window messages go through a recording sender and show as `recorded` in the transcript | No sandbox yet (see the Twilio row above) | `scheduler.py` (`make_senders`), `sending.py` |

### Recruiter portal (28 Dec, second build)
**TL;DR:** the portal follows the agreed login decision. These are the gaps and small calls it made on top.

| Rule the code assumes | Why this draft | Where it lives |
|---|---|---|
| Pico 2.1.1 and htmx 2.0.4 load from jsdelivr with integrity hashes, pinned in code like any dependency | A changed file on the CDN is refused by the browser; no build step | `web/assets.py` |
| The session secret must be 32+ characters, and the search waits 300 ms after typing. Fixed in code, not settings | Security floors, not tuning | `web/app.py`, templates |
| CSRF is checked in a middleware for every POST, the login form included, with a hook to exempt the Twilio webhook later | Covers anything mounted later, like the admin panel | `web/csrf.py` |
| No body size cap before the CSRF check reads a form | **Done 29 Dec:** every request over `max_request_body_bytes` (64 KB) gets a 413 before it's read in full, the webhook included. Only a working upload link gets a bigger one (`upload_max_mb`) | `web/security.py` |
| Anyone can keep the demo login locked (added 29 Dec) | Default taken: accepted for the demo and written down. The username is public and it's the only account, so five wrong passwords every 15 minutes lock reviewers out | [portal login](decisions/portal-login-password-session.md#known-cost-anyone-can-keep-the-demo-account-locked) |
| Cookie sessions couldn't be revoked on the server: a copied cookie worked until it expired (`session_cookie_days`) | **Built 28 Dec (Byron's call):** a `portal_session` table holds a hash of each session id; logout and "Log out everywhere" revoke rows, sessions end 7 days after login, on real time. Removing a recruiter from config still cuts them off | [portal login](decisions/portal-login-password-session.md), `store/portal_sessions.py` |
| Usernames allow 64 characters, the event log's actor 32, so long names are cut in the log. The lengths should match (a migration) | **Done 28 Dec:** widened to 64 with a migration | `models.py`, `migrations/` |
| A failed login logs `anonymous` and whether the username exists, never what was typed | People sometimes type a password into the username box | `web/auth.py` |
| No HSTS header and no rate limit or lockout on login yet | **Done 28 Dec:** HSTS on every response, a username locks for 15 minutes after 5 wrong passwords | [portal login](decisions/portal-login-password-session.md) |
| Times show in the candidate's country timezone; the test clock banner shows app time in UTC | Recruiters think in local time | `web/context.py` |
| No single test yet that walks every route and checks it needs a login; each page has its own | Comes with the admin panel. The photo route has its own login test | `tests/test_web.py` |
| The demo account is an admin, so reviewers see the test clock panel. Its password is handed over separately, not in the README | Keep credentials out of the repo | `config/portal.yaml` |

### Recruiter sign-off (29 Dec)
**TL;DR:** confirming and overturning a draft follows the [human sign-off](decisions/human-sign-off-on-outcomes.md) decision. These are the defaults it took where the decision was silent. Byron agrees or changes each.

| Default taken | Why | Where it lives |
|---|---|---|
| The way to reach a person is an email address, `rejection_contact_email`, made up for now | The bot answers the WhatsApp number, so "reply here" wouldn't reach a person | `config/portal.yaml` |
| The notice also leaves the reason out when a later answer made it untrue | Never tell someone they need a licence they've just said they have | `sign_off.py` |
| Each reason is its own template name, such as `rejection_notice_licence` | Meta approves each text separately | `sign_off.py` |
| No undo: a decision can only be made again once the candidate changes an answer or writes back | The candidate may have been told already | `sign_off.py` |
| Deciding again, "not eligible" is only offered when a current answer fails a requirement | With nothing failing there are no grounds. Overturning and keeping are still there | `sign_off.py` (`open_review`) |
| Keeping a decision needs a short reason too | The history has to say why the new answer didn't matter | `sign_off.py` |
| If the candidate wrote, or their answers were updated, after the page was opened, the recruiter has to look first. The same if the notice would now read differently or go another way, such as the window closing | They may have fixed the problem, or said STOP | `sign_off.py` |
| An "ok" to the notice isn't taken as a yes to the keep-me question before it. If they never answered it, their next message gets it asked again | Consent has to be clear | `sign_off.py` |
| Overturning to qualified clears the reason; to not now keeps it. Flags stay | The flags are what to ask on the call | `sign_off.py` |
| A failed notice is never tried again on its own. A recruiter can press **Try again**, or **I've told them**, and until then the candidate stays in To review (Byron asked for the button, 29 Dec) | Nobody is left untold, and a person decides on every send | `sign_off.py` (`retry_notice`, `mark_contacted`) |
| A notice cut off mid-send ("Not known") stays in To review, marked "May not have been told". One still being sent isn't listed: the app remembers it in memory, so a restart lists it. **Send again** first asks Twilio's log and makes the recruiter confirm (Byron asked for this, 29 Dec) | It may have arrived, and nobody should be rejected twice | `sign_off.py` (`find_arrival`, `mark_arrived`) |
| Sending again isn't offered when Twilio's log shows the message as delivered or on its way | A recruiter can't know better than the log. If it fails later, the page says so next time | `sign_off.py`, `send_again.html` |
| A timeout, a dropped connection or a Twilio server error counts as "Not known", not "Not sent". Only a refusal, or never connecting, is "Not sent" | Twilio may have accepted it before the line dropped | `sending.py` (`may_have_gone`) |
| After a restart mid-send, **It arrived** doesn't add the message to the transcript. The sign-off box shows who said so | We only keep a hash of what was being sent | `sign_off.py` |
| **Byron to confirm:** someone who writes after the notice goes back to To review and hears once "a recruiter will look at your application again". A question gets the contact address every time. Not for STOP, or only "ok", "no" or "thanks" | The notice promises a second look, and the chat can't explain a decision | `after_outcome.py`, `after_notice.*` in `config/messages/fallbacks.yaml` |
| **Byron to confirm:** if the notice failed or was cut off, writing back gets the usual reply instead. They're already in To review | They may not have heard the decision yet, so we don't talk about it | `after_outcome.py` |
| **Byron to confirm:** a first draft whose answers changed opens the chat again and leaves To review until the new outcome. If a document contradicts them, or they said STOP first, it stays, shows the current reason, and has no Confirm when nothing fails any more | The latest answer wins, and with nothing failing there are no grounds to reject | `store/outcome_changes.py`, `sign_off.py` (`open_review`) |
| **Byron to confirm:** while the chat is open again, the upload link doesn't work. It works again if they still qualify, and photos already sent count | They may not need the same documents any more | `store/uploads.py` |
| **Byron to confirm:** the motorbike reason in Spain also names a B held for 3 years. The notices end with a shorter line, "For questions or a second look, a person will answer at {contact}", to stay under 300 characters | Someone 6 months short only has to wait | `agent/wording.py`, `rejection_notice` in `config/messages/fallbacks.yaml` |
| **Default taken 29 Dec, Byron to confirm:** once told, the same rejection can't be sent again unless their answers or the reasons change. The page says "They already got this message" and offers Keep the decision or moving them on | Asking "why?" shouldn't get someone rejected twice | `sign_off.py` (`_told_the_same`) |
| **Default taken 29 Dec, Byron to confirm:** notices use the first name only, and no name when the text would pass 300 characters | A 60 character name took the licence notice to 344 | `agent/wording.py` (`rejection_notice`) |
| **Byron to confirm:** a name with a curly brace in it is left out of messages, and a notice with a gap in its text is held back, never swapped for other words | The recruiter approved exact words | `agent/wording.py`, `sign_off.py` |
| **Known gap:** a notice Twilio accepted reads "Sent on WhatsApp" and leaves To review, even if WhatsApp fails to deliver it later | Knowing better needs Twilio's status callback, on the [roadmap](roadmap.md) | `web/labels.py` |
| **Byron to confirm:** the sign-off migration can't be undone once there are decisions | Undoing it would make everyone rejected look like a draft nobody has told | `migrations/` |
| Keeping a decision whose notice failed still leaves them in To review | Keeping it isn't a new decision, and they still haven't been told | `store/sign_offs.py` (`untold`) |
| **Byron to confirm:** someone moved to qualified gets the upload link when they next write, not straight away | The page tells the recruiter to contact them, and nothing is sent by a move | `sign_off.py` (`overturn`), `agent/machine.py` |
| **Byron to confirm:** turned down after booking a call, they get no reminder, but the call stays booked and keeps its time | Cancelling a call isn't built. The recruiter sees it on the page | `scheduler.py`, `agent/call_reply.py` |

### Sample candidates (29 Dec)
**TL;DR:** `uv run screening-seed` adds seven made-up candidates to an empty database, so a reviewer without Twilio sees a working portal. Defaults taken, Byron agrees or changes each.

| Default taken | Why | Where it lives |
|---|---|---|
| Scripted chats go through the real turn code. Only Claude's reading of each message is scripted | The portal can't show a status, flag or summary the app wouldn't produce | `seed.py`, `data/seed_candidates.yaml` |
| Replies are the pre-written wording, marked "Sample, not sent" in the transcript | No Claude call, and nobody mistakes them for real sends | `seed.py` |
| They're marked `is_sample` in the database, and nothing is ever sent to them, even with Twilio connected and whatever a recruiter clicks. No nudges are planned for them either | A made-up number could belong to someone | `send_safely` in `sending.py`, `tests/test_samples.py` |
| Their numbers start with 0 after the country code, which no number in Spain or Mexico does | We found no range set aside for fiction in either country, so these are ones nobody can have | `data/seed_candidates.yaml` |
| It refuses if there's any candidate already, never runs by itself, and has no reset | It can't mix with or delete real chats | `seed.py` |

**Found while building it, not fixed:** "in 2 months" said on 30 January is read as 1 March, not 30 March. The date code falls back to the first of the month. The agent reads the date back, so the candidate can correct it, but it can turn a "not now" into a "qualified" (`agent/dates.py`).

### Eval runner (28 Dec, second build)
**TL;DR:** the runner had to read the scenario format in places the README doesn't settle. One finding is a real agent gap: a button tap with no text is lost on yes or no steps.

| Rule the runner assumes, or what it found | Why, or what it means | Where it lives |
|---|---|---|
| **Finding:** with under 18 and no licence, the agent asks the licence plan; the scenario expects the age date to cover it and asks insurance next | **Settled 28 Dec:** Byron kept the agent's behaviour (ask each separately, later date wins). Scenario updated, it passes | [right to work and age](decisions/right-to-work-and-age.md) |
| **Finding:** a tap with no text only reaches the agent on store choice, commute and confirm steps, so a yes or no tap on, say, `age_18_plus` is lost | **Fixed 28 Dec (Byron's call):** every step that offers buttons now reads the tapped id in code, text or not; a stale id from another step is ignored | `agent/machine.py` (`with_tapped_answer`) |
| **Finding (first live run, 28 Dec):** every extract call got a 400, because Haiku 5.5 can't enforce a schema this big (28 fields that can be null, its limit is 16, plus a grammar size limit). Reply calls worked | **Fixed 28 Dec (Byron's call):** Haiku gets the extraction schema in its prompt and code checks it; Sonnet fallback stays enforced. One live call passed. Probes and cost in [live eval findings](live-eval-findings.md) | [Claude calls](decisions/claude-calls-json-outputs-two-step.md) |
| **Finding (first live run):** replaying a failure dropped its alert flag, and no attempt recorded its tokens, so a live run couldn't add up its cost | **Fixed 28 Dec:** cassettes keep `alert`; each attempt records input and output tokens | `screening/evals/cassette.py`, `llm/caller.py` |
| A tap is sent as the button's label (the text) plus its option id, as Twilio sends Body and ButtonPayload | Matches what Twilio delivers | `screening/evals/` |
| `provisional_outcome` (9 files) isn't stored by the agent | **Parked 28 Dec (Byron's call):** showing it to recruiters is on the [roadmap](roadmap.md). Since 29 Dec the runner works it out from the stored answers with the agent's own gate rules, so the scenario keys are checked | `screening/evals/checks.py` |
| Two scenarios use settings that don't exist (`start_date_auto_promote`, `verified_first_default`), so they're skipped | Come with their features | scenario files |
| Keys the runner can't check load and show as not checked | **Settled 29 Dec:** the scorecard line names each one, and the README lists why | `evals/scenarios/README.md` |
| **Settled (Byron, 29 Dec):** the silence nudge opens with "¡Sigamos, Lucía!" instead of "¿Seguimos?" ([re-prompts](decisions/journey-order-booking-and-reprompts.md)). **Default taken 29 Dec:** five questions that asked two things at once now ask one | The new one-question check caught them. A nudge with two questions also leaves a "sí" unclear | `config/messages/fallbacks.yaml` |
| **Default taken 29 Dec:** message limits now count the whole message, lists included. Outcomes go from 500 to 300 characters, the read-back from 600 to 500, and a run of days reads as "lunes a viernes" | Live runs sent outcomes of 355 characters and a read-back of 506. The design says about 300 | `config/defaults.yaml` (`reply_max_chars_by_step`), `agent/turn.py`, `agent/wording.py` |
| **Default taken 29 Dec:** the first question about where they are must name the country. A new check, `country_named`, enforces it | The country decision says so, and live runs often left it out | `agent/checks.py` |
| **Settled (Byron, 29 Dec):** code doesn't block a reply with two question marks | It was dropped at runtime on 28 Dec for blocking natural replies, but the evals fail a run over it. The prompt asks for one, and after the 29 Dec fixes 3 of 1,193 live messages still had two, all about one thing ("Are you 18 or older? Yes or no?") | [reply checks](decisions/reply-checks-and-allowed-facts.md), `src/screening/evals/messages.py` |
| **Default taken 29 Dec:** `llm_calls` counts the extract call only, and `template_after` means "not before" | The scenarios were written before the reply became its own call, and the template time is a setting | `evals/scenarios/README.md` |
| A branch's `expect` deep-merges with the top-level one: maps combine, lists and plain values are replaced | Our reading of "merged key by key" | `screening/evals/` |
| `fields.language` follows the variant (an `en` variant expects `en`) | Otherwise "a variant never changes an expected field" contradicts the language check | `screening/evals/` |
| `experience_platforms` and chosen stores compare in any order; `stores_in_reach` stays nearest first | The README only says this for flags | `screening/evals/` |
| The language check reads the words sent, with a small word list per language, not the language the agent stored | **Changed 29 Dec:** checking the agent against its own label could never fail | `screening/evals/messages.py` |
| **Default taken 29 Dec:** a live or recorded run with more than `eval_max_fallback_replies` (1) pre-written replies fails. A hand-written cassette doesn't, since it uses them on purpose | Such a run mostly tests our own wording. In 125 live runs only one had two | `screening/evals/checks.py`, `config/evals.yaml` |
| **Default taken 29 Dec:** each step has a short list of words, and a reply with none of them fails `asks`. The lists are the evals' own, not the agent's | A check that shares the agent's list can't catch the agent's mistakes. New wording may need a word added | `screening/evals/messages.py` |
| A variant that rewords nothing on a path makes no run; variant wording never touches a prelude | Avoids duplicate runs | `screening/evals/` |
| New setting `eval_turn_gap_seconds` (30): the clock gap before a turn that sets none | The format's default | `config/evals.yaml` |

New settings, in `config/nudges.yaml` and `config/portal.yaml`: `whatsapp_window_hours`, `in_window_nudges`, `outside_window_nudges`, `reprompt_enabled_by_stage`, `recap_after_silence_minutes`, `scheduler_tick_seconds`, `simulated_templates`, `template_cost_usd`, `test_clock_enabled`, `test_clock_presets`, `test_clock_max_jump_hours`, `recruiters`, `session_cookie_days`, `portal_list_limit`.

## To-dos

What to do today is at the top, in [Now](#now-29-dec).

### After the hand-in
Settle the gaps and strengthen thin reasoning, so every block in [why we chose it](why-we-chose.md) holds up under questions.
- [ ] **Postcodes outside the two areas we loaded:** some Spanish postcodes also exist in Mexico (08500 is near Barcelona and in Mexico City), so that candidate is switched to Mexico. Seen on 29 Dec in a check of the state machine, not fixed.
- [ ] **Finish the [coding rules](coding-rules.md):** turn the stub into the full list, each rule with its check (lint, CI or test) and source decision, then point CLAUDE.md at it.
- [ ] **Unfinished uploads:** when does "qualified, uploads not done" become "not now"? Draft in the open questions above.
- [ ] **Optional uploads:** the link closes once required slots are in, which blocks optional ones. Draft fix in the open questions above.
- [x] **Python tooling:** give real reasons for uv, ruff and the Python version beyond "modern and fast". Done 28 Dec: moved to 3.14 with the reasons in the [tooling decision](decisions/python-tooling-uv-ruff.md) and its block in [why we chose it](why-we-chose.md).
- [ ] **FastAPI:** add evidence, not only judgment, for picking it over Flask and Django ([framework](decisions/web-framework-fastapi.md)).
- [ ] **Verified candidates rank higher:** set `verification_score_weight` and how we chose it ([ranking](decisions/verification-in-ranking.md)).
- [ ] **Start date limit:** find a source or reasoning for 30 days, and settle whether it's Judgment or Assumption, since the decision and settings table disagree ([start date](decisions/start-date-and-ready-soon.md)).
- [ ] **Country from phone number:** back the foreign-code mapping with evidence, or keep it labelled as an assumption with an on-site check ([country](decisions/country-from-phone-number.md)).
- [ ] **Settings in config:** expand the two-bullet "why" ([settings](decisions/settings-in-config-admin-panel-after-gate.md)). The format is settled: YAML, changed only by a push ([settings as YAML](decisions/settings-yaml-pydantic.md)).
- [ ] **Store vehicles:** say whether the Spain "B licence held 3 years" rule for 125cc applies to store-supplied motos ([vehicle supply](decisions/vehicle-supply-per-store.md)).

### Live checks still to do
- [ ] Day-one Twilio test: stop the server, send a sandbox message, confirm it's listable through the Messages API; check which webhook retry settings Twilio accepts ([inbound delivery](investigations/twilio-inbound-delivery.md)).
- [ ] Railway setup checks ([hosting](decisions/hosting-railway-always-on.md)): EU West (Amsterdam) selectable on Hobby; scheduled volume backups available on Hobby; a 10 MB upload goes through; serverless is off; deploys only from `main` after CI; time a sandbox message round trip to the 200.
- [x] Ship trimmed GeoNames CSVs for the two metro areas, with credit, plus the Madrid barrio hand table ([location data](investigations/location-data-and-stores.md)). Done in `src/screening/data/`.
- [ ] The latency test (about 60 calls, under $1), to check the timeouts against real numbers ([timeouts](decisions/model-timeouts-and-fallback.md)). First real calls are done ([live findings](live-eval-findings.md)).
