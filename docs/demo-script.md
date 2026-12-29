# Demo video script

**TL;DR:** five minutes, seven sections, three WhatsApp chats. The messages are based on the eval scenarios, and the order of questions was checked against the state machine. How Claude words each reply will vary, so do one practice run of each chat first.

| Time | Section |
|---|---|
| 0:00 to 0:30 | [1. The problem](#1-the-problem-000-to-030) |
| 0:30 to 2:00 | [2. A qualified chat](#2-a-qualified-chat-030-to-200) |
| 2:00 to 2:45 | [3. Everything in one message, then English](#3-everything-in-one-message-then-english-200-to-245) |
| 2:45 to 3:15 | [4. Not eligible, saved as a draft](#4-not-eligible-saved-as-a-draft-245-to-315) |
| 3:15 to 4:10 | [5. The recruiter portal](#5-the-recruiter-portal-315-to-410) |
| 4:10 to 4:40 | [6. Evals](#6-evals-410-to-440) |
| 4:40 to 5:00 | [7. What's next](#7-whats-next-440-to-500) |

## Before you record
- [ ] App running and connected to WhatsApp ([setup checklist](setup-twilio-and-deploy.md)). Rejoin the sandbox if it's been 3 days.
- [ ] **One phone is one candidate.** Best is three numbers joined to the sandbox, so the portal shows three people.
- [ ] **Only one phone?** Run locally. After each chat, film that candidate's portal page. Then stop the app, delete `data/screening.db` and its `-wal` and `-shm` files, and start again. The portal section will only show the last person.
- [ ] **Want a fuller list?** On an empty database, run `uv run screening-seed` before the first chat. It adds seven made-up candidates, and never messages them, even with Twilio connected, so both sample drafts are safe to click. If you use it, say on camera that they're sample data. Filtering by **Not eligible** then shows Bruno and Nuria as well as Marco.
- [ ] **Which number you use matters.** Numbers starting +52, +1 or another +5 start as Mexico. Most others start as Spain, including +34 and +62. Use a Spain-start number for sections 2 and 4. Any number works for section 3.
- [ ] Hide the real phone number. It shows on the candidate page in the portal.
- [ ] Phone mirrored on screen, notifications off. Portal logged in as `demo` in a second window.
- [ ] Record the chats in full, then speed them up in the edit. They won't fit in real time.
- [ ] Use the made-up names below, never a real one.

## 1. The problem (0:00 to 0:30)
**On screen:** the README's problem paragraph, or one slide with the four numbers.

**Say:**
> "Grupo Sazón gets about a thousand applications a week for delivery drivers, in Spain and Mexico. 13 recruiters phone them, about 15 calls a day each. 60% of people never pick up, and 80% of recruiter time goes to people who don't qualify.
> So I flipped it. The candidate messages first, on WhatsApp, and an AI does the screening. Let me show you."

## 2. A qualified chat (0:30 to 2:00)
**On screen:** WhatsApp, full screen. Based on [happy-path-spain-moped](../evals/scenarios/happy-path-spain-moped.yaml).

**Send these, one at a time:**

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name. It also says it's an AI |
| 2 | `Lucía Ferrer Gil` | 18 or over |
| 3 | `Sí` | Right to work |
| 4 | `Sí, soy española` | Where she lives |
| 5 | `28010` | Stores nearby |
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
| 16 | `Todo bien` | **Outcome: qualified** |

**Say while it plays:**
> "It says it's an AI straight away. One short question at a time, like a normal chat.
> She gives a postcode, and it finds the stores she can reach.
> Here it checks the licence against the vehicle. AM covers a moped, so she's fine. The rules are different in Mexico, and they're plain code, not the AI's opinion.
> 'Next Monday' becomes a real date, and it checks that with her.
> It reads everything back once, and she's qualified. She gets a secure link, uploads her licence photo on her phone, and WhatsApp offers her times for a call with a recruiter. She types the number of one, and it's booked."

## 3. Everything in one message, then English (2:00 to 2:45)
**On screen:** WhatsApp, a new candidate. Based on [several-fields-one-message](../evals/scenarios/several-fields-one-message.yaml) and [language-switch-mid-chat](../evals/scenarios/language-switch-mid-chat.yaml).

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name |
| 2 | `Soy Diego Ramírez Soto, vivo en la Roma Norte, tengo carro y licencia tipo A, busco tiempo completo en las noches, tengo 2 años en Uber Eats y puedo empezar el lunes` | 18 or over, nothing he already said |
| 3 | `Sorry, can we switch to English? Yes, I'm 24` | Right to work, **in English** |
| 4 | `Yes, I'm Mexican` | Stores in Mexico City |
| 5 | Tap **All of them** (or type it) | Insurance |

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

## 4. Not eligible, saved as a draft (2:45 to 3:15)
**On screen:** WhatsApp, a new candidate. Based on [no-licence-no-plan](../evals/scenarios/no-licence-no-plan.yaml), moved to Madrid. In the edit, show messages 6 and 7, then jump to 13.

| # | Send | The agent then asks about |
|---|---|---|
| 1 | `Hola, quiero ser repartidor` | Name |
| 2 | `Marco Villegas Cruz, vivo en el 28010 y tengo moto propia` | 18 or over |
| 3 | `Sí` | Right to work |
| 4 | `Sí, soy español` | Stores nearby |
| 5 | Tap **Todas** (or type it) | Licence |
| 6 | `No tengo carnet` | Does he plan to get it? |
| 7 | `No, no me lo pienso sacar` | Insurance |
| 8 | `Sí, me cubre para repartir` | Availability |
| 9 | `Solo fines de semana, por la tarde` | Days and shifts |
| 10 | `Sábado y domingo en la comida`, then `Sí` | Start date |
| 11 | `Ya mismo` | Experience |
| 12 | `Medio año en Glovo` | Reads everything back |
| 13 | `Sí, todo bien` | **"A recruiter will review your application"**, and whether to keep his details |
| 14 | `No, gracias` | Ends the chat |

**Say:**
> "Marco has no licence and no plan to get one, so he doesn't qualify. But the AI doesn't reject him. It says a recruiter will review it, and saves a draft. A person makes that call, not a bot. If he'd said 'I'll have it by March', he'd be a 'not now' with a date, and we'd keep him in mind."

## 5. The recruiter portal (3:15 to 4:10)
**On screen, in order:**
1. The candidate list, with all three people.
2. Tick **Not eligible**. Only Marco is left. Untick it.
3. Search `lucia`, without the accent. Lucía still shows up.
4. Open Lucía. Point at the summary, then the details, stores and transcript.
5. Go back, open the **To review** tab, then Marco. Point at the reason and the exact message.
6. Press **Confirm and send**. The notice arrives on WhatsApp, and the page shows who decided and when.

**Say:**
> "This is what the recruiter gets. Everyone in one list, with their status. I can filter it, or search by name, with or without the accent.
> Here's Lucía. The summary has everything she told us, so there's no need to read the chat. But the whole chat is here if I want it.
> The summary is built by code from her answers, so it can't make anything up.
> And here's Marco's draft, waiting for a person. I see why, and exactly what he'll get, with what he'd need to fix. I confirm, and only now is he told, with a way to reach someone. If the AI got it wrong, I overturn it and say why. And if he gets his licence and writes back, he returns to this list for a new decision."

**With the sample data:** Bruno's 24 hour window has closed, so the page shows his notice as a simulated template before you confirm. Either notice is then saved in the transcript as "Sample, not sent". Nuria only missed her start date, so she's the one to overturn.

**Extra, if you have time:** leave a fourth chat half finished, open the **Test clock panel** and press **Next event**. The "carry on whenever you like" nudge arrives on the phone for real.

## 6. Evals (4:10 to 4:40)
**On screen:** a terminal, then the [scorecard](eval-scorecard.md).

```bash
uv run pytest evals
```

**Say:**
> "How do I know it works? I wrote 30 scripted conversations: clean ones, messy ones, someone who goes quiet, someone who sends their ID number. Each one checks the exact fields and the exact outcome.
> We wrote the expected answers, not the AI. The recorded runs replay for free, with no API key.
> Here's the latest scorecard, including what isn't checked yet."

Read the real numbers off the scorecard on the day. Don't say one that isn't on screen.

## 7. What's next (4:40 to 5:00)
**On screen:** the "Top 5 improvements" list in the [README](../README.md#top-5-improvements).

**Say:**
> "Next I'd connect real recruiter calendars. Before real candidates, automatic data deletion and a proper WhatsApp number.
> The core is small on purpose, and the rest plugs into it. Thanks for watching."
