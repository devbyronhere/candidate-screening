---
title: Lead scoring and city supply
question: What predicts a delivery driver who starts and stays, and how should city supply change the queue?
date: 2026-12-26
strength: Weak
status: on-site needed
feeds_decisions: [../decisions/verification-in-ranking.md, ../decisions/screening-questions.md]
supersedes: none
superseded_by: none
---
# Lead scoring and city supply

## At a glance
- **Question:** What should the lead score weight, and what should change when a city has too many or too few applicants?
- **Answer:** Keep the hard gates, weight the score toward schedule fit and fast replies, and let city supply change outreach speed and queue size, never the gates.
- **Changed in the build:** score weights live in per-country config, each labelled Assumption or Evidence; the chat asks a concrete days-and-hours question and shows the real schedule and pay.
- **Confidence:** Weak. Public evidence is thin, mostly vendor-made, and none of it is about delivery drivers.
- **Open on site:** real hire and 90-day retention data by source and city, to replace the default weights.

## Conclusions
- Showing the job honestly (schedule, pay) is the best-supported lever against early quitting (Moderate). See [schedule fit claim check](schedule-fit-claim-check.md).
- Schedule stability matters, but that is an employer-side fix, not something screening can test (Moderate). [Shift Project](https://shift.hks.harvard.edu/its-about-time-how-work-schedule-instability-matters-for-workers-families-and-racial-inequality).
- Speed to first shift and reminders help, per single vendor cases (Weak). [Fountain](https://www.fountain.com/posts/onboarding-and-retention).
- No evidence found that prior delivery experience predicts retention, so it gets a low weight (Weak).
- Both markets have a large competing gig pool, so speed of contact matters (Weak). [CCOO](https://www.ccoo.es/77d9dbe0722417ba90d9473d111352bb000001.pdf), [El Imparcial](https://www.elimparcial.com/mexico/2026/01/15/plan-piloto-de-seguridad-social-para-repartidores-y-choferes-de-plataformas-digitales-ya-beneficio-a-912-mil-personas-en-mexico-asi-funciona-el-modelo-que-busca-ampliar-la-proteccion-laboral-desde-2026/).
- Never lower a gate in a dry city. Contact faster and send reminders instead (Assumption, design choice).

## Reasoning
- Searched for driver-specific retention predictors. Found none. Everything usable is hourly or frontline work in general.
- The "schedule fit is best-supported" claim was checked against primary sources and only a softer version holds, so it is treated as a hypothesis to measure.
- Supply counts for Spain riders and Mexico platform workers conflict between sources and include car drivers. Used only as context, never as a number in a rule.
- Fairness pushed several choices: zone and city can proxy for ethnicity or income, experience years can proxy for age, availability gaps can proxy for caring duties.
- Since the score only orders the queue and a human decides every hire, rough weights are acceptable for a pilot as long as they are labelled.

## Assumptions
- **Default weights (sum 100):** availability matches open shifts 35, reply speed and chat completion 25, delivery experience 15, start within 7 days 15, zone proximity 10. No driver data exists. On-site: fit a simple model on the client's hire and day-90 data and reset.
- **Flood threshold:** open leads above 3x the 14-day hiring need. Placeholder. On-site: measure real hires per location per week.
- **Dry threshold:** under 1x the 14-day hiring need. Same.
- **Reply window:** 15 minute target, 24 h expiry. Fast contact is urged but no source gives a number. On-site: compare start rates by reply delay.
- **Never scored:** age, gender, nationality, accent, name, photo, health, family details. Zone is a gate and a distance, nothing more.

## Sources
- [Radancy Labs](https://www.radancy.com/radancy-labs/the-revolving-door-in-frontline-hiring-is-a-design-problem/), May 2026, small vendor survey of early leavers citing job misrepresentation.
- [Fountain on onboarding and retention](https://www.fountain.com/posts/onboarding-and-retention), 2026-08-27, vendor summary of Shift Project and BambooHR figures plus its own case study.
- [Shift Project, Schneider and Harknett](https://shift.hks.harvard.edu/its-about-time-how-work-schedule-instability-matters-for-workers-families-and-racial-inequality), 2019-10-16, turnover by schedule notice.
- [CCOO report](https://www.ccoo.es/77d9dbe0722417ba90d9473d111352bb000001.pdf), date not confirmed, Spain rider counts and contract shift.
- [El Imparcial](https://www.elimparcial.com/mexico/2026/01/15/plan-piloto-de-seguridad-social-para-repartidores-y-choferes-de-plataformas-digitales-ya-beneficio-a-912-mil-personas-en-mexico-asi-funciona-el-modelo-que-busca-ampliar-la-proteccion-laboral-desde-2026/), 2026-01-15, IMSS platform-worker pilot count.
- [El Cronista](https://www.cronista.com/mexico/finanzas-economia/el-seguro-social-incorporara-a-repartidores-y-choferes-de-aplicaciones-en-2026-tendran-servicio-medico-y-atencion-como-cualquier-trabajador), date not confirmed, a conflicting higher count.
