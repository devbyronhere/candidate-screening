# Eval scorecard

**TL;DR:** 121 of 125 live runs passed (97%), across 25 scenario files. Every run that should reach an outcome (112 of them) reached the right one. The 4 failures are below in plain words. Tone and the recruiter summary aren't checked here.

| | |
|---|---|
| **Date and commit** | 29 Dec 2026, `7772bf8`. Live runs only, no replays counted |
| **Models** | Claude Haiku 5.5, with Sonnet 5.6 as the fallback |
| **Cost** | $1.36 for the round. A full chat is about 1.5 cents |
| **Length** | A full chat is usually 17 or 18 candidate messages. Someone who says a lot in one message needs 10 |
| **Who grades** | Exact checks in code, against answers we wrote. Claude grades nothing |

**Results vary.** The model words things differently each time, and each run was played once. Three of the 4 failures passed in the round before, and two that failed then passed now. The fourth, `under-18` in English, failed the same way both times.

**Added after that round (29 Dec):** `upload-completes-then-booking` was played live in its 4 wordings, from the first "hola" to the keep-me question, and is recorded. All 4 passed, so 125 FINAL-RUN recordings replay now. An earlier version, before call times became numbered text, passed 3 of 4: the English one failed on a bug in our own language check, since fixed. These 4 aren't in the numbers here.

**How people answer about the call (29 Dec):** [96 phrases](../evals/booking_phrases.yaml) in Spain Spanish, Mexican Spanish and English, each read live three times by Haiku 5.5.

| Of 288 answers | |
|---|---|
| Handled as we wanted | 282 |
| Asked again, which is safe | 6 |
| Wrong time booked | **0** |

- "None of the morning ones, 4 is fine" and "a las 10:00h" were asked again all 3 times.
- **The fallback model reads them too:** Sonnet 5.6 got 16 of 16 right, each phrase once, with the schema enforced. Those readings aren't recorded.
- **Two rounds before this one** had 70 phrases: 203 of 210, then 206 after a fix. "Actually I can do 3" was read right by Claude but taken for 3 hours a week by our code.
- This tests what gets booked, not the wording of the reply.

## How we got here
| Round | Passed |
|---|---|
| First full round, 28 Dec | 39 of 122 |
| Second full round, 29 Dec | 101 of 126 |
| Third, on an earlier commit, 29 Dec | 122 of 125 |
| **Final code, 29 Dec** | **121 of 125** |

We made the checks stricter along the way, so the rounds aren't a like for like comparison. The first two each include one replay of a hand-written recording. The last two are all live.

## The 4 failures
| Run | What the candidate saw | How bad |
|---|---|---|
| `under-18`, English | They answered "None" to the experience question. The agent said it hadn't caught that and asked again. The script then ran one question behind, so one slip shows as 5 failed checks | **A repeatable miss, not noise:** the last two rounds failed the same way. It costs one extra question |
| `ambiguous-bike`, English | The same thing asked twice in one message: "Is your motorbike insured for deliveries? Does your insurance cover you when you work as a rider?" | Clear enough, but breaks our one-question rule |
| `several-fields-one-message`, Spain Spanish | A Spaniard living in Mexico City wrote "coche", and the agent said "coche" back. In Mexico it should say "carro" | They'd understand. The wrong word for the country |
| `several-stores-location-pin`, choosing stores | The agent listed the three stores they picked and asked "Es lo que quieres?", without the opening question mark. Our check didn't recognise that as a request to confirm | Mostly the check. The missing "¿" is a real slip |

## Every scenario
| Scenario | Runs | Passed |
|---|---|---|
| **ambiguous-bike** | 4 | **3** |
| bicycle-only | 4 | 4 |
| code-switching | 1 | 1 |
| confirm-step-correction | 4 | 4 |
| experience-vague | 4 | 4 |
| foreign-number-lives-in-madrid | 4 | 4 |
| goes-quiet-and-returns | 9 | 9 |
| happy-path-spain-moped | 4 | 4 |
| id-number-or-photo-in-chat | 7 | 7 |
| insurance-reask | 8 | 8 |
| invalid-answer-twice | 4 | 4 |
| junk-emoji-voice-note | 2 | 2 |
| keep-me-answers | 11 | 11 |
| language-switch-mid-chat | 1 | 1 |
| licence-mismatch-plans-to-fix | 4 | 4 |
| model-failure-and-fallback | 1 | 1 |
| no-licence-no-plan | 8 | 8 |
| no-vehicle-no-supplied-store | 4 | 4 |
| off-topic-and-rude | 4 | 4 |
| one-word-name | 7 | 7 |
| right-to-work-answers | 10 | 10 |
| **several-fields-one-message** | 4 | **3** |
| **several-stores-location-pin** | 8 | **7** |
| **under-18** | 4 | **3** |
| unknown-place-then-pin | 4 | 4 |
| **Total** | **125** | **121** |

A run is one scenario in one wording: Spain Spanish, Mexico Spanish, English, or typos and slang. What each one proves is in the [scenario README](../evals/scenarios/README.md#gate-coverage).

## What can't run yet
29 of the 158 FINAL-RUN written runs, waiting on a feature or on the test runner.

| Scenario | Runs | Waiting for |
|---|---|---|
| no-store-in-reach-commute | 8 | The runner can't mark stores as closed |
| no-licence-no-plan, recruiter confirms | 8 | The runner can't press the recruiter's button. [test_sign_off](../tests/test_sign_off.py) covers it instead |
| start-date-too-far | 8 | Moving a "not now" to qualified when the date comes round |
| store-supplies-vehicle | 4 | The runner can't set which stores supply a vehicle |
| recruiter-tool-list-filter-open | 1 | The runner can't drive the portal. [test_web](../tests/test_web.py) covers it instead |

## What isn't checked
- **Tone.** No automatic check, on any run. A person has to read the [samples](../samples/README.md).
- **Judged questions,** like "is this reply clear?". They're written in the scenarios, but there's no judge.
- **The recruiter summary.** Unit tests cover it. The evals only check its call time and hours lines.
- **Real people.** We wrote both the candidate's lines and the expected answers.

**What reading the chats showed, that the checks missed:**
- Too many messages open with "Gracias" and the name.
- One English chat that passed had a Spanish sentence in it: "Thanks, Lucía. Son puestos en España. Are you 18 or older?" The language check only judged the whole message, so one stray sentence got through. It now reads each sentence too.
- A few Spanish questions are missing the opening "¿".

## What replays offline
The 121 FINAL-RUN passing runs were saved in [evals/cassettes/](../evals/cassettes/) and replay in CI, with no key. The one exception is `happy-path-spain-moped` in English, dropped because of the stray Spanish sentence above. The 4 failures aren't saved. We never edit a recording to make it pass.

## Run it again
```bash
uv run pytest evals                                          # replay: free, offline
uv run pytest evals --live -k "happy-path-spain-moped"       # real calls, needs a key, costs money
```
Add `--record-cassettes` to save the calls and `--export-samples` to write the chats to `samples/`.
