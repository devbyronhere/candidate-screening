---
title: Queue and callbacks
question: How should a live recruiter queue estimate waits, and when should it offer a callback instead?
date: 2026-12-26
strength: Weak
status: on-site needed
feeds_decisions: [../decisions/whatsapp-first-24h-window.md]
supersedes: none
superseded_by: none
---
# Queue and callbacks

## At a glance
- **Question:** How do we show a fair wait time, and when do we offer a callback?
- **Answer:** Estimate the wait as place in line times average call length divided by recruiters free, and offer a callback within about 30 seconds or when the wait passes 5 minutes.
- **Changed in the build:** nothing yet. This supports the live queue on the [roadmap](../roadmap.md#2-next-features), which comes after the core gate.
- **Confidence:** Weak. The maths is standard, but patience data is a survey of call-centre staff, from phone queues, not chat.
- **Open on site:** real screening call length and recruiter online hours.

## Conclusions
- Wait for place k is roughly k times average call length divided by recruiters free. A simple form of the Erlang C model. (Strong, [TechTarget, Erlang C](https://www.techtarget.com/enterprise-software/definition/Erlang-C?amp=1))
- With 13 recruiters free and a 6-minute call, place 4 waits about 2 minutes. With 3 free, it's about 8. (Strong maths, Weak inputs)
- People leave fast. Staff surveyed say about 43% of callers give up within a minute and about 62% within two. (Weak, [Call Centre Helper](https://www.callcentrehelper.com/customer-patience-appears-to-be-at-an-all-time-low-209500.htm))
- Best practice is to show both the wait and a callback option and let the person choose. (Weak, [Mindful](https://getmindful.com/blog/how-long-should-customers-hold/))
- WhatsApp business-initiated calls are possible in Spain and Mexico but need per-user permission, and unanswered calls cost you that permission. So a recruiter calling on WhatsApp is a pilot, not a given. (Moderate, [Meta, Cloud API calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling))

## Reasoning
- The headcount of 13 isn't the right input. Breaks and wrap-up mean the live count of free recruiters is what matters.
- If ~43% leave within a minute, waiting 30 seconds before offering a callback is reasonable. 20 to 30 is safer.
- About 1 in 3 people say they'd wait 5 minutes or less, so above 5 minutes we skip the queue and go straight to a callback.
- All the patience data is from phone queues. In a chat, people can leave and come back, so patience may be longer, or shorter because stopping is easy.
- Searched for screening call length for drivers. Found nothing public.
- Meta's page and changelog disagree on daily call permission limits.

## Assumptions
- **Assumption:** a screening call takes 6 minutes. Why: no public figure. On-site: time real calls for a week.
- **Assumption:** callback offer after 30 seconds. Why: the abandonment curve. On-site: A/B test 20, 30 and 60 seconds.
- **Assumption:** show an ETA only up to 5 minutes, cap the queue at 10. Why: patience data and place 10 at ~4.6 minutes. On-site: tune after measuring call length.

## Sources
- [TechTarget, Erlang C](https://www.techtarget.com/enterprise-software/definition/Erlang-C?amp=1), undated, accessed 2026-12-26, the wait formula.
- [Genesys, Erlang C glossary](https://docs.genesys.com/Glossary:Erlang_C), undated, accessed 2026-12-26, the same.
- [Call Centre Helper](https://www.callcentrehelper.com/customer-patience-appears-to-be-at-an-all-time-low-209500.htm), 2022-07-21, staff survey on abandonment by wait time.
- [Nextiva](https://nextiva.com/blog/customer-patience-data-study.html), undated vendor blog, how long people say they'd wait.
- [Mindful](https://getmindful.com/blog/how-long-should-customers-hold/), undated vendor article, when to offer a callback.
- [Meta, Cloud API calling](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling), changelog to 2026-03-23, WhatsApp calling rules.
- [Infobip, business-initiated calling](https://support.infobip.com/docs/whatsapp/whatsapp-business-calling/business-initiated-calling), accessed 2026-12-26, Spain and Mexico listed as supported.
