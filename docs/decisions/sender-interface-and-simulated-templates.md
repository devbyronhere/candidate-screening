---
title: One sender interface, simulated templates on the sandbox, and a test clock
status: agreed
date: 2026-12-28
basis: Evidence + Judgment
backed_by: [../investigations/twilio-sandbox-limits.md]
settings: [simulated_templates, text_sender, test_clock_enabled, test_clock_presets, test_clock_max_jump_hours]
---
# One sender interface, simulated templates on the sandbox, and a test clock

Status: agreed by Byron on 28 Dec 2026 on the technical decisions review page, as recommended. Reason: the sandbox can't send real templates after the 24 hour window, so a labelled simulation plus a test clock is the honest way to show the full nudge journey in a demo. Built on the scheduler branch. Since 29 Dec the real `TwilioSender` (`twilio_api.py`) sends free text and quick replies; `text_sender` picks it (`twilio`) or the recording sender (`recorded`), which tests and evals always use. Templates stay simulated. A run with no Twilio account records replies instead of sending them, and logs a warning at start-up.

## At a glance
- **Decision:** all outbound messages go through one sender interface. `TwilioSender` sends in-window messages for real. `SimulatedTemplateSender` logs the rendered template, its category and cost, and marks it sent. An injectable clock fast-forwards the 24 h window.
- **Why:** the sandbox only allows Twilio's three built-in templates, so our after-window nudge and recruiter template nudges can't really send. A production sender needs Meta business verification, which "can take several weeks" (Evidence, [Twilio sandbox](../investigations/twilio-sandbox-limits.md)).
- **Basis:** Evidence for the sandbox limits, Judgment for the design.
- **What would change it:** a verified production sender before hand-in. Then switch `simulated_templates` off.

## Options
| Option | Pros | Cons | Best for |
|---|---|---|---|
| **A. One interface: real session sends, simulated templates, injectable clock** | Whole design demoable; real sender is one setting away; evals test window logic exactly | Templates aren't really delivered; simulation must be labelled in the portal | Any sandbox demo of a template flow |
| B. Only show in-window behaviour | Nothing simulated | Hides nudges and reminders, which are gate item 4 | If time runs out |
| C. Get a production sender now | Real templates | Several weeks, not possible before hand-in | The pilot |

## Chosen and why
**A.**
- `simulated_templates` is on while on the sandbox. Every simulated send shows in the portal transcript with a clear "simulated template" label, the category and the cost.
- `test_clock_enabled` is on in the repo's config, for evals and the hand-in demo, so "25 hours later" runs in seconds. **Production sets it to `false` in `config/nudges.yaml`.** Agreed 29 Dec 2026 (Byron is reviewing it on the decisions review page and may change it).
  - **How we got here:** the code review pointed out it's on in the only config we have, while the docs promised off in production. It stays on because this repo is the demo and only admins see the panel, so the production value is written down here.

**How the test clock works (agreed with Byron, 28 Dec):**
- Every part of the code asks a `Clock` for "now", never the system time: the window check, the scheduler tick, nudges, retries and upload link expiry.
- The test clock is system time plus an offset stored in the database, so the webhook and scheduler agree and it survives a restart. One offset for everyone (Judgment: synthetic data, and simpler than an offset per candidate).
- `test_clock_enabled` is a value in config, not a Railway variable, like every other setting. Nobody toggles it during the demo. When on, the portal shows admins a **Test clock** panel:
  - **Next event:** jumps to the next due item and fires it (nudge, window closing, 72 h reminder). The main demo button: no maths, and it follows the nudge settings if they change.
  - **Presets** from `test_clock_presets` (+1 h, +24 h, +25 h).
  - **Custom:** any amount, such as +3 h.
  - **Reset:** back to zero, for a fresh run on reseeded data.
- After each jump, a scheduler tick runs at once so anything due fires straight away. Forward only, since going back would break message order.
- A banner on every portal page shows the offset ("Test clock: +25 h").
- **Two kinds of time.** Clock time (with the offset) is for anything with a date: the 24 h window, due items, upload link expiry, the stale-reply check, retention. Elapsed time inside a turn (the 10 s holding message, the 60 s turn budget, the 10 s and 1 min send retries) uses a real stopwatch, so a jump never cuts a live turn short (Judgment).
- **Custom jumps are capped** at `test_clock_max_jump_hours` (168, a week), so a typo can't jump months and set off the retention purge on demo data (Judgment).
- **Traces and events store real time plus the offset at that moment,** so analysis afterwards isn't confused by jumps. The transcript shows clock time, which is what the demo needs.
- Twilio's real window doesn't move. Our code picks the sender from our clock, so after a jump it routes to the simulated sender. That's the logic we want to show.

**Demo flow:** chat on WhatsApp and stop replying; **Next event** sends the real in-window nudge to the phone; **Next event** again closes the window, so the template nudge is simulated, shown in the transcript with its text, category and cost; reply on WhatsApp and a new window opens and the chat resumes; optionally **Next event** again for the 72 h reminder and "not now".

- For the demo, the recruiter joins the sandbox too, so [recruiter nudges](recruiter-portal-and-whatsapp.md) go as free text inside an open window.
- Sandbox sessions expire 3 days after joining: rejoin before the demo and script the join step in the README.

**For production:**
- Suggest reusing the client's verified WhatsApp Business number if they already have one, which skips the weeks of verification.
- Suggest starting Meta business verification on day one of the pilot if they don't.
- We assumed no existing number, so we chose simulation for the hand-in.

## Risks
- Templates after the window can't really send (certain): labelled simulation plus the test clock. See [risks](../risks.md).
