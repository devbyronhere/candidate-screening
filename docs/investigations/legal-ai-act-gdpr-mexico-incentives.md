---
title: Legal (AI Act, GDPR, Mexico, incentive pay)
question: What do the AI Act, GDPR, Spanish labour law and Mexico's data law require of an AI screening agent, and is recruiter incentive pay safe?
date: 2026-12-26
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/human-sign-off-on-outcomes.md, ../decisions/talent-pool-keep-me-question.md, ../decisions/llm-choice.md, ../decisions/onboarding-document-checks.md, ../decisions/outcomes-and-statuses.md]
supersedes: none
superseded_by: none
---
# Legal (AI Act, GDPR, Mexico, incentive pay)

## At a glance
- **Question:** What legal rules shape the screening agent's design?
- **Answer:** Recruitment AI is high-risk from 2 Dec 2027, and an auto-reject with no human check looks like a banned automated decision, so a person confirms outcomes and we build notices, logs and oversight now.
- **Changed in the build:** a human confirms every "not eligible"; "not now" goes through a batch review; first message says an AI screens; logs kept at least 6 months; incentive pay off by default.
- **Confidence:** Moderate. Desk research, not legal advice. The AI Act date comes from law-firm commentary, not the Official Journal. The SCHUFA link is a press release, not the judgment.
- **Open on site:** whether sample review is enough, retention periods, and incentive pay, with lawyers in Spain and Mexico.

## Conclusions
- The AI omnibus (Regulation (EU) 2026/1744) moved high-risk rules for recruitment to 2 Dec 2027 (Moderate, law-firm commentary). [White & Case](https://www.whitecase.com/insight-alert/eu-ai-omnibus-enters-force-amending-ai-act), [Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/), 2026-05-27.
- Deployers must assign trained human oversight, keep logs at least six months, and tell candidates they face a high-risk AI system (Strong). [AI Act art. 26](https://artificialintelligenceact.eu/article/26/).
- GDPR art. 22 is a prohibition in principle, and a score is a "decision" when someone relies on it decisively (Moderate, press release). [Court of Justice, SCHUFA](https://curia.europa.eu/jcms/upload/docs/application/pdf/2023-03/cp230049en.pdf).
- So a hard-gate rejection with no human check looks like a solely automated decision. Meaningful human review is the usual way out (Judgment, our reading, not a ruling).
- Spanish works councils have a right to know the rules of algorithms affecting working conditions; unclear whether that covers candidates (Weak, ruling not final). [Cuatrecasas](https://www.cuatrecasas.com/es/spain/laboral/art/obligacion-informacion-algoritmica-llega-tribunales), 2025-07-29.
- Mexico's 2025 data law needs a privacy notice that separates purposes; no automated-decision rule found (Moderate). [Garrigues](https://www.garrigues.com/es_ES/noticia/mexico-nueva-ley-federal-proteccion-datos-personales-posesion-particulares-introduce).
- Recruiter incentive pay for support calls has no public answer (Weak, nothing found).

## Reasoning
- The date moved, but notices, logs and oversight are a lot of work, and the client would deploy before 2027 anyway. Building them now costs less than retrofitting.
- Grupo Sazón is most likely the deployer. Who counts as provider needs a lawyer.
- Logs and data residency rules feed the LLM choice: production needs an EU-hosted model with a clear retention story.
- A flat fee per completed support call is lower risk than a share of the driver's future earnings, which links recruiter pay to the driver and may blur employment status.
- Searched for AEPD and EDPB guidance on automated decisions in hiring, retention periods, and rules on licence images. None reached.

## Assumptions
- **A1 Human review of rejections:** a person confirms every "not eligible" before the candidate is told. On-site: Spanish data protection lawyer on whether sampling is enough.
- **A2 Retention:** chat and logs kept 6 months, then deleted; hired candidates move to the HR file. On-site: a lawyer in each country.
- **A3 Licence images:** encrypted, deleted after verification. Note: the build now requires a licence upload before the recruiter queue, so the legal basis for ID images matters more. On-site: confirm in Spain and Mexico.
- **A4 Mexico automated decisions:** covered by the notice and the human-review rule. On-site: Mexican privacy counsel.
- **A5 Incentive pay:** off by default behind a setting. On-site: labour lawyer in Spain and in Mexico before turning it on.
- **Wording:** "not eligible at this time based on [licence or area]", with a human contact and a way to contest. Never "rejected by AI".

## Sources
- [White & Case on the AI omnibus](https://www.whitecase.com/insight-alert/eu-ai-omnibus-enters-force-amending-ai-act), accessed 2026-12-26 via search summary (page blocked). Confirm on EUR-Lex.
- [Gibson Dunn on the omnibus agreement](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/), 2026-05-27, earlier status and AI literacy change.
- [AI Act art. 26](https://artificialintelligenceact.eu/article/26/), accessed 2026-12-26, deployer duties.
- [Court of Justice press release, SCHUFA (C-634/21)](https://curia.europa.eu/jcms/upload/docs/application/pdf/2023-03/cp230049en.pdf), March 2023, likely the Advocate General's opinion, not the 2023-12-07 judgment.
- [Cuatrecasas on Audiencia Nacional ruling 101/2025](https://www.cuatrecasas.com/es/spain/laboral/art/obligacion-informacion-algoritmica-llega-tribunales), 2025-07-29, works council algorithm rights.
- [Garrigues on Mexico's LFPDPPP](https://www.garrigues.com/es_ES/noticia/mexico-nueva-ley-federal-proteccion-datos-personales-posesion-particulares-introduce), accessed 2026-12-26; [official text](https://www.diputados.gob.mx/LeyesBiblio/ref/lfpdppp.htm) not read.
