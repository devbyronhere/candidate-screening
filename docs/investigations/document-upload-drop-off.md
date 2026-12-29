---
title: Document upload drop-off
question: How many candidates drop off when asked to upload documents, and which upload design loses the fewest?
date: 2026-12-26
strength: Weak
status: on-site needed
feeds_decisions: [../decisions/documents-via-upload-page.md, ../decisions/claim-now-prove-later.md, ../decisions/licence-upload-before-recruiter.md]
supersedes: none
superseded_by: none
---
# Document upload drop-off

## At a glance
- **Question:** What's the drop-off for document uploads in hiring, and is in-chat, Flows or a web page best?
- **Answer:** Nobody publishes a drop-off rate for document uploads in hiring, so the design rests on general evidence (fewer steps, less time, one place) plus judgment.
- **Changed in the build:** one upload page with a slot per document, a checklist, photo tips, progress saved on the same link, no login. WhatsApp sends the link and reminders at 24 h and 72 h.
- **Confidence:** Weak. The search for real data came up empty. What exists is secondary, old, vendor-made or from other fields.
- **Open on site:** a pilot that measures completion directly.

## The failed search
We looked for real numbers on each of these and found none we'd trust:
- Drop-off rate for document uploads in hiring.
- Mobile vs desktop, or camera vs file picker, upload completion.
- WhatsApp Flows vs web forms. Only unsourced vendor claims ("2 to 3x", "158% higher").
- Save-and-resume lifting completion. Only form vendors claim it, with no number.
- Voice notes as help for low-literacy users.

So the decision is a judgment, labelled as one, and the pilot below is how we'd replace it with data.

## Conclusions
- Long applications lose people. Apply rate was about 12.5% under 5 minutes vs about 3.6% over 15. Applies to forms, not uploads. (Moderate, [Pin, quoting Appcast 2023](https://www.pin.com/blog/application-length-drop-off-study/))
- Field count matters more than step count, and a progress bar should match the real steps. Checkout research, not hiring. (Moderate, [Baymard](https://baymard.com/research/checkout-usability))
- Plain language, a list of accepted documents, photo tips, a confirmation after each upload and a non-digital fallback help people with low digital confidence. (Moderate, [US Department of Labor](https://www.dol.gov/agencies/eta/ui-modernization/customer-experience/doc-uploader-cx))
- One page with a checklist beats one link per document, since each link is another context switch. (Weak, judgment)

## Reasoning
- With no direct data, we used the evidence that does exist: keep it short, ask only for what's needed, make it clear.
- The policy already rules out in-chat ID photos (see [whatsapp-id-document-policy.md](whatsapp-id-document-policy.md)), so the real choice was how to build the page, not whether to have one.
- Flows add build work for an unproven gain, so they wait until a pilot shows the page isn't enough.
- Banking onboarding data (68% abandon, 2022) is too old and too far from hiring to size anything.

## Assumptions
- **Assumption:** drivers complete uploads at a rate similar to other mobile users. Why: no driver data. On-site: measure in the pilot, split by country and phone type.
- **Assumption:** unreadable photos are a major cause of delay. Why: common in other fields. On-site: count rejections per reason.
- **Assumption:** saving progress on the same link helps. Why: vendor claims only. On-site: log returns to the link.

## Pilot
- **Metric:** share of booked candidates with all documents accepted before the first shift. Also time to complete and recruiter minutes spent chasing.
- **Arms:** recruiter-collected photos (control) vs the upload page. Randomise at booking, per country, same reminders.

## Sources
- [Pin, application length drop-off](https://www.pin.com/blog/application-length-drop-off-study/), 2026-05-24, re-quotes Appcast 2023 on apply rate by form length.
- [Baymard, checkout usability](https://baymard.com/research/checkout-usability), accessed 2026-12-26, fields vs steps.
- [Baymard, checkout flow](https://baymard.com/learn/checkout-flow-ux-optimization), accessed 2026-12-26, honest progress indicators.
- [US Department of Labor, document uploader](https://www.dol.gov/agencies/eta/ui-modernization/customer-experience/doc-uploader-cx), accessed 2026-12-26, upload design for low literacy.
- [Signicat](https://www.signicat.com/the-battle-to-onboard-2022/abandonment-to-financial-service-onboarding-over-the-years), 2022-05-06, banking onboarding abandonment, context only.
- [ChatDaddy](https://chatdaddy.tech/blog/whatsapp-flows), accessed 2026-12-26, example of unsourced Flows claims.
- [FormAssembly](https://www.formassembly.com/product/features/save-and-resume/), accessed 2026-12-26, example of unsourced save-and-resume claims.
