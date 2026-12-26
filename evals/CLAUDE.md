# Rules for evals/

- **Expected answers are written by us, from the design doc.** Never copy a model's output into an expected answer. Claude's score is the baseline, not the benchmark.
- **One scenario per edge case or path** in [../docs/design.md](../docs/design.md). If the design changes, update the matching scenario in the same change.
- **Three layers:** unit tests in tests/ (deterministic rules), scenario evals here (scripted candidate turns, checked JSON, outcome, re-asks, language), and a quality rubric with a human spot check.
- **Check things that can be checked.** Prefer exact checks (field values, status, message count, language) over judged ones. Use an LLM judge only for tone and clarity, and note the self-preference risk when Claude judges Claude.
- **Synthetic candidates only.** Invented names, numbers and places.
- **A failing eval is a finding.** Don't loosen the expected answer to make it pass. Fix the code or record why the design changed.
