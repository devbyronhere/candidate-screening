# Requirements map

TL;DR: every requirement in the [brief](brief.md), where it's designed, where it's built and what proves it. "Built in" and "Proved by" fill in as code lands. A row with no proof isn't done.

## Phase 1: design doc
| Requirement | Designed in | Status |
|---|---|---|
| Conversation stages and branching | [design.md](design.md) | not started |
| Agent personality | [design.md](design.md) | not started |
| Data fields and validation rules | [design.md](design.md) | not started |
| Edge case: candidate stops responding | [design.md](design.md) | not started |
| Edge case: invalid or ambiguous answers | [design.md](design.md) | not started |
| Edge case: switch between Spanish and English | [design.md](design.md) | not started |
| Qualified vs disqualified paths | [design.md](design.md), [outcomes and statuses](decisions/outcomes-and-statuses.md) | decided, not written up |
| Message tone and length | [design.md](design.md) | not started |

## Phase 2: core build
| Requirement | Decision | Built in | Proved by | Gate item |
|---|---|---|---|---|
| Python | (brief) | | | |
| LLM, justified | [LLM choice](decisions/llm-choice.md) | | | |
| Natural dialogue following the design | [design.md](design.md) | | evals | 8 |
| Structured JSON with all fields | [screening questions](decisions/screening-questions.md) | | unit tests, evals | 1 |
| Reject invalid input, ask again | [design.md](design.md) | | evals | 2 |
| Full conversation history | | | unit tests | 5 |
| Save conversations and data | | | unit tests | 5 |
| Post-conversation summary | | | evals | 5 |
| Graceful failures, no crashes | | | unit tests, evals | 6 |
| Recruiter tool to track candidates | [verification in ranking](decisions/verification-in-ranking.md) | | manual check | 7 |

## Bonuses we're doing in the core
| Bonus | Why it's core here | Decision |
|---|---|---|
| Multi-language and code-switching | Client is in Spain and Mexico | [design.md](design.md) |
| Re-engagement | The 24-hour window makes it central | [WhatsApp first](decisions/whatsapp-first-24h-window.md) |
| Guardrails and data privacy | ID data and AI hiring law | [WhatsApp boundary](decisions/whatsapp-boundary.md), [human sign-off](decisions/human-sign-off-on-outcomes.md) |
| Tests and evals | How we prove the gate | [evals](decisions/evals-with-claude-as-baseline.md) |

Other bonuses (voice, RAG, analytics, scheduling, ATS and deployment design) are on [ideas.md](ideas.md), after the gate.

## Deliverables
| Deliverable | Where | Status |
|---|---|---|
| Git repo | this repo | started |
| Process design doc | [design.md](design.md) | not started |
| Demo video, 5 to 10 min (Robert asked for about 5), at least 1 day before the review | link goes here | not started |
| README: setup, architecture, decisions, improvements | [../README.md](../README.md) | skeleton |
| Sample conversations | samples/ | not started |
