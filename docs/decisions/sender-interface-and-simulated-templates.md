---
title: One sender interface, simulated templates, and a test clock
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md]
settings: [simulated_templates, text_sender, test_clock_enabled, test_clock_presets, test_clock_max_jump_hours]
---
# One sender interface, simulated templates, and a test clock

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: we can't send real templates after the 24 hour window, so a labelled simulation plus a test clock is the honest way to show the full nudge journey in a demo.

**Built (29 Dec):**
- `TwilioSender` (`twilio_api.py`) sends free text and quick replies on WhatsApp. `text_sender` picks it (`twilio`) or the recording sender (`recorded`), which tests and evals always use.
- Templates stay simulated: no real template sender is built yet ([roadmap](../roadmap.md)).
- `WebChatSender` answers people on the demo web chat. `Senders.pick` is the one place that chooses, from the channel stored on the candidate, so a web chat never goes to Twilio.
- With no Twilio account WhatsApp is off, and a warning is logged at start-up. The web chat still works.

**Off for the demo (29 Dec):** in our live test Twilio accepted the replies, but WhatsApp didn't deliver them. So a [web chat](web-chat-for-the-demo.md) stands in, and `TwilioSender` waits for a real client's number.

## At a glance
- **Decision:** all outbound messages go through one sender interface. `TwilioSender` sends in-window messages through Twilio. `SimulatedTemplateSender` logs the rendered template, its category and cost, and marks it sent. An injectable clock fast-forwards the 24 h window.
- **Why:** we planned on Twilio's sandbox when we chose this, and it only allows three built-in templates, so our after-window nudge couldn't really send. A production sender needs Meta business verification, which "can take several weeks" (Evidence, [Twilio sandbox](../investigations/twilio-sandbox-limits.md)).
- **Basis:** Evidence for the sandbox limits, Judgment for the design.
- **What would change it:** templates approved by Meta and a real template sender in the code. Until then `simulated_templates` has to stay on: switching it off stops the app at start-up.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. One interface: real session sends, simulated templates, injectable clock** | Whole design demoable; a real template sender fits the same interface; evals test window logic exactly | Templates aren't really delivered; simulation must be labelled in the portal | Any sandbox demo of a template flow |
| B. Only show in-window behaviour | Nothing simulated | Hides nudges and reminders, which are gate item 4 | If time runs out |
| C. Get a production sender now | Real templates | Several weeks, not possible before hand-in | The pilot |

## Chosen and why
**A.**
- `simulated_templates` is on. Every simulated send shows in the portal transcript with a clear "simulated template" label, the category and the cost.
- `test_clock_enabled` is on in the repo's config, for evals and the hand-in demo, so "25 hours later" runs in seconds. **Production sets it to `false` in `config/nudges.yaml`.** Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
  - **How we got here:** the code review pointed out it's on in the only config we have, while the docs promised off in production. It stays on because this repo is the demo and only admins see the panel, so the production value is written down here.

**How the test clock works (agreed with Byron, 28 Dec):**
- Every part of the code asks a `Clock` for "now", never the system time: the window check, the scheduler tick, nudges, retries and upload link expiry.
- The test clock is system time plus an offset stored in the database, so the webhook and scheduler agree and it survives a restart. One offset for everyone (Judgment: synthetic data, and simpler than an offset per candidate).
- `test_clock_enabled` is a value in config, not a Railway variable, like every other setting. Nobody toggles it during the demo. When on, the portal shows admins a **Test clock** panel:
  - **Next event:** jumps to the next due item and fires it (a nudge, a template, an upload or call reminder). The main demo button: no maths, and it follows the nudge settings if they change.
  - **Presets** from `test_clock_presets` (+1 h, +24 h, +25 h).
  - **Custom:** any amount, such as +3 h.
  - **Reset:** back to zero, for a fresh run on reseeded data.
- After each jump, a scheduler tick runs at once so anything due fires straight away. Forward only, since going back would break message order.
- A banner on every portal page shows the offset ("Test clock: +25 h").
- **Two kinds of time.** Clock time (with the offset) is for anything with a date: the 24 h window, due items, upload link expiry. Elapsed time inside a turn (the 10 s holding message, the 60 s turn budget) uses a real stopwatch, so a jump never cuts a live turn short (Judgment).
- **Custom jumps are capped** at `test_clock_max_jump_hours` (168, a week), so a typo can't jump the demo months ahead (Judgment).
- **Traces, events and the transcript all store clock time.** The offset isn't kept beside each row, so a jump looks like real time passing. Each jump is logged as its own event.
- Twilio's real window doesn't move. Our code picks the sender from our clock, so after a jump it routes to the simulated sender. That's the logic we want to show.

**Demo flow:** start a chat and stop replying mid-screening, then press **Next event** three times:
1. The first free nudge, after an hour of silence. It goes out as a normal message in the chat.
2. The last free nudge, 2 hours before the window closes. The same.
3. The template nudge, an hour after the window closed. Simulated: the transcript shows its text, category and cost.

Then nothing is due. Silence never becomes "not now": they stay in progress. Reply and the chat picks up where it stopped. Someone who qualified and still owes photos gets the 24 h and 72 h upload reminders instead of step 3.

**For production:**
- Suggest reusing the client's verified WhatsApp Business number if they already have one, which skips the weeks of verification.
- Suggest starting Meta business verification on day one of the pilot if they don't.
- We assumed the client has no number yet, so the hand-in runs on a web chat, with simulated templates. The full list is in [going live](web-chat-for-the-demo.md#what-going-live-on-whatsapp-needs).

## Risks
- Templates after the window can't really send (certain): labelled simulation plus the test clock. See [risks](../risks.md).
