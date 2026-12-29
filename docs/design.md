# Phase 1 design: WhatsApp screening for Grupo Sazón drivers

**TL;DR:** the candidate messages first on WhatsApp. In one short chat the agent collects the brief's 7 fields, plus age, right to work, vehicle and insurance. It re-asks anything unclear and sorts them into qualified, not now or not eligible. A person confirms every rejection.

**The glance below is the Phase 1 document.** Everything after it is the detail, for when you want the why.

## Process design at a glance

### Stages and branching
| Stage | What happens | If it goes wrong | Status |
|---|---|---|---|
| 1 Hello | Says it's an AI. Picks the language from their first message and the country from their number | No clear language: Spanish | Built |
| 2 Basics | Name, 18 or over, right to work, where they live, which nearby stores | No store in reach: offers the nearest one | Built |
| 3 Vehicle | Own vehicle, type, licence class, insurance | Licence doesn't match the vehicle: "planning to get it?" | Built |
| 4 Work fit | Availability, schedule, days and shifts, start date, experience | Start is over 30 days away: not now | Built. Matching days to each store's real shifts: **[not built yet](roadmap.md)** |
| 5 Confirm | Reads the answers back once | They correct it, and it reads back again | Built |
| 6 Outcome | Qualified, not now or not eligible | See the paths below | Built |
| 7 Upload, verified, booking | Licence photo on a secure page, then pick a call time | Reminders after 24 and 72 hours | Built. Needs a public address for the link |
| 8 Keep my details? | A separate yes or no, silence means no | Never chased | Built. Qualified people get it after booking, opened with "Separately" |

- **The order is a guide.** Give three answers in one message and it skips ahead to what's missing.
- **Fail early, kindly.** A failed must-have gets one "do you plan to fix it?" question straight away. Area and start date don't: area gets "would you commute to the nearest store?", and a late start is simply not now.

### Personality
A friendly dispatcher: quick, warm, direct, and on the candidate's side. Uses "tú" and their first name. Never pretends to be human, and never oversells the job.

### Fields and validation
| Field | Accepted | Must-have? |
|---|---|---|
| Full name | Name and surname. One word: asked once more, then kept and flagged | No |
| Driver's licence | The class must cover their vehicle in their country. "No" with no plan to get one: not eligible | Yes |
| City or zone | Postcode, neighbourhood or pin, within 10 to 12 km of a store | Yes |
| Availability and schedule | Full-time, part-time or weekends. Morning, afternoon, evening or flexible, plus days and shifts | No |
| Experience | Years (0 is fine) and platforms | No |
| Start date | A date or "now", within 30 days | Yes |
| Added by us: age, right to work, vehicle, insurance | 18 or over, allowed to work, a vehicle we can use, cover for deliveries | Yes |

Claude reads the message into JSON. Code decides whether each value is accepted.

### Edge cases
| Case | What the agent does |
|---|---|
| **Stops responding** | Nudges after 1 hour and again 2 hours before WhatsApp's 24 hour window closes. One template after it, then it stops. When they return, it picks up at the next missing answer |
| **Invalid or ambiguous answer** | Invalid: says what it needs with an example, asks again, moves on after 2 failed tries and flags it. Ambiguous ("bike"): offers a choice, never guesses. A must-have left unanswered goes to a recruiter as a draft |
| **Switches language** | Replies in the language of their latest message. Mixed messages get the main one. Nothing is asked twice |

### Qualified and disqualified paths
| Outcome | When | What the candidate hears | What happens next |
|---|---|---|---|
| **Qualified** | Every must-have passes | "You meet the requirements", with a secure upload link | Upload, verified, booked call. With no public address set, a recruiter follows up |
| **Not now** | Fails one but could fix it | What's missing and when to try again | Kept for later if they say yes |
| **Not eligible** | Fails one with no plan to fix it | "A recruiter will review your application", plus what the job needs if it's one thing they can fix. Never a rejection from the AI | Saved as a draft. A recruiter confirms it, and only then is the candidate told, or overturns it |

