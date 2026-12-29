# Eval scorecard

**TL;DR:** 143 of 144 live runs passed (99%), across 29 scenario files. All 131 runs with an outcome to check ended as they should. The one miss asked two questions in one message. Separately, two Spanish phrases about the call are sometimes misread, but no wrong time was booked. Tone and the recruiter summary aren't checked here.

| | |
|---|---|
| **Date and commit** | 29 Dec 2026, `200f905`. Live runs only, no replays counted |
| **Models** | Claude Haiku 5.5, with Sonnet 5.6 as the fallback |
| **Cost** | $1.66 for the 144 runs, and $0.17 for the booking phrases below with their repeats. A full screening is about 1.6 cents |
| **Length** | A full chat is usually 17 or 18 candidate messages. Someone who says a lot in one message needs 10 |
| **Who grades** | Exact checks in code, against answers we wrote. Claude grades nothing |

**What this covers:** the prompt and the code at `200f905`. The web chat and six code fixes came after it and weren't part of this run. The web chat runs the same agent. The fixes cover the candidate's country and where their documents are, messages still unread when we send call times, a plain yes or no after the call list, and a nationality that needs a permit. None of them changes the prompt.

**Results vary.** The model words things differently each time, and each run was played once. All 4 failures from the round before passed this time.

## How people answer about the call
[96 phrases](../evals/booking_phrases.yaml) in Spain Spanish, Mexican Spanish and English, each read live three times by Haiku 5.5, on the same commit.

| Of 288 answers | |
|---|---|
| Handled as we wanted | 278 |
| Asked again, which is safe | 7 |
| Misread, but nothing booked | 3 |
| Wrong time booked | **0** |

**Known misses.** We read these two phrases 9 more times each, so the rates are out of 12:

| They say | When | Misread | What happens |
|---|---|---|---|
| "al final cualquiera" ("any is fine after all") | They turned every time down, and we've asked how many hours a week they want | 4 of 12 | We take it as their answer about hours, so we don't offer the call times again |
| "la 3 no puedo" ("I can't do 3") | They're looking at the list of times | 2 of 12 | We take it as no time suits them, so we don't ask which other one does |

We're leaving both for now. Nobody gets a wrong call, and a recruiter is already flagged that no time fitted.

- "None of the morning ones, 4 is fine" was asked again all 3 times.
- **The fallback model, tested in an earlier round:** Sonnet 5.6 got 16 of 16 right, each phrase once, with the schema enforced. Those readings aren't recorded.
- **The round before** had the same 96 phrases: 282 handled as we wanted, 6 asked again, none misread. That's the recording CI replays.
- This tests what gets booked, not the wording of the reply.

## How we got here
| Round | Passed |
|---|---|
| First full round, 28 Dec | 39 of 122 |
| Second full round, 29 Dec | 101 of 126 |
| Third, on an earlier commit, 29 Dec | 122 of 125 |
| Fourth, `7772bf8`, 29 Dec | 121 of 125 |
| **Final, `200f905`, 29 Dec** | **143 of 144** |

We changed the checks and added scenarios along the way, so the rounds aren't a like for like comparison. The first two each include one replay of a hand-written recording. The last three are all live.

## The one failure
| Run | What the candidate saw | How bad |
|---|---|---|
| `several-stores-location-pin`, choosing stores, English | Two questions in one message about the right to work: "Are you Spanish, or an EU, EEA or Swiss citizen? If not, do you have a card that lets you work in Spain?" | Clear enough to answer, but breaks our one-question rule |

## Every scenario
| Scenario | Runs | Passed |
|---|---|---|
| ambiguous-bike | 4 | 4 |
| answer-changed-after-outcome | 4 | 4 |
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
| several-fields-one-message | 4 | 4 |
| **several-stores-location-pin** | 8 | **7** |
| under-18 | 4 | 4 |
| unknown-place-then-pin | 4 | 4 |
| upload-completes-then-booking | 7 | 7 |
| wrong-country-mexico-to-spain | 4 | 4 |
| wrong-country-spain-to-mexico | 4 | 4 |
| **Total** | **144** | **143** |

A run is one path through a scenario in one wording: Spain Spanish, Mexico Spanish, English, or typos and slang. What each one proves is in the [scenario README](../evals/scenarios/README.md#gate-coverage).

## What can't run yet
29 of the 173 written runs, waiting on a feature or on the test runner.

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
- In an earlier round, one English chat that passed had a Spanish sentence in it: "Thanks, Lucía. Son puestos en España. Are you 18 or older?" The language check only judged the whole message then. It now reads each sentence too.
- In earlier rounds, a few Spanish questions were missing the opening "¿".

## What replays offline
All 144 runs that can run have a recording in [evals/cassettes/](../evals/cassettes/) and replay in CI, with no key.

- **11 are from this run:** 5 that had no recording, and the 6 behind the [samples](../samples/README.md).
- **133 are from earlier rounds,** and still pass every check on this code. That includes the run that failed live this time.
- We only keep a recording of a run that passed, and never edit one to make it pass.

## Run it again
```bash
uv run pytest evals                                          # replay: free, offline
uv run pytest evals --live -k "happy-path-spain-moped"       # real calls, needs a key, costs money
```
Add `--record-cassettes` to save the calls and `--export-samples` to write the chats to `samples/`.
