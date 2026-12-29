# Sample conversations

**TL;DR:** six chats with Claude's real replies, from the [final eval run](../docs/eval-scorecard.md). The candidates are scripted and made up. Short on time? Read the first one, it takes under a minute.

| Chat | What it shows | Why it matters |
|---|---|---|
| [Qualified, Mexico](several-fields-one-message-typos.md) | Name, area, car, licence, hours, experience and start date in one message, full of typos | It reads them all and only asks for what's missing, so the chat is 10 messages, not 18 |
| [Qualified, Spain](happy-path-spain-moped-es-MX.md) | One answer at a time, with a moped and an AM licence. The candidate uses Mexican words like "motoneta" | The full set of questions, and Spanish licence rules |
| [Not now](licence-mismatch-plans-to-fix-es-MX.md) | A car licence for a 125cc motorbike, with the right one coming in March | A fixable problem becomes a future rider with a date, not a no |
| [Not eligible, as a draft](no-licence-no-plan-typos.md) | No licence and no plan to get one, with slang and typos | They're told a recruiter will review it. The agent never rejects anyone |
| [Switches to English](language-switch-mid-chat-base.md) | Starts in Spanish, asks for English halfway | It switches at once and keeps every answer already given |
| [Goes quiet, then comes back](goes-quiet-and-returns-back-after-window-base.md) | Two nudges, one template after 24 hours, then a reply a day later | It picks up at the same question. The script stops there, so this one doesn't reach an outcome |

**Reading them:**
- "Agent (recorded)" means the message was saved, not sent to a phone.
- "Un segundo…" is the holding message, sent when Claude is slow.
- Templates are simulated and labelled.
