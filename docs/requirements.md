# Requirements map

**TL;DR:** every item in the [brief](brief.md), where it's built and what proves it. All the core requirements are built. "Proved by" lists only tests and scenarios that check the item.

**How strong is the proof?**
- **Unit tests** run on every push with a fake model. They prove our rules, not Claude's reading.
- **Scenarios** run whole chats. In the final live round, 121 of 125 runs FINAL-RUN passed. Every scenario linked below as proof passed in all its wordings, except several fields in one message and ambiguous bike (3 of 4 each). Details on the [eval scorecard](eval-scorecard.md).
- **139 runs replay** FINAL-RUN on every push, from recorded Claude answers: 120 of those, 12 from three scenarios added since, and 7 upload and booking runs.

## Phase 1: process design
All in [Process design at a glance](design.md#process-design-at-a-glance), with a Built or Not built yet status per stage.

| Requirement | Section | Status |
|---|---|---|
| Conversation stages, order and branching | [Stages](design.md#stages-and-branching) | Done |
| Agent personality | [Personality](design.md#personality) | Done |
| Data fields and validation rules | [Fields](design.md#fields-and-validation) | Done |
| Edge case: stops responding | [Edge cases](design.md#edge-cases) | Done |
| Edge case: invalid or ambiguous answers | [Edge cases](design.md#edge-cases) | Done |
| Edge case: switches language | [Edge cases](design.md#edge-cases) | Done |
| Qualified and disqualified paths | [Paths](design.md#qualified-and-disqualified-paths) | Done |
| Message tone and length | [Tone](design.md#tone-and-length) | Done |

## Phase 2: core build
| Requirement | Built in | Proved by | Status |
|---|---|---|---|
| Python | [pyproject.toml](../pyproject.toml), Python 3.14 | [CI](../.github/workflows/ci.yml): lint, types, tests, migrations | Built |
| LLM, justified | [llm/caller.py](../src/screening/llm/caller.py), [llm/gateway.py](../src/screening/llm/gateway.py) | Reasons in [which LLM](decisions/llm-choice.md). Calls and fallback in [test_caller](../tests/test_caller.py) | Built |
| Natural dialogue following the design | [agent/machine.py](../src/screening/agent/machine.py), [llm/prompts.py](../src/screening/llm/prompts.py), [agent/checks.py](../src/screening/agent/checks.py) | Order: [test_machine](../tests/test_machine.py). Length, one question, wording: checked on every message in the [eval runs](eval-scorecard.md). **Tone isn't proved,** it needs a person to read the [samples](../samples/README.md) | Built |
| Structured JSON with all fields | [agent/extraction.py](../src/screening/agent/extraction.py) | [happy path](../evals/scenarios/happy-path-spain-moped.yaml), [several fields in one message](../evals/scenarios/several-fields-one-message.yaml), [test_caller](../tests/test_caller.py) | Built |
| Reject invalid input, ask again | [agent/machine.py](../src/screening/agent/machine.py) | [test_machine](../tests/test_machine.py), [invalid answer twice](../evals/scenarios/invalid-answer-twice.yaml), [ambiguous bike](../evals/scenarios/ambiguous-bike.yaml) | Built |
| Full conversation history | [store/candidates.py](../src/screening/store/candidates.py), [agent/turn.py](../src/screening/agent/turn.py) | [test_store](../tests/test_store.py), [test_turn](../tests/test_turn.py) | Built |
| Save conversations and data | [models.py](../src/screening/models.py), [store/](../src/screening/store/) | [test_store](../tests/test_store.py) | Built |
| Post-conversation summary | [agent/summary.py](../src/screening/agent/summary.py), written by code after every turn | [test_store](../tests/test_store.py), [test_web](../tests/test_web.py). The evals don't check it | Built |
| Graceful failures, no crashes | [llm/caller.py](../src/screening/llm/caller.py), [stall_retry.py](../src/screening/stall_retry.py) | [test_caller](../tests/test_caller.py), [test_stall_retry](../tests/test_stall_retry.py), [junk input](../evals/scenarios/junk-emoji-voice-note.yaml), [model failure](../evals/scenarios/model-failure-and-fallback.yaml) | Built |
| Recruiter tool | [web/pages.py](../src/screening/web/pages.py), [sign_off.py](../src/screening/sign_off.py) | [test_web](../tests/test_web.py): login, list, filters, summary, transcript. [test_sign_off](../tests/test_sign_off.py): confirm and overturn a draft. Its scenario file can't run yet | Built |

## Bonus features
| Bonus | Built in | Proved by | Status |
|---|---|---|---|
| Multi-language and code-switching | [llm/prompts.py](../src/screening/llm/prompts.py), [agent/checks.py](../src/screening/agent/checks.py) | [test_checks](../tests/test_checks.py), [language switch](../evals/scenarios/language-switch-mid-chat.yaml), [code-switching](../evals/scenarios/code-switching.yaml) | Built |
| Guardrails and data privacy | [agent/checks.py](../src/screening/agent/checks.py), [agent/redaction.py](../src/screening/agent/redaction.py) | [test_checks](../tests/test_checks.py), [test_redaction](../tests/test_redaction.py), [off-topic and rude](../evals/scenarios/off-topic-and-rude.yaml), [ID number in chat](../evals/scenarios/id-number-or-photo-in-chat.yaml) | Built |
| Re-engagement | [agent/nudges.py](../src/screening/agent/nudges.py), [scheduler.py](../src/screening/scheduler.py) | [test_nudges](../tests/test_nudges.py), [test_scheduler](../tests/test_scheduler.py), [goes quiet and returns](../evals/scenarios/goes-quiet-and-returns.yaml) | Built. The template after 24 hours is simulated |
| Tests and evals | [tests/](../tests/), [evals/](../src/screening/evals/) | [CI](../.github/workflows/ci.yml), [scorecard](eval-scorecard.md) | Built. No simulated candidates or tone judge |
| ATS integration design | [ATS integration](decisions/ats-integration.md) | A design, nothing to test | Done, design only as the brief asks |
| Deployment design | [Hosting](decisions/hosting-railway-always-on.md), [path to a pilot](technical-design.md#pilot-upgrade-path), [Dockerfile](../Dockerfile) | No automated check. Steps in the [setup checklist](setup-twilio-and-deploy.md) | Live on Railway since 29 Dec, on the free trial. The demo runs on a web chat, WhatsApp is [off until there's a verified client number](decisions/web-chat-for-the-demo.md) |
| Interview scheduling | [Journey and booking](decisions/journey-order-booking-and-reprompts.md), [booking.py](../src/screening/agent/booking.py) | [test_booking](../tests/test_booking.py), [test_call_reply](../tests/test_call_reply.py), [scenario](../evals/scenarios/upload-completes-then-booking.yaml), [96 phrases](../evals/booking_phrases.yaml) | Built: a fixed list of call times, one reminder. No calendar sync |
| Sentiment analysis | | | Not built, on the [roadmap](roadmap.md) |
| Analytics | Data only: every turn is saved in `turn_trace` | [test_store](../tests/test_store.py) checks the traces | Report not built |
| Voice agent, RAG | | | Parked, reasons on the [roadmap](roadmap.md#3-later-optional) |

## Deliverables
| Deliverable | Where | Status |
|---|---|---|
| Git repository | This repo | Done |
| Process design document | [design.md](design.md) | Done |
| Demo video | [Script](demo-script.md) | To record |
| README | [README.md](../README.md) | Done |
| Sample conversations | [samples/](../samples/README.md) | Done: six chats from the final eval run |
