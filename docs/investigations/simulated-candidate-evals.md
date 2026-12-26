---
title: Simulated candidate for evals
question: How do we test the agent against an LLM playing realistic candidates, and keep the result checkable?
date: 2026-12-26
strength: Moderate
status: desk done
feeds_decisions: [../decisions/evals-with-claude-as-baseline.md]
supersedes: none
superseded_by: none
---
# Simulated candidate for evals

## At a glance
- **Question:** how do we test the agent against an LLM playing candidates, and still check results exactly?
- **Answer:** copy the tau-bench pattern. Each persona has a hidden true profile, code checks the extracted fields and status, and each persona runs 5 times for a pass rate.
- **Changed in the build:** a small hand-written simulator (about 150 lines, plain pytest, no framework), skipped by default so normal test runs stay fast and free.
- **Confidence:** Moderate. The pattern is well established. The pitfalls come partly from 2026 preprints, read from abstracts only.
- **Open on site:** none. Real transcripts from a pilot would show how far simulated candidates differ from real ones.

## Conclusions
- The usual pattern: one LLM plays the user from a persona plus hidden facts, the loop ends at a stop signal or a turn cap, and code checks the end state (Strong, [tau-bench](https://arxiv.org/abs/2406.12045)).
- Off-the-shelf options exist: [openevals and LangSmith](https://docs.langchain.com/langsmith/multi-turn-simulation), [DeepEval](https://www.deepeval.com/docs/conversation-simulator), [Promptfoo](https://www.promptfoo.dev/docs/providers/simulated-user) and [MLflow](https://mlflow.org/docs/latest/genai/eval-monitor/running-evaluation/conversation-simulation). The loop is simple enough to write by hand (Strong).
- Simulated users are too cooperative, giving cleaner and more complete answers than people do, which flatters the agent (Moderate, [Sim2Real gap](https://arxiv.org/abs/2603.11245)).
- Personas drift back toward a helpful assistant over long chats (Weak to Moderate, [TRACER](https://arxiv.org/pdf/2609.28690), [EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.2426.pdf)).
- Single runs aren't repeatable, so report a pass rate over several runs (Strong, [tau-bench](https://arxiv.org/abs/2406.12045)).
- An LLM judge favours its own model's text, so the core score uses no judge, and the simulator uses another model family as a guard (Strong for judges, [Panickssery et al.](https://arxiv.org/abs/2404.13076)).
- Cost is trivial: about USD 0.30 per full run on Claude Haiku 5.5, about USD 5 on Sonnet 5.6 (Moderate, our token estimate from [list pricing](https://platform.claude.com/docs/en/about-claude/pricing)).

## Reasoning
- **The hidden profile makes a fuzzy chat exact.** The simulator knows the true values for our fields (name, zone, vehicle, licence class, years held, insured, availability, schedule, experience, start date) plus the expected status. It reveals them only in its persona's style. The test compares the extracted fields with the truth, field by field, plus the status.
- **Against over-cooperation and drift:** restate the persona rules every turn ("answer only what was asked, one fact per message"), add a code check that simulator messages stay in character (length, language), and include personas who refuse or contradict themselves.
- **Repeatability:** use low temperature and log every transcript. Seeds and temperature 0 still aren't fully deterministic, so rely on N runs and a threshold.
- **Cost maths:** 10 personas x 5 runs x 12 turns is about 1,200 calls, about 2.1M input and 130k output tokens.

## Plan
- `sim/simulator.py`: a persona dataclass (style rules, language, hidden truth, expected status) and a loop that stops at the agent's final message or 15 turns.
- 6 to 10 personas in YAML: vague, chatty, impatient, Spanish and English mixed, typos, plus one not eligible and one not now.
- A pytest file marked `sim`, skipped by default. It runs each persona 5 times and needs at least 80% exact field and status match.
- Dump the transcript on failure. Each failure found becomes a new hand-written scenario.

## Assumptions
- **Assumption:** about 12 turns and about 2k tokens of context per call. Why: typical length of our scripted chats. Check: measure on the first runs.
- **Decided:** v1 of the simulator runs on Claude, so it works with one API key. Once it's working, swap the simulator to a non-Claude model (setting `sim_model`) to limit self-preference. Until then, results carry a note that Claude is testing Claude.

## Sources
- [tau-bench paper](https://arxiv.org/abs/2406.12045), accessed 2026-12-26: simulated user, end-state checks, pass^k.
- [tau-bench repo](https://github.com/sierra-research/tau-bench), accessed 2026-12-26: simulator strategies, points to tau2-bench.
- [LangSmith multi-turn simulation](https://docs.langchain.com/langsmith/multi-turn-simulation), accessed 2026-12-26: openevals simulated user with a pytest example.
- [DeepEval ConversationSimulator](https://www.deepeval.com/docs/conversation-simulator), accessed 2026-12-26: callback-based conversation generation.
- [Promptfoo simulated user](https://www.promptfoo.dev/docs/providers/simulated-user), accessed 2026-12-26: config-driven, runs on their servers by default.
- [MLflow conversation simulation](https://mlflow.org/docs/latest/genai/eval-monitor/running-evaluation/conversation-simulation), accessed 2026-12-26: same idea inside MLflow.
- [Mind the Sim2Real Gap](https://arxiv.org/abs/2603.11245), accessed 2026-12-26: simulators too cooperative and uniform.
- [TRACER](https://arxiv.org/pdf/2609.28690), accessed 2026-12-26: persona inconsistency.
- [EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.2426.pdf), accessed 2026-12-26: assistant persona overrides the user persona.
- [LLM evaluators favour their own generations](https://arxiv.org/abs/2404.13076), accessed 2026-12-26: self-preference bias.
- [Claude API pricing](https://platform.claude.com/docs/en/about-claude/pricing), accessed 2026-12-26: rates used in the estimate.
