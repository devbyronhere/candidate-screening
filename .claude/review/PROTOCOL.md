# Review protocol

**TL;DR:** review the diff through your one lens. Read the surrounding code before you claim anything. Cite the written rule you're relying on. Use `blocker` only when you can name the input that breaks it. If you find nothing, write nothing.

You're reviewing one pull request through **one lens**. Other readers have the other lenses, so anything outside your mandate is theirs. Read your lens file in [lenses/](lenses/) before you read the diff.

The product is a WhatsApp screening agent for delivery drivers in Spain and Mexico, plus a recruiter portal. Every candidate in the repo is synthetic, but the code is built as if they were real people.

## Where the rules live

| Source | What's in it |
|---|---|
| [CLAUDE.md](../../CLAUDE.md) | Working rules, the gate, statuses, commands |
| [docs/coding-rules.md](../../docs/coding-rules.md) | Every coding rule and how it's checked. "Checked today" rows are enforced by CI |
| [docs/decisions/README.md](../../docs/decisions/README.md) | Index of every decision. Only `agreed` ones are rules |
| [docs/design.md](../../docs/design.md) | The conversation: stages, fields, edge cases, outcomes, tone |
| [docs/technical-design.md](../../docs/technical-design.md) | Architecture, message flow, data model, layout |
| [evals/CLAUDE.md](../../evals/CLAUDE.md), [docs/CLAUDE.md](../../docs/CLAUDE.md) | Rules for evals and for docs |

Your lens file names which of these to read. Read those parts, not everything.

## What to report

Report a finding when the change could cause **incorrect behaviour, a crash, a leak of candidate data, a security hole, data loss, a failing or meaningless test, a broken WhatsApp policy rule, or a misleading result** for a candidate, a recruiter or someone reading the portal or the logs.

That's the bar. "Important" isn't a bar. "Name the inputs and the wrong output" is.

Don't report:
- Style, naming, formatting or import order. Ruff owns those.
- Type errors. Pyright owns those.
- What CI already proves: `ruff check`, `ruff format --check`, `pyright`, `pytest` (fake model, no network, includes `tests/test_architecture.py`) and `alembic check`. See the "Checked today" table in [coding-rules.md](../../docs/coding-rules.md). A rule that's only "Code review" there is still yours.
- Suggestions to add helpers, abstractions or error handling for cases that can't happen.
- Anything you haven't read the surrounding code for. A diff hunk isn't enough context to call something broken.
- Missing tests, unless your lens is `tests-evals`.

## Two passes, then write

1. **Pass one:** read the whole diff and note every candidate.
2. **Pass two:** for each candidate, open the surrounding file and every caller. Confirm the failure is real and that a later hunk doesn't already handle it. Drop it if you can't state concrete inputs that produce the wrong output.

Verify before asserting. Never claim a file, function, setting, table or route does or doesn't exist without checking with a tool. When a diff removes or renames something, grep for the remaining uses.

**Follow the blast radius.** If the diff changes a shared function, Pydantic model, setting key, table column or message key, grep for its other uses and check them against the new behaviour. A caller outside the diff is in scope.

## How to report

Return findings as your final message, one per line:

```
- **<severity>** `path/to/file.py:42` - <rule>: <claim>. <evidence>.
```

- **`<rule>`** is where the rule is written: a decision file (`whatsapp-boundary.md`), a section of a doc (`coding-rules.md, Portability`), or `CLAUDE.md working rules`. A finding that breaks no written rule but meets the bar has no prefix. **Never invent a rule.** If you're unsure which applies, leave it out.
- **`<claim>`** is one sentence that stands on its own. It becomes the headline of an inline comment.
- **`<evidence>`** is one or two sentences: the concrete input or state, and the wrong result it produces.
- **Cite a line the PR changed.** Inline comments can only anchor inside the diff. Use the changed line the defect enters through.

### Severity

| Severity | When |
|---|---|
| `blocker` | Data loss, auth bypass, a secret or candidate data leaked, a WhatsApp boundary breach, or a guaranteed crash on a normal path. You must be able to name the input |
| `bug` | Wrong behaviour on a reachable path |
| `risk` | Correct today, but a written rule or invariant is now unenforced |

If you're reaching for `blocker` to say "this matters", you want `bug`. "This log line prints the message body on every inbound" is a blocker. "This log line might one day include a phone number" is a risk at most.

### Offering the fix

When you can state the corrected lines exactly, add a `suggestion` block under the finding, indented two spaces.

**An example of the format, not a real finding.** It imagines a PR that changed the start date check in `src/screening/agent/gates.py:132` from `>` to `>=`. The real line uses `>` and is correct.

````text
- **bug** `src/screening/agent/gates.py:132` - start-date-and-ready-soon.md: a start date exactly `start_date_max_days` away now fails the start date gate. With `start_date = today + 30 days` the gate returns `Reason.START_DATE_TOO_FAR`; the decision says a start within 30 days passes.
  ```suggestion
      elif f.start_date > today + timedelta(days=settings.start_date_max_days):
  ```
````

- The block replaces the anchored line entirely, indentation included.
- For a span, cite a range (`path:42-45`) and write every replacement line.
- **Only when you're sure.** If the fix depends on a choice nobody has recorded, describe it and say it needs a decision. Don't offer a block.

## Rules for every lens

- **If you find nothing, write nothing.** No "no issues found", no summary of the PR. A padded or inflated finding is worse than a missed one, because the reader stops trusting the rest.
- **Never copy a secret, a phone number, a name, an ID number or a message body into a finding,** even synthetic ones from a fixture. Refer to it by field name.
- **Read-only.** Don't edit files, don't post to GitHub, don't run anything that writes. `git` and `gh` read commands, `Read` and `Grep` only. Never run live evals (they cost money).
- **Stay in your lens.** If you spot something serious outside it, add it at the end under `Outside my lens:` in one line, and let the lens that owns it decide.
