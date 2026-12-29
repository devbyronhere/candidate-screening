---
title: Checking every reply before it's sent, and the allowed facts it's checked against
status: agreed
date: 2026-12-28
basis: Judgment
backed_by: [../investigations/claude-api-for-extraction.md, ../investigations/whatsapp-id-document-policy.md]
settings: [reply_checks, reply_max_chars_by_step, public_job_facts, example_date_days_ahead]
---
# Checking every reply before it's sent, and the allowed facts it's checked against

## At a glance
- **Decision:** every reply the model writes is checked by code before it goes out. Each check has a mode: off, shadow (log what it would have blocked, change nothing) or enforce (block, regenerate once, then use pre-written wording). Fourteen checks are enforced, two run in shadow, three were dropped. Invented facts are caught against `allowed_facts`, a set code rebuilds from stored data on every turn.
- **Why:** option A lets the model write freely so replies feel natural (see [agent architecture](agent-architecture-state-machine.md), add-on 6). The checks keep that freedom safe. But checks that are too strict block good, natural replies, so only checks that protect against real harm are enforced.
- **Basis:** Judgment.
- **What would change it:** shadow data showing a shadow check catches real problems (move it to enforce), or an enforced check firing on good replies (loosen it).
- **Agreed:** by Byron on 28 Dec 2026, in the review of add-on 6.

## How a reply is checked
1. The reply call fills a fixed schema, validated by Pydantic: `text`, `asks` (the field ids it asked for), `language`, `acknowledges` (memory item ids it mentioned, like `m7`, the seventh memory item).
2. Code removes room for error before the model writes:
   - **Buttons and lists are built by code** from the step's options. The model only writes the text.
   - **Links are placeholders** (`{upload_link}`), swapped in by code after the checks. The model never types a URL.
   - **The allowed facts go into the prompt** as "the only facts you may mention".
3. Code runs the checks below.
4. On an enforced fail: regenerate once, telling the model gently what to fix ("a little shorter"). On a second fail: send the pre-written message for that step and language, from config.
5. Failures are logged as reason codes only, never message text. Shadow fires are saved in the [turn trace](turn-traces-and-event-log.md), so someone can review whether they were real problems.

```python
reply = await write_reply(context)
problems = check_reply(reply, step, state, allowed_facts)   # enforced checks only
if problems:
    reply = await write_reply(context, fix=problems)
    problems = check_reply(reply, step, state, allowed_facts)
if problems:
    reply = fallback_message(step, state.language)
log_check(step, problems)            # reason codes only
send(reply, buttons=build_buttons(step))
```

