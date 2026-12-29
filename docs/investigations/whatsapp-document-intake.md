---
title: Collecting documents over WhatsApp
question: Can we collect licence and vehicle documents through WhatsApp itself, and what would that take?
date: 2026-12-26
strength: Moderate
status: desk done
feeds_decisions: [../decisions/documents-via-upload-page.md, ../decisions/whatsapp-boundary.md]
supersedes: none
superseded_by: none
---
# Collecting documents over WhatsApp

## At a glance
- **Question:** Should document photos arrive in the chat, through Flows, or through our own upload page?
- **Answer:** Technically the chat works, but compression and the ID policy make our own upload page the better path, with WhatsApp sending only the link and reminders.
- **Changed in the build:** documents go to a secure upload page. ID photos sent in chat are deleted and answered with the link. Reminders are utility templates.
- **Confidence:** Moderate. Limits and expiry times are from official docs. Compression claims are third-party, and Meta's delete behaviour is unconfirmed.
- **Open on site:** confirm with the provider that a document reminder is classed as utility.

## Conclusions
- Inbound size limits are fine for licences: images up to 5 MB, PDFs up to 100 MB. (Strong, [Meta media reference](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media))
- Media download URLs expire after 5 minutes, so any in-chat path needs a prompt download worker. (Strong, [Meta media reference](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media))
- Normal photo sends get compressed, which can blur licence text. "Send as document" avoids it but adds friction. (Weak, [ghacks](https://www.ghacks.net/how-to-send-pictures-on-whatsapp-in-high-quality/))
- Meta keeps API media for up to 30 days and we found no way to delete it on request. Twilio keeps it until we delete it. (Moderate, [Twilio Media resource](https://www.twilio.com/docs/messaging/api/media-resource))
- WhatsApp Flows can pick photos and documents, but files still pass through Meta's systems, so Flows don't get round the ID policy. (Moderate, [Flows media upload](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/media_upload))
- A booking-linked document reminder fits the utility category. (Moderate, [Meta utility templates](https://developers.facebook.com/docs/whatsapp/business-management-api/message-templates/utility-templates))

## Reasoning
- The policy question decides this, not the tech. See [whatsapp-id-document-policy.md](whatsapp-id-document-policy.md).
- Even ignoring policy, the chat path means a compressed image, a provider copy we can't fully control, and a 5-minute download race.
- Our own page gives full resolution, size checks, a front and back guide, and the file never touches WhatsApp or Twilio storage.
- The cost is a step outside the chat. Whether that hurts completion is covered in [document-upload-drop-off.md](document-upload-drop-off.md).
- Searched for an official Meta page on compression. Found none.
- Couldn't confirm whether WhatsApp's end-to-end encryption reaches the business, as the whitepaper's business section wasn't readable.

## Assumptions
- **Assumption:** a document reminder tied to a booking is classed as utility. Why: it's transactional. On-site: submit the template and see Meta's category.
- **Assumption:** Meta can't delete inbound media on request. Why: no delete endpoint found. On-site: ask the provider.
- **Assumption:** utility messages cost about USD 0.02 in Spain and USD 0.009 in Mexico. Why: secondary rate tables. On-site: Meta rate card CSV.

## Sources
- [Meta, Cloud API media reference](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media), accessed 2026-12-26, formats, size limits, URL expiry.
- [Twilio, WhatsApp media guidance](https://www.twilio.com/docs/whatsapp/guidance-whatsapp-media-messages), modified 2026-12-15, Twilio size limits.
- [Twilio, Media resource](https://www.twilio.com/docs/messaging/api/media-resource), accessed 2026-12-26, media kept until deleted.
- [Meta, utility templates](https://developers.facebook.com/docs/whatsapp/business-management-api/message-templates/utility-templates), accessed 2026-12-26, what counts as utility.
- [Meta, Flows media upload](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/media_upload), accessed 2026-12-26, Flows file limits and malware warning.
- [WhatsApp Business Policy](https://whatsappbusiness.com/policy/), updated 2026-01-01, the ID number rule.
- [ghacks](https://www.ghacks.net/how-to-send-pictures-on-whatsapp-in-high-quality/), read via search, photo compression vs document send.