### Tone and length
- One question per message, under 300 characters (500 for store lists and the read-back, 420 for an outcome that says what the job needs).
- Buttons for short choices. One emoji at most, and only in the hello and the outcome.
- Plain words: "A1 (125cc bike)", not "A1". Spain and Mexico get their own vocabulary.
- Bad news is short, kind and says what's next.

---

# The detail

Each choice links to its decision record in [decisions/](decisions/README.md). This part describes the full design. Where it goes further than the build, the Status column above wins.

## 1. Conversation stages

```
 Candidate taps link or QR ─► 24 h window opens
 1 Hello      AI notice, language from their first message, country from their number
 2 Basics     name, 18 or over?, right to work? (on a permit: proof on upload page)
              where they'll work (neighbourhood, postcode or pin) ─► stores in reach
              ── none in reach? ─► "would you commute to the nearest?"
 3 Vehicle    own vehicle? (always asked; stores that supply one don't need it)
              vehicle type, licence class (+ years held if Spain B on a motorbike)
              ── class doesn't match? ─► plan-to-fix
              own vehicle only: insured for you? (re-ask once if no)
 4 Work fit   availability, schedule, days and shifts, start date, experience
              ── start too far away? ─► not now, with a ready-by date
 5 Confirm    one-line read-back of the answers, "anything wrong?"
 6 Outcome    qualified ─► upload link (licence, + work permit if they said they have one)
                 ─► verified ─► book a recruiter call (numbered times)
              not now ─► what's missing + ready-by date
              not eligible ─► drafted, recruiter confirms, then told
 7 Optional   "two quick optional questions": vehicle in your name, hours a week
 8 Keep me?   separate yes or no question about the talent pool, everyone
```

**[Not built yet](roadmap.md):** checking their days against each store's real shifts, with a plan-to-fix question if nothing overlaps.

Required first, then the call, then optional, then consent ([journey order](decisions/journey-order-booking-and-reprompts.md)). Steps 1 to 6 are the required tier.

Rules for branching:
- **Order is a guide, not a script.** If a candidate gives three answers in one message, the agent takes all three and skips ahead. It only asks for what's still missing.
- **Fail fast on gates, kindly.** A gate fail (age, right to work, vehicle, licence, insurance) triggers one plan-to-fix follow-up straight away, so nobody answers ten questions only to be told no ([screening questions](decisions/screening-questions.md)).
- **One language at a time.** The link on each ad pre-fills the candidate's first message in the ad's language ("Hola, quiero ser repartidor"), and the agent replies in that language. If the first message doesn't show one (an emoji, "hi"), it uses `default_language`, Spanish.
- **Country from the number, stated out loud.** +34 means Spain, +52 Mexico, other codes are mapped by a setting. The agent names the country naturally ("These jobs are in Mexico") so the candidate can correct it, and uses Spain or Mexico wording to match ([country from phone](decisions/country-from-phone-number.md)).
- **Plan-to-fix sorts the outcome.** "Yes, by March" means not now, with a ready-by date. "No" means not eligible, except no vehicle or bicycle only, which is always not now. Either way, the rest of the fields are still collected, since their data is still valuable for the pipeline.

## 2. Personality

A friendly dispatcher, not a recruiter or a bot. Quick, warm, direct, and on the candidate's side.
- Uses their first name once it knows it. Uses tú in Spain and Mexico.
- Says it's an AI in the first message and never pretends otherwise ([human sign-off](decisions/human-sign-off-on-outcomes.md)).
- Doesn't oversell the job. It states the real requirements (each store's real shifts: [not built yet](roadmap.md)), because honest job previews are the best-supported part of the retention research ([schedule-fit check](investigations/schedule-fit-claim-check.md)).
- Off-topic or rude input gets one polite redirect, then the agent carries on with the question.

## 3. Fields and validation

