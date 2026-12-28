# Open questions and to-dos

**TL;DR:** what's still undecided, and the work queued behind it. Open now: Byron's review of the technical decisions, the settings file format, the day-one sandbox test, when unfinished uploads turn into not now, distance defaults per vehicle or country, and the gate's scenario count.

## Open questions
| Question | Options or draft | Blocks |
|---|---|---|
| Technical decisions (agent architecture and Claude calls agreed, the rest proposed) | Byron reviews them on the technical decisions review page, then they are marked agreed or changed, with their block in [why we chose it](why-we-chose.md) | The build |
| Can a candidate upload optional documents after the required ones? `upload_link_single_use` closes the link once every required slot is in, but the [upload page](decisions/documents-via-upload-page.md) also has optional slots | Draft: the link closes once every slot, required and optional, is in or the candidate taps "done"; the recruiter can send a fresh link | Upload token rules |
| Settings format: YAML files or `config/defaults.py` | The agreed settings decision says `defaults.py`; the proposed [settings decision](decisions/settings-yaml-pydantic.md) says YAML with Pydantic. Pick one, then update the other | The config folder |
| Do our own buttons and lists send from the sandbox? | Day-one test, record the result here ([buttons and lists](decisions/interactive-messages-with-text-fallback.md)) | Whether `interactive_messages_enabled` stays on |
| When does "qualified, uploads not done" become "not now"? [Outcomes](decisions/outcomes-and-statuses.md) lists unfinished uploads under both | Draft: stays qualified while upload reminders run (`upload_reminder_hours` 24 and 72), becomes not now after the last reminder with no upload | Status rules in the state machine, scheduler due items |
| Distance defaults: per vehicle or per country? [Store matching](decisions/store-matching-by-distance.md) sets them per vehicle (car 12 km), the [comparable chains](investigations/comparable-chains-rider-ops.md) note talks per country (moto 10 km Spain, 12 km Mexico) | Draft: keep per vehicle, add an optional per-country override | Shape of `max_distance_km_by_vehicle` in config |
| How many eval scenarios does gate item 9 need? The gate says about 15, the [evals decision](decisions/evals-with-claude-as-baseline.md) says 17, [evals/scenarios.md](../evals/scenarios.md) has 19 rows | Draft: change the gate to "the scenario set in evals/scenarios/ passes" | Gate item 9 wording in CLAUDE.md and the [core-first gate](decisions/core-first-gate.md) |
| About 18 flow rules the eval scenarios found unclear (store list before vehicle, re-ask count, which reason wins, keep-me timing for people who never upload, and more) | Each is listed with the assumption used in the open points table of [evals/scenarios/README.md](../evals/scenarios/README.md) | The scenarios that depend on them |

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
- [ ] **Settings in config:** expand the two-bullet "why", once the YAML or `defaults.py` question is settled ([settings](decisions/settings-in-config-admin-panel-after-gate.md)).
- [ ] **Store vehicles:** say whether the Spain "B licence held 3 years" rule for 125cc applies to store-supplied motos ([vehicle supply](decisions/vehicle-supply-per-store.md)).

### When the code starts
- [ ] Day-one Twilio test: stop the server, send a sandbox message, confirm it's listable through the Messages API; check which webhook retry settings Twilio accepts ([inbound delivery](investigations/twilio-inbound-delivery.md)).
- [ ] Railway setup checks ([hosting](decisions/hosting-railway-always-on.md)): EU West (Amsterdam) selectable on Hobby; scheduled volume backups available on Hobby; a 10 MB upload goes through; serverless is off; deploys only from `main` after CI; time a sandbox message round trip to the 200.
- [ ] Ship trimmed GeoNames CSVs for the two metro areas, with credit, plus the Madrid barrio hand table ([location data](investigations/location-data-and-stores.md)).
