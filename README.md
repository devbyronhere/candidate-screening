# candidate-screening

**TL;DR:** candidates apply on WhatsApp, and that chat feeds a real recruitment platform.
- **For candidates:** no app to install, no website, no form. About [91 to 95% of people online](docs/investigations/channels-whatsapp-vs-sms.md) in Spain and Mexico already use WhatsApp. An AI agent screens them in Spanish or English. If they qualify, they send a licence photo on a secure page and book a call.
- **For recruiters:** a portal with everyone in one list, each with a summary and the whole chat. They confirm every rejection.
- **Under the hood:** code makes every decision. Claude only reads messages and words replies.
- **For the demo,** a [web chat](docs/decisions/web-chat-for-the-demo.md) stands in for WhatsApp.

**New here?** Start with the [features](docs/features.md): what each part does, why, and what's left out. The [docs guide](docs/README.md) points to everything else.

**The problem** ([brief](docs/brief.md), fictional client): about 1,000 applications a week, 60% of candidates don't answer calls, and 80% of recruiter time goes to people who don't qualify. So the candidate starts the chat, and the screening happens before a recruiter spends a minute.

## Read these 3 things in under 20 minutes
1. [Features](docs/features.md): the whole product, no code needed (10 min)
2. [Process design at a glance](docs/design.md#process-design-at-a-glance): the conversation, the rules and the edge cases (4 min)
3. [Sample conversations](samples/README.md): six chats, start with the first two (3 min)

**Here for the code?** Open [`agent/turn.py`](src/screening/agent/turn.py), one turn from message to reply, then [`agent/gates.py`](src/screening/agent/gates.py), how an outcome is decided.

Got longer? [Requirements map](docs/requirements.md) shows where each brief item is built and tested. [Why we chose it](docs/why-we-chose.md) has every decision with its reason.

## What's built
| Part | Works today | Designed, not built |
|---|---|---|
| **Screening agent** | All 7 brief fields plus age, right to work, vehicle and insurance. Several answers in one message, re-asks, corrections, language switches. STOP works even when Claude is down | Matching against each store's real shifts |
| **Outcomes** | Qualified, not now (with a date), not eligible (a draft, told only once a recruiter confirms). Worked out again if an answer changes later | Moving "not now" people back by themselves near their date |
| **After qualifying** | A secure upload page for the licence photo, "verified" once it's in, then a recruiter call booked in the chat, with a reminder | Changing or cancelling a call in the chat, several calls at once |
| **Web chat and WhatsApp** | The demo runs on a [web chat](docs/decisions/web-chat-for-the-demo.md) in the portal. WhatsApp through Twilio is the production channel, off for the demo: buttons with a text fallback, catch-up for missed messages | Real templates after 24 hours: these are simulated and labelled. Showing when a sent message never arrived |
| **Silent candidates** | Two free nudges, then one template, then stop. They resume where they left off. Upload and booking are chased too. Silence never counts as an answer | Check-ins with "not now" people |
| **Recruiter portal** | Login, list with call times, filters, name search, summary, uploaded photos, transcript. Confirm or overturn each not eligible draft, and decide again if an answer changes | Ranked queue, daily WhatsApp nudge to recruiters |
| **Evals** | 33 scripted scenarios in several wordings, exact checks, replay with no key. 29 run today, 4 wait for features or runner support | Tone judge, simulated candidates |

**Eval result: 143 of 144 live runs passed** (29 Dec), and all 131 outcomes checked were right. The one failure and what isn't checked are on the [scorecard](docs/eval-scorecard.md).

## Run it locally
You need [uv](https://docs.astral.sh/uv/). It installs Python 3.14 for you.

```bash
uv sync                  # install
uv run pytest            # unit tests and eval replay: no key, no network
uv run pytest evals      # just the evals, with a scorecard

# Seven made-up candidates, so the portal has something to show
PHONE_HASH_KEY=$(openssl rand -hex 32) uv run screening-seed

# The portal, with throwaway keys. Open http://localhost:8000
SESSION_SECRET=$(openssl rand -hex 32) PHONE_HASH_KEY=$(openssl rand -hex 32) uv run screening-serve
```

- **Log in as `demo`.** The password comes with the hand-in notes, never in the repo. Use Chrome or Firefox: Safari may refuse the secure cookie on plain `http://localhost`.
- **Try the sign-off:** open **To review**, confirm Bruno and overturn Nuria.
- **The seven candidates are scripted.** The rules, flags and summaries are the real code. Claude isn't called, so the replies are the plain pre-written ones. For Claude's wording, open the [samples](samples/README.md).

**To chat with it yourself,** all you need is a Claude key. No Twilio account:

```bash
export ANTHROPIC_API_KEY=<your key>
PUBLIC_BASE_URL=http://localhost:8000 SESSION_SECRET=$(openssl rand -hex 32) PHONE_HASH_KEY=$(openssl rand -hex 32) uv run screening-serve
```

1. Log in as `demo` and open **Demo chat**.
2. Pick Spain or Mexico and start. Each start is a new candidate, with a card in the portal.
3. Say `Hola` or `Hi`, and answer the way a real person would. Use made-up details. For the upload page, any made-up picture works.
4. Too quiet? Jump ahead with the **Test clock** at the top of the page, and the nudges turn up in the chat.

| Variable | What it's for |
|---|---|
| `SESSION_SECRET` | Signs the login cookie. Required, 32 characters or more |
| `PHONE_HASH_KEY` | Hashes each candidate's phone number, so the same phone finds its chat, and signs the upload links. Required. Keep the same one for a database |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | WhatsApp only. Set both, or neither: the web chat and portal work without them |
| `ANTHROPIC_API_KEY` | Claude, for live chats and live evals |
| `PUBLIC_BASE_URL` | This app's address, like `https://name.up.railway.app`, or `http://localhost:8000` on your laptop. Turns on the upload link. Without it, the chat says a recruiter will send one |

Live evals make real calls and cost money, so keep them narrow: `uv run pytest evals --live -k <scenario>`. More in the [scenario README](evals/scenarios/README.md).

**How changes get reviewed:** seven focused reviewers, one per concern (correctness, security, data, model calls, conversation, tests, conventions). In a Claude Code session here, run `/review-lenses <PR number>`. It writes up findings and posts nothing unless you say so ([how it works](.claude/review/README.md)).

## Architecture
One FastAPI service: web chat, WhatsApp webhook, agent, scheduler, upload page and portal in one process, with SQLite.

```mermaid
flowchart LR
  C[Candidate on WhatsApp<br>through Twilio] --> I[Store the message]
  D[Demo web chat<br>stands in for now] -.-> I
  I --> E[Claude reads<br>message to JSON]
  E --> S[Code decides<br>fields, gates, next step]
  S --> R[Claude words<br>the reply]
  R --> K[Code checks<br>the reply]
  K --> O[Reply goes back<br>the way they wrote]
  S <--> DB[(SQLite)]
  N[Scheduler<br>nudges, retries] --> O
  N <--> DB
  U[Upload page] --> DB
  DB <--> P[Recruiter portal]
```

- **One agent, two ways in.** WhatsApp is the real channel, switched off for the demo. The web chat runs the same code from "Store the message" on.
- **Store first, answer later.** The message is saved and acknowledged at once. The turn runs in the background, so a slow model never loses a message.
- **Two Claude calls per turn, code in between.** The model never picks the next step or sets a status.
- **A failure ladder.** Haiku, one retry where a retry could help, then Sonnet, then pre-written wording. If neither model can read the message, it's retried later, then flagged for a recruiter.
- **`agent/` has no web or database code** ([src/screening](src/screening/)), and a test enforces it.
- **Every tunable value sits in [config/](config/)** with a reason and a link to its decision.

More in the [technical design](docs/technical-design.md).

## The 6 decisions that matter most
1. [A state machine, not a free-running agent](docs/decisions/agent-architecture-state-machine.md): the model never picks the next step or an outcome, so every rule can be tested.
2. [The candidate messages first](docs/decisions/whatsapp-first-24h-window.md): that opens WhatsApp's 24 hour window, so there are no cold calls and no templates to start.
3. [A person signs off every "not eligible"](docs/decisions/human-sign-off-on-outcomes.md): the agent only drafts it, because of GDPR and basic fairness.
4. [No ID numbers or document photos in the chat](docs/decisions/whatsapp-boundary.md): typed ID numbers are removed before they're stored or sent to Claude.
5. [Code checks every reply before it goes out](docs/decisions/reply-checks-and-allowed-facts.md): invented pay, dates or links get blocked.
6. [Fixable fails become "not now"](docs/decisions/outcomes-and-statuses.md): "I'll have my licence in March" is a future rider, not a no.

## Why Haiku 5.5, with Sonnet 5.6 behind it
- **The job is small:** read a short message into fields, word a short reply. Code does the reasoning, so a fast, cheap model is enough.
- **Cost:** about 1.6 cents a screening, measured on live eval runs. Reading every message with Sonnet would make it about 32 cents, some 20 times more.
- **Sonnet is the safety net.** It steps in when Haiku times out, is overloaded, refuses or returns bad JSON.
- **The catch:** our extraction schema is too big for Haiku to enforce, so it goes in the prompt and code validates the answer. Sonnet gets it enforced ([how we call Claude](docs/decisions/claude-calls-json-outputs-two-step.md)).
- The model is one config line. Production depends on the client's cloud and data terms ([which LLM](docs/decisions/llm-choice.md)).

## Bonus features
| Done | Where |
|---|---|
| Multi-language and code-switching | [design](docs/design.md#4-edge-cases) |
| Guardrails and data privacy | [reply checks](docs/decisions/reply-checks-and-allowed-facts.md), [WhatsApp boundary](docs/decisions/whatsapp-boundary.md) |
| Re-engagement | [nudges](docs/decisions/journey-order-booking-and-reprompts.md) |
| Booking a recruiter call | [journey](docs/decisions/journey-order-booking-and-reprompts.md) |
| Tests and evals | [tests/](tests/), [scenarios](evals/scenarios/README.md) |
| ATS integration, design only | [Fountain through an outbox](docs/decisions/ats-integration.md) |
| Deployment design | [hosting](docs/decisions/hosting-railway-always-on.md), [path to a pilot](docs/technical-design.md#pilot-upgrade-path) |

**Parked on purpose:**
- **Voice:** a second channel doubles the testing before chat is proven.
- **RAG:** no FAQ was provided, and inventing job facts is what the guardrails block.
- **Analytics:** every turn is traced already, but a report needs real traffic to mean anything.
- **Recruiters' own calendars:** calls book into a fixed list of times per country, with no calendar sync.
- **Sentiment analysis:** rude messages get one polite redirect. Spotting frustration is on the roadmap.

## Top 5 improvements
From the [roadmap](docs/roadmap.md), in the order I'd do them:
1. **Data protection, before any real candidate:** delete data when its keep period ends, sign model and hosting agreements, and have a lawyer check the rejection wording.
2. **WhatsApp on a verified client number,** with approved templates and the code to send them, delivery status, and retries for failed sends.
3. **Real recruiter calendars:** several calls at once, and changing or cancelling one in the chat.
4. **Postgres, a worker and monitoring,** in that order.
5. **Faster reviews:** a daily WhatsApp nudge to recruiters, so they confirm while the notice is still free.

## Scaling to 10K candidates a week
- **Load is modest.** 10K chats x about 18 messages x 2 Claude calls is around 36 calls a minute on average. Peaks will be much higher, so I'd load test.
- **Claude is the small bill:** about $160 a week. Twilio at $0.005 a message is about $900 for the replies alone, before Meta's own fees.
- **What breaks first is the single process.** SQLite, the in-app scheduler and the in-memory lock per candidate all assume one server.
- **The fix, in order:** Postgres, photos in a bucket, then a queue with workers that keeps each candidate's messages in order. The agent code doesn't change.
- **People are the real limit.** 13 recruiters need several calls bookable at once, a ranked queue and quick sign-offs more than they need faster servers.

## Known limitations
- **The demo isn't on WhatsApp.** In our live test on 29 Dec messages arrived and the app answered, but WhatsApp blocked the replies (Twilio error 63051, sender or account locked). Meta gave no reason. Our best guess is that the business is made up. So the demo runs on a web chat, and WhatsApp waits for a real, verified client ([what going live needs](docs/decisions/web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs)).
- **The portal can't show a failed delivery.** "Sent on WhatsApp" means Twilio accepted the message, not that it arrived.
- **One call at a time per country.** Each half hour can be booked once in Spain and once in Mexico, however many recruiters are free. Candidates can't cancel a booked call in the chat: a recruiter is flagged.
- **Moving someone to qualified doesn't message them.** A recruiter who does it in the portal has to phone.
- **STOP is final.** There's no way back in by chat, and a "message not read" flag can't be cleared in the portal.
- **A sign-off has no undo.** A recruiter can only decide again once the candidate changes an answer or writes back. A notice that fails or is cut off waits in To review for a recruiter to send it again: nothing retries it automatically.
- **The contact address in the rejection notice is made up** (`rejection_contact_email`). Set a real one, and have a lawyer check the wording, before real candidates.
- **The upload link needs `PUBLIC_BASE_URL`.** Without it the journey stops at "qualified": the agent says a recruiter will send a link, and nothing in the portal sends one.
- **Nobody checks that a photo is genuine.** "Verified" means the documents are in. A recruiter looks at them. Someone who only says "yes" or "not sure" to right to work uploads no proof of it, so the recruiter checks on the call.
- **No real conversations yet.** We wrote the scenarios and the expected answers ourselves.
- **Templates are simulated,** because Meta hasn't approved any of ours and the code to send them isn't built. The transcript labels them. Turning `simulated_templates` off stops the app at start-up.
- **Failed WhatsApp sends aren't retried,** only recorded and shown as "Not sent".
- **Data isn't deleted automatically yet,** so use synthetic data only.
- **Neighbourhoods and stores cover the Madrid and Mexico City areas only,** where the made-up stores are. Someone in Barcelona is told how far the nearest store is and asked if they'd travel. If not, the result is not now, outside the area. From a number we read as Mexican, "Barcelona" first gets "Spain or Mexico?".
- **Login is demo-grade.** Any login can open and write in any web chat. Single sign-on is the upgrade for a real client.
