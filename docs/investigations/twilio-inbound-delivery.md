---
title: Are inbound WhatsApp messages lost when Twilio, or our server, is down?
question: If Twilio has an outage, or our webhook is down or slow, do candidates' messages still reach us?
date: 2026-12-28
strength: Moderate
status: settled
feeds_decisions: [../decisions/twilio-webhook-ack-then-reply.md, ../decisions/scheduler-in-app-due-items.md]
supersedes: none
superseded_by: none
---
# Are inbound WhatsApp messages lost when Twilio, or our server, is down?

## At a glance
- **Twilio outage: probably delayed, not lost.** Meta retries delivery to the provider for up to 7 days, and Twilio's status page describes such incidents as "inbound messages may be delayed". No Twilio doc promises redelivery. Basis: Evidence for Meta, Assumption for Twilio.
- **Our server down: Twilio does not redeliver later.** Retries all fit inside 15 seconds, and by default there's one retry, only on a connect failure. After that the webhook call is dropped. Basis: Evidence.
- **But nothing is lost for good.** Twilio stores every inbound message as a Message record, kept 400 days by default, listable through its REST API. So we can catch up ourselves. Basis: Evidence, with one inference to test.
- **Strength:** Moderate. Public docs read on 28 Dec 2026; nothing tried yet.

## Findings
| Question | Answer | Source (read 28 Dec 2026) |
|---|---|---|
| Does Twilio retry a failed webhook? | Only inside 15 s total. Default: 1 retry, on TCP connect or TLS failure only. A 5xx or timeout isn't retried unless configured | [Connection overrides](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides) |
| Can retries be tuned? | Yes, with URL fragments: `#ct` connect timeout, `#rt` read timeout, `#tt` total, `#rc` retry count (0 to 5), `#rp` policy (4xx, 5xx, ct, rt, all) | Same page |
| Is there a fallback URL? | Yes for production senders ("Primary handler fails"); Twilio advises separate infrastructure. Not mentioned for the sandbox | [Availability and reliability](https://www.twilio.com/docs/usage/security/availability-reliability), [error 11200](https://www.twilio.com/docs/api/errors/11200), [sandbox](https://www.twilio.com/docs/whatsapp/sandbox) |
| Are inbound messages stored if the webhook failed? | A Message record is created on receipt, `direction` inbound, filterable by `To`, `From`, `DateSent`. That it's listable after a failed webhook is inferred, not stated | [Message resource](https://www.twilio.com/docs/messaging/api/message-resource) |
| How long are they kept? | Up to 400 days by default, configurable 7 to 400 | [Twilio blog](https://www.twilio.com/en-us/blog/new-data-controls-twilio-messaging), [changelog](https://www.twilio.com/en-us/changelog/messaging-data-availability-updated-to-13-months) |
| Does Meta retry delivery? | "Meta retries delivery with decreasing frequency until the request succeeds, for up to 7 days", and duplicates can happen. Written for direct Cloud API users | [Meta webhooks](https://developers.facebook.com/docs/whatsapp/cloud-api/guides/set-up-webhooks) |
| Has Twilio had such incidents? | Yes, a Meta outage on 14 to 15 Oct 2024: "inbound messages may be delayed" | [Twilio status](https://status.twilio.com/incidents/wx0pfxvsrkz1) |

Searched and found nothing: a Twilio doc on queueing or replaying inbound webhooks after the 15 seconds (a third-party guide also says there's "no built-in replay"); a sandbox fallback URL.

## What it means for the design
- Our earlier reason ("Twilio holds or retries those") was only half right: fine for a Twilio outage, wrong for our own downtime.
- The fix is a catch-up job that lists inbound messages from Twilio and processes any we haven't stored. See the [webhook decision](../decisions/twilio-webhook-ack-then-reply.md).
- Day-one test: stop the server, send a sandbox message, then list it through the API.
