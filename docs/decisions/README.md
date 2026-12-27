# Decisions

One file per decision. Each starts with "At a glance", then the detail, then what would change it.
Basis is Evidence (linked source), Judgment (our call) or Assumption (a guess with an on-site check). Research behind each decision is in [investigations](../investigations/).

## Process

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Build the core first, behind a 9-point gate](core-first-gate.md) | Nothing extra gets built until the 9 gate points pass | Judgment | Agreed |
| [Claim now, prove later](claim-now-prove-later.md) | Self-declared answers in chat, documents proven later by a person | Judgment | Agreed |

## Channel

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Design the flow around the WhatsApp 24 hour window](whatsapp-first-24h-window.md) | Candidate starts the chat, AI collects everything and hands off inside the window | Evidence + Judgment | Agreed |
| [What stays in WhatsApp and what leaves it](whatsapp-boundary.md) | Conversation in chat, document photos and ID numbers never | Evidence | Agreed |

## Screening flow

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [What the screening asks](screening-questions.md) | 7 brief fields plus vehicle, in your name, insured for you, plan-to-fix follow-ups | Evidence + Judgment | Agreed |
| [Licence class must match the vehicle, per country](licence-gate-by-vehicle.md) | Per-country licence and vehicle table, bicycles off by default | Evidence | Agreed |
| [Outcomes and statuses](outcomes-and-statuses.md) | In progress, qualified, verified, not now, not eligible | Judgment + Evidence | Agreed |
| [Match candidates to stores by straight-line distance](store-matching-by-distance.md) | Neighbourhood, postcode or pin, every store within a max distance per vehicle, offer a commute if none | Evidence + Judgment + Assumption | Agreed |
| [Recruiter portal first, WhatsApp for nudges](recruiter-portal-and-whatsapp.md) | All recruiter work in a mobile web portal; WhatsApp nudges with counts and links only; candidate contact from the company number; masked calls after the gate | Evidence + Judgment | Agreed |
| [Journey order, call booking and re-prompts](journey-order-booking-and-reprompts.md) | Required questions, uploads, book a call, optional questions, consent; tunable nudges inside and after the window | Judgment + Evidence | Agreed |
| [Ask about right to work and age, with proof where it matters](right-to-work-and-age.md) | 18+ and right to work asked in both countries; non-citizens upload proof before a recruiter calls, in both | Evidence + Judgment + Assumption | Agreed |
| [Each store says whether it supplies the vehicle](vehicle-supply-per-store.md) | v1 supplied or not per store, always ask about own vehicle, mixed fleets in the data model for v2 | Evidence + Judgment + Assumption | Agreed (v1) |
| [Infer the country from the phone number, and say it out loud](country-from-phone-number.md) | +34 Spain, +52 Mexico, foreign codes mapped, country stated so it can be corrected | Judgment + Assumption | Agreed |
| [Start date decides "ready soon"](start-date-and-ready-soon.md) | Within 30 days passes, later is not now, moved back automatically near the date | Judgment | Agreed |

## Documents

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Documents arrive through one secure upload page](documents-via-upload-page.md) | One link, one mobile page, a slot per document, no login | Evidence + Judgment | Agreed |
| [Licence photo upload before recruiter contact](licence-upload-before-recruiter.md) | Licence photo required by default, other items admin-chosen | Judgment | Agreed |
| [Document and background checks](onboarding-document-checks.md) | Recruiter signs off every document, AI checks assist after the gate, no criminal or social checks | Evidence + Judgment | Agreed |

## Ranking

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Verified candidates rank higher](verification-in-ranking.md) | Score boost for uploads plus a "verified first" toggle | Judgment | Agreed |

## Legal and consent

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [A person signs off on every negative outcome](human-sign-off-on-outcomes.md) | Recruiter confirms not eligible before telling, batch review for not now | Evidence | Agreed |
| [Ask everyone the keep-me question at the end](talent-pool-keep-me-question.md) | Separate yes or no consent for the talent pool, silence is no | Evidence + Assumption | Agreed |

## LLM and evals

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Which LLM](llm-choice.md) | Haiku 5.5 for the demo, production gated on DPA and eval | Evidence + Judgment | Agreed (demo), proposed (production) |
| [Evals, with Claude as the baseline](evals-with-claude-as-baseline.md) | Three layers, expected answers written by us | Judgment | Agreed |

## Settings

| Decision | In one line | Basis | Status |
|---|---|---|---|
| [Settings live in config, admin panel after the gate](settings-in-config-admin-panel-after-gate.md) | All settings in `config/defaults.py`, no UI in the core | Judgment | Agreed |
