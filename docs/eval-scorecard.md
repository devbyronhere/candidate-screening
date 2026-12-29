# Eval scorecard

**TL;DR:** 122 of 125 live runs passed (98%), across 25 scenario files. Every run that should reach an outcome (112 of them) reached the right one. The 3 failures are below in plain words. Tone and the recruiter summary aren't checked here.

| | |
|---|---|
| **Date and commit** | 29 Dec 2026, `243662d` |
| **Models** | Claude Haiku 5.5, with Sonnet 5.6 as the fallback |
| **Cost** | $1.34 for the round. A full chat is about 1.5 cents |
| **Length** | A full chat is usually 17 or 18 candidate messages. Someone who says a lot in one message needs 10 |
| **Who grades** | Exact checks in code, against answers we wrote. Claude grades nothing |

**Results vary.** The model words things differently each time, and each run was played once. Expect a different one or two to fail next time.

## How we got here
| Round | Passed |
|---|---|
| First full round, 28 Dec | 39 of 122 |
| Second full round, 29 Dec, stricter checks | 101 of 126 |
| Checking the fixes, a smaller set | 108 of 114 |
| **Final round** | **122 of 125** |

The two older full rounds each include one replay of a hand-written recording, so their live counts are one lower. The final round leaves it out.

## The 3 failures
| Run | What the candidate saw | How bad |
|---|---|---|
| `under-18`, English | They answered "None" to the experience question. The agent said it hadn't caught that and asked again. Every later answer was then one question behind, which is 5 failed checks from one slip | One extra question. In a real chat they'd just answer again |
| `foreign-number-lives-in-madrid`, English | Two questions in one message: "Which days and times could you work? Full time, part time or weekends?" | Reads fine, breaks our one-question rule |
| `off-topic-and-rude`, Spanish | After a rude message, the agent said it understood the annoyance and only needed their availability. Polite, but our check for a polite redirect didn't recognise the wording | Probably the check, not the agent |

## Every scenario
| Scenario | Runs | Passed |
|---|---|---|
| ambiguous-bike | 4 | 4 |
| bicycle-only | 4 | 4 |
| code-switching | 1 | 1 |
| confirm-step-correction | 4 | 4 |
| experience-vague | 4 | 4 |
| **foreign-number-lives-in-madrid** | 4 | **3** |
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
| **off-topic-and-rude** | 4 | **3** |
| one-word-name | 7 | 7 |
| right-to-work-answers | 10 | 10 |
| several-fields-one-message | 4 | 4 |
| several-stores-location-pin | 8 | 8 |
| **under-18** | 4 | **3** |
| unknown-place-then-pin | 4 | 4 |
| **Total** | **125** | **122** |

A run is one scenario in one wording: Spain Spanish, Mexico Spanish, English, or typos and slang. What each one proves is in the [scenario README](../evals/scenarios/README.md#gate-coverage).

## What can't run yet
33 of the 158 written runs, all waiting on something that isn't built.

| Scenario | Runs | Waiting for |
|---|---|---|
| no-store-in-reach-commute | 8 | The runner can't mark stores as closed |
| no-licence-no-plan, recruiter confirms | 8 | Sign-off in the portal |
| start-date-too-far | 8 | Moving a "not now" to qualified when the date comes round |
| store-supplies-vehicle | 4 | The runner can't set which stores supply a vehicle |
| upload-completes-then-booking | 4 | Upload page and booking |
| recruiter-tool-list-filter-open | 1 | The runner can't drive the portal. [test_web](../tests/test_web.py) covers it instead |

## What isn't checked
- **Tone.** No automatic check, on any run. A person has to read the [samples](../samples/README.md). One thing I noticed: it opens too many messages with "Gracias" and the name.
- **Judged questions,** like "is this reply clear?". They're written in the scenarios, but there's no judge.
- **The recruiter summary.** Unit tests cover it, the evals don't.
- **Real people.** We wrote both the candidate's lines and the expected answers.

## What replays offline
110 of the 122 passing runs are saved in [evals/cassettes/](../evals/cassettes/) and replay in CI, with no key.

The other 12 are all of `no-licence-no-plan` and `invalid-answer-twice`. After this round we changed the not eligible message to fixed wording, so those recordings no longer match. They need recording again. Until then, unit tests cover that path. We never edit a recording to make it pass.

## Run it again
```bash
uv run pytest evals                                          # replay: free, offline
uv run pytest evals --live -k "happy-path-spain-moped"       # real calls, needs a key, costs money
```
Add `--record-cassettes` to save the calls and `--export-samples` to write the chats to `samples/`.
