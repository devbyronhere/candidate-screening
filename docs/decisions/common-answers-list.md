---
title: A list of common short answers, read by code
status: agreed
date: 2026-12-29
basis: Judgment
backed_by: none
settings: none
---
# A list of common short answers, read by code

## At a glance
- **Decision:** one file, [config/common_answers.yaml](../../config/common_answers.yaml), lists the short answers people often send and what each one means, per question and language. When the whole message is on the list for the question just asked, code uses that meaning, whatever the model read.
- **Why:** the model reads most messages well, but "None", "nada" and "cuando sea" came out differently from run to run. A fixed meaning for a fixed phrase never varies.
- **Basis:** Judgment.
- **What would change it:** real chats showing a phrase on the list that people use to mean something else.
- **Agreed:** 29 Dec 2026 by Byron.

## Decision
| Question | They write | It means |
|---|---|---|
| Experience | none, no, nada, ninguna, nunca, cero | No experience |
| Start date | whenever, cuando sea, cuando queráis, ya, asap, cuanto antes | As soon as possible ([start date](start-date-and-ready-soon.md)) |
| Preferred schedule | me da igual, cualquiera, any, lo que sea | Flexible |
| Every other question with a short answer | yes, no, a licence class, a vehicle, "todas" | What it says |

How it works:
- **Whole message only.** "No, tengo dos años" isn't "no", so the model reads it.
- **Only the question just asked.** "Ya" answers the start date, not the licence.
- **Small differences don't matter:** capitals, accents, punctuation, emoji, stretched letters ("siiii") and fillers like "jaja", "lol" or "gracias".
- **It beats the model for that question.** Things the model picked up to remember are kept. One exception: for "which country?", if the model read the other country we [ask again](country-from-phone-number.md), since moving wipes answers.
- **Not used after "what's wrong with it?"** at the read-back. "Ok" there is a nod, so it never confirms.
- **The same list goes into the extraction prompt as examples,** so the model learns from it for longer messages.
- **Not used** for a message with a question in it, or one sent before the question went out.
- **One group counts at every step:** `any_step` holds the clear ways to say "stop messaging me", read with no Claude call ([STOP works without Claude](logging-security-privacy.md#stop-works-without-claude-29-dec)). It isn't in the prompt, since those messages never reach the model.
- **A second group, `mentions`, is matched anywhere in the message** and never fills anything in. Once there was no answer we can use, it picks [how to ask again](reply-checks-and-allowed-facts.md#what-code-guarantees-whatever-the-model-writes-29-dec): "I don't know yet", "thanks", or some experience with no amount. It isn't in the prompt.

**Nothing goes on the list if it could mean two things for that question.** Left out for that reason:

| Phrase | Question | Could mean |
|---|---|---|
| "bike", "scooter" | Vehicle | Two kinds of vehicle |
| "me da igual" | Availability, shifts | Any of the choices, so none is picked |
| "ok" | Keep my details | Consent, or just "got it" |
| "ahorita" | Start date | Now, or some time later |
| "de momento no" | Plan to get a licence | No, or not yet |

## Why
- A wrong reading of a short answer costs a re-ask, or a wrong field nobody notices until the call.
- A list in config is easy to read, test and add to, with no code change.
- It's a list of phrases, not settings, so it sits in its own file and isn't in the settings table.

## Considered and not chosen
- **Prompt examples only:** cheaper to write, but the model can still read the same word two ways.
- **Matching a phrase anywhere in the message:** catches more, but "no" is inside "no, tengo dos años".

## What would change it
- Real chats: add the short answers that got re-asked, remove any that were read wrong.
