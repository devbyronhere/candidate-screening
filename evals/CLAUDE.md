# Rules for evals/

- **Expected answers are written by us, from the design doc.** Never copy a model's output into an expected answer. Claude's score is the baseline, not the benchmark.
- **One scenario per edge case or path** in [../docs/design.md](../docs/design.md). If the design changes, update the matching scenario in the same change.
- **Three layers:** unit tests in tests/ (deterministic rules), scenario evals here (scripted candidate turns, checked JSON, outcome, re-asks, language), and a person reading the samples for tone. A quality rubric is planned, not built yet.
- **Check things that can be checked.** Prefer exact checks (field values, status, message count, language) over judged ones. Use an LLM judge only for tone and clarity, and note the self-preference risk when Claude judges Claude.
- **Synthetic candidates only.** Invented names, numbers and places.
- **Cassettes are recorded, not edited.** When a prompt, schema or scenario changes, record again with `--live --record-cassettes`. Never edit a recorded answer by hand to get a pass. A cassette written by hand is allowed only to test the harness or a rule before a recording exists, must say `source: hand-written`, and the scorecard labels it, because it proves nothing about the model.
- **Nothing is skipped quietly.** A check the runner can't make is named on the scorecard as not checked. It never counts as a pass.
- **A failing eval is a finding.** Don't loosen the expected answer to make it pass. Fix the code or record why the design changed.
