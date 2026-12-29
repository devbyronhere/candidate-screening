# Demo video script

**TL;DR:** five and a half minutes, seven sections, three chats. They work from any phone, with an extra step if the agent asks which country. The order of questions was checked by running each chat through the real turn code. How Claude words each reply will vary, so do one practice run of each chat first.

| Time | Section |
|---|---|
| 0:00 to 0:25 | [1. The problem](#1-the-problem-000-to-025) |
| 0:25 to 2:15 | [2. Qualified, uploaded and booked](#2-qualified-uploaded-and-booked-025-to-215) |
| 2:15 to 3:00 | [3. Everything in one message, then English](#3-everything-in-one-message-then-english-215-to-300) |
| 3:00 to 3:30 | [4. Not eligible, saved as a draft](#4-not-eligible-saved-as-a-draft-300-to-330) |
| 3:30 to 4:30 | [5. The recruiter portal](#5-the-recruiter-portal-330-to-430) |
| 4:30 to 5:00 | [6. Evals](#6-evals-430-to-500) |
| 5:00 to 5:30 | [7. What's next](#7-whats-next-500-to-530) |

## Before you record
- [ ] **Check that replies arrive where you'll film the chats.** On 29 Dec our WhatsApp number was still locked by Meta ([where it stands](open-questions.md#now-29-dec)). The messages below are the same wherever the chat runs. If it isn't WhatsApp, say so on camera.
- [ ] App running ([setup checklist](setup-twilio-and-deploy.md)), with `PUBLIC_BASE_URL` set. Without it Lucía gets no upload link, and there's no booking to film.
- [ ] **One number is one candidate.** Best is three, so the portal shows three people.
- [ ] **Only one number?** Run locally. After each chat, film that candidate's portal page. Then stop the app, delete `data/screening.db` and its `-wal` and `-shm` files, and start again. The portal section will only show the last person.
- [ ] **Never send STOP from a number you still need.** It silences that number for good. If you want to show it, make it the very last thing you film.
- [ ] **Know if you'll get the country question.** The agent guesses the country from the number, then asks "¿En qué país quieres trabajar?" if the address is in the other one. Each section has that reply as its own step.

  | Your number starts | It guesses | Sections 2 and 4 (Madrid) | Section 3 (Mexico City) |
  |---|---|---|---|
  | +34, and most others | Spain | Skip the country step | No step needed |
  | +52, +1 or another +5 | Mexico | Do the country step | No step needed |
- [ ] **A made-up photo for the upload,** JPEG or PNG, on the phone. Never a real licence.
- [ ] **Want a fuller list?** On an empty database, run `uv run screening-seed` before the first chat. It adds seven made-up candidates, and never messages them, even with Twilio connected, so both sample drafts are safe to click. If you use it, say on camera that they're sample data. Filtering by **Not eligible** then shows Bruno and Nuria as well as Marco.
- [ ] Hide the real phone number. It shows on the candidate page in the portal.
- [ ] Chat on screen, notifications off. Portal logged in as `demo` in a second window.
- [ ] Record the chats in full, then speed them up in the edit. They won't fit in real time.
- [ ] Use the made-up names below, never a real one.

**If a reply starts "Perdona, no he entendido tu última respuesta":** it couldn't use the answer. Just answer again. A second miss on the same question gets "No pasa nada, un reclutador te lo preguntará" and moves on, so redo that take.

## 1. The problem (0:00 to 0:25)
**On screen:** the README's problem paragraph, or one slide with the four numbers.

**Say:**
> "Grupo Sazón gets about a thousand applications a week for delivery drivers, in Spain and Mexico. 13 recruiters phone them. 60% of people never pick up, and 80% of recruiter time goes to people who don't qualify.
> So I flipped it. The candidate messages first, on WhatsApp, and an AI does the screening. Let me show you."

## 2. Qualified, uploaded and booked (0:25 to 2:15)
**On screen:** the chat, full screen. Based on [happy-path-spain-moped](../evals/scenarios/happy-path-spain-moped.yaml).

**Send these, one at a time:**

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name. It also says it's an AI |
| 2 | `Lucía Ferrer Gil` | 18 or over |
| 3 | `Sí` | Right to work |
| 4 | `Sí, soy española` | Where she lives |
| 5 | `28010` | Stores nearby, or which country |
| 5a | **Only if it asks which country:** tap **España** (or type it). Skip on a +34 number | Right to work again, now for Spain |
| 5b | **Only after 5a:** `Sí, soy española` | Stores nearby |
| 6 | Tap **Todas** (or type it) | Own vehicle |
| 7 | `Sí, un ciclomotor de 50cc` | Licence |
| 8 | `El AM` | Insurance |
| 9 | `Sí, el seguro me cubre a mí y también para reparto` | Availability |
| 10 | `Media jornada, por las noches` | Days and shifts |
| 11 | `Lunes, miércoles y jueves en la cena, y el sábado comida y cena` | Reads the shifts back |
| 12 | `Sí, eso es` | Start date |
| 13 | `El lunes que viene` | Confirms the date |
| 14 | `Sí` | Experience |
| 15 | `Un año en Glovo` | Reads everything back |
| 16 | `Todo bien` | **Outcome: qualified,** with the upload link |
| 17 | Open the link, upload the photo | **Verified.** Lists up to 10 numbered call times |
| 18 | `2` | Confirms the day and time, then an optional question: is the moped in her name? |
| 19 | `Sí` | Optional: how many hours a week she'd like |
| 20 | `20` | Whether to keep her details for other jobs |
| 21 | `Sí` | Thanks her and repeats the call time |

In the edit, spend the time on 1 to 8, 13, and 16 to 18. Speed through the rest, and cut 5a and 5b if you had them.

**Say while it plays:**
> "It says it's an AI straight away. One short question at a time, like a normal chat.
> She gives a postcode, and it finds the stores she can reach.
> Here it checks the licence against the vehicle. AM covers a moped, so she's fine. The rules are different in Mexico, and they're plain code, not the AI's opinion.
> 'Next Monday' becomes a real date, and it checks that with her.
> It reads everything back once, and she's qualified.
> Now the proof. She opens a secure page and uploads her licence photo there, because we never take documents in the chat.
> The moment it's in, she gets times for a call. She types a number, and it's booked. No recruiter has done anything yet."

## 3. Everything in one message, then English (2:15 to 3:00)
**On screen:** the chat, a new candidate. Based on [several-fields-one-message](../evals/scenarios/several-fields-one-message.yaml) and [language-switch-mid-chat](../evals/scenarios/language-switch-mid-chat.yaml).

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name |
| 2 | `Soy Diego Ramírez Soto, vivo en la Roma Norte, Ciudad de México, tengo carro y licencia tipo A, busco tiempo completo en las noches, tengo 2 años en Uber Eats y puedo empezar el lunes` | 18 or over, nothing he already said |
| 2a | **Only if it asks which country:** tap **México** (or type it). It shouldn't, on any number, +34 and +52 included | 18 or over |
| 3 | `Sorry, can we switch to English? Yes, I'm 24` | Right to work, **in English** |
| 4 | `Yes, I'm Mexican` | Stores in Mexico City |
| 5 | Tap **All of them** (or type it) | Insurance |

**Keep "Ciudad de México" in message 2.** It names the country, so there's no question. From a number it reads as Spanish, "Roma Norte" alone makes it ask.

You can cut here. To finish the chat, so the portal shows him as qualified:

| # | Send | The agent then asks about |
|---|---|---|
| 6 | `Yes, it covers me and deliveries` | Days and shifts |
| 7 | `Monday to Saturday, dinner` | Reads the shifts back |
| 8 | `Yes` | Confirms the date |
| 9 | `Yes, that Monday` | Reads everything back |
| 10 | `All correct` | **Outcome: qualified** |

**Say:**
> "People don't answer one question at a time. Diego sends nearly everything at once, and it only asks for what's missing.
> He lives in Mexico City, so it uses Mexican rules and Mexican words.
> Then he switches to English, and it follows. Nothing is lost and nothing gets asked twice."

## 4. Not eligible, saved as a draft (3:00 to 3:30)
**On screen:** the chat, a new candidate. Based on [no-licence-no-plan](../evals/scenarios/no-licence-no-plan.yaml), moved to Madrid. In the edit, show messages 6 and 7, then jump to 13.

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name |
| 2 | `Marco Villegas Cruz, vivo en el 28010 y tengo moto propia` | 18 or over |
| 3 | `Sí` | Right to work, or which country |
| 3a | **Only if it asks which country:** tap **España** (or type it). Skip on a +34 number | Right to work |
| 4 | `Sí, soy español` | Stores nearby |
| 5 | Tap **Todas** (or type it) | Licence |
| 6 | `No tengo carnet` | Does he plan to get it? |
| 7 | `No, no me lo pienso sacar` | Insurance |
| 8 | `Sí, me cubre para repartir` | Availability |
| 9 | `Solo fines de semana, por la tarde` | Days and shifts |
| 10 | `Sábado y domingo en la comida`, then `Sí` | Start date |
| 11 | `Ya mismo` | Experience |
| 12 | `Medio año en Glovo` | Reads everything back |
| 13 | `Sí, todo bien` | **"A recruiter will review your application",** which licence the job needs, and whether to keep his details |
| 14 | `No, gracias` | Ends the chat |

**Say:**
> "Marco has no licence and no plan to get one, so he doesn't qualify. But the AI doesn't reject him. It says a recruiter will review it, tells him which licence he'd need, and saves a draft. A person makes that call, not a bot. If he'd said 'I'll have it by March', he'd be a 'not now' with a date."

## 5. The recruiter portal (3:30 to 4:30)
**On screen, in order:**
1. The candidate list, with all three people, and Lucía's call time.
2. Tick **Not eligible**. Only Marco is left. Untick it.
3. Search `lucia`, without the accent. Lucía still shows up.
4. Open Lucía. Point at the summary, then the licence photo, the call and the transcript.
5. Go back, open the **To review** tab, then Marco. Point at the reason and the exact message.
6. Press **Confirm and send**. The notice arrives in his chat, and the page shows who decided and when.

**Say:**
> "This is what the recruiter gets. Everyone in one list, with their status and their call time. I can filter it, or search by name, with or without the accent.
> Here's Lucía. The summary has everything she told us, her photo is here to check, and the whole chat is below if I want it.
> The summary is built by code from her answers, so it can't make anything up.
> And here's Marco's draft, waiting for a person. I see why, and exactly what he'll get. I confirm, and only now is he told, with a way to reach someone. If the AI got it wrong, I overturn it and say why. And if he gets his licence and writes back, he returns to this list for a new decision."

**With the sample data:** Bruno's 24 hour window has closed, so the page shows his notice as a simulated template before you confirm. Either notice is then saved in the transcript as "Sample, not sent". Nuria only missed her start date, so she's the one to overturn.

**Extra, if you have time:** leave a fourth chat half finished, open the **Test clock panel** and press **Next event**. It fires whatever is due next for anyone, so Diego's upload reminder may come first. Press again until the fourth chat's nudge arrives in the chat: "¡Sigamos!", then the question they stopped at ("Let's carry on!" in English).

## 6. Evals (4:30 to 5:00)
**On screen:** a terminal, then the [scorecard](eval-scorecard.md).

```bash
uv run pytest evals
```

**Say:**
> "How do I know it works? I wrote 33 scripted conversations: clean ones, messy ones, someone who goes quiet, someone who sends their ID number. 29 of them run today. Each one checks the exact fields and the exact outcome.
> I set the expected answers, not the AI. The recorded runs replay for free, with no API key.
> Here's the latest scorecard, including what isn't checked yet."

Read the real numbers off the scorecard on the day. Don't say one that isn't on screen.

## 7. What's next (5:00 to 5:30)
**On screen:** the "Top 5 improvements" list in the [README](../README.md#top-5-improvements).

**Say:**
> "Before any real candidate, it needs to delete data on time, and WhatsApp has to approve our templates, so nudges can reach people after 24 hours. For now those are simulated, and labelled.
> After that, real recruiter calendars, so several calls can happen at once.
> The core is small on purpose, and the rest plugs into it. Thanks for watching."
