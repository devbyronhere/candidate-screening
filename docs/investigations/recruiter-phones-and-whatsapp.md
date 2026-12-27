---
title: Recruiters on personal phones and personal WhatsApp
question: Can recruiters contact candidates from their personal WhatsApp, and what is standard?
date: 2026-12-27
strength: Moderate
status: settled
feeds_decisions: [../decisions/recruiter-portal-and-whatsapp.md]
supersedes: none
superseded_by: none
---
# Recruiters on personal phones and personal WhatsApp

## At a glance
- **Question:** can recruiters message and call candidates from their own WhatsApp, and what do others do?
- **Answer:** WhatsApp allows normal one-to-one use, but under Spanish GDPR it's risky, and it isn't what the market does. Candidate data ends up on devices and backups the company can't control, and the AEPD has fined employers over staff using personal WhatsApp for work. Standard practice is a company number on the API, with a shared recruiter inbox.
- **Changed in the build:** recruiter contact with candidates goes through the company number. Personal phones can still receive nudges (counts and links only) and can ring through a masked call bridge.
- **Confidence:** Strong on WhatsApp rules, Moderate on the legal risk (the fines were about staff numbers, not candidate data).

## Conclusions
- **One number runs one app at a time,** either the consumer app or the Business app (Strong, [FAQ](https://faq.whatsapp.com/663543925287107/)).
- **Bulk or copy-paste messaging from the consumer or Business app risks a ban;** normal one-to-one messages are low risk (Strong, [FAQ](https://faq.whatsapp.com/5957850900902049/), [Messaging Guidelines](https://www.whatsapp.com/legal/messaging-guidelines?lang=en)).
- **Sharing a Business app number** allows 4 linked devices, or 10 with paid Meta Verified. Too few for 13 recruiters (Strong, [linked devices](https://faq.whatsapp.com/647349420360876), [multi-agent](https://faq.whatsapp.com/395911122612120)).
- **On the API, any number of agents can share one number** through a shared inbox, which our portal can be (Strong, [Twilio Flex](https://www.twilio.com/docs/flex/admin-guide/setup/conversations/manage-conversations-whatsapp-addresses)).
- **AEPD fines:** LVMH Iberia €70k (paid €42k) for a staff number in work WhatsApp groups; an employee was fined €300 for messaging a customer (Moderate, [ECIJA, Oct 2025](https://www.ecija.com/actualidad-insights/la-aepd-sanciono-la-incorporacion-del-numero-personal-de-una-trabajadora-en-un-grupo-de-whatsapp-laboral-por-proteccion-de-datos/), [Xataka](https://www.xatakamovil.com/movil-y-sociedad/multan-a-frutero-salamanca-cientos-euros-usar-telefono-clienta-para-ligar-whatsapp/amp)).
- **Employers can't force controls onto a personal phone** (LOPDGDD art. 17.2), and the AEPD labour guide leans against personal phones for work (Moderate, [AEPD guide](https://www.aepd.es/guias/la-proteccion-de-datos-en-las-relaciones-laborales.pdf)).
- **Backups:** WhatsApp chats back up to personal Google Drive or iCloud, unencrypted by default (Strong, [FAQ](https://faq.whatsapp.com/490592613091019/)).
- **Mexico:** the new LFPDPPP (March 2025) keeps the controller and processor model; nothing specific on WhatsApp found (Moderate, [Hogan Lovells](https://www.hoganlovells.com/en/publications/mexicos-new-federal-data-protection-law-what-it-means-for-companies)).
- **WhatsApp business calling** works in Spain and Mexico. User-initiated calls are free, business-initiated ones need permission and are billed per 6 seconds. Twilio supports it, but it needs Meta business verification (Strong, [Meta calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling), [Twilio](https://www.twilio.com/docs/voice/whatsapp-business-calling)).
- **Twilio Proxy is closed to new customers;** masking is built on Programmable Voice instead (Strong, [Twilio Proxy](https://www.twilio.com/docs/proxy)).

## What's standard
- High-volume hourly hiring platforms (Fountain, Talkpush, Paradox) run WhatsApp on a company number with a shared inbox ([Fountain](https://fountain.com/posts/engage-applicants-globally-with-fountains-whatsapp-integration), [Talkpush](https://talkpush.com/)).
- Recruiting guidance says never text candidates from a personal phone ([ERE webinar](https://pro.eremedia.com/videos/high-volume-hiring-candidate-experience-research-webinar)).
- Personal WhatsApp is common informally; no survey measures it (Weak).

## Risks of personal WhatsApp for us
- The company can't see, export or delete the chats, which breaks access and erasure requests and retention rules.
- Candidate data sits in personal cloud backups.
- Candidate lists leave with a recruiter who quits.
- The recruiter's own number is exposed to hundreds of strangers.
- Copy-paste outreach can get their account banned.
- Anything said off-platform is missing from our transcript and summary.

## Options
Chosen: portal messaging from the company number plus a plain dialler call for the hand-in, masked calls first after the gate ([decision](../decisions/recruiter-portal-and-whatsapp.md)).

| | Option | Effort |
|---|---|---|
| v1 | Recruiters reply to candidates from the portal, sent from the company WhatsApp number and logged | Low, reuses our sender |
| v1 | Masked click-to-call: Twilio rings the recruiter's phone, then bridges to the candidate from a company caller ID | Medium, needs Programmable Voice and a number per country |
| v2 | Candidates call the company WhatsApp number (free); the call rings a recruiter in the browser | Unproven, needs a proof of concept and business verification |
| v2 | Business-initiated WhatsApp calls after the candidate gives permission | Needs business verification |

## Assumptions
- **Assumption:** recruiters have no work phones and use personal ones. Check: ask the client.
- **Assumption:** Grupo Sazón can pass Meta business verification. Check: ask the client.

## Sources
All accessed 2026-12-27. Linked inline above.

Searched and found nothing: Spain and Mexico per-minute WhatsApp call rates, Workstream, Factorial or Personio specifics, and a survey on recruiters' personal WhatsApp use. Browser answering of WhatsApp calls on Twilio is undocumented.
