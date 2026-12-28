# Ideas

**TL;DR:** Good ideas we're not building yet, sorted by when. Each one names the client problem it solves.

**Rule:** everything here waits until the [9-point gate](decisions/core-first-gate.md) passes. Then build the "After the gate" items in rank order, as time allows before hand-in.

**When:**
- **After the gate:** small, worth doing before hand-in if there's time, ranked 1, 2, 3.
- **v2:** the next build phase, the first iteration with the client.
- **Pilot:** needs something only a live client gives us (real data, Meta verification, legal sign-off).
- **Parked:** no plan yet.

Effort is rough: S (hours), M (a day), L (several days).

| When | Idea | Client problem it solves | Effort | Notes | Link |
|---|---|---|---|---|---|
| After the gate, 1 | Peak-shift fit score: each store sets its busy slots (say Fri to Sun dinner), the recruiter sees "covers 4 of 5 peak shifts at Sazón Centro", and it lifts ranking | Recruiters call the people who cover the shifts the store actually struggles to fill | S to M | Cheapest first pick, because the availability grid already exists, and it ties screening to the client's real staffing need | [screening questions](decisions/screening-questions.md) |
| After the gate, 2 | Masked calls: "Call" makes Twilio ring the recruiter, then bridges to the candidate from a company number | Recruiters on personal phones don't expose their own number | M | Needs a Twilio voice number per country | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| After the gate, 3 | Live queue and callbacks | Qualified people wait and drift off before a recruiter calls | M | Most effort of the three | [queue and callbacks](investigations/queue-and-callbacks.md) |
| After the gate, 4 | Report command: totals for a date range from the turn traces, written to a Markdown file (funnel, check fire rates, fallback rate, cost, time) | Nobody can see how the agent is doing without reading chats | S | Cheap once traces exist; good demo on the eval runs | [turn traces](decisions/turn-traces-and-event-log.md) |
| v2 | Full naturalness judge: run on every scenario and simulated chat, judge with a non-Claude model, and calibrate its scores against a sample rated by people | The v1 judge only covers a subset and is Claude judging Claude, so it may go easy on scripted replies | M | v1 runs a light judge on a subset with exact checks primary | [agent architecture](decisions/agent-architecture-state-machine.md) |
| v2 | Ask two short questions per message (`max_questions_per_message` 2), rolled out as an A/B test on completion time and drop-off | Fewer turns to finish a screening | S | The setting exists, left at 1 in v1; needs real traffic to compare | [agent architecture](decisions/agent-architecture-state-machine.md) |
| v2 | Model-based reply checker for risky stages (outcome and plan-to-fix messages): a small Haiku call that catches paraphrased rejections or promises the word checks miss | Word checks can't catch "no vamos a poder seguir contigo" | S | Only if evals show leaks; adds about a second on those stages | [reply checks](decisions/reply-checks-and-allowed-facts.md) |
| v2 | Weekly recruiter digest on WhatsApp (sign-ups, calls done, conversion versus last week) | Keeps the team pointed at the numbers without opening the portal | S | Totals only | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| v2 | Read-only recruiter WhatsApp assistant ("who's next?", "my calls today") | Quick answers on the go | M | Counts, times and links only, every action stays in the portal | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| v2 | Mixed vehicle fleets per store (counts per vehicle type, updated on placement) | Stores with a few company motos can't say so in v1 | M | Data model ready | [vehicle supply](decisions/vehicle-supply-per-store.md) |
| v2 | AI document pre-checks | Recruiters spend time on blurry, expired or wrong-class licences | M | Builds on the upload page | [document check confidence](investigations/document-check-confidence.md) |
| v2 | Upload to jump the queue | Recruiters want ready people first; candidates want to be seen sooner | S | Builds on the upload page | [verification in ranking](decisions/verification-in-ranking.md) |
| v2 | Full admin panel with an AI-readable change log | Ops can't change settings without a developer, and nobody knows what changed when | L | After the settings exist | [settings decision](decisions/settings-in-config-admin-panel-after-gate.md) |
| v2 | Analytics: a report page in the portal, sent on a schedule, built on the turn traces | Client can't see where candidates drop off | M | Needs a few weeks of data | [turn traces](decisions/turn-traces-and-event-log.md) |
| v2 | Model-written improvement suggestions every N conversations or weekly: reads the worst conversations' traces, proposes prompt or setting changes, a person approves, evals test them | Problems are found by luck, not systematically | M | Needs real volume and a human review step | [turn traces](decisions/turn-traces-and-event-log.md) |
| Pilot | Tune settings automatically from trace data | Defaults are guesses | M | Needs real data and client sign-off | [turn traces](decisions/turn-traces-and-event-log.md) |
| v2 | WhatsApp Flows for structured answers, only where answers are fixed choices (vehicle type, licence class, the availability grid) and never as the only path: the chat answer always works too. Old phones turn out not to be the main risk (about 0.5% to 2% can't render one); error screens, weak data and form abandonment (maybe 10% to 30%) are. Static Flows, 1 to 2 screens, text fallback on failure. Roll out as an A/B test against the text version, measuring response rate, completion and drop-off ([Flows reliability](investigations/whatsapp-flows-reliability.md)) | Typing answers is slower than tapping, and free text can be misread | M | Not in the MVP: the demo runs on the Twilio sandbox, and Flows need a full WhatsApp Business account plus Meta publishing, which we won't wait on. Also the fallback if evals show availability parsing is unreliable. Not for documents | [screening questions](decisions/screening-questions.md), [WhatsApp boundary](decisions/whatsapp-boundary.md) |
| v2 | Ask availability against each store's real shift needs ("Sazón Centro needs Fri dinner, Sat lunch. Which can you do?") | Answers match real demand, so recruiters can book straight away | M | Needs a shift-needs setting per store; messy when a candidate matches several stores | [screening questions](decisions/screening-questions.md) |
| Pilot | WhatsApp calls on the company number (candidate taps call, a recruiter answers in the browser; or business-initiated after permission) | Calls stay on the company number, free when the candidate calls | M to L | Needs Meta business verification and a proof of concept; browser answering is undocumented | [recruiter phones](investigations/recruiter-phones-and-whatsapp.md) |
| Pilot | Lead score tuning | Ranking uses guessed weights | M | Needs pilot data | [lead scoring and city supply](investigations/lead-scoring-and-city-supply.md) |
| Pilot | Consent clarity A/B test | Unclear consent wording | S | Clarity only, after the client's DPO signs off | [talent pool decision](decisions/talent-pool-keep-me-question.md) |
| Pilot | Talent pool re-engagement | New zones or busy seasons need riders fast | M | Needs real people who said yes to keep-me | [talent pool consent](investigations/talent-pool-consent.md) |
| Pilot | Recruiter-picked AI re-engagement | Good leads go cold and nobody has time to chase them | M | Needs real leads to chase | [outcomes and statuses](decisions/outcomes-and-statuses.md) |
| Pilot | RAG FAQ | Candidates ask about pay, shifts and zones | M | Needs the client's FAQ; none was provided | none |
| Parked | Support calls and incentive pay | Some candidates need a person to help them sign up | M | Off by default, needs labour lawyers | [legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md) |
| Parked | Vehicle loan partner | Keen people with no vehicle are lost | L | Needs a partner | [screening questions](decisions/screening-questions.md) |
| Parked | Voice agent | Some candidates prefer to talk, not type | L | Not asked for | none |
