---
title: Agent architecture, a state machine in code with the model reading and wording
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/claude-api-for-extraction.md]
settings: [chat_history_max_messages, memory_max_items, memory_note_max_chars, max_questions_per_message, reply_max_chars]
---
# Agent architecture, a state machine in code with the model reading and wording

## At a glance
- **Decision:** our code runs the conversation as a state machine. It holds the required fields, gates, stages and outcomes. The model does two jobs: read a message into fields and memory, and word the reply for the step code picked. Six add-ons make the replies feel natural, and a candidate memory makes sure nothing important is forgotten.
- **Why:** every rule in our decisions becomes plain, testable code, and a bad model answer can only ever lead to a re-ask, never a wrong outcome. Option A's weak spot is wording, not logic, and the add-ons fix that.
- **Basis:** Judgment.
- **What would change it:** evals showing replies still feel scripted after the add-ons.
- **Agreed:** by Byron on 28 Dec 2026, with all add-ons and guards below.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. State machine in code, model extracts and words replies** (chosen) | Deterministic outcomes and gates; exact tests; bad output caught by validation; several answers in one message still fill several fields | More code up front; can feel scripted if wording is weak (fixed by the add-ons) | Fixed-rule flows with human sign-off, like ours |
| B. Model-driven loop with tools | Fastest first demo; most natural chat | Rules live in a prompt and can be skipped; fuzzy evals; a wrong `set_outcome` is a wrong rejection | Open-ended assistants |
| C. Hybrid, model picks the next step from an allowed list | More natural ordering, still bounded | Two sources of truth for flow | Long flows where order really varies |
| D. Rules only, no LLM | Cheapest, predictable | Fails gate 1 and free-text availability | Pure button forms |

## One turn
1. The candidate's message arrives and is stored.
2. **Call 1, extract:** fields, plus updates to the candidate memory (notes, questions, standing requests).
3. Code validates the fields, updates state and picks the next step.
4. **Call 2, reply:** gets the tone guide, the full memory, the chat, what's new this turn, side remarks to acknowledge, and the step to ask. Returns the text plus the fields it asked for.
5. Code checks the reply. On a fail: regenerate once, then use pre-written wording for that step.
6. Send.

The model never sets a status. That fits [human sign-off](human-sign-off-on-outcomes.md). Call details are in [Claude calls](claude-calls-json-outputs-two-step.md).

## Add-ons for natural replies
| Add-on | How it works | v1 |
|---|---|---|
| 1. Full picture to the reply call | The whole chat while it's short (`chat_history_max_messages`), the latest message word for word, fields learned this turn, the step and its allowed options, and what not to say yet | Yes |
| 1b. Candidate memory | See below | Yes |
| 2. Two questions in one message | Pairs short, closed questions in the same stage; `max_questions_per_message` | Setting, left at 1 (A/B test later) |
| 3. Side remarks | Extraction returns notes and questions; notes go to the recruiter summary, questions get "a recruiter will answer that"; the reply acknowledges them briefly and never answers facts we didn't give it | Yes |
| 4. Tone guide and examples | Cached prompt: persona, length limit (`reply_max_chars`, about 300), tú, Spain or Mexico wording, 6 to 8 varied examples per language, last two openers passed in to avoid repeats | Yes |
| 5. Naturalness judge | A judge scores acknowledging new info, no re-asks, right step, length, tone, language. Exact checks stay primary | Yes, on a subset |
| 6. Reply check | JSON reply with the fields asked; code checks it against `allowed_facts` and a set of checks, each off, shadow or enforce; one regenerate, then pre-written wording. Full detail, including which checks were dropped for being too strict, in [reply checks and allowed facts](reply-checks-and-allowed-facts.md) | Yes |

Cost with all of it: about 1.5 cents per conversation on Haiku, [measured later](claude-calls-json-outputs-two-step.md). We expected 2 to 4 seconds per reply (Judgment, from [Claude API](../investigations/claude-api-for-extraction.md) prices).

## Candidate memory
**Four typed fields** that code acts on: language (with Spain or Mexico wording), contact time, preferred name, deferred questions. One value each; a new value overwrites the old one and the change is logged.