| Field | Accepts | Invalid or unclear means | Gate? |
|---|---|---|---|
| Full name | First name plus at least one surname | One word or obvious junk: ask once for the full name. Still one word: keep it and flag it | No |
| City and zone | A neighbourhood, postcode or location pin, matched to every store within `max_distance_km_by_vehicle` ([store matching](decisions/store-matching-by-distance.md)) | Unknown place: ask for a postcode or pin. None in reach: ask if they'd commute to the nearest store. Only the postcode and matched stores are kept | Yes |
| 18 or over | Yes or no | "No": plan-to-fix asks when they turn 18, a date means not now, none means not eligible ([right to work and age](decisions/right-to-work-and-age.md)) | Yes (`min_age`, 18) |
| Right to work | Yes, No, Not sure. Asked as authorisation, never nationality alone | "Not sure": goes to the recruiter flagged, no knockout. "No": plan-to-fix asks if a permit is on the way. People who say they work on a permit upload proof before a recruiter call (`require_work_permit_upload`) | Yes |
| Own vehicle, then vehicle type | car, moped or motorbike. Bicycle and e-bike only when `bicycles_allowed` is on | "bike": ask which (motorbike or bicycle). No own vehicle is fine if a store in reach supplies one ([vehicle supply](decisions/vehicle-supply-per-store.md)) | Yes, per store (bicycles off by setting) |
| Driver's licence | Yes or no, plus class | Must match the vehicle per country ([licence gate](decisions/licence-gate-by-vehicle.md)) | Yes |
| Years held | Number | Only asked for Spain B on a motorbike, 3+ needed | Yes, in that case |
| Vehicle in your name (optional, after booking) | Yes or no | Recorded for the recruiter | No |
| Hours a week (optional, after booking) | A number or a range | Shown next to the hours their shifts come to | No |
| Insured for you | Yes or no | "No" or "not sure": one explicit re-ask (`insurance_reask_enabled`). Skipped for vehicle supplied stores | Yes, own vehicle stores only |
| Availability | full-time, part-time, weekends | Free text gets mapped to one. If it fits two ("part time, only weekends"), a short choice question asks which, never a guess. The read-back at the end is the confirmation, there's no separate one ([details](decisions/screening-questions.md)) | No |
| Preferred schedule | morning, afternoon, evening, flexible | Plus concrete days and shifts, read back to confirm. Checking them against each store's real shifts: [not built yet](roadmap.md), there's no store shift data | Not today. Designed as yes, if no overlap |
| Experience | Years (0 is fine) and platforms | "a bit": ask for rough years | No |
| Start date | A date, "now" or "whenever" (which means now) | Relative dates ("next Monday") become a real date and get confirmed. Later than `start_date_max_days` means not now | Yes |

The extractor returns one JSON object every turn, with a value per field, plus a list of the words each value came from and how sure it is. Our own validator, not the model, decides whether a value is accepted.

## 4. Edge cases

| Case | What the agent does |
|---|---|
| **Goes quiet mid-chat** | Free nudges inside the window (default: after 60 min of silence, and 2 h before it closes), then one utility template after it. Their reply opens a new window. Which stages get chased, and when, are settings ([journey and re-prompts](decisions/journey-order-booking-and-reprompts.md)). The silence nudge asks the pending question again. On return it picks up at the next missing field, with a one-line recap |
| **Invalid answer** | Says it didn't understand their last answer, asks again with an example ([reply checks](decisions/reply-checks-and-allowed-facts.md)). After 2 failed tries on the same field, it says a recruiter will ask about that, moves on and flags the field. A gate left unanswered counts as not passed: a not eligible draft for the recruiter to decide ([outcomes](decisions/outcomes-and-statuses.md)) |
| **Ambiguous answer** | Asks a choice question ("motorbike or bicycle?"), never guesses on a gate field |
| **Lives in the other country** | Asks which country they want to work in, then asks the right to work for that one ([country](decisions/country-from-phone-number.md)) |
| **Changes an answer after the outcome** | The latest answer wins and the outcome is worked out again, unless a document or a recruiter decision contradicts it ([outcomes](decisions/outcomes-and-statuses.md)) |
| **Switches language** | Replies in the language of the candidate's latest message. Mixed Spanish and English gets a reply in the main language. Stored data is language-neutral |
| **Sends a photo or ID number in chat** | Never opens a file, and cuts the number out before storing the message. Gives a short reason and says documents go through a secure link ([WhatsApp boundary](decisions/whatsapp-boundary.md)) |
| **Asks a question the agent can't answer** | Says a recruiter will answer, and notes it in the summary |
| **Junk, emoji, voice notes** | Voice note: asks for text (for now). Junk: one redirect. Never crashes |
| **LLM times out or returns bad JSON** | Retries once. After 2 failed validations, falls back to `llm_fallback_model`. If reading the message still fails, sends "give me a moment" and saves the turn for retry. If the last retry fails, one line says a recruiter will message them. If only wording the reply fails, the pre-written version of the message goes out ([timeouts and fallback](decisions/model-timeouts-and-fallback.md)) |

