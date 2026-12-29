---
title: WhatsApp Flows reliability for front-line applicants
question: Are WhatsApp Flows reliable enough on the phones our applicants use, and what do they cost the rest of the system?
date: 2026-12-27
strength: Moderate
status: on-site needed
feeds_decisions: []
supersedes: none
superseded_by: none
---
# WhatsApp Flows reliability for front-line applicants

## At a glance
- **Question:** will Flows open on our applicants' phones, and what do they cost the system?
- **Answer:** old phones aren't the real risk any more: WhatsApp's own minimum OS versions are stricter than the Flows minimums. The real risks are sporadic error screens, weak connections, people giving up on forms, and that the Twilio sandbox probably can't send Flows.
- **Changed in the build:** no Flows in the MVP. Later, sometimes, always with a text fallback.
- **Confidence:** Moderate on support facts, low on the share who fail. No source measures this for low-income Android users in Mexico or Spain.
- **Open on site:** a pilot, and a 10-minute test send to confirm sandbox support.

## Conclusions
- **Support floors:** Flows need Android 6.0+ or iOS 12+ (Strong, [Meta Flows guides](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides)). WhatsApp itself now needs Android 6.0+ and iOS 15.5+ (Strong, [WhatsApp OS FAQ](https://faq.whatsapp.com/1150261202542208/?locale=en_US)), and expired app builds force an update. So almost anyone who can use WhatsApp can render a Flow.
- **WhatsApp Web:** the docs disagree; the changelog says support started December 2025 (Moderate, [changelog](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/changelogs)). KaiOS WhatsApp has ended entirely (Strong, [FAQ](https://faq.whatsapp.com/420008397294796)).
- **Unsupported clients** get no Flow, and the business gets a "Message Undeliverable" error, so a fallback can be triggered (Moderate, [changelog](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/changelogs)).
- **Devices:** Mexico about 78% Android, Spain about 69% (Moderate, [StatCounter MX](https://gs.statcounter.com/os-market-share/mobile/mexico), [StatCounter ES](https://gs.statcounter.com/os-market-share/mobile/spain)). Mexico's Android mix is mostly 13 to 16 ([versions](https://gs.statcounter.com/android-version-market-share/mobile-tablet/mexico)).
- **Bugs in practice:** sporadic "Something went wrong" and load failures, mainly iOS, no fix posted; data endpoints time out after 10 seconds (Moderate, [forum](https://developers.secure.facebook.com/community/threads/1095504088817855), [error codes](https://developers.secure.facebook.com/docs/whatsapp/flows/reference/error-codes)).
- **Twilio** supports Flows on production senders and in-session since September 2025 (Strong, [Twilio Flows](https://www.twilio.com/docs/content/flows), [changelog](https://www.twilio.com/en-us/changelog/whatsapp-flows)), but nothing says the sandbox does (Weak, [sandbox](https://www.twilio.com/docs/whatsapp/sandbox)).
- **No review of the Flow itself,** but a published Flow can't be deleted, unhealthy Flows get throttled, and templates carrying a Flow still need approval (Strong, [lifecycle](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/lifecycle)).

## Estimate: share of applicants who can't use a Flow
| Failure | Estimate | Why |
|---|---|---|
| Can't render at all | about 0.5% to 2% | OS floors already cover Flows; leftovers are device bugs and desktop users |
| Opens but fails | about 1% to 5% | error screens, weak prepaid data, endpoint timeouts (static Flows cut this) |
| Opens but gives up | likely 10% to 30% | behaviour, not tech; one unsourced vendor figure gives 55% to 80% completion for single-screen Flows |

## Effect on our system
- **Transcripts:** answers arrive as JSON, not text, so we convert them into a readable turn.
- **LLM context:** the agent only knows what we inject about what was shown and returned.
- **Evals:** simulated candidates can't tap, so evals need a stub plus the text fallback path, and real devices need manual checks.
- **Analytics:** two funnels (Flow sent, opened, submitted, abandoned, versus chat turns).
- **Fallback:** a text path has to exist and be tested for every Flow question anyway.

## Recommendation
- MVP on the sandbox: no Flows. Numbered text options work everywhere.
- On a production sender: static Flows, no data endpoint, 1 to 2 screens, for multi-field fixed-choice blocks only. Fall back to text on "undeliverable" or no reply within a few minutes.

## Assumptions
- **Assumption:** applicants use their own phones, not shared or desktop clients. Check: pilot data.
- **Assumption:** StatCounter roughly reflects this group, probably more Android and lower-end. Check: device data from a pilot.

## Sources
All accessed 2026-12-27.
- [Meta Flows guides](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides), [changelog](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/changelogs), [lifecycle](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/lifecycle), [best practices](https://developers.facebook.com/documentation/business-messaging/whatsapp/flows/guides/bestpractices), [error codes](https://developers.secure.facebook.com/docs/whatsapp/flows/reference/error-codes).
- Meta forum threads: [Flow won't open](https://developers.secure.facebook.com/community/threads/535682402595840), [TypeError](https://developers.secure.facebook.com/community/threads/1095504088817855).
- [WhatsApp OS FAQ](https://faq.whatsapp.com/1150261202542208/?locale=en_US), [KaiOS FAQ](https://faq.whatsapp.com/420008397294796), [Android Headlines, Oct 2026](https://androidheadlines.com/2026/10/whatsapp-outdated-phone-login-warning-support.html).
- [StatCounter Mexico](https://gs.statcounter.com/os-market-share/mobile/mexico), [Spain](https://gs.statcounter.com/os-market-share/mobile/spain), [Mexico Android versions](https://gs.statcounter.com/android-version-market-share/mobile-tablet/mexico).
- [Twilio twilio/flows](https://www.twilio.com/docs/content/flows), [whatsapp/flows](https://www.twilio.com/docs/content/whatsapp-flows), [changelog](https://www.twilio.com/en-us/changelog/whatsapp-flows), [sandbox](https://www.twilio.com/docs/whatsapp/sandbox).
- [getkanal](https://getkanal.com/blog/whatsapp-flows-guide-ecommerce): unsourced completion rates.

Searched and found nothing: share of users on old WhatsApp versions, Flows accessibility, vendor data on low-end devices.
