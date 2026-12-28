---
title: WhatsApp policy on ID documents
question: Does the WhatsApp Business Policy let us ask candidates for licence or ID photos in the chat?
date: 2026-12-26
strength: Strong
status: on-site needed
feeds_decisions: [../decisions/documents-via-upload-page.md, ../decisions/whatsapp-boundary.md, ../decisions/reply-checks-and-allowed-facts.md, ../decisions/claim-now-prove-later.md, ../decisions/recruiter-portal-and-whatsapp.md]
supersedes: none
superseded_by: none
---
# WhatsApp policy on ID documents

## At a glance
- **Question:** Can we ask for a licence or ID photo inside WhatsApp?
- **Answer:** No. The policy bans asking people to share personal ID card numbers, and a licence photo shows one, so the safe reading is that it's covered.
- **Changed in the build:** no document photos or ID numbers in the chat. Documents go to our own upload page. ID photos sent anyway are deleted and answered with the link.
- **Confidence:** Strong on the wording, which is a direct "don't". Our reading that photos count is a judgment, with no Meta statement either way.
- **Open on site:** confirm in writing with the provider or Meta Business Support that the upload link approach is fine.

## Conclusions
- The policy says "Don't share or ask people to share ... personal ID card numbers, or other sensitive identifiers." It's a ban, not a suggestion. (Strong, [WhatsApp Business Policy](https://whatsappbusiness.com/policy/))
- It names numbers, not photos, but a licence photo carries the number, so asking for one is very likely covered. Registration and insurance papers carry identifiers too. (Moderate, judgment on [the policy](https://whatsappbusiness.com/policy/))
- Breaking it can end in a permanent ban. The ladder runs from a warning, to template blocks, to blocks on all messages, to an account lock, to permanent disablement. (Strong, [Meta policy enforcement](https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement))
- WhatsApp is the whole intake channel, so losing it would stop all screening. The risk isn't worth taking. (Strong, follows from the above)
- A link to our own page keeps the file off WhatsApp, which fits the policy's purpose. (Moderate, judgment)

## Reasoning
- The policy question decides document intake. The technical options are in [whatsapp-document-intake.md](whatsapp-document-intake.md).
- The ban covers asking for ID data, not WhatsApp hiring in general. Screening answers, vehicle questions, nudges, booking and the upload link are all fine in the chat.
- Searched for a Meta clarification on document photos. Found none.
- Searched for a KYC exception for banks or fintechs. Found none, which isn't proof none exists.
- Searched for Spain- or Mexico-specific WhatsApp rules. Found none.
- The Flows best-practice page covers a `sensitive` field flag but doesn't permit ID documents, so Flows don't escape the rule.
- "Sensitive identifiers" isn't defined. The separate Messaging Policy URL returned a 404.

## Assumptions
- **Assumption:** a licence photo counts as sharing a personal ID card number. Why: it shows the number. On-site: confirm in writing with the provider or Meta.
- **Assumption:** a link to our own secure upload page is compliant. Why: the file never passes through WhatsApp. On-site: confirm the same way. Never fall back to asking for the number in chat.
- **Assumption:** no KYC exception applies in Spain or Mexico. Why: none found. On-site: ask the provider.

## Sources
- [WhatsApp Business Policy](https://whatsappbusiness.com/policy/), updated 2026-01-01, section 3 on data and the ID number ban, section 7 on enforcement.
- [Meta, policy enforcement](https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement), accessed 2026-12-26, the penalty ladder.
- [Meta, policy enforcement violations](https://developers.facebook.com/documentation/business-messaging/whatsapp/policy-enforcement-violations), accessed 2026-12-26, violation types.
- [Meta, Flows best practices](https://developers.facebook.com/docs/whatsapp/flows/guides/bestpractices), accessed 2026-12-26, the `sensitive` field flag, no ID document permission.
