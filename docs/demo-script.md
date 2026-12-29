# Demo video script

**TL;DR:** the plan the video was recorded from, in clips that were then joined. It's a guide, so the wording and times in the video differ. The pitch comes first: candidates apply on WhatsApp, code makes the decisions, and it feeds a real recruitment platform. Then the app proves it. Compliance, outages, tests, docs and next steps come last.

| Time | Part | On screen |
|---|---|---|
| 0:00 | [1. The problem](#1-the-problem-000) | README |
| 0:15 | [2. Why WhatsApp](#2-why-whatsapp-015) | README, architecture diagram |
| 1:10 | [3. Who decides](#3-who-decides-110) | README, architecture diagram |
| 1:55 | [4. Why a web chat today](#4-why-a-web-chat-today-155) | Web chat decision |
| 2:20 | [5. Two live messages](#5-two-live-messages-220) | Diego's chat |
| 2:55 | [6. A finished chat](#6-a-finished-chat-255) | Lucía's chat |
| 3:30 | [7. The recruiter's side](#7-the-recruiters-side-330) | Portal |
| 4:30 | [8. Built for the real world](#8-built-for-the-real-world-430) | Features page |
| 5:20 | [9. How I know it works](#9-how-i-know-it-works-520) | Scorecard |
| 5:40 | [10. Where to look deeper](#10-where-to-look-deeper-540) | Docs on GitHub |
| 6:05 | [11. What's next](#11-whats-next-605) | Features page |
| 6:45 | End | |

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
5. Turn notifications off, zoom the browser to 125%, and time one full run. If it's over 6:55, use the [cuts](#if-you-run-over).

## 1. The problem (0:00)
**Show:** the README, at the problem paragraph.

> "Grupo Sazón gets about a thousand driver applications a week. Thirteen recruiters phone them. 60% never pick up, and 80% of recruiter time goes to people who don't qualify."

## 2. Why WhatsApp (0:15)
**Show:** the README's architecture diagram. Point at "Candidate on WhatsApp", then at "Recruiter portal" for the last point.

> "So I turned it around, and this is the heart of what I built: candidates apply on WhatsApp. In Spain and Mexico, over nine in ten people online already use it. No app, no website, no form. They say hello, and they're applying.
>
> And WhatsApp gives us more than a form would:
> - No cold calls. They've already chatted with us, so a recruiter's call feels warm.
> - A lead from the first message. We have their number, on an app they use every day.
> - Easy to nudge. If they stop halfway, we message them right there, and they pick up where they left off.
> - It talks back. If an answer isn't clear, it asks again. A form just accepts it.
> - It feeds a real recruitment platform. By the time a recruiter calls, the candidate has passed the rules and picked the time."

## 3. Who decides (1:10)
**Show:** the same diagram. Move along the middle: Claude reads, code decides, Claude words, code checks.

> "The other big choice was not to let the AI run the conversation. Claude reads the message and words the reply. Code makes every decision in between, and checks each reply before it goes out. Because code checks every reply, made-up pay or dates get blocked before they're sent and every rule can be tested and explained.
>
> That also means a small, cheap model is enough: under two cents a screening. So the AI does the repetitive part, and people make the decisions."

**Stay on the diagram:** circle the whole picture.

> "And I kept it simple on purpose: one app and one small database. The README covers how it grows to ten thousand candidates a week."

## 4. Why a web chat today (1:55)
**Show:** the web chat decision.

> "I connected a real WhatsApp number, and messages came in. But WhatsApp blocked our replies, most likely because Grupo Sazón isn't a real business. A real client would use their own verified number, so this goes away.
>
> So today a web chat stands in. Behind it is the same agent, the same rules and the same platform."

## 5. Two live messages (2:20)
**Show:** Diego's chat. Paste this and send it:

```
Soy Diego Ramírez Soto, vivo en la Roma Norte, Ciudad de México, tengo carro y licencia tipo A, busco tiempo completo en las noches, tengo 2 años en Uber Eats y puedo empezar el lunes
```

**Say while it answers:**
> "I'm the candidate now. Real people don't answer one question at a time, so Diego sends nearly everything at once: his name, where he lives, his car, his licence, his hours and his experience.
>
> That's the split in action. Claude reads it, and code works out what's missing. So it doesn't ask for his licence again. It asks if he's 18."

**Send:** `Sorry, can we switch to English? Yes, I'm 24`

> "He switches to English, and it follows, without losing anything."

## 6. A finished chat (2:55)
**Show:** Lucía's chat, from the top. Scroll steadily, and stop at each message below.

> "Here's one I finished earlier."

- **Hi, I'm Grupo Sazón's virtual assistant (AI)**
  > "It says it's an AI straight away, and asks one short question at a time."
- **Which licence do you have? / The AM one**
  > "It checks her licence against her vehicle, and each country has its own rules."
- **This is your summary... Is that right?**
  > "It reads everything back before deciding anything."
- **You can upload your documents here securely**
  > "Her licence photo goes on a secure page, never in the chat."
- **Done! Your call is on Wednesday 30 December at 12:00**
  > "Then she picks a call time, and it's booked. No recruiter has done anything yet."

## 7. The recruiter's side (3:30)
**Show:** the candidate list, Lucía's page, Valeria's page, then **To review** and Bruno. Don't confirm Bruno.

> "This is what recruiters get: everyone in one list. They don't chase or take notes. Every answer is saved from the first message, with the status, the reason and the call time. The other names are sample data.
>
> Lucía's page has a summary, her photo and the whole chat. Code writes the summary from her answers, so nothing is made up.
>
> Valeria doesn't have a licence yet, but she's getting one. A form would lose her. Here she's a 'not now', with what's missing and when she'll be ready.
>
> And this is the part I care about most. The AI never rejects anyone. Bruno doesn't meet a requirement, so it drafts a 'not eligible', with the reason and the message he'd get. A person confirms it or overturns it."

## 8. Built for the real world (4:30)
**Show:** "10. STOP and privacy", then "13. When Claude is down", then "15. Settings". They follow each other down the page.

> "Now, what it takes to run this for real. Hiring is high risk under the EU AI Act, so I designed for that. It says it's an AI, a person signs off every rejection, and ID numbers and photos stay out of the chat.
>
> And things break. Every message is saved before anything else happens. If Claude fails, it retries, then tries a second model.
>
> If that fails too, it tells the candidate to give it a moment, and tries again after 1, 5 and 15 minutes. Then it flags a recruiter.
>
> Distances, nudge times, call hours, licence rules: all settings, each with its reason. The client can change them without touching the code."

## 9. How I know it works (5:20)
**Show:** "16. Evals and review lenses" on the features page, then "Every scenario" on the scorecard.

> "An AI agent can go wrong in ways normal tests don't catch. So I built a system that tests the whole conversation:
> - Made-up candidates chat with the real agent. They send messy answers, switch language, go quiet and send junk.
> - The right outcome is written down first. Code does the marking, not another AI.
> - Outages are tested too. We make Claude fail on purpose, and check nobody is left in silence.
> - Every change is checked automatically. Recorded chats replay for free, so if a change breaks something, we know before it goes live."

## 10. Where to look deeper (5:40)
**Show:** the features page, then the decisions list, then the human sign-off decision.

> "I wrote everything down to make this easier for you to review. You can see how and why it was built, without digging through the code or guessing.
>
> The features page covers what each part does, and why it works that way.
>
> The decisions cover the big choices, more than forty of them. Each has the reason, and what would change my mind. Like why a person signs off every rejection."

## 11. What's next (6:05)
**Show:** "Not in the demo, and why" on the features page, then click through to the roadmap.

> "I built this as if Grupo Sazón were a real client going live, so the docs cover what's missing too. 'Not in the demo, and why' has what must come before real candidates, what's next, and what I left out on purpose.
>
> The roadmap is the full plan, in order. Each item says why it matters and how big it is, often with research already done.
>
> And it works for your agent too. Point it at the repo and quiz it: why is this built this way? Why is that missing? The context is all there.
>
> So that's it. Drivers apply with an app they already have, and recruiters spend their time on people who can do the job. For more detail, start with the README. Thanks for watching."

## If you run over
Cut in this order:
1. The English message in part 5
2. The settings lines in part 8
3. The agent lines in part 11

## If something goes wrong
- **It says it didn't understand:** send the answer again. After two misses it moves on.
- **A slow reply:** keep talking. The words in part 5 are there to cover the wait.
- **A bad live take:** start a new candidate and do Diego again. Lucía's chat isn't affected.
- **Want to show STOP?** It only ends that one made-up candidate, so use a spare chat.
