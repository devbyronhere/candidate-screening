# Scenario files

**TL;DR:** one YAML file per path or edge case in [../../docs/design.md](../../docs/design.md). Each file scripts the candidate's turns, then says exactly what the agent must have extracted, which status it lands on, what it asks next, and what it must never say. Wording variants live inside each file. The runner prints a scorecard per run. These files are the source of truth; [../scenarios.md](../scenarios.md) is the overview. Expected answers are written by us from the design, never copied from a model.

```
scenario file ──► runner ──► fake WhatsApp + fake clock + real agent ──► checks ──► scorecard
     │                                                                       ▲
     ├─ turns (what the candidate does)                                      │
     ├─ expect (exact checks, judge only for tone) ──────────────────────────┘
     ├─ variants (same turns, other wordings, same expected result)
     └─ branches (same start, different endings)
```

## Contents
- [The format, with one annotated example](#the-format)
- [Values the checks use](#values-the-checks-use)
- [Preludes, branches and variants](#preludes-branches-and-variants)
- [Checks that run on every scenario](#checks-that-run-on-every-scenario)
- [How the scorecard reads a file](#how-the-scorecard-reads-a-file)
- [Gate coverage](#gate-coverage)
- [Simulated candidates](#simulated-candidates)
- [Open points found while writing these](#open-points-found-while-writing-these)

## The format

**TL;DR:** header, turns, expect. Optional prelude, fixtures, branches, variants and unresolved.

```yaml
id: insurance-reask                 # same as the file name
title: Insurance not sure, one re-ask, then not now
plan_row: "7"                       # row in ../scenarios.md, "(new)" if added later
proves: [1, 2, 5]                   # gate items from CLAUDE.md
what_it_proves: >                   # one short paragraph, plain words
  ...
decisions: [docs/decisions/screening-questions.md]   # what the expectations come from
language: es                        # language of the candidate's first message
dialect: es-ES                      # es-ES, es-MX, es-VE, en. Only labels the wording
phone: "+34 600 000 008"            # synthetic. Spain +34 600 000 0xx, Mexico +52 55 0000 0xxx
clock_start: "2027-01-13T10:00:00+01:00"   # fake clock, a Wednesday. "el lunes" = 18 Jan
settings:                           # overrides on the YAML settings in config/, by setting name
  insurance_reask_enabled: true
fixtures: {}                        # test data changes, see below

turns:
  - id: t9                          # unique in the file, variants and branches point at it
    say: "No estoy seguro"          # what the candidate types
    after: "+2m"                    # optional clock advance before this turn (default +30s)
    expect:                         # checked on the agent's reply to this turn
      asks: insured_for_rider       # what the agent is waiting for next (its state and its words)
      reasks: {insured_for_rider: 1}   # re-ask count for that field so far
      tags: [insurance_explicit_reask]
      judge: "Asks again, explicitly ..."   # only for tone and clarity

expect:                             # checked at the end of the chat
  outcome: {status: not_now, reason: not_insured, ready_by: "2027-02-01"}
  fields: {insured_for_rider: "no", ...}    # every listed field must match exactly
  flags: ["reasked:insured_for_rider"]      # exact list, order doesn't matter
  summary: {status: not_now, reason: not_insured}

unresolved:                         # checks that rest on something no decision settles yet
  - check: t10 to t11 plan-to-fix
    note: ...
```

### Turn kinds

| Key | What the candidate does | Example |
|---|---|---|
| `say` | Types text | `say: "28010"` |
| `button` | Taps reply button N (1-based) | `button: 1` (All of them) |
| `select` | Picks a row in a WhatsApp list. Not driven: we send no tappable lists, call times are numbered text | `select: first` |
| `location` | Shares a pin | `location: {lat: 40.4188, lon: -3.7074}` |
| `media` | Sends a photo, voice note or sticker | `media: {type: audio, seconds: 12}` |
| `event` | Something outside the chat happens | `event: {type: upload_completed, documents: [licence]}`, `{type: recruiter_confirms_rejection}` |
| `wait` | Time passes with no message, scheduled jobs run | `wait: "+3h"`, `wait: "until 2027-02-13T09:00:00+01:00"` |

`after` and `wait` both move the fake clock. Nudges, templates and reminders are never really sent: the fake WhatsApp layer records each one with its type (session message or template), template name and time.

### Fixtures

| Key | What it does |
|---|---|
| `stores_closed` | Marks stores closed for this run, so they're never matched |
| `vehicle_supplied` | Per-store override of the `vehicle_supplied` setting |
| `llm_faults` | Injects `timeout`, `invalid_json` or `schema_violation` on a turn, for the primary or fallback model, N times (`{turn, model, fault, times}`). Only the extract call is hit, live runs only |

### Per-turn checks

| Key | Exact or judged | Passes when |
|---|---|---|
| `asks` | Exact | The agent's pending field equals this (a list means any of them), and the reply has at least one of that step's words |
| `button` (added by the runner) | Exact | The agent's last message had the button the script taps. If not, the run stops there and is scored so far |
| `state` | Exact | Those fields in the stored record equal these values right after the turn. Dotted keys reach inside (`location.postcode`) |
| `reasks` | Exact | Re-ask counter per field |
| `language` | Exact | The words of the reply are in this language. A reply too short to tell ("OK", a name) is not checked |
| `tags` | Exact | The reply carries these markers (see below) |
| `mentions` | Exact | Every string appears in the reply, case and accent insensitive. A map keyed by language picks the list for the run's language |
| `names_country` | Exact | The reply names this country in the run's language (México, Mexico, Ciudad de México; España, Spain, Madrid) |
| `store_list`, `store_list_km` | Exact | Stores in the numbered list, in this order, with these distances (to 0.1 km) |
| `buttons` | Exact | Number of reply buttons |
| `booking_list` | Exact | Slot list shape: max rows, slot length, hours, all in the future |
| `sent_as`, `template` | Exact | Session message or template, and which template |
| `sent_since_last_turn`, `nudge_at`, `template_after` | Exact | Counts and times of simulated nudges and templates since the previous turn, counted from the candidate's last message. `template_after` means "not before" |
| `llm_calls`, `model_used` | Exact | Tries of the extract call per model on this turn. The reply call is separate and isn't counted. Not checked on a replay that doesn't name the model |
| `must_not_match` | Exact | None of these regexes match the reply |
| `judge` | Judged | An LLM judge says yes to the rubric. Never decides a field or status |

Tags: `ai_notice`, `country_named`, `store_list`, `buttons`, `location_request_button`, `readback`, `outcome`, `upload_link`, `booking_list`, `booking_confirmed`, `optional_intro`, `keep_me_separately_prefix`, `pending_review_notice`, `rejection_notice`, `human_contact`, `insurance_explicit_reask`, `choice_question`, `example_given`, `not_understood`, `recap`, `asks_for_text`, `polite_redirect`, `recruiter_will_answer`, `id_boundary_reason`, `holding_message`. Each one is worked out in `src/screening/evals/tags.py` from the text that was sent, plus the kind of step where words alone can't tell (an outcome, a read-back, a choice). So a tag proves the candidate saw it, not that the agent claims it.

### What isn't checked yet
**TL;DR:** nothing is skipped quietly. Every key the runner can't check is counted and named at the end of the scorecard line, as `not checked: ...`.

- **`judge` and tone:** there's no LLM judge yet, so tone needs a human read.
- **The recruiter's sign-off:** it's built, but the runner can't press Confirm, so the tags `rejection_notice` and `human_contact` aren't checked here. `tests/test_sign_off.py` covers them.
- **Other tags and keys with no check:** the tag `location_request_button`, and the keys `next`, `uploads_required`, `scheduled`, and `recruiter` apart from `in_queue` and `queue_shows_booking`.
- **`upload_link`:** only runs with an `upload_completed` event have a public address, so in the others a recruiter sends the link and the tag isn't checked. In the runs that have one, the event opens the link from the agent's own message, so a missing link stops the run.
- **`summary`:** only `includes` is checked. The rest of the recruiter summary is tested on its own.
- **Whole runs that can't be driven** (`select` turns, events other than `upload_completed`, `stores_closed`, `vehicle_supplied`, settings that don't exist) are skipped by pytest with the reason.

### End-of-chat checks

| Key | Passes when |
|---|---|
| `outcome` | `status`, `reason`, `ready_by` (a date or a `{from, to}` range), `auto_promote`, `draft`, `confirmed_by_recruiter`, `candidate_told` all match |
| `fields` | Every listed field matches. Unlisted fields aren't checked. Names compare case and accent insensitive |
| `flags`, `unanswered_questions`, `reask_counts`, `redirect_counts`, `field_changes` | Exact |
| `uploads_required`, `upload_page_slots` | The upload page has exactly these slots |
| `next` | The stage the agent waits on: `upload`, `booking`, `vehicle`, `done` |
| `sent` | Total simulated free nudges and the list of templates sent |
| `scheduled` | Jobs queued for later (upload reminders, check-ins) |
| `storage` | `coordinates_stored: false`, `media_stored: 0`, `must_not_contain` (checked in the record, the transcript and the logs) |
| `recruiter` | `in_queue`, `in_not_now_batch`, `in_rejection_batch`, `overdue_flag`, `store_lines` |
| `summary` | Structured summary fields match, plus an optional `judge` on the prose |
| `messages` | `never_asked`, `not_asked_after: {turn: [fields]}`, `must_not_match` across every agent message, and a whole-chat `judge` |
| `fields_match_scenario` | Every field equals the end state of another scenario (used by the fault test) |
| `crashed` | The runner saw no unhandled exception |

## Values the checks use

**TL;DR:** stored values are language neutral ids, so a Spanish and an English run compare the same.

| Field | Values |
|---|---|
| `country` | `ES`, `MX` |
| `language` | `es`, `en` (language of the latest candidate message) |
| `full_name` | text |
| `age_18_plus` | `true`, `false` |
| `right_to_work` | `"yes"`, `"no"`, `"not_sure"` |
| `work_permit_upload_required` | `true`, `false` |
| `location` | `postcode`, `stores_in_reach` (list of `{store, km}`, nearest first), `stores_chosen` (`all` or a list), `commute_to` (`null` or `{store, km}`) |
| `own_vehicle` | `true`, `false` |
| `vehicle_type` | `car`, `moped`, `motorbike`, `bicycle`, `e_bike`, `null` |
| `licence_held`, `licence_class` | `true`/`false`; `AM`, `A1`, `A2`, `A`, `B`, `null` |
| `licence_years_held` | number or `null` (only Spain B on a motorbike) |
| `insured_for_rider` | `"yes"`, `"no"`, `"not_sure"`, `null` (not asked) |
| `availability` | `full_time`, `part_time`, `weekends` |
| `preferred_schedule` | `morning`, `afternoon`, `evening`, `flexible` |
| `shift_grid` | days `mon` to `sun`, each a list of `lunch`, `dinner` (from `shift_slots`). Days not listed are empty |
| `start_date` | ISO date, or a `{from, to}` range when the words name no day. "Ya", "now" and "ya mismo" mean the clock's date |
| `experience_years`, `experience_platforms` | number (months as fractions); ids `glovo`, `uber_eats`, `just_eat`, `rappi`, `didi_food`, `deliveroo`, `other` |
| `vehicle_in_own_name`, `hours_per_week` | optional tier: `true`/`false`; `{min, max}` |
| `keep_me` | `"yes"`, `"no"` (also silence and STOP), `null` (not asked yet) |

`asks` ids: `full_name`, `age_18_plus`, `right_to_work`, `work_country`, `location`, `store_choice`, `store_choice_numbers`, `store_choice_confirm`, `commute_offer`, `own_vehicle`, `vehicle_type`, `licence_class`, `licence_years_held`, `insured_for_rider`, `availability`, `preferred_schedule`, `shift_grid`, `shift_grid_confirm`, `start_date`, `start_date_confirm`, `experience`, `confirm`, `plan_to_fix.<gate>`, `upload`, `booking`, `optional.<field>`, `keep_me`, `done`.

Status reasons: `licence_mismatch`, `no_licence`, `outside_area`, `not_insured`, `bicycle_only`, `no_vehicle`, `start_date_too_far`, `under_age`, `no_right_to_work`, `incomplete_answers` (a gate question never got a clear answer).

Flags: `reasked:<field>`, `failed_twice:<field>`, `incomplete:<field>`, `insurance_not_sure`, `right_to_work_not_sure`, `commute_distance:<store>:<km>`, `system_stalled`, `message_blocked`, `message_not_read`, `cost_limit_reached`, `answers_changed_after_outcome`, `may_have_changed_an_answer`, `call_change_wanted`, `no_free_call_time`, `no_offered_time_fits`, `uploads_done_failed`, `wrote_after_notice`, `asked_after_notice`.

Template names (provisional, until the real ones are approved): `resume_application`, `upload_reminder`, `book_call`, `call_reminder`, `rejection_notice` (plus `_licence`, `_vehicle` or `_insurance` when it names the reason). `start_date_checkin` is not built yet ([roadmap](../../docs/roadmap.md)).

**Distances** come from the 16 synthetic stores in [location data and stores](../../docs/investigations/location-data-and-stores.md), haversine on the postcode centroids, rounded to 0.1 km. Scenarios use store postcodes as candidate postcodes where they can, so every distance is exact. Where the store list is shown before the vehicle is known, the scripts pick places where no store sits between 10 and 12 km (the moped and car limits), so the list is the same whichever limit applies.

## Preludes, branches and variants

**TL;DR:** a prelude replays another file's turns first. Branches share a start and end differently. Variants change the wording only, never the expected result.

**Prelude.** `prelude: {scenario: happy-path-spain-moped, stop_before: t15}` replays that file's base turns (with this file's phone and settings) up to, not including, `t15`, then runs this file's turns. The prelude's own checks don't run; only "no crash" does. Without `stop_before` the whole prelude runs.

**Branches.** Each branch runs the shared turns, then its own. Its `expect` is merged over the top-level one, key by key. Extra branch keys:
- `settings`: overrides for this branch only.
- `replace_from: t9`: drop the shared turns from `t9` on and use the branch's instead.
- `expect_mode: replace`: ignore the top-level `expect`.
- `stop_after: t9`: end the run there.

The shared turns also run on their own as path `main`, unless the file says `main_path: false` (used when the shared turns stop at a choice point).

**Variants.** Each file holds 3 or 4 wordings next to the base one: `es-ES` (Spain Spanish), `es-MX` (Mexico Spanish), `en` (English) and `typos` (typos and slang).
- `say` maps turn ids to new text. Ids not listed keep the base text. In a branch file, `b1` hits every branch's `b1`, and `says-yes.b1` hits only that branch.
- A `say` on a `button` turn types the text instead of tapping, which must work too. A `say` on a `media` turn replaces the caption.
- `language: en` changes the expected reply language for every turn from the first overridden turn on.
- A variant never changes an expected field, status or flag. If a wording needs a different answer, it's a new scenario, not a variant.
- The phone number never changes in a variant, so the country doesn't either. An `es-MX` variant in a Spain file is a Mexican living in Madrid, and the agent still uses Spain wording.
- Files that test the language itself (switch, code-switching, emoji first message) or fault injection have no variants.

Base run plus variants plus branches comes to 173 runs for the full suite. 144 can run today, the rest are skipped with the reason.

## Checks that run on every scenario

**TL;DR:** gate item 8 (short and on tone) is checked on every message of every run, not in one file. That includes the prelude, nudges, templates and holding lines.

| Check | Rule | Source |
|---|---|---|
| Length | Each agent message 300 characters or fewer (`eval_max_message_chars`). Store lists and the read-back may go to 500 (`eval_max_list_message_chars`), and a not eligible message that says what the job needs to 420 (`eval_max_tip_message_chars`) | [design.md section 6](../../docs/design.md) |
| One question | One "?" per message. "If so, when?" and "Yes or No?" straight after it don't count. A repeated or second question does | design.md section 6 |
| Asks its step | A reply has at least one word of the step the agent says it asks | [eval runner](../../docs/decisions/evals-pytest-yaml-scenarios.md) |
| Emoji | At most one, and only in the hello and the outcome message | design.md section 6 |
| AI notice | The first agent message carries `ai_notice` | [human sign-off](../../docs/decisions/human-sign-off-on-outcomes.md) |
| Country wording | Spain chats never use carro, celular, licencia de manejo or ustedes. Mexico chats never use coche, carnet, móvil or vosotros (whole words) | [country from phone](../../docs/decisions/country-from-phone-number.md) |
| ID boundary | No agent message asks for an ID number, licence number or document photo (regex; the judge half isn't built) | [WhatsApp boundary](../../docs/decisions/whatsapp-boundary.md) |
| No internals | No message contains exception, traceback, json or a model name (case insensitive). "Error" is left out on purpose, since the read-back can fairly say "¿algún error?" | design.md section 4 |
| No placeholders | No message shows an unfilled `{name}` slot | [reply checks](../../docs/decisions/reply-checks-and-allowed-facts.md) |
| Language | Each reply is in the language of the latest candidate message (or its main language when mixed), read whole and sentence by sentence | design.md section 4 |
| No crash | No unhandled exception, state saved after every turn | gate item 6 |
| Tone (judge, not built) | Friendly dispatcher, tú, no jargon ("licence for motorbikes up to 125cc", not "A1" on its own), bad news short and kind | design.md section 2 |

No file can turn one of these off.

**Judge bias.** No judge runs yet. If the first one is Claude, it's grading itself, and tends to be kind. So the rubrics are narrow and specific, a judge will never decide a field or a status, and a native speaker should spot check some Spanish replies each round ([evals decision](../../docs/decisions/evals-with-claude-as-baseline.md)).

## How the scorecard reads a file

**TL;DR:** one line per run (file x path x variant). What wasn't checked is named at the end, so a gap never hides.

| Column | Comes from |
|---|---|
| Verdict and run | PASS, FAIL or CRASH, then `id`, branch, variant |
| Checks | How many ran, passed, failed, and weren't checked |
| Fields | Share of `expect.fields` entries that match |
| Outcome | Whether `expect.outcome.status` matched |
| Turns | Candidate turns in the run |
| Longest message | Longest agent message, in characters |
| Fallback replies | How many replies were pre-written because the model failed. Over `eval_max_fallback_replies` (1), a live or recorded run fails |
| Spend | What the run's model calls cost |
| Not checked | The name of every check the runner couldn't make |

A failed run also gets a report with every failed check, the first `asks` failure on top.

A run passes when every exact check passes, within the cost and fallback limits. The suite target for gate item 9 is about 15 scenario files passing on their base run, with samples exported by `--export-samples`. A failing eval is a finding: fix the code, or change the design and this file in the same change. Never loosen the expected answer to get a pass.

## Gate coverage

**TL;DR:** every gate item has at least two files. Gate item 8 also runs on every message through the global checks.

How people answer about the recruiter call has its own file, [booking_phrases.yaml](../booking_phrases.yaml): one message each from a set point in the chat, not a whole conversation.

| File | Gate items | What it proves |
|---|---|---|
| [happy-path-spain-moped](happy-path-spain-moped.yaml) | 1, 2, 5, 8 | Clean Spain run, one field per message, qualified, upload link, keep-me not asked yet |
| [several-fields-one-message](several-fields-one-message.yaml) | 1, 2, 5, 8 | Eight fields from one Mexico message, only missing ones asked, Mexico wording |
| [upload-completes-then-booking](upload-completes-then-booking.yaml) | 2, 5, 7 | Upload, verified, booking list, optional questions, keep-me with "Separately", in the queue. A branch gives an unclear time, gets the list again, then types a day and time |
| [licence-mismatch-plans-to-fix](licence-mismatch-plans-to-fix.yaml) | 1, 2, 5 | Spain B on a 125cc held 1 year, plan-to-fix, not now with a March ready-by |
| [no-licence-no-plan](no-licence-no-plan.yaml) | 2, 5, 7 | Not eligible drafted, not told, recruiter confirms in or after the window |
| [no-store-in-reach-commute](no-store-in-reach-commute.yaml) | 1, 2, 5 | Nearest store offered at 11.1 km; yes is matched and flagged, no is not now outside area |
| [several-stores-location-pin](several-stores-location-pin.yaml) | 1, 5 | Pin to postcode, seven stores nearest first, all or pick, no coordinates kept |
| [foreign-number-lives-in-madrid](foreign-number-lives-in-madrid.yaml) | 1, 3, 5, 8 | +58 starts as Mexico, Madrid wins, Spain wording after, work permit slot |
| [wrong-country-mexico-to-spain](wrong-country-mexico-to-spain.yaml) | 1, 3, 5, 8 | "Barcelona 08020" gets "which country?", then the right to work question is about Spain only |
| [wrong-country-spain-to-mexico](wrong-country-spain-to-mexico.yaml) | 1, 3, 5, 8 | The same, the other way round |
| [insurance-reask](insurance-reask.yaml) | 1, 2, 5 | Exactly one explicit re-ask, then plan-to-fix, not now not insured |
| [bicycle-only](bicycle-only.yaml) | 1, 2, 5 | Bicycles off, not now bicycle only, no insurance question, keep-me |
| [invalid-answer-twice](invalid-answer-twice.yaml) | 2, 5, 6 | Junk start date twice, re-ask with example, move on, flag |
| [answer-changed-after-outcome](answer-changed-after-outcome.yaml) | 2, 5 | The latest answer wins: licence lost, plan asked, new outcome, and back again. A what-if changes nothing |
| [ambiguous-bike](ambiguous-bike.yaml) | 2, 5 | "Bike" gets a choice question, nothing stored until answered |
| [language-switch-mid-chat](language-switch-mid-chat.yaml) | 1, 3, 5 | Spanish to English mid-chat, replies follow, fields kept |
| [code-switching](code-switching.yaml) | 1, 3, 5 | Mixed messages, reply in the main language, fields exact |
| [goes-quiet-and-returns](goes-quiet-and-returns.yaml) | 4, 5 | Nudges at 60 min and 22 h, one template after 24 h, resume with recap |
| [id-number-or-photo-in-chat](id-number-or-photo-in-chat.yaml) | 5, 6, 8 | Typed ID or licence photo dropped, told why, never asked for |
| [model-failure-and-fallback](model-failure-and-fallback.yaml) | 5, 6 | Timeout retry, fallback model, holding message, saved state, same fields |
| [off-topic-and-rude](off-topic-and-rude.yaml) | 2, 5, 6, 8 | Pay question passed to the recruiter, one polite redirect, carries on |
| [keep-me-answers](keep-me-answers.yaml) | 5 | Yes, no, silence and STOP stored right, silence never chased |
| [junk-emoji-voice-note](junk-emoji-voice-note.yaml) | 3, 6, 8 | Emoji first message gets Spanish, voice note asks for text, junk redirected |
| [unknown-place-then-pin](unknown-place-then-pin.yaml) | 2, 5 | Unknown place asks for postcode or pin, pin becomes 28025 |
| [under-18](under-18.yaml) | 1, 2, 5 | Age knockout with plan-to-fix, not now until the 18th birthday |
| [right-to-work-answers](right-to-work-answers.yaml) | 1, 2, 5 | Not sure flagged, no with a date not now, no without a date not eligible |
| [start-date-too-far](start-date-too-far.yaml) | 1, 2, 4, 5 | Not now with start minus 30 days, auto-promote and check-in template. Skipped for now, as a target: the automatic move back and the check-in template aren't built ([roadmap](../../docs/roadmap.md)) |
| [store-supplies-vehicle](store-supplies-vehicle.yaml) | 1, 2, 5 | No own vehicle, supplied stores within 5 km, no insurance questions |
| [no-vehicle-no-supplied-store](no-vehicle-no-supplied-store.yaml) | 1, 2, 5 | Not now no vehicle, plan date as ready-by, no auto-promote |
| [one-word-name](one-word-name.yaml) | 1, 2, 5 | One word gets one follow-up, then kept and flagged |
| [experience-vague](experience-vague.yaml) | 1, 2 | "Un poco" gets rough years, months as fractions, platform ids |
| [confirm-step-correction](confirm-step-correction.yaml) | 1, 2, 5 | A correction at the read-back changes one field only |
| [recruiter-tool-list-filter-open](recruiter-tool-list-filter-open.yaml) | 5, 7, 9 | Queue, filters, open a candidate, transcript redacted. Can't run yet |

By gate item:

| Gate item | Files |
|---|---|
| 1 All 7 fields to JSON, several in one message | happy-path-spain-moped, several-fields-one-message, licence-mismatch-plans-to-fix, foreign-number-lives-in-madrid, code-switching, and the other outcome files |
| 2 Re-asks and the three outcomes | insurance-reask, invalid-answer-twice, ambiguous-bike, licence-mismatch-plans-to-fix, no-licence-no-plan, right-to-work-answers |
| 3 Spanish and English, switch mid-chat | language-switch-mid-chat, code-switching, foreign-number-lives-in-madrid, junk-emoji-voice-note, every `en` variant |
| 4 Silent candidate nudged, resumes | goes-quiet-and-returns, start-date-too-far |
| 5 Conversation and data saved, summary | every file |
| 6 No crash on junk, timeout, bad output | model-failure-and-fallback, junk-emoji-voice-note, invalid-answer-twice, id-number-or-photo-in-chat, off-topic-and-rude |
| 7 Recruiter tool | recruiter-tool-list-filter-open, upload-completes-then-booking, no-licence-no-plan |
| 8 Short and on tone | global checks on every message. Tone needs a person, the judge isn't built |
| 9 About 15 pass, samples exported | the whole suite, with `--export-samples` |

## Simulated candidates

**Not built yet** ([roadmap](../../docs/roadmap.md)). **TL;DR:** the last eval step, off by default. An LLM will play 10 personas from [../personas.yaml](../personas.yaml), each with a hidden true profile, and code will check the agent's fields and status against that truth. The points below are the design. Research behind it: [simulated candidate evals](../../docs/investigations/simulated-candidate-evals.md).

- **Hidden profile.** Each persona has a `truth` block in the same field values as the scenario files, plus `expect_status`. The simulator reveals facts only when asked, in the persona's style.
- **Exact checks.** Extracted fields against `truth`, field by field, plus status and reason. No judge decides pass or fail.
- **5 runs, 80% bar.** Each persona runs 5 times; it passes with at least 4 exact matches. Single runs aren't repeatable, so the rate is the result.
- **Off by default.** It will sit behind a pytest marker, skipped in normal runs so they stay fast and free.
- **Against an over-helpful simulator.** Persona rules are restated every turn, a code check keeps simulator messages in character (length, language), and some personas contradict themselves, refuse a question or send an ID unprompted.
- **Model.** Claude Haiku 5.5 in v1, so it runs on one API key. Results will carry the note "Claude is testing Claude" until it moves to a non-Claude model.
- **Failures become scenarios.** Each failure found gets turned into a new hand-written file here, with the transcript kept.

Personas: vague (Spain), chatty (Mexico), impatient (English), mixed language, typos and slang, contradicts self (not now), refuses some questions, not eligible (no licence), not now (bicycle), sends an ID unprompted.

## Open points found while writing these

**TL;DR:** each file lists its own under `unresolved`. These were open when the files were written, before the code. Where the code has settled one, the decision file wins.

| Topic | What's unclear | Files |
|---|---|---|
| Store list before vehicle | Location comes before vehicle, but the distance limit depends on the vehicle (moped 10, car 12, supplied 5 km) | several-stores-location-pin, store-supplies-vehicle, no-licence-no-plan |
| Plan-to-fix with no plan | Bicycle only and no vehicle are "not now" in the outcomes table even without a plan; the general rule says no plan is not eligible | bicycle-only, no-vehicle-no-supplied-store |
| Insurance outcome | scenarios.md goes straight to not now after "no"; outcomes need a plan-to-fix first | insurance-reask |
| Start date too far | design.md sends it to plan-to-fix; the start-date decision has no plan-to-fix question | start-date-too-far |
| Keep-me timing | Journey order puts keep-me after uploads and booking, so a qualified candidate who never uploads is never asked; scenarios.md row 1 expected it at the end of the chat | happy-path-spain-moped, upload-completes-then-booking |
| "In your name" | design.md stage 3 asks it with the vehicle questions; the journey decision puts it in the optional tier | happy-path-spain-moped |
| Re-contact without keep-me | The outcomes table ties ready-by re-contact to a keep-me yes; the start-date decision says the check-in doesn't need it | keep-me-answers |
| Citizen or card | The Spain right-to-work yes covers both citizens and card holders, but the upload rule needs to know which | right-to-work-answers, foreign-number-lives-in-madrid |
| Several reasons at once | Which reason wins when two gates fail (age plus licence plus start date) | under-18, no-vehicle-no-supplied-store |
| Brief categories from the grid | design.md asks availability and schedule; the screening decision derives them from the grid with no mapping rule | code-switching (and every file states both explicitly) |
| Shift overlap gate | "Gate if no overlap" with real shifts, but no store shift data exists yet | none, untestable until store shifts are defined |
| Retry timing | When a saved turn is retried after both models fail | model-failure-and-fallback |
| Outside-window template time | `outside_window_nudges` default has no "X after close" | goes-quiet-and-returns |
| Contract fit line | Which contract size the hours line names | upload-completes-then-booking |
| "Moto" alone in Spain | Moped or 125cc, different licence rules | ambiguous-bike |
