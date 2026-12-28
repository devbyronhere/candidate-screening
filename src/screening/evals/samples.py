"""Write a passing run's conversation to samples/ as Markdown, for gate item 9.

Opt-in (``--export-samples``), so a normal test run writes nothing. Only synthetic scenario data
ever reaches these files.
"""

from __future__ import annotations

from pathlib import Path

from screening.evals.format import MAIN
from screening.evals.runner import RunResult
from screening.settings import REPO_ROOT

SAMPLES_DIR = REPO_ROOT / "samples"


def sample_path(result: RunResult, directory: Path = SAMPLES_DIR) -> Path:
    run = result.run
    parts = [run.scenario.id] + ([] if run.path == MAIN else [run.path]) + [run.variant]
    return directory / f"{'-'.join(parts)}.md"


def render(result: RunResult) -> str:
    run, state = result.run, result.final_state
    lines = [
        f"# {run.scenario.title}",
        "",
        f"Scenario `{run.scenario.id}`, path `{run.path}`, wording `{run.variant}`. "
        "Synthetic candidate, simulated sends.",
        "",
    ]
    if state is not None:
        reason = f", {state.reason.value}" if state.reason else ""
        ready = f", ready by {state.ready_by.isoformat()}" if state.ready_by else ""
        lines += [f"**Outcome:** {state.status.value}{reason}{ready}", ""]
    lines += ["| Time (UTC) | Who | Message |", "|---|---|---|"]
    for line in result.transcript:
        who = "Candidate" if line.direction == "in" else "Agent"
        if line.template:
            who += f" (template {line.template})"
        elif line.direction == "out" and line.sent_via:
            who += f" ({line.sent_via})"
        body = line.body.replace("|", "\\|").replace("\n", "<br>")
        lines.append(f"| {line.at:%Y-%m-%d %H:%M} | {who} | {body} |")
    return "\n".join(lines) + "\n"


def export(result: RunResult, directory: Path = SAMPLES_DIR) -> Path:
    path = sample_path(result, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(result), encoding="utf-8")
    return path
