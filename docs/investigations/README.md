# Investigations

**How to use this folder:** read this index first. Each row gives the answer in one line. Open a note only when you need the reasoning or the sources. Every note starts with a five-line "At a glance" block.

Desk research done on Sat 26 Dec 2026, public sources only. Legal notes are not legal advice. "On-site needed" means the answer rests on something only the client, a lawyer or a provider can confirm; those steps are collected in [../on-site-checks.md](../on-site-checks.md).

Strength: **Strong** (primary source says it directly), **Moderate** (good sources, some gaps), **Weak** (little public evidence, mostly reasoning).

## Channel
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Channels, WhatsApp vs SMS vs others](channels-whatsapp-vs-sms.md) | Which channel should candidates in Spain and Mexico use, and what does the 24-hour window mean for the flow? | WhatsApp first, started by the candidate, everything collected inside the free 24 h window, one utility template nudge after it | Moderate | on-site needed | [whatsapp-first-24h-window](../decisions/whatsapp-first-24h-window.md) |
| [Collecting documents over WhatsApp](whatsapp-document-intake.md) | Can we collect licence and vehicle documents through WhatsApp itself, and what would that take? | Technically the chat works, but compression and the ID policy make our own upload page better, with WhatsApp sending only the link and reminders | Moderate | desk done | [documents-via-upload-page](../decisions/documents-via-upload-page.md), [whatsapp-boundary](../decisions/whatsapp-boundary.md) |
| [WhatsApp policy on ID documents](whatsapp-id-document-policy.md) | Does the WhatsApp Business Policy let us ask for licence or ID photos in the chat? | No. The policy bans asking for personal ID card numbers, a licence photo shows one, and breaking the rule can end in a permanent ban | Strong | on-site needed | [documents-via-upload-page](../decisions/documents-via-upload-page.md), [whatsapp-boundary](../decisions/whatsapp-boundary.md) |
| [Portal stack](portal-stack.md) | What should the mobile recruiter portal, upload page and login be built in? | FastAPI + Jinja + HTMX as one service, password plus signed session cookie. Streamlit weak on phones, React too slow for two days | Moderate | settled | none yet (technical decisions in review) |
| [Hosting](hosting.md) | Where should the demo run so Twilio always gets a fast answer? | One always-on Fly.io machine in Frankfurt with a volume; Railway Hobby as fallback. Sleeping free tiers miss Twilio's 15 s timeout | Moderate | settled | none yet (technical decisions in review) |
| [Recruiter phones and WhatsApp](recruiter-phones-and-whatsapp.md) | Can recruiters contact candidates from their personal WhatsApp, and what is standard? | Allowed by WhatsApp but risky under GDPR, with AEPD fines on record. Standard is a company number with a shared inbox. Contact goes through the company number | Moderate | settled | [recruiter portal](../decisions/recruiter-portal-and-whatsapp.md) |
| [WhatsApp Flows reliability](whatsapp-flows-reliability.md) | Are WhatsApp Flows reliable on our applicants' phones, and what do they cost the system? | Old phones aren't the risk (0.5% to 2%); error screens, weak data and abandonment are, and the sandbox likely can't send them. No Flows in the MVP, later with a text fallback | Moderate | on-site needed | none yet ([ideas](../ideas.md)) |
| [Document upload drop-off](document-upload-drop-off.md) | How many candidates drop off at document upload, and which design loses the fewest? | No public drop-off data exists (failed search recorded), so one upload page with a checklist is a labelled judgment, to be tested in a pilot | Weak | on-site needed | [documents-via-upload-page](../decisions/documents-via-upload-page.md) |

## Candidates and scoring
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Lead scoring and city supply](lead-scoring-and-city-supply.md) | What predicts a delivery driver who starts and stays, and how should city supply change the queue? | Keep the hard gates, weight the score toward schedule fit and fast replies, and let city supply change outreach speed and queue size, never the gates | Weak | on-site needed | [verification-in-ranking](../decisions/verification-in-ranking.md), [screening-questions](../decisions/screening-questions.md) |
| [Schedule fit claim check](schedule-fit-claim-check.md) | Is schedule fit really the best-supported predictor of a driver who stays past 90 days? | Weak as worded: the strong evidence is about employer scheduling after hire, so schedule fit is a hypothesis to test and the honest job preview is the supported part | Moderate | desk done | [screening-questions](../decisions/screening-questions.md) |
| [Talent pool consent](talent-pool-consent.md) | Do we need consent to keep a candidate's details for future roles, and when and how should we ask? | Screening needs no consent, but keeping someone does in Spain, so ask once, separately, at the end of the chat, with silence meaning no | Moderate | on-site needed | [talent-pool-keep-me-question](../decisions/talent-pool-keep-me-question.md) |

