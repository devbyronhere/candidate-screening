# Lens: conventions

The working rules in `CLAUDE.md` that nothing in CI enforces. They're kept by discipline, so this lens is the discipline.

**Rules to read:**
- The working rules in [CLAUDE.md](../../../CLAUDE.md)
- [docs/CLAUDE.md](../../../docs/CLAUDE.md), for any change under `docs/`
- [settings-in-config-admin-panel-after-gate.md](../../../docs/decisions/settings-in-config-admin-panel-after-gate.md), [settings-yaml-pydantic.md](../../../docs/decisions/settings-yaml-pydantic.md), [core-first-gate.md](../../../docs/decisions/core-first-gate.md)
- The "Other agreed rules" list in [coding-rules.md](../../../docs/coding-rules.md)

## Mandate

- **Every tunable value is a setting.** A number, duration, threshold, limit or list in `src/` that someone might want to tune belongs in `config/*.yaml` with its default, a one-line reason and a decision link, read through `settings.py`. CI checks that each setting has a reason and a link; you check for the value that never became a setting. Where a choice rests on an assumption about how people will behave, it should be a setting.
- **Settings come only from YAML.** No database overrides, no environment variables for settings (env vars hold secrets only, except `PORT` and `PUBLIC_BASE_URL`), nothing in the app writes to config.
- **No silent decisions.** If the code makes a choice no file in `docs/decisions/` records (a new gate rule, a new retry, a new status, a new message shown to candidates), it should be an open question in [docs/open-questions.md](../../../docs/open-questions.md), not decided in code. Code that hard-codes something the docs mark as open is a finding.
- **Docs move with the code.** If the PR changes what an agreed decision says, check in the same PR: the decision file's status and date, its "How we got here", the [decisions index](../../../docs/decisions/README.md), and its block in [why-we-chose.md](../../../docs/why-we-chose.md). A new decision or investigation file without its folder README updated is a finding.
- **Assumptions are labelled.** A new claim or default resting on no evidence goes in [docs/assumptions.md](../../../docs/assumptions.md), and the doc says Evidence, Judgment or Assumption.
- **Core first.** Nothing from the [roadmap](../../../docs/roadmap.md)'s next features or later sections is built until every gate item passes. A PR building one of those is a finding unless the gate is done.
- **No em or en dashes** in docs, config comments, messages or code comments. The brief, quoted word for word, is the only exception.
- **Names and comments never lean on ticket numbers.** No file, function, test, branch or heading named after an issue number. A comment must still make sense with the number deleted.
- **Relative links only** between repo files, never Notion.
- **Time comes from the `Clock`.** CI bans `datetime.now()` and friends outside `clock.py`; report only a workaround (`datetime.fromtimestamp(time.monotonic())`, a default argument evaluated at import).

## Report

Quote the line and name the rule. If it isn't written in `CLAUDE.md`, `docs/coding-rules.md`, `docs/CLAUDE.md` or a decision file, it isn't a finding for this lens.

Good:
```
- **risk** `src/screening/agent/nudges.py:33` - CLAUDE.md working rules: the 45 minute quiet period before a second nudge is hard-coded. It should be a setting in `config/nudges.yaml` with a reason and a link to journey-order-booking-and-reprompts.md.
```

Not a finding: "I'd name this function differently".
