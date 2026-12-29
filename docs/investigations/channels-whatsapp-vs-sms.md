---
title: Channels, WhatsApp vs SMS vs others
question: Which channel should candidates in Spain and Mexico use to apply, and what does WhatsApp's 24-hour window mean for the flow?
date: 2026-12-26
strength: Moderate
status: on-site needed
feeds_decisions: [../decisions/whatsapp-first-24h-window.md, ../decisions/journey-order-booking-and-reprompts.md, ../decisions/web-chat-for-the-demo.md]
supersedes: none
superseded_by: none
---
# Channels, WhatsApp vs SMS vs others

**Note, 29 Dec:** WhatsApp is still the production pick. The demo runs on a web chat, because replies from our number were blocked and our Twilio account has no sandbox ([decision](../decisions/web-chat-for-the-demo.md)).

## At a glance
- **Question:** WhatsApp, SMS or something else for driver applicants, and how do its rules shape the flow?
- **Answer:** WhatsApp first, started by the candidate, with everything collected inside the free 24-hour window and one paid template nudge after it.
- **Changed in the build:** candidate-started chat, window expiry tracked per candidate, one utility template nudge, opt-in proof stored, pluggable channel layer, mock chat for the demo.
- **Confidence:** Moderate. Reach data is strong for the general population, but there's nothing on driver applicants and no hiring study on reply rates.
- **Open on site:** Grupo Sazón's real reply rates by channel, and how applicants arrive today.

## Conclusions
- WhatsApp reaches about 91 to 95% of internet users in both Spain and Mexico. (Strong, [CNMC](https://www.cnmc.es/eu/node/420468?back=news), [Statista Mexico](https://www.statista.com/statistics/1310373/favorite-social-media-mexico))
- Telegram is far behind in Spain, about 17%. Not worth a second channel at launch. (Strong, [CNMC](https://www.cnmc.es/eu/node/420468?back=news))
- WhatsApp gets more replies than SMS, about 27 points more in the one solid study, though not in hiring. (Moderate, [IZA DP 15263](https://www.iza.org/publications/dp/15263))
- Free-form replies are allowed for 24 hours after each candidate message. After that, only paid, pre-approved templates, and only to opted-in users. (Strong, [Meta pricing](https://developers.facebook.com/docs/whatsapp/pricing))
- A marketing template costs about USD 0.08 in Spain, a utility one about USD 0.02. So nudges should be utility, and few. (Moderate, [Gallabox rate card](https://docs.gallabox.com/pricing-and-billing/whatsapp-pricing/rate-card.md))
- The Twilio sandbox works for a demo but sessions expire every 3 days and only joined numbers get messages. (Strong, [Twilio sandbox](https://www.twilio.com/docs/whatsapp/sandbox))

## Reasoning
- Reach is near total in both countries, so WhatsApp doesn't exclude anyone a phone call would reach.
- The 60% no-answer problem is about calls. A chat the candidate starts themselves skips the cold call entirely.
- Since the window resets on every candidate message, the cheapest flow is to collect everything while the candidate is active, and hand qualified people to a recruiter before the window closes.
- Searched for driver or hiring reply-rate data by channel in Spain or Mexico. Found none. Vendor "98% open rate" claims have no method, so we ignored them.
- Meta's own rate files weren't readable, so prices come from a reseller. A second reseller shows lower figures. Prices only size the nudge budget, they don't change the channel choice.

## Assumptions
- **Assumption:** driver applicants use WhatsApp at roughly the general rate. Why: no driver-specific data. On-site: pull applicant contact and reply rates by channel for the last 90 days.
- **Assumption:** planning rates are the Gallabox table plus 25%. Why: resellers disagree and Meta's CSV wasn't readable. On-site: get Meta's list rates plus the provider's markup.
- **Assumption:** most messages land inside the window, with one utility nudge per silent candidate. Why: first contact comes from the candidate via a link, QR code or ad. On-site: ask how applicants arrive and whether a phone number is captured with consent.

## Sources
- [Meta, WhatsApp pricing](https://developers.facebook.com/docs/whatsapp/pricing), accessed 2026-12-26, per-message pricing by category and the 24-hour window.
- [WhatsApp Business Policy](https://whatsappbusiness.com/policy/), updated 2026-01-01, opt-in and opt-out rules.
- [Gallabox rate card](https://docs.gallabox.com/pricing-and-billing/whatsapp-pricing/rate-card.md), accessed 2026-12-26, reseller rates for Spain and Mexico from 2026-10-01.
- [GoHighLevel pricing changelog](https://ideas.gohighlevel.com/changelog/updated-whatsapp-per-message-pricing-effective-july-2026), accessed 2026-12-26, a second, lower reseller view.
- [Twilio WhatsApp sandbox](https://www.twilio.com/docs/whatsapp/sandbox), modified 2026-08-19, sandbox limits.
- [CNMC](https://www.cnmc.es/eu/node/420468?back=news), survey date not found, WhatsApp vs Telegram use in Spain.
- [Statista, WhatsApp in Europe](https://statista.com/statistics/1005178/share-population-using-whatsapp-europe), Q3 2024, Spain penetration.
- [Statista, Mexico](https://www.statista.com/statistics/1310373/favorite-social-media-mexico), Q2 2025, read via search summary, Mexico reach.
- [IZA DP 15263](https://www.iza.org/publications/dp/15263), accessed 2026-12-26, WhatsApp vs SMS vs voice response rates in a Colombia survey.
