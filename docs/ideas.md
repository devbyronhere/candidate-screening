# Ideas

**TL;DR:** Good ideas we're not building yet. Each one names the client problem it solves.

**Rule:** everything here is parked until the [9-point gate](decisions/core-first-gate.md) passes. Then pick 1 or 2. The first pick is the live queue and callbacks.

Effort is rough: S (hours), M (a day), L (several days).

| Idea | Client problem it solves | Effort | Status | Link |
|---|---|---|---|---|
| Full naturalness judge: run on every scenario and simulated chat, judge with a non-Claude model, and calibrate its scores against a sample rated by people | The v1 judge only covers a subset and is Claude judging Claude, so it may go easy on scripted replies | M | v2. v1 runs a light judge on a subset with exact checks primary | [agent architecture](decisions/agent-architecture-state-machine.md) |
| Ask two short questions per message (`max_questions_per_message` 2), rolled out as an A/B test on completion time and drop-off | Fewer turns to finish a screening | S | v2. The setting exists, left at 1 in v1 | [agent architecture](decisions/agent-architecture-state-machine.md) |
| Masked calls: "Call" makes Twilio ring the recruiter, then bridges to the candidate from a company number | Recruiters on personal phones don't expose their own number | M | First add-on after the gate | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| Weekly recruiter digest on WhatsApp (sign-ups, calls done, conversion versus last week) | Keeps the team pointed at the numbers without opening the portal | S | After the gate. Totals only | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| Read-only recruiter WhatsApp assistant ("who's next?", "my calls today") | Quick answers on the go | M | v2. Counts, times and links only, every action stays in the portal | [recruiter portal](decisions/recruiter-portal-and-whatsapp.md) |
| WhatsApp calls on the company number (candidate taps call, a recruiter answers in the browser; or business-initiated after permission) | Calls stay on the company number, free when the candidate calls | M to L | v2. Needs Meta business verification and a proof of concept; browser answering is undocumented | [recruiter phones](investigations/recruiter-phones-and-whatsapp.md) |
| Mixed vehicle fleets per store (counts per vehicle type, updated on placement) | Stores with a few company motos can't say so in v1 | M | v2, data model ready | [vehicle supply](decisions/vehicle-supply-per-store.md) |
| Live queue and callbacks | Qualified people wait and drift off before a recruiter calls | M | First after the gate | [queue and callbacks](investigations/queue-and-callbacks.md) |
| AI document pre-checks | Recruiters spend time on blurry, expired or wrong-class licences | M | After the gate | [document check confidence](investigations/document-check-confidence.md) |
| Recruiter-picked AI re-engagement | Good leads go cold and nobody has time to chase them | M | Parked | [outcomes and statuses](decisions/outcomes-and-statuses.md) |
| Talent pool re-engagement | New zones or busy seasons need riders fast | M | Parked | [talent pool consent](investigations/talent-pool-consent.md) |
| Upload to jump the queue | Recruiters want ready people first; candidates want to be seen sooner | S | Parked | [verification in ranking](decisions/verification-in-ranking.md) |
| Lead score tuning | Ranking uses guessed weights | M | Parked, needs pilot data | [lead scoring and city supply](investigations/lead-scoring-and-city-supply.md) |
| Full admin panel with an AI-readable change log | Ops can't change settings without a developer, and nobody knows what changed when | L | Parked | [settings decision](decisions/settings-in-config-admin-panel-after-gate.md) |
| Vehicle loan partner | Keen people with no vehicle are lost | L | Parked | [screening questions](decisions/screening-questions.md) |
| Support calls and incentive pay | Some candidates need a person to help them sign up | M | Parked, off by default, needs labour lawyers | [legal note](investigations/legal-ai-act-gdpr-mexico-incentives.md) |
| Voice agent | Some candidates prefer to talk, not type | L | Parked | none |
| RAG FAQ | Candidates ask about pay, shifts and zones | M | Parked, no FAQ provided | none |
| Analytics | Client can't see where candidates drop off | M | Parked | none |
| Consent clarity A/B test | Unclear consent wording | S | Parked, clarity only, after DPO sign-off | [talent pool decision](decisions/talent-pool-keep-me-question.md) |
| Peak-shift fit score: each store sets its busy slots (say Fri to Sun dinner), the recruiter sees "covers 4 of 5 peak shifts at Sazón Centro", and it lifts ranking | Recruiters call the people who cover the shifts the store actually struggles to fill | S to M | First pick after the gate alongside the live queue; cheap because the availability grid already exists | [screening questions](decisions/screening-questions.md) |
| WhatsApp Flows for structured answers, only where answers are fixed choices (vehicle type, licence class, the availability grid) and never as the only path: the chat answer always works too. Old phones turn out not to be the main risk (about 0.5% to 2% can't render one); error screens, weak data and form abandonment (maybe 10% to 30%) are. Static Flows, 1 to 2 screens, text fallback on failure. Roll out as an A/B test against the text version, measuring response rate, completion and drop-off ([Flows reliability](investigations/whatsapp-flows-reliability.md)) | Typing answers is slower than tapping, and free text can be misread | M | Future improvement, not in the MVP: the demo runs on the Twilio sandbox, and Flows would need a full WhatsApp Business account plus Meta publishing, which we won't wait on. Also the fallback if evals show availability parsing is unreliable. Not for documents | [screening questions](decisions/screening-questions.md), [WhatsApp boundary](decisions/whatsapp-boundary.md) |
| Ask availability against each store's real shift needs ("Sazón Centro needs Fri dinner, Sat lunch. Which can you do?") | Answers match real demand, so recruiters can book straight away | M | Needs a shift-needs setting per store; messy when a candidate matches several stores | [screening questions](decisions/screening-questions.md) |