## 5. Outcomes

Built: the three outcomes, their messages, verified, booking, the keep-me question, and a recruiter confirming or overturning each draft, with the final notice. **[Not built yet](roadmap.md):** ranking and the verified-first toggle, the not now batch, the morning nudge, and re-contact near the ready-by date. They're marked * below.

| | Qualified, then verified | Not now | Not eligible |
|---|---|---|---|
| When | Passes every gate | Fails a gate, plans to fix it | Fails a gate, no plan to fix it |
| Candidate hears | "You meet the requirements", upload link, then booking once verified | What's missing, ready-by date confirmed | At the end of the chat: "a recruiter will review your answers and get back to you as soon as possible". Once confirmed: "not eligible at this time", what to fix if it's their licence, vehicle or insurance, plus a human contact |
| Recruiter sees | Everyone in the list, filtered by status. Ranked, with a verified-first toggle* | In the list. A batch review* | The drafted notice and reason, one candidate at a time. A WhatsApp nudge each morning* ([human sign-off](decisions/human-sign-off-on-outcomes.md)) |
| Next | Upload reminders at `upload_reminder_hours`, then the recruiter | Re-contact near the ready-by date*, if they said yes to keep me | Nothing, unless they said yes to keep me |

The statuses are in progress, qualified, verified, not now and not eligible ([outcomes and statuses](decisions/outcomes-and-statuses.md)). Every outcome ends with the keep-me question. Qualified people get it after booking, so someone who never uploads isn't asked ([talent pool](decisions/talent-pool-keep-me-question.md)).

At the end, the summary for the recruiter has: status and reason, all fields, flags (re-asked fields, unanswered questions, insurance not sure), ready-by date, and the keep-me answer.

## 6. Tone and length

- **One idea per message, two at most.** Under about 300 characters. Never a wall of text.
- **One question per message** (`max_questions_per_message`).
- **Buttons** for fixed choices with up to 3 options, plain text for longer ones. Stores and call times come as a numbered list. Free text for name, zone and dates.
- **Emoji:** at most one, only in the hello and the outcome.
- **No jargon:** say what a licence covers, not just its letter: "A1 (125cc bike)", not "A1". The same letter differs per country: "A" is any motorbike in Spain and a car in Mexico City.
- **Bad news is short, kind and specific,** with a next step.

The first message, in whichever one language the candidate used (Spanish shown first, it's the default):
```
ES: ¡Hola! Soy el asistente virtual (IA) de Grupo Sazón para el puesto de repartidor. ¿Cómo te llamas? Nombre y apellidos, por favor.
EN: Hi! I'm Grupo Sazón's virtual assistant (AI) for the delivery rider job. What's your full name?
```

Test plan: [evals/scenarios.md](../evals/scenarios.md) has one scenario per path and edge case above, each run in several wordings ([evals decision](decisions/evals-with-claude-as-baseline.md)). A simulated candidate is [not built yet](roadmap.md).
