# Features: what it does, why, and what's left out

**TL;DR:** candidates apply on WhatsApp, and that chat feeds a real recruitment platform.
- **For candidates:** no app to install, no website, no form. About [91 to 95% of people online](investigations/channels-whatsapp-vs-sms.md) in Spain and Mexico already use WhatsApp. We assume drivers do too.
- **The chat:** an AI agent screens them in Spanish or English, checks the rules for their country, and books a call for the ones who qualify.
- **For recruiters:** a portal with everyone in one list. A person signs off every "not eligible".
- **Who decides:** code. Claude only reads messages and words replies.
- **For the demo,** a [web chat](#14-web-chat-and-whatsapp) stands in for WhatsApp.

```
Candidate says hello ─► screening chat ─► outcome ─┬─► qualified ─► licence photo ─► call booked
                                                   ├─► not now ─► told what's missing, and when to come back
                                                   └─► not eligible (a draft) ─► a recruiter confirms or overturns
```

| The conversation | After the chat | Under the hood |
|---|---|---|
| [1. Screening chat](#1-the-screening-chat) | [6. Recruiter sign-off](#6-recruiter-sign-off) | [12. Reply checks](#12-reply-checks) |
| [2. Several answers at once, and corrections](#2-several-answers-at-once-and-corrections) | [7. Upload page](#7-upload-page) | [13. When Claude is down](#13-when-claude-is-down) |
| [3. Spanish and English](#3-spanish-and-english) | [8. Call booking](#8-call-booking) | [14. Web chat and WhatsApp](#14-web-chat-and-whatsapp) |
| [4. Rules by country and vehicle](#4-rules-by-country-and-vehicle) | [9. Nudges, and picking up again](#9-nudges-and-picking-up-again) | [15. Settings](#15-settings) |
| [5. Three outcomes](#5-three-outcomes) | [10. STOP and privacy](#10-stop-and-privacy) | [16. Evals and review lenses](#16-evals-and-review-lenses) |
| | [11. Recruiter portal](#11-recruiter-portal) | |

**Looking for what I left out?** Jump to [Not in the demo, and why](#not-in-the-demo-and-why).

# The conversation

## 1. The screening chat
**What it does:** asks for the brief's 7 fields, plus age, right to work, vehicle and insurance. Candidates apply when it suits them, and recruiters stop chasing calls nobody answers.
- **How it works:** Claude reads the message into fields. Code checks each value and picks the next question. Claude words it. An unclear answer is asked again with an example. After two misses it moves on and flags it.
- **Why this way:** a [state machine in code](decisions/agent-architecture-state-machine.md) can be tested and explained. A free-running agent can't.
- **See it:** **Demo chat** in the portal menu, [a full chat](../samples/happy-path-spain-moped-es-MX.md), [`agent/machine.py`](../src/screening/agent/machine.py)
- **Not in it yet:** checking someone's days against each store's real shifts. We don't have the client's shift data.

## 2. Several answers at once, and corrections
**What it does:** takes everything someone says in one message, and lets them change it later. Real people don't answer one question at a time.
- **How it works:** one read fills as many fields as the message has, and the agent only asks for what's missing. It reads everything back before the outcome. If an answer changes after that, the outcome is worked out again.
- **Why this way:** [the latest answer wins](decisions/outcomes-and-statuses.md), unless it goes against a document we hold or a recruiter's decision. Then a recruiter looks.
- **See it:** [seven answers in one message](../samples/several-fields-one-message-typos.md), [`agent/extraction.py`](../src/screening/agent/extraction.py)
- **Not in it yet:** joining quick messages. Three in a row get three replies.

## 3. Spanish and English
**What it does:** replies in the language of the candidate's latest message, with Spain or Mexico wording to match. Nobody has to pick a language.
- **How it works:** Claude spots the language on every message, and code checks the reply came out in it. A switch loses no answers. If the first message doesn't show a language, it's Spanish.
- **Why this way:** answers are stored without a language, so [nothing is asked twice](design.md#4-edge-cases).
- **See it:** [a switch halfway through](../samples/language-switch-mid-chat-base.md), [`agent/wording.py`](../src/screening/agent/wording.py)
- **Not in it yet:** any other language. The portal itself is in English.

## 4. Rules by country and vehicle
**What it does:** checks the licence covers the vehicle, and that a store is close enough. Spain and Mexico have different rules, and a wrong match wastes everyone's time.
- **How it works:** a table says which licence covers which vehicle in each country. An "A" is any motorbike in Spain, and a car in Mexico City. Distance is a straight line, 10 to 12 km depending on the vehicle.
- **Why this way:** [the licence rules](decisions/licence-gate-by-vehicle.md) come from the law, so they're data in config, not something Claude judges. Same for [store distance](decisions/store-matching-by-distance.md).
- **See it:** [a car licence for a motorbike](../samples/licence-mismatch-plans-to-fix-es-MX.md), [`config/licences.yaml`](../config/licences.yaml), [`agent/gates.py`](../src/screening/agent/gates.py)
- **Not in it yet:** real stores. The 16 here are made up, around Madrid and Mexico City.

## 5. Three outcomes
**What it does:** sorts people into **qualified**, **not now** or **not eligible**. Someone who gets their licence in March is a future rider, not a no.
- **How it works:** each must-have passes or fails in code. If a licence is missing, say, the agent asks if they plan to get one. A plan means not now, with a date. No plan means a not eligible draft.
- **Why this way:** [a fixable problem isn't a rejection](decisions/outcomes-and-statuses.md), and it keeps good people for later.
- **See it:** [not now](../samples/licence-mismatch-plans-to-fix-es-MX.md), [not eligible](../samples/no-licence-no-plan-typos.md), [`agent/gates.py`](../src/screening/agent/gates.py)
- **Not in it yet:** writing to "not now" people when their date comes. A recruiter does that today.

# After the chat

## 6. Recruiter sign-off
**What it does:** a person confirms or overturns every "not eligible". Until then, the candidate only hears that a recruiter will review it.
- **How it works:** the recruiter sees the reason and the exact message the candidate will get. Confirm sends it. Overturn needs a reason, and moves them to qualified or not now. If their answers change, it comes back for a new decision.
- **Why this way:** [a person signs off](decisions/human-sign-off-on-outcomes.md) because GDPR limits decisions made only by a machine, and because it's fair.
- **See it:** **To review** in the portal, then Bruno. [`sign_off.py`](../src/screening/sign_off.py)
- **Not in it yet:** undo, and a message when someone is moved to qualified. The recruiter contacts them.

## 7. Upload page
**What it does:** qualified people send their licence photo on a secure page, never in the chat. People on a work permit send that too.
- **How it works:** a secret link opens a mobile page with one slot per document. Every photo is redrawn as a clean JPEG, which drops location data. Once they're all in, the status is **verified** and the link closes.
- **Why this way:** [ID documents don't belong in WhatsApp](decisions/whatsapp-boundary.md). Its policy forbids asking for them, and [one page](decisions/documents-via-upload-page.md) is easier to protect.
- **See it:** the link at the end of a qualified chat, then **Documents** on the candidate's page. [`web/uploads.py`](../src/screening/web/uploads.py)
- **Not in it yet:** checking a photo is genuine. "Verified" means it's in, and a recruiter looks at it.

## 8. Call booking
**What it does:** offers real free times in the chat and books one. No phone tag.
- **How it works:** the candidate picks a number, or answers in their own words. Code compares Claude's reading with what they wrote, and asks again if the two disagree. A reminder goes an hour before.
- **Why this way:** the call comes [straight after the photo](decisions/journey-order-booking-and-reprompts.md), while they're still in the chat.
- **See it:** the **Call** column in the portal, [`agent/booking.py`](../src/screening/agent/booking.py), [`call_desk.py`](../src/screening/call_desk.py)
- **Not in it yet:** recruiters' real calendars, several calls at once, and cancelling in the chat. Today it's one call per half hour in each country.

## 9. Nudges, and picking up again
**What it does:** follows up when someone goes quiet, and carries on from the same question when they're back.
- **How it works:** one nudge after an hour, one more 2 hours before WhatsApp's 24 hour window closes, then one template, then it stops. Uploads get reminders after 24 and 72 hours. Silence never counts as an answer.
- **Why this way:** messages inside the window are close to free, so [the paid one comes last](decisions/journey-order-booking-and-reprompts.md), and only once.
- **See it:** [goes quiet, then comes back](../samples/goes-quiet-and-returns-back-after-window-base.md). In the portal, the **Test clock** jumps a day ahead. [`scheduler.py`](../src/screening/scheduler.py)
- **Not in it yet:** real templates after 24 hours. They're simulated and labelled, because Meta has to approve them first.

## 10. STOP and privacy
**What it does:** STOP ends all messages, even when Claude is down. ID numbers and document photos stay out of the chat.
- **How it works:** code reads a clear STOP, with no model involved. Typed ID numbers are cut out before the message is saved or sent to Claude. Files sent on WhatsApp are deleted unread. Logs hold no names, phone numbers or message text.
- **Why this way:** [the parts that protect people](decisions/logging-security-privacy.md) shouldn't depend on a model being up. Keeping someone's details is [its own yes or no question](decisions/talent-pool-keep-me-question.md).
- **See it:** send `STOP` in a spare demo chat. [`agent/redaction.py`](../src/screening/agent/redaction.py), [`common_answers.yaml`](../config/common_answers.yaml)
- **Not in it yet:** deleting data after 12 months, which has to come before real candidates. There's also no way back in after STOP.

## 11. Recruiter portal
**What it does:** everyone in one list, with status, reason, call time and flags. A recruiter knows who to call without reading every chat.
- **How it works:** filter by status or country, or search by name. On a phone each person is a card with their name and status, and **More information** opens the rest. Each candidate's page has a summary, their details, photos and the whole chat. Code writes the summary from their answers, so it can't make anything up.
- **Why this way:** [one place for the work](decisions/recruiter-portal-and-whatsapp.md), and [simple server pages](decisions/portal-ui-htmx.md) that work on a phone.
- **See it:** log in as `demo`. Seven made-up people are ready once you run `screening-seed`. [`web/pages.py`](../src/screening/web/pages.py), [`agent/summary.py`](../src/screening/agent/summary.py)
- **Not in it yet:** ranking, messaging from the portal, and a daily nudge to recruiters.

# Under the hood

## 12. Reply checks
**What it does:** stops a wrong reply before it's sent.
- **How it works:** code checks each reply for things like invented pay, dates or links, a rejection nobody signed off, and the wrong language. A blocked reply is worded again once, then swapped for a pre-written one.
- **Why this way:** a prompt asks nicely, [code makes sure](decisions/reply-checks-and-allowed-facts.md).
- **See it:** [`agent/checks.py`](../src/screening/agent/checks.py)
- **Not in it yet:** a check on tone.

## 13. When Claude is down
**What it does:** keeps the chat going when Claude fails, and loses no messages.
- **How it works:** every message is saved before Claude sees it. If Haiku fails, it tries once more when that could help, then Sonnet. If neither can word a reply, a pre-written one goes out. If neither can read the message, the candidate hears "give me a moment", and it's tried again after 1, 5 and 15 minutes. After that, a recruiter is flagged.
- **Why this way:** [nobody should be met with silence](decisions/model-timeouts-and-fallback.md).
- **See it:** [the failure tests](../evals/scenarios/model-failure-and-fallback.yaml), [`llm/gateway.py`](../src/screening/llm/gateway.py), [`config/stalls.yaml`](../config/stalls.yaml)
- **Not in it yet:** an alert when several chats fail at once.

## 14. Web chat and WhatsApp
**What it does:** lets you play the candidate in a browser. It stands in for WhatsApp, which is the channel this is built for.
- **How it works:** pick Spain or Mexico and start. Each start is a new candidate. A web message goes through the same agent, checks, nudges and summary as a WhatsApp one. Only the way in and out differs.
- **Why this way:** on our own number, messages arrived and the app answered, but [WhatsApp blocked the replies](decisions/web-chat-for-the-demo.md) and gave no reason. Our best guess is that the business is made up.
- **See it:** **Demo chat** in the portal menu. [`web/chat.py`](../src/screening/web/chat.py) for the page, [`web/webhook.py`](../src/screening/web/webhook.py) and [`twilio_api.py`](../src/screening/twilio_api.py) for WhatsApp.
- **Not in it yet:** WhatsApp switched on. It needs [a real, verified business](decisions/web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs).

## 15. Settings
**What it does:** the client can change how it behaves without touching the code: distances, nudge times, call hours, licence rules and more.
- **How it works:** each setting sits in [config/](../config/) with its value, a one-line reason and a link to its decision. A bad value stops the app at start-up.
- **Why this way:** many defaults are guesses until there's real data, so [guesses are settings](decisions/settings-in-config-admin-panel-after-gate.md). Changes go through Git, so there's always a history.
- **See it:** [`config/nudges.yaml`](../config/nudges.yaml), [every setting in one table](decisions/settings-in-config-admin-panel-after-gate.md#decision), [`settings.py`](../src/screening/settings.py)
- **Not in it yet:** a page in the portal that shows them.

## 16. Evals and review lenses
**What it does:** proves the agent works on messy, realistic chats, and catches it when a change breaks something.
- **How it works:** scripted candidates run through the real agent, each in several wordings. Code compares the result with answers we wrote. In the last live run, 143 of 144 passed. Recorded runs replay for free, with no key.
- **Review lenses:** seven focused AI reviewers, one per concern, run by hand on a pull request. They [write up what they find](../.claude/review/README.md) and post nothing without a yes.
- **Why this way:** [exact checks](decisions/evals-with-claude-as-baseline.md) are easy to trust. A model grading a model isn't.
- **See it:** [the scorecard](eval-scorecard.md), [the scenarios](../evals/scenarios/), or run `uv run pytest evals`
- **Not in it yet:** simulated candidates and a tone judge. We wrote every script, so they only cover what we thought of.

# Not in the demo, and why
**TL;DR:** the core came first. The rest is on the [roadmap](roadmap.md), with a reason and a rough size for each.

### Must-haves before real candidates
| What | Why it isn't here |
|---|---|
| **Deleting data automatically** | The demo only has made-up people. Real ones need it from day one |
| **A data agreement for the model, with EU processing** | Only the client can sign it |
| **A lawyer's check of the rejection wording** | Needs a lawyer in Spain and one in Mexico |
| **WhatsApp on the client's verified number,** with approved templates and delivery status | Needs a real business that Meta can verify |
| **Postgres, a worker and monitoring** | One server is plenty for a demo |

More in [production ready](roadmap.md#1-production-ready-before-a-pilot-with-real-candidates).

### Next features
| What | Why it's next |
|---|---|
| **Recruiters' real calendars** | One call per half hour won't be enough for 13 recruiters |
| **Matching people to each store's shifts** | Shows who covers the hours a store can't fill. Needs the client's shift data |
| **A ranked list, and a daily nudge to recruiters** | The best people get called first |
| **ATS integration** | [Designed](decisions/ats-integration.md), not built. The brief asks for the design only |

More in [next features](roadmap.md#2-next-features).

### Left out on purpose
| What | Why |
|---|---|
| **Voice agent** | A second channel doubles the testing before chat is proven |
| **RAG for questions about the job** | We got no FAQ, and guessing pay or shifts is what the checks block. Questions go to the recruiter |
| **Analytics page** | Every turn is recorded already. A report needs a few weeks of real traffic |
| **Sentiment analysis** | Rude messages get one polite redirect. Spotting frustration is a next feature |
| **AI checks on documents** | A person should look at an ID. AI could help them later, not decide |

More in [later, optional](roadmap.md#3-later-optional).
