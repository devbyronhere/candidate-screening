# Open questions and to-dos

**TL;DR:** what's still undecided, and the work queued behind it. Open now: Byron's review of the technical decisions, the settings file format, and the day-one sandbox test.

## Open questions
| Question | Options or draft | Blocks |
|---|---|---|
| Technical decisions (17, proposed) | Byron reviews them on the technical decisions review page, then they are marked agreed or changed | The build |
| Settings format: YAML files or `config/defaults.py` | The agreed settings decision says `defaults.py`; the proposed [settings decision](decisions/settings-yaml-pydantic.md) says YAML with Pydantic. Pick one, then update the other | The config folder |
| Do our own buttons and lists send from the sandbox? | Day-one test, record the result here ([buttons and lists](decisions/interactive-messages-with-text-fallback.md)) | Whether `interactive_messages_enabled` stays on |

## To-dos
- [ ] When the code starts: ship trimmed GeoNames CSVs for the two metro areas, with credit, plus the Madrid barrio hand table ([location data](investigations/location-data-and-stores.md)).
