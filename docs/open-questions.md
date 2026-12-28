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
- [ ] When the code starts: ship trimmed GeoNames CSVs for the two metro areas, with credit, plus the Madrid barrio hand table ([location data](investigations/location-data-and-stores.md)).
