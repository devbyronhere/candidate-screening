# Demo video script

**TL;DR:** under five minutes, because Loom stops at 5:00. The point comes first: candidates apply on WhatsApp, an app they already have, and that feeds a real recruitment platform. Then the app proves it, with two live messages, a finished chat, the portal and the docs.

| Time | Part | On screen |
|---|---|---|
| 0:00 | [1. The problem](#1-the-problem-000) | README |
| 0:20 | [2. Why WhatsApp](#2-why-whatsapp-020) | README diagram, then the web chat decision |
| 1:15 | [3. Two live messages](#3-two-live-messages-115) | Diego's chat |
| 2:00 | [4. A finished chat](#4-a-finished-chat-200) | Lucía's chat |
| 2:30 | [5. The recruiter's side](#5-the-recruiters-side-230) | Portal |
| 3:10 | [6. Why it's built this way](#6-why-its-built-this-way-310) | Docs on GitHub |
| 3:55 | [7. How I know it works](#7-how-i-know-it-works-355) | Scorecard |
| 4:15 | [8. What's next](#8-whats-next-415) | Features page |
| 4:45 | End | |

## Before you record
**On an empty database, run `uv run screening-seed` first.** It adds the sample candidates, Bruno included, and it refuses once anyone else is in there.

**Then do Lucía's whole chat.** It's your finished chat, and a practice run.

1. Log in to the portal as `demo`, open **Demo chat**, pick **Spain** and start.
2. Send these one at a time. If it asks something in a different order, just answer it.

| # | Send |
|---|---|
| 1 | `Hola, quiero ser repartidor` |
| 2 | `Lucía Ferrer Gil` |
| 3 | `Sí` (18 or over) |
| 4 | `Sí, soy española` |
| 5 | `28010` |
| 6 | Tap **Todas** |
| 7 | `Sí, un ciclomotor de 50cc` |
| 8 | `El AM` |
| 9 | `Sí, el seguro me cubre a mí y también para reparto` |
| 10 | `Media jornada, por las noches` |
| 11 | `Lunes, miércoles y jueves en la cena, y el sábado comida y cena` |
| 12 | `Sí, eso es` |
| 13 | `El lunes que viene` |
| 14 | `Sí` |
| 15 | `Un año en Glovo` |
| 16 | `Todo bien` |
| 17 | Open the upload link and upload a made-up picture, never a real licence |
| 18 | The number of a time tomorrow, so the call is still to come when you film |
| 19 | `Sí` (the moped is in her name) |
| 20 | `20` (hours a week) |
| 21 | `Sí` (keep her details) |

3. **Start Diego's chat in a new tab.** Pick **Mexico**, send `Hola, quiero ser repartidor`, and stop when it asks for his name.
4. **Open these tabs, in this order:**
   1. README on GitHub
   2. `docs/decisions/web-chat-for-the-demo.md`
   3. Diego's chat, with the live message ready to paste
   4. Lucía's finished chat, scrolled to the top
   5. The portal's candidate list
   6. `docs/features.md`
   7. `docs/decisions/README.md`
   8. `docs/decisions/human-sign-off-on-outcomes.md`
   9. `docs/eval-scorecard.md`
5. Turn notifications off, zoom the browser to 125%, and time one full run. If it's over 4:50, use the [cuts](#if-you-run-over).

## 1. The problem (0:00)
**Show:** the README, at the problem paragraph.

> "Grupo Sazón gets about a thousand driver applications a week. Thirteen recruiters phone them. 60% never pick up, and 80% of recruiter time goes to people who don't qualify."

## 2. Why WhatsApp (0:20)
**Show:** the README's architecture diagram, which starts at "Candidate on WhatsApp" and ends at the portal.

> "So I turned it around, and this is the heart of what I built: candidates apply on WhatsApp. In Spain and Mexico, over nine in ten people online already use it. No app to install, no website to find, no form. They open our number, say hello, and they're applying.
>
> That chat feeds a real recruitment platform, so recruiters only spend time on people who can do the job."

**Show:** the web chat decision.

> "I connected a real WhatsApp number. Messages came in and the app answered, but WhatsApp blocked the replies, and gave no reason. My best guess is that it's because Grupo Sazón is made up. A real client would use their own verified business.
>
> So today a web chat stands in. Behind it is the same agent, the same rules and the same platform."

## 3. Two live messages (1:15)
**Show:** Diego's chat. Paste this and send it:

```
Soy Diego Ramírez Soto, vivo en la Roma Norte, Ciudad de México, tengo carro y licencia tipo A, busco tiempo completo en las noches, tengo 2 años en Uber Eats y puedo empezar el lunes
```

**Say while it answers:**
> "I'm the candidate now. Real people don't answer one question at a time, so Diego sends nearly everything at once.
>
> Claude reads the message into structured data. Then plain code checks each answer and decides what's still missing. So it doesn't ask for his licence again. It asks if he's 18."

**Send:** `Sorry, can we switch to English? Yes, I'm 24`

> "He switches to English, and it follows, without losing anything."

## 4. A finished chat (2:00)
**Show:** Lucía's chat. Scroll steadily, and stop where it says so.

> "Here's one I finished earlier. It says it's an AI straight away, and asks one short question at a time.
>
> *(Licence)* It checks her licence against her vehicle, and each country has its own rules.
>
> *(Read-back)* It reads everything back before deciding anything.
>
> *(Upload link)* Her licence photo goes on a secure page, never in the chat. Then she picks a call time, and it's booked. No recruiter has done anything yet."

## 5. The recruiter's side (2:30)
**Show:** the candidate list, then Lucía's page, then **To review** and Bruno. Don't confirm Bruno.

> "This is what recruiters get: everyone in one list, with their status and call time. The other names are sample data.
>
> Lucía's page has a summary, her photo and the whole chat. Code writes the summary from her answers, so nothing is made up.
>
> And this is the part I care about most. The AI never rejects anyone. Bruno doesn't meet a requirement, so it drafts a 'not eligible', with the reason and the message he'd get. A person confirms it or overturns it."

## 6. Why it's built this way (3:10)
**Show:** the features page, then the decisions list, then the human sign-off decision.

> "You don't need to read the code to follow this. The features page covers what each part does, why, and what I left out.
>
> The biggest choice was not to let the AI run the conversation. Claude reads messages and words the replies. Code picks the next question and decides the outcome, so every rule can be tested and explained.
>
> That also means a small, cheap model is enough: under two cents a screening.
>
> Every choice is written down, more than forty, with the reason and what would change my mind. This one is why a person signs off every rejection."

## 7. How I know it works (3:55)
**Show:** the scorecard.

> "I tested it with scripted conversations: messy answers, language switches, people who go quiet. In the last live run, 143 of 144 passed, and every outcome we checked was right."

## 8. What's next (4:15)
**Show:** "Not in the demo, and why" on the features page.

> "I built this as if Grupo Sazón were a real client going live. Before real candidates use it, it needs a verified WhatsApp number with approved templates, automatic data deletion, and a lawyer's check of the rejection wording.
>
> After that, recruiters' real calendars. I left out voice on purpose, until chat is proven.
>
> So candidates apply with an app they already have, the AI does the repetitive part, and people make the decisions. Thanks for watching."

## If you run over
Cut in this order:
1. The English message in part 3
2. "That also means a small, cheap model is enough..." in part 6
3. "After that, recruiters' real calendars..." in part 8

## If something goes wrong
- **It says it didn't understand:** send the answer again. After two misses it moves on.
- **A slow reply:** keep talking. The words in part 3 are there to cover the wait.
- **A bad live take:** start a new candidate and do Diego again. Lucía's chat isn't affected.
- **Want to show STOP?** It only ends that one made-up candidate, so use a spare chat.
