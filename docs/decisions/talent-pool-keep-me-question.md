---
title: Ask everyone the keep-me question at the end
status: agreed
date: 2026-12-26
basis: Evidence + Assumption
backed_by: [../investigations/talent-pool-consent.md, ../investigations/legal-ai-act-gdpr-mexico-incentives.md]
settings: [retention_months]
---
# Ask everyone the keep-me question at the end

## At a glance
- **Decision:** At the end of every chat, ask a separate yes or no question about keeping their details for future roles. Silence counts as no.
- **Why:** Spain's data protection authority (AEPD) says a talent pool needs its own consent. Asking everyone lets the client run an urgent "message everyone" campaign later, legally.
- **Basis:** Evidence for the consent rule, Assumption for the 12 month default.
- **What would change it:** The client's DPO setting a different retention period or wording.

## Decision

Wording:

```
Can we keep your details for up to {retention_months} months and contact you if a suitable driver role opens? Reply YES or NO. You can say STOP any time. Your answer doesn't affect this application.
```

- `{retention_months}` comes from the `retention_months` setting. Default 12, labelled Assumption, to be set by the client's DPO.
- **Nothing deletes by it yet.** Byron, 29 Dec 2026: deleting photos and records after `retention_months` is a compliance requirement, to be done after the demo and before any real candidate uses this. ID document photos are personal data, and we promise "up to 12 months". Scope and safeguards are in the [roadmap](../roadmap.md#compliance-must-be-done-before-launch).
- **Built 29 Dec:** code adds this wording after the outcome, and the model never writes it. Until then the model reworded it ("shall we keep you in mind?"), so a yes wasn't the consent agreed here. The Yes and No buttons stand in for "Reply YES or NO", which keeps the whole message under 300 characters.
- In Spanish (our translation, for the DPO to check): "¿Guardamos tus datos hasta {retention_months} meses y te escribimos si sale un puesto de repartidor? Puedes decir STOP cuando quieras. No afecta a esta solicitud."
- **STOP gets its own reply:** "Done. We won't message you again or keep your details for other openings." Once, and nothing after it. Code reads a clear STOP itself, so it works when Claude is down ([how](logging-security-privacy.md#stop-works-without-claude-29-dec)).
- **When they get it:** not now and not eligible with the outcome, verified after the call and the optional questions. Someone who qualifies and never uploads isn't asked.
- Verified candidates get a prefix, "Thanks! Separately, in case this role doesn't work out:", so it doesn't sound like a rejection.
- Asked at the end, separate from the application, so the answer can't affect the outcome.
- Silence counts as no.
- Only people who said yes may be contacted about other roles. STOP turns a yes into a no. Contacting them isn't built yet ([roadmap](../roadmap.md)).
- No A/B testing of the wording for opt-in rate. Testing for clarity only is a future idea, after DPO sign-off.

## Why
- Consent must be free, specific and separate. Bundling it with the application would fail that.
- Asking at the end means the candidate already knows their outcome, so the choice is fairer.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| End of chat, everyone (chosen) | Separate, fair, biggest legal pool | One more message |
| Up front, before screening | Captures drop-offs | Feels bundled, lower trust |
| Only not now | Shorter for others | Loses qualified people who later drop out |

## What would change it
- A DPO ruling on retention or wording. Change the setting, not the code.
