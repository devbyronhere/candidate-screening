---
title: Web chat for the demo, WhatsApp for production
status: agreed
date: 2026-12-29
basis: Evidence + Judgment
backed_by: [../investigations/channels-whatsapp-vs-sms.md, ../investigations/twilio-sandbox-limits.md]
settings: [web_chats_per_day, web_chat_message_max_chars, web_chat_poll_seconds]
---
# Web chat for the demo, WhatsApp for production

Status: agreed by Byron on 29 Dec 2026. Both sides are built: the chat page, and WhatsApp behind it.

## At a glance
- **Decision:** the demo runs on a web chat page at `/chat`. WhatsApp stays as the production channel, with its code and tests kept, and is switched off for the demo.
- **Why:** our WhatsApp replies are being blocked, and nothing in our code fixes that. The brief asks for a screening conversation and doesn't name WhatsApp.
- **Basis:** Evidence for what happened in our live test, Judgment for the choice.
- **What would change it:** a WhatsApp sender whose replies arrive. See [going live](#what-going-live-on-whatsapp-needs).

## Options
| Option | Pros | Cons |
|---|---|---|
| **A. Web chat for the demo, WhatsApp kept for production** (chosen) | Works today. Same agent, checks, summary and portal. Each chat can be a separate candidate | Reviewers don't see it on a phone in WhatsApp. One more page to build |
| B. Wait for Meta to unlock the number | The real channel on camera | No reason given and no date, on hand-in day |
| C. The Twilio sandbox | Real WhatsApp, no registration | Our account's console doesn't offer it |
| D. Another number or provider | Might deliver | A new registration for the same fictional business could end the same way |
| E. Only show the evals and samples | Nothing to build | Nobody can try it |

## Chosen and why
**A.**
- **One agent, two ways in.** A web message is stored and answered by the same code as a WhatsApp one. Only the way in and the way out differ.
- **It says what it is.** The page is labelled "Demo chat, standing in for WhatsApp", and doesn't copy WhatsApp's look.
- **It sits behind the demo login,** so strangers can't spend our Claude credit. At most 50 new chats can start in 24 hours (`web_chats_per_day`).
- **It needs no Twilio account,** only a Claude key.
- **Each chat has a random address** in place of a phone number, so every start is a separate candidate.
- **The candidate picks Spain or Mexico at the start,** since there's no phone number to [read the country from](country-from-phone-number.md).
- **The same rules hold:** no ID numbers or photos in the chat, and made-up data only.

**What the web chat doesn't prove:** delivery on WhatsApp, buttons on a real phone, or templates after 24 hours.

## How we got here
1. **26 Dec:** the channel research picked WhatsApp for reach, and suggested a channel layer we could swap, with a mock chat for the demo ([channels](../investigations/channels-whatsapp-vs-sms.md)). We built for real WhatsApp instead.
2. **29 Dec, our own number:** it registered and showed **Online**. Two real messages arrived and the app answered both in Spanish. Twilio accepted the replies, then marked them undelivered with error 63051.
3. **What that means:** Twilio's docs call it "WhatsApp Sender or Account is Locked" ([63051](https://www.twilio.com/docs/api/errors/63051)). Meta gave no reason. Our best guess is that the business behind the number is made up, but nobody has confirmed that (Assumption).
4. **The sandbox:** its link sends our account to Twilio's new console, which doesn't have one.
5. **The trial account:** it refused a tester from another country.
6. **So we split it:** a web chat to show the agent, WhatsApp kept for a real client.

## What going live on WhatsApp needs
1. **A real, verified business.** Meta's check "can take several weeks" ([Twilio](https://www.twilio.com/docs/whatsapp/self-sign-up)), so start it first. A client that already has a verified number skips the wait.
2. **An approved display name** for the number.
3. **Approved templates,** plus the code to send them, for anything after 24 hours. Today they're [simulated](sender-interface-and-simulated-templates.md).
4. **Delivery status callbacks.** Today the portal says "Sent on WhatsApp" once Twilio accepts a message, even if it never arrives ([webhook](twilio-webhook-ack-then-reply.md)).
5. **One full chat on a real phone,** to check that replies and buttons arrive.

These cover the channel only. Data deletion and the other must-haves are on the [roadmap](../roadmap.md#1-production-ready-before-a-pilot-with-real-candidates).

## What would change it
- **A verified client number whose replies arrive:** WhatsApp goes on. The web chat stays a demo and test tool.
- **A client who wants to screen on their own site too:** the page could become a real channel. It would need its own way to identify people and to stop abuse.