## The checks and their modes
| Check | Mode | Why |
|---|---|---|
| Valid schema | Enforce | Nothing works without it |
| `asks` equals the intended step | Enforce | The core of option A's safety: the model can't drift to another step. The goodbye and the upload message ask nothing, so an empty `asks` passes there (29 Dec) |
| Per-step length limit | Enforce | Cheap and clear. A limit per step type, because the read-back and store lists are naturally longer. Counts the message as they get it, code-built lists included, the upload link not (changed 29 Dec: the evals caught outcomes and read-backs over the design's limits) |
| No ID or photo requests in the chat | Enforce | WhatsApp policy ([boundary](whatsapp-boundary.md)). Blocks only requests to send an ID or photo in the chat, or mentions of identity documents (DNI, NIE, CURP, INE). Checked sentence by sentence (29 Dec): a sentence may name a document only if it has the upload link and doesn't also say "here" or "in this chat". So "sube una foto de tu carnet de conducir en este enlace" passes and "mándamela aquí o en este enlace" doesn't. Asking for the ID number itself is always blocked |
| No ID numbers in the reply | Enforce | Echoing a typed DNI would be bad. Runs before links are inserted, so upload tokens can't trigger it |
| No outcome before sign-off | Enforce | A human confirms rejections ([human sign-off](human-sign-off-on-outcomes.md)). Blocks only definite outcome statements ("no has sido seleccionado"), not conditional explanations ("si no tienes A2 todavía, para esta tienda no podrías empezar") or quotes ("me rechazaron en Glovo"). "You're hired" is always blocked |
| Says how documents go (29 Dec) | Enforce | On the upload step only. With a link, the message must contain it. With none, it must say a recruiter will send one. Without this, "qualified" could go out with no next step |
| Names the country (29 Dec) | Enforce | On the first question about where they are, once. The country is a guess from their number, and naming it is how they can correct us ([country from phone](country-from-phone-number.md)). Live runs showed the model often left it out |
| Doesn't ask about the other country (agreed 29 Dec 2026 by Byron) | Enforce | On the right to work question, if the reply names the other country, the question itself has to name the right one and only that, so "Sorry, I asked about Mexico by mistake. Can you work in Spain?" passes. On every step, "estos puestos son en México" is blocked when the jobs are in Spain. "Son en España, no en México" passes (29 Dec), and the second try is told which question to ask, whatever the step. After a switch to Spain, one live reply still asked about Mexico, and a "sí" to it would be stored for Spain |
| Invented money, times, dates, URLs | Enforce | The highest-harm invention: a promised wage or a made-up shift. Money means an amount, in digits or words ("diez euros la hora"). The word "sueldo" alone passes, so "a recruiter will tell you about the pay" isn't blocked (29 Dec, build default, Byron to review) |
| Regenerate, then fallback | Always on | The safety net; the chat never stalls |
| Required step words | Shadow | A backup in case `asks` is wrong. Wide word lists per language and country, and the option labels count ("¿Te dieron A1, A2 o B?" passes). Enforce only if shadow data shows `asks` can't be trusted |
| Language detector | Enforce (was shadow until 29 Dec) | Real slips showed up: recorded chats sent Spanish questions to an English candidate. Blocks a reply labelled with the wrong language, and "¿" or "¡" in an English one. Otherwise it skips under about 40 characters, removes names, places, stores and delivery apps first, and only counts a confident wrong answer. **Each sentence is read on its own too** (29 Dec): two common words of the other language, and more than twice as many as the right one, blocks it (`language_check_sentence_min_words`). "Son puestos en España" had got through in the middle of an English message |
| Other invented numbers | Shadow | High false-positive risk ("dos preguntas", "llevo 2 años") |
| Question-mark count | Dropped | Blocked natural rewording ("¿Tienes carnet? ¿De qué tipo?") and softeners ("¿vale?"). **Nothing covers it at runtime today** (corrected 29 Dec): `asks` is the model's own claim and the judge isn't built. The prompt asks for one question, and the evals fail a run with two. **It stays unblocked** (agreed 29 Dec 2026 by Byron) |
| Spain or Mexico word lists | Dropped at runtime, kept in evals | A Mexican reading "coche" understands it, so the harm is tiny, while false positives ("vale la pena" in Mexico, echoing the candidate's own "carro") and upkeep are real. As an eval check it still guides the prompt |
| `acknowledges` keyword check | Dropped | If the model wrongly claims it acknowledged a remark, the remark just goes unmentioned, a small slip. The tone judge would catch it in evals, but it's not built yet |

All modes live in one setting, `reply_checks`, one entry per check, with the defaults above.

### What code guarantees, whatever the model writes (29 Dec)
**TL;DR:** some things are too important, or too simple, to leave to a check that can only regenerate. Defaults taken in the build, Byron to review.

| Guarantee | How |
|---|---|
| The first message says it's an AI | If the model's text doesn't, code puts the pre-written notice in place of its greeting. Too long with it added: the pre-written message goes instead. "One second…" and "give me a moment" get it too when they come first |
| No placeholder reaches a candidate | The model is offered only the placeholders this step can fill. **The last line:** `send_safely`, the one way out, looks for `{like_this}` in every message, nudges included. If it finds one it sends safe pre-written wording, logs an error and flags the candidate `message_blocked`, since that wording says a recruiter will write |
| An answer we can't use gets a plain "I didn't understand" (agreed 29 Dec 2026 by Byron) | Code sends the whole message: "Perdona, no he entendido tu última respuesta.", the question again, and an example of what to write. In Mexico it's "Perdona, no entendí tu última respuesta.", in English "Sorry, I didn't understand your last answer." A clear answer that only needs a detail (a one-word name, "bike", "un poco") never gets it. After the second miss we move on and a recruiter reviews |
| "I didn't understand" is only said when it's true (29 Dec, build default, Byron to review) | "I don't know yet" gets "No pasa nada." ("No problem."), the question and its example. "Bastante" or "a while" for experience just gets "roughly how long?". "Gracias" after the outcome gets the open question again. Each still counts as a try |
| Examples are ones we could accept (29 Dec, build default, Byron to review) | People copy them. A date is worked out from today (`example_date_days_ahead`), never past `start_date_max_days`. A licence is the first one on the list they're shown. "Do you mean A or B?" uses A and B |
| Giving up on a question is said out loud, once (agreed 29 Dec 2026 by Byron) | After `max_field_attempts` tries, code opens the next message with "No pasa nada, un reclutador te lo preguntará." ("No problem, a recruiter will ask you about that."), then the next question or the read-back. It counts towards the length limit. Not said for the read-back, the keep-me question or "which country?", where there's nothing left for a recruiter to ask |
| The first question after a country switch names the new country (agreed 29 Dec 2026 by Byron) | Code writes it, opening with "Vale, España entonces." ([country](country-from-phone-number.md)) |
| Emoji only in the hello and the outcome, one at most | Code takes out any other. The words are fine without it, so there's no second model call |
| Lists start on their own line | Code adds the line break when the model writes `{stores}` or `{readback}` mid-sentence |
| Consent is asked in the agreed words | The [keep-me question](talent-pool-keep-me-question.md) goes after the model's text, word for word. Goodbyes and the reply to STOP are pre-written too, so nobody is promised a call |
| A question of theirs gets a reply | Code hands the model the questions in their message. If its reply fails the checks, or the message is always pre-written (a not eligible draft), it opens with "Eso te lo dirá un reclutador." The goodbye after STOP doesn't |
| Buttons aren't typed out as well | Choices that go out as buttons aren't handed to the model, except the two in "do you mean A or B?" |
| No upload link yet, no promise of one | With no link configured, the step says so. Both the model and the pre-written wording say a recruiter will send a secure link |

**Why shadow mode, not A/B tests, for guards:** an A/B test would let real bad replies reach half the candidates. Shadow mode runs the check on everyone, changes nothing, and shows how often it would fire and whether those fires were real. A/B tests stay for things that change what the candidate experiences, like two questions per message or WhatsApp Flows ([roadmap](../roadmap.md#2-next-features)).

## Allowed facts
**What it is:** the set of facts the model may mention in this reply. Anything factual in the reply that isn't in the set counts as invented.

**Where the facts come from:**
| Source | Examples |
|---|---|
| Confirmed candidate fields | Ana, 28013, moped, A1, 15 March, 12 to 20 h, Mon and Wed dinner |
| Memory | typed fields, plus each list item's interpretation and time frame ("March 2027", "125cc") |
| The current step | its options (A1, A2, B), button labels, numbers in its wording |
| Settings marked as sayable to candidates | `min_age` 18, `start_date_max_days` 30, and `retention_months` 12 on the step that mentions it |
| Matched stores | names, neighbourhoods, distances worked out by code |
| Booking | the times on offer, as the step's options |
| Dates worked out by code | today, the ready-by date, start date minus 30 days. The model never does date maths |
| The candidate's own messages | numbers only, never money |
| Small counting words | uno to diez, one to ten |
| Client-approved job facts | `public_job_facts`: pay range, contract hours, shift times. Empty by default |

**Why candidate money is excluded:** if a candidate says "me dijeron que pagan 10 €/h", echoing "10 €" sounds like we're confirming the pay. Money only ever comes from `public_job_facts`.

**An approved pay fact allows its own amount, nothing else (29 Dec, build default, Byron to review).** With "9 €/hora" approved, "25 €" is still blocked. The facts also go to the model word for word, so it can say them.

**Why `public_job_facts` is empty by default:** the client gave us no approved pay or shift wording. Until they do, the agent says a recruiter will tell them. It's also a clear demo point: the agent can't promise pay until the client approves the words.

**How the match works:** pull numbers, money, times, dates and URLs from the reply (regex plus a Spanish-aware date parser such as `dateparser`); compare with the set. Numbers and times must match exactly: "3 pm" doesn't count as "15:00", and "4 km" doesn't count as 3.7. Treating those as the same is not built yet. Leftover money, times, dates or URLs are enforced; other numbers are shadow.

**Rebuilt every turn, not maintained:** code builds the set fresh just before each reply call, with `build_allowed_facts(state, step, settings, today, candidate_messages)`.
- **Why:** every source is already stored and always current. A list kept and edited across the chat would have to mirror every change by hand and would drift: a corrected start date, a cancelled booking, a closed store or a changed setting would each leave a stale fact behind. Rebuilt from the truth each time, it's always right.
- **Also:** no extra state to save, update or test, and it takes milliseconds.
- **Kept for debugging:** a snapshot of the set used for each reply is saved in the turn trace, so you can see what a blocked reply was checked against.
- **Quirk:** numbers from the candidate's messages come from the chat that's sent. Past `chat_history_max_messages`, very old ones stop counting; anything important is already in fields or memory.

## How we got here
These are the questions that shaped this decision, kept so the reasoning can be explained later.
1. **"How is this checked in code?"** The first draft listed checks without saying how. Writing them out showed that `asks` and `acknowledges` are the model's own claims, so code needs light cross-checks instead of trusting them.
2. **"What is m7?"** The example claimed an acknowledgement its text didn't contain, which showed why self-reported fields can be wrong.
3. **"Are our guards too strict?"** Byron's example: counting question marks blocks "¿Tienes carnet? ¿De qué tipo?". A sweep found more, the worst being that the ID-photo block would have stopped the agent asking for the driving licence upload, because "carnet" also means driving licence. Each check was rewritten to block only the real harm.
4. **"Are some guards unnecessary?"** Byron asked whether the language detector and the Spain or Mexico word lists were both needed, and suggested making one a setting to test. That led to the off, shadow and enforce modes, three checks dropped and three moved to shadow.
5. **"Where do allowed facts come from, and is the list built every turn or maintained?"** Rebuilt every turn, for the reasons above.
6. **The language check moves from shadow to enforce (29 Dec, default taken in the build, Byron to review).** This page said "enforce if shadow shows real slips". The recorded chats did: an English candidate got Spanish questions. The word lists were too short to notice, so they grew too.
7. **The language check reads each sentence (29 Dec).** A live English reply had "Son puestos en España" in the middle, for two reasons: the prompt gave that sentence as its example whatever the chat's language, and the check counted the whole message, where only "en" was a word it knew. Now every example in the prompt comes in both languages, and the check reads each sentence. Before turning it on we ran it over the 1,525 recorded replies: it flagged one, and that one was a real mix.

## Evals this adds
- **A must-pass set:** natural replies the checks must not block, in `tests/test_checks.py`. A check that blocks one is too strict. This tests the guards themselves.
- Forbidden-content scenarios: pay invented, an ID requested in chat, an outcome before sign-off, a paraphrased rejection (needs the tone judge, which isn't built yet, since word checks can't catch it).
- Watch two numbers in a pilot: how often each check fires, and the fallback rate. Above about 2% means a check is too strict.

## Known limit
Word and pattern checks miss paraphrases: "lo siento, no vamos a poder seguir contigo" implies a rejection without a blocked word. Covered today by the prompt, and by only giving outcome wording once code has a confirmed outcome. The tone judge that would catch it in evals isn't built yet. A small model-based checker for risky stages is a [next feature](../roadmap.md#2-next-features), only if evals show leaks.
