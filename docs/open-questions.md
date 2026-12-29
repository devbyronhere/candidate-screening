# Open questions and to-dos

**TL;DR:** what's still undecided, and the work queued behind it. Open now: Byron's review of the technical decisions, the settings file format, the day-one sandbox test, when unfinished uploads turn into not now, distance defaults per vehicle or country, and the gate's scenario count.

## Open questions
| Question | Options or draft | Blocks |
|---|---|---|
| Technical decisions (agent architecture and Claude calls agreed, the rest proposed) | Byron reviews them on the technical decisions review page, then they are marked agreed or changed, with their block in [why we chose it](why-we-chose.md) | The build |
| Can a candidate upload optional documents after the required ones? `upload_link_single_use` closes the link once every required slot is in, but the [upload page](decisions/documents-via-upload-page.md) also has optional slots | Draft: the link closes once every slot, required and optional, is in or the candidate taps "done"; the recruiter can send a fresh link | Upload token rules |
| Which Twilio account runs the WhatsApp demo? (28 Dec) The new trial account has a sandbox (+1 737 250 8034), but trial testers must have a number from the signup country (+62), which Byron doesn't have to hand, and only one tester at a time. The main upgraded account shows no WhatsApp sandbox we could find | Parked. Build and test the webhook offline against Twilio's request format, record sample conversations through the simulated sender. Later: upgrade the trial (risk: the sandbox may disappear on upgrade, as it seems to have on the main account) or register a real WhatsApp sender | A live WhatsApp demo, the day-one sandbox test |
| Do our own buttons and lists send from the sandbox? | Day-one test, record the result here ([buttons and lists](decisions/interactive-messages-with-text-fallback.md)) | Whether `interactive_messages_enabled` stays on |
| When does "qualified, uploads not done" become "not now"? [Outcomes](decisions/outcomes-and-statuses.md) lists unfinished uploads under both | Draft: stays qualified while upload reminders run (`upload_reminder_hours` 24 and 72), becomes not now after the last reminder with no upload | Status rules in the state machine, scheduler due items |
| Distance defaults: per vehicle or per country? [Store matching](decisions/store-matching-by-distance.md) sets them per vehicle (car 12 km), the [comparable chains](investigations/comparable-chains-rider-ops.md) note talks per country (moto 10 km Spain, 12 km Mexico) | Draft: keep per vehicle, add an optional per-country override | Shape of `max_distance_km_by_vehicle` in config |
| How many eval scenarios does gate item 9 need? The gate says about 15, the [evals decision](decisions/evals-with-claude-as-baseline.md) says 17, [evals/scenarios.md](../evals/scenarios.md) has 19 rows | Draft: change the gate to "the scenario set in evals/scenarios/ passes" | Gate item 9 wording in CLAUDE.md and the [core-first gate](decisions/core-first-gate.md) |
| About 18 flow rules the eval scenarios found unclear (store list before vehicle, re-ask count, which reason wins, keep-me timing for people who never upload, and more) | Each is listed with the assumption used in the open points table of [evals/scenarios/README.md](../evals/scenarios/README.md) | The scenarios that depend on them |
| The rules the build had to assume (28 Dec) | Listed with where they live in the code in [build assumptions](#build-assumptions-28-dec) below. Each is a setting or one small function, so a change is cheap | Nothing yet: the build runs on the drafts |

## Build assumptions (28 Dec)
**TL;DR:** the core build needed answers the decisions didn't give. These are the drafts it runs on, labelled as assumptions and kept easy to change. Byron agrees or changes each; nothing here is final.

| Rule the code assumes | Why this draft | Where it lives |
|---|---|---|
| The store list comes before the vehicle question, using the largest allowed own-vehicle limit. It narrows once the vehicle is known; with no own vehicle, only stores that supply one, within `supplied_vehicle_max_distance_km` | Matches the scenario order (location, then stores, then vehicle) | `agent/reach.py` |
| A field gets one re-ask; after `max_field_attempts` (2) failed tries the agent moves on and flags `failed_twice:<field>` | Keeps the chat moving; the recruiter sees the gap | setting `max_field_attempts`, `agent/machine.py` |
| A missing field after too many tries doesn't block qualified; it adds `incomplete:<field>` | A person can fill it in; blocking would lose good candidates on a typo | `agent/machine.py` (`finalise_outcome`) |
| A clarifying question ("bike": motorbike or bicycle?) doesn't count as a failed try | The candidate answered, just vaguely | `agent/machine.py` |
| No vehicle and bicycle only are always not now, even with no plan; the plan question is still asked | The outcomes table lists them as not now | `agent/gates.py` (`ALWAYS_NOT_NOW`) |
| Outside the area and a start date too far get no plan-to-fix question | Nothing for the candidate to fix; the date gives the ready-by | `agent/gates.py` (`NO_PLAN_QUESTION`) |
| Start date too far: not now with ready-by = start date minus `start_date_max_days` | So the team contacts them in time for their start | `agent/gates.py` |
| Several failed gates: not eligible beats not now, the main reason is the first in journey order, all reasons are kept, ready-by is the latest date | One clear headline, nothing hidden | `agent/gates.py` (`decide_outcome`) |
| A plan answer we couldn't read counts as not now with no date, never not eligible | A rejection needs a clear "no plan" | `agent/gates.py` |
| Insurance "no" or "not sure" gets one explicit re-ask; then "no" goes to the plan question and "not sure" passes with the `insurance_not_sure` flag | Many riders don't know their policy wording; a recruiter checks | setting `insurance_reask_enabled`, `agent/gates.py` |
| A store vehicle's insurance is the store's, so store-vehicle riders aren't asked | They don't insure the store's vehicle | `agent/gates.py` (`insurance_applies`) |
| A vague month ("en marzo") becomes the first of that month, marked relative so it gets a confirm | Safe early date; the confirm catches a wrong guess | `agent/dates.py` |
| A postcode or place in the other country switches the candidate's country | What they say beats the guess from the phone number | `agent/machine.py` (`_apply_location`) |
| No store in reach: offer the nearest store as a commute, once, behind `offer_commute_when_none_nearby`. A "no" is not now, outside area | Some people will travel; the recruiter sees the distance flag | `agent/machine.py` |
| The recruiter summary is built by code, not the model | Can't invent or drop a field, costs nothing, always current | `agent/summary.py` |
| Field evidence (source text and confidence) is a compact `evidence` list in the extraction, not three columns per field | Smaller schema for Haiku; the read-back confirm does the checking | `agent/extraction.py` |
| The state is stored as one JSON column, with copies of the filter fields as columns. No separate `field_value` and `memory_item` tables yet | One source of truth for the agent; the portal filters on the columns. Tables can be split out later with a migration | `models.py` |
| Phone numbers in logs and traces are HMAC-SHA256 with a key from `PHONE_HASH_KEY` | A plain hash of a phone number is easy to reverse by brute force | `store/candidates.py` |
| No server-side `fallbacks` parameter on the Claude calls | Our own ladder already sends a refusal to Sonnet, and Haiku refusals have no server-side fallback | `llm/caller.py` |
| A bare "yes" to the right to work, with no citizen or permit, leaves the upload rule unknown; the recruiter checks | Asking "citizen or permit?" every time is one more question | `agent/state.py` (`work_permit_upload_required`) |

New settings this added, each in `config/defaults.yaml` with its reason and decision: `llm_effort`, `llm_bad_output_retries`, `llm_retry_max_tokens`, `country_timezones`, `max_field_attempts`, `experience_platforms`, `sqlite_busy_timeout_ms`.

## To-dos

### Before we build (after all technical decisions are reviewed)
Settle the gaps and strengthen thin reasoning, so every block in [why we chose it](why-we-chose.md) holds up under questions. Add to this list as the review turns up more.
- [ ] **Finish the [coding rules](coding-rules.md):** turn the stub into the full list, each rule with its check (lint, CI or test) and source decision, then point CLAUDE.md at it.
- [ ] **Unfinished uploads:** when does "qualified, uploads not done" become "not now"? Draft in the open questions above.
- [ ] **Optional uploads:** the link closes once required slots are in, which blocks optional ones. Draft fix in the open questions above.
- [ ] **Python tooling:** give real reasons for uv, ruff and Python 3.13 beyond "modern and fast" ([tooling](decisions/python-tooling-uv-ruff.md)).
- [ ] **FastAPI:** add evidence, not only judgment, for picking it over Flask and Django ([framework](decisions/web-framework-fastapi.md)).
- [ ] **Verified candidates rank higher:** set `verification_score_weight` and how we chose it ([ranking](decisions/verification-in-ranking.md)).
- [ ] **Start date limit:** find a source or reasoning for 30 days, and settle whether it's Judgment or Assumption, since the decision and settings table disagree ([start date](decisions/start-date-and-ready-soon.md)).
- [ ] **Country from phone number:** back the foreign-code mapping with evidence, or keep it labelled as an assumption with an on-site check ([country](decisions/country-from-phone-number.md)).
- [ ] **Settings in config:** expand the two-bullet "why" ([settings](decisions/settings-in-config-admin-panel-after-gate.md)). The format is settled: YAML, changed only by a push ([settings as YAML](decisions/settings-yaml-pydantic.md)).
- [ ] **Store vehicles:** say whether the Spain "B licence held 3 years" rule for 125cc applies to store-supplied motos ([vehicle supply](decisions/vehicle-supply-per-store.md)).

### When the code starts
- [ ] Day-one Twilio test: stop the server, send a sandbox message, confirm it's listable through the Messages API; check which webhook retry settings Twilio accepts ([inbound delivery](investigations/twilio-inbound-delivery.md)).
- [ ] Railway setup checks ([hosting](decisions/hosting-railway-always-on.md)): EU West (Amsterdam) selectable on Hobby; scheduled volume backups available on Hobby; a 10 MB upload goes through; serverless is off; deploys only from `main` after CI; time a sandbox message round trip to the 200.
- [x] Ship trimmed GeoNames CSVs for the two metro areas, with credit, plus the Madrid barrio hand table ([location data](investigations/location-data-and-stores.md)). Done in `src/screening/data/`.
- [ ] First real Claude calls, once Byron has signed in: the latency test (about 60 calls, under $1) and a check that `messages.parse()` with `output_config.effort` behaves on Haiku 5.5 as the fakes assume ([timeouts](decisions/model-timeouts-and-fallback.md)).
- [ ] Next build steps: webhook and sender, scheduler (nudges), recruiter portal, eval runner ([technical design](technical-design.md)).