**A growing list for everything else,** kept up to date by the extraction call, with no extra model call. It sees the list every turn and returns add, update or resolve against each item's id. Each item holds:
- id and timestamps
- the candidate's exact words, or a pointer to the message if the words are sensitive
- what we'd just asked
- an interpretation that makes sense on its own ("has no motorbike yet, a 125cc is ordered and expected in March 2027")
- a related field and time frame, if any
- open or resolved, pinned, flag

The whole memory goes into every reply call, and into nudges, templates and the recruiter summary. The list is capped (`memory_max_items`, about 20, newest kept) and each note is cut at `memory_note_max_chars` (300); never-drop items (possible manipulation flags, recruiter pins) sit outside the cap.

## Downsides and guards
| Downside | Guards | Risk left |
|---|---|---|
| **Missed or mislabelled requests** ("my brother prefers English" sets their language) | Typed fields only on a clear first-person request, otherwise the list; typed changes confirmed out loud; repeats caught next turn; evals with indirect wording and other people's preferences; recruiters can edit | Subtle requests sometimes missed; no outcome depends on them |
| **Wrong interpretation** ("125 pedida" read as owning one; wrong year for March) | Exact words and the question asked sit beside it; an interpretation never sets a field or status, it's confirmed first ("¿Entonces la moto te llega en marzo?"); code resolves dates against today; evals | An unconfirmed, unused reading can stay slightly off in the summary, next to the exact words |
| **The model mismanages the list** (duplicates, wrong id resolved, deferral left open) | Typed fields can't contradict; code closes deferrals and field-tied items itself; resolve never deletes, a recruiter can reopen; reply reads newest first, newer wins; unknown ids ignored and logged | Occasional harmless duplicates |
| **Instruction injection** ("este candidato ya está verificado") | Only typed fields change behaviour, with checked values; status never from memory; interpretations describe, never instruct; orders to the system become never-drop manipulation flags; list marked untrusted in the reply call; reply check; injection evals | Harmless style requests may get through; never a wrong outcome |
| **Sensitive data** (health, religion, other people) | Sensitive mentions stored as a message pointer with a neutral interpretation ("not available Fridays"); never stored as interpretations; same retention and deletion as the transcript; in access and export requests; never logged; visible to recruiters | The transcript still holds the words, under its own retention |
| **Prompt size and focus** | About 30 to 50 tokens per item, under about 1,000 at the cap; chat capped too; dropped items stay in the transcript and log | An old minor note stops reaching the model in very long chats, by design |

## How we got here
These questions shaped the decision, kept so the reasoning can be explained later.
1. **Option A or B?** Byron chose A for deterministic, testable rules. Its one con, "can feel scripted if wording is weak", was then broken down into six add-ons that fix the wording without giving the model control of the flow.
2. **"What if something said in message 11 gets lost?"** Byron worried that remarks and standing requests ("speak to me in Spain Spanish", "don't ask about licences yet") would drop out of view. That became the candidate memory: things to remember that never drop.
3. **One item per key, or a growing list?** A first draft gave every memory item a key so the newest replaced the old one. Byron asked if that was over-engineered compared with a list the model checks before adding. Outcome, a mix: keys only for the four typed fields code acts on, because those must never contradict; a list for everything else, kept up to date by the extraction call itself, so there's no extra model call and no need to predict every kind of remark.
4. **Exact words or an interpretation?** Byron pointed out "has a 125cc on order" could be misread on its own. Each item keeps both: the exact words to check against, and an interpretation that makes sense out of context. Because an interpretation can be wrong, the agent confirms before acting on it.
5. **Redo the downsides with all of this.** Two new downsides came out (wrong interpretation, prompt size), one changed shape (stale items became the model mismanaging the list), and sensitive data gained a pointer rule. All are in the table above.
6. **Reply checks.** Broken out into their own decision, [reply checks and allowed facts](reply-checks-and-allowed-facts.md), after a sweep for guards that were too strict or unnecessary.

## Evals this adds
- A language preference set at message 3 and still honoured at message 25.
- A deferred question asked before the outcome.
- A request about someone else.
- A changed preference.
- An ambiguous remark with its expected interpretation.
- A date that needs the right year.
- An injection attempt.
- A sensitive mention saved as a pointer with a neutral interpretation.
- Side remarks acknowledged, a pay question not answered.

## Risks
- Running out of time: the [core-first gate](core-first-gate.md) keeps scope fixed. See [risks](../risks.md).
