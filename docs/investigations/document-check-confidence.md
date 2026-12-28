---
title: Document check confidence
question: How far can software be trusted to check a driving licence photo, and what must a person still review?
date: 2026-12-26
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/onboarding-document-checks.md, ../decisions/claim-now-prove-later.md, ../decisions/licence-upload-before-recruiter.md]
supersedes: none
superseded_by: none
---
# Document check confidence

## At a glance
- **Question:** Can we auto-verify a licence from a phone photo?
- **Answer:** Only the cheap parts. Photo quality, rule checks and name matching are reliable; tamper detection from one photo is not, so a recruiter signs off every time.
- **Changed in the build:** licence verification stays roadmap for the core. After the gate, a cheap LLM vision pre-check marked "assistive, not proof" feeds a recruiter review. No selfie matching.
- **Confidence:** Moderate. Vendor docs were read, but accuracy figures are mostly marketing and the reliability labels below are engineering judgment.
- **Open on site:** test 100 real phone photos per country, and a vendor demo with Mexican state licences.

## Confidence table

| Check | Reliability | Catches | Misses | Auto-pass? |
| --- | --- | --- | --- | --- |
| (a) Photo quality | High | Blur, glare, crop, missing side | Nothing about authenticity | Yes (to fail with feedback) |
| (b) Type and country or state | Medium (Spain), Low (Mexico states) | Wrong document, wrong side | Rare state designs | Spain yes; Mexico confirm with a human |
| (c) OCR on phone photo | Medium | Clean printed fields | Dates and names on glare or worn cards | Only if high confidence and cross-checked |
| (d) Rules (expiry, class) | High, if (c) is right | Expired, wrong class | Wrong date read by OCR | Yes, after (c) passes |
| (e) Name matching | High with normalisation | Accent and surname-order differences | True identity mismatch | Yes on exact match after normalising |
| (f) Authenticity from one photo | Low | Obvious edits, screen photos | Good forgeries | Never. Human always |
| (g) Selfie plus liveness | Medium to High (vendor, lab-tested) | Basic spoofs | Legal risk remains | Only with a lawful basis, else human |

## Conclusions
- Big cloud ID readers are US-only or give no Spain or Mexico specifics (Strong). [AWS](https://docs.aws.amazon.com/textract/latest/dg/how-it-works-identity.html), [Google](https://docs.cloud.google.com/document-ai/docs/processors-list), [Azure](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/id-document).
- Even vendors that report tamper signals recommend human review (Strong). Google ID Proofing docs, same page.
- Spanish licence support is documented for some vendors; no vendor checked names Mexican state licences (Moderate). [Entrust (Onfido)](https://documentation.identity.entrust.com/guide/supported-documents-instant/).
- Independent testing exists for liveness only, not document checks, and a lab pass isn't a product certification (Strong). [iBeta](https://www.ibeta.com/iso-30107-3-presentation-attack-detection-confirmation-letters/).
- Selfie matching is the hardest part legally. In Spain, consent from a job candidate is weak because of the power imbalance (Moderate). [DLA Piper](https://privacymatters.dlapiper.com/2026/12/spain-aepd-revisits-its-approach-to-biometric-access-controls/), 2026-12.
- Keep any check to identity confirmation, since recruitment AI is high-risk under the AI Act (Moderate). [Annex III](https://artificialintelligenceact.eu/annex/3/).

## Reasoning
- Split the job into seven checks because "verify the licence" hides very different reliability levels.
- The cheap checks (a, d, e) don't depend on authenticity, so they can give the candidate instant feedback like "photo is blurry, please retake".
- Authenticity from one photo is where forgeries win, and a wrong auto-reject harms a real person. So no auto-reject on it, ever.
- Mexico state licences have many designs and no documented vendor support, so they always go to a person in the first release.
- Price wasn't the blocker: AWS is cents per page and Veriff self-serve under USD 2 per check. The blocker is coverage and law.
- Jumio, Mitek, IDnow, MetaMap, Incode and Truora coverage wasn't checked. Veriff's list is behind sign-in.

## The rule
1. Fail fast with exact feedback: blur, glare, crop, missing back, expired, wrong class, name mismatch.
2. Pre-check passes only if quality, type, key fields, rules and name all pass with high confidence.
3. Always to a recruiter: any Mexican state licence, any low-confidence field, any authenticity signal.
4. No auto-reject on authenticity or face scores. The candidate only sees "a recruiter will review".

## Assumptions
- **Reliability labels (a) to (e):** engineering judgment, not a published study. On-site: test 100 real phone photos per country.
- **Production vendor:** only after a pilot on real samples, with a DPIA and a non-biometric fallback. On-site: vendor demo plus DPO.
- **Azure ID pricing:** not found. On-site: check the calculator if Azure is shortlisted.

## Sources
- [Microsoft Learn, ID document model](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/id-document), updated 2026-10-19, photo limits, no accuracy figure.
- [AWS Textract AnalyzeID](https://docs.aws.amazon.com/textract/latest/dg/how-it-works-identity.html), accessed 2026-12-26, US IDs only. [Pricing](https://aws.amazon.com/textract/pricing/).
- [Google Document AI processors](https://docs.cloud.google.com/document-ai/docs/processors-list), accessed 2026-12-26, US-only licence parser.
- [Entrust supported documents](https://documentation.identity.entrust.com/guide/supported-documents-instant/), accessed 2026-12-26, Spain and Mexico listed, no states.
- [iBeta confirmation letters](https://www.ibeta.com/iso-30107-3-presentation-attack-detection-confirmation-letters/), accessed 2026-12-26, liveness lab results by vendor.
- [NIST face recognition tests](https://www.nist.gov/programs-projects/face-recognition-vendor-test-frvt), ongoing, per-vendor scores not retrieved.
- [Veriff pricing](https://www.veriff.com/pricing), accessed 2026-12-26, marketing page.
- [DLA Piper on AEPD and biometrics](https://privacymatters.dlapiper.com/2026/12/spain-aepd-revisits-its-approach-to-biometric-access-controls/), 2026-12, law firm summary.
- [AI Act Annex III](https://artificialintelligenceact.eu/annex/3/), accessed 2026-12-26, biometric verification carve-out and recruitment high-risk.
- [Garrigues on Mexico's data law](https://www.garrigues.com/es_ES/noticia/mexico-nueva-ley-federal-proteccion-datos-personales-posesion-particulares-introduce), sensitive data needs express written consent.