## Service areas
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Service areas, where a rider can work](service-areas.md) | How should a candidate tell us where they can work, and how do we check it? | For a chain the store is the zone: postcode or pin, nearest 1 to 3 stores within a travel time per vehicle, keep only the match | Moderate | on-site needed | [store-matching-by-distance](../decisions/store-matching-by-distance.md) |
| [Location data and synthetic stores](location-data-and-stores.md) | What open data turns a postcode, neighbourhood or pin into a point, and where do the demo stores go? | GeoNames postcode centroids offline, a hand table for Madrid barrios, no online geocoder, 16 synthetic stores at real places | Strong | desk done | [store-matching-by-distance](../decisions/store-matching-by-distance.md) |
| [How comparable chains run their riders](comparable-chains-rider-ops.md) | How do real own-fleet chains in Spain and Mexico hire, schedule and equip riders? | Per store, part-time lunch and dinner shifts, weekends expected; Spain usually supplies the moto, Mexico mixed; 18+, licence and right to work required | Moderate | desk done | [store-matching-by-distance](../decisions/store-matching-by-distance.md), [screening-questions](../decisions/screening-questions.md) |

## Vehicles and documents
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Vehicle and licence rules (Spain, CDMX)](vehicle-and-licence-rules.md) | Which licence does each delivery vehicle need in Spain and Mexico City, and what must the employer check? | The licence class has to match the vehicle, so screening asks for both and a person checks the documents before the first shift | Moderate | on-site needed | [licence-gate-by-vehicle](../decisions/licence-gate-by-vehicle.md), [screening-questions](../decisions/screening-questions.md), [claim-now-prove-later](../decisions/claim-now-prove-later.md) |
| [Document check confidence](document-check-confidence.md) | How far can software be trusted to check a driving licence photo, and what must a person still review? | Photo quality, rule checks and name matching are reliable; tamper detection from one photo is not, so a recruiter signs off every time | Moderate | on-site needed | [onboarding-document-checks](../decisions/onboarding-document-checks.md), [claim-now-prove-later](../decisions/claim-now-prove-later.md) |
| [Spain background and document checks](spain-background-checks.md) | Which licence, fines, criminal record and identity checks can an employer in Spain lawfully run on a delivery driver? | Licence class and validity through the candidate's own DGT proof plus an identity match; no criminal records, fines, social media or credit checks | Weak | on-site needed | [onboarding-document-checks](../decisions/onboarding-document-checks.md) |
| [Mexico background and document checks](mexico-background-checks.md) | Which licence, fines, criminal record and identity checks can an employer in Mexico lawfully run on a delivery driver? | Licence validity through the public SEMOVI page (CDMX, Edomex), expiry and name checks, consented INE and CURP checks; no blanket criminal record letter | Weak | on-site needed | [onboarding-document-checks](../decisions/onboarding-document-checks.md) |

## Legal
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Right to work and minimum age, Spain and Mexico](right-to-work-and-age.md) | Should right to work and age be screening questions, how often do they disqualify, and how is proof checked? | Spain: both knockouts, missing permit likely common, non-EU proof before the call. Mexico: 18+ is law for moto delivery, permits rarer, checked at onboarding | Moderate | on-site needed | [right-to-work-and-age](../decisions/right-to-work-and-age.md) |
| [Legal (AI Act, GDPR, Mexico, incentive pay)](legal-ai-act-gdpr-mexico-incentives.md) | What do the AI Act, GDPR, Spanish labour law and Mexico's data law require of an AI screening agent, and is recruiter incentive pay safe? | Recruitment AI is high-risk from 2 Dec 2027 and an unchecked auto-reject looks like a banned automated decision, so a person confirms outcomes and notices, logs and oversight get built now | Moderate | on-site needed | [human-sign-off-on-outcomes](../decisions/human-sign-off-on-outcomes.md), [talent-pool-keep-me-question](../decisions/talent-pool-keep-me-question.md), [llm-choice](../decisions/llm-choice.md) |

## LLM
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [LLM choice, neutral comparison](llm-neutral-comparison.md) | Which LLM for the demo and for production, judged the same way across vendors? | Haiku 5.5 on the direct API for the demo with synthetic data. Production is open between three EU-processing options, decided by data terms and the eval | Moderate | on-site needed | [llm-choice](../decisions/llm-choice.md), [evals-with-claude-as-baseline](../decisions/evals-with-claude-as-baseline.md) |
| [Simulated candidate for evals](simulated-candidate-evals.md) | How do we test the agent against an LLM playing realistic candidates, and keep the result checkable? | Copy tau-bench: personas with a hidden true profile, exact field and status checks, 5 runs each for a pass rate, simulator on another model family | Moderate | desk done | [evals-with-claude-as-baseline](../decisions/evals-with-claude-as-baseline.md) |
| [LLM choice, first pass](llm-choice-first-pass.md) | Which LLM should run the screening agent? | Picked Claude Haiku 5.5, but the brief leaned toward Anthropic, so it was replaced by the neutral comparison | Weak | superseded | none (superseded by [llm-neutral-comparison](llm-neutral-comparison.md)) |

## Queue
| Note | Question | Answer in one line | Strength | Status | Fed decisions |
|---|---|---|---|---|---|
| [Queue and callbacks](queue-and-callbacks.md) | How should a live recruiter queue estimate waits, and when should it offer a callback? | Wait is about place × call length ÷ free recruiters. Offer a callback after about 30 s, or straight away if the wait is over 5 min | Weak | on-site needed | none yet (supports the live queue on [ideas](../ideas.md)) |
