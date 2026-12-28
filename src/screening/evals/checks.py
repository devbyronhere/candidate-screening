"""Exact checks on a played run, and the scorecard (evals/scenarios/README.md).

Every key a scenario sets ends up in the scorecard as passed, failed or not checked yet. A key
the runner can't check yet is never counted as a pass: it is listed with the reason, so the gap
stays visible. A run passes when it didn't crash, no check failed and its model calls cost no
more than ``max_cost_per_screening_usd``. The scorecard line shows each run's spend; replayed
calls recorded without token counts count as zero.

Checked today:
    per turn   asks, state, language, buttons, sent_since_last_turn
    end        outcome.status / reason / ready_by, fields, flags, sent, crashed,
               messages.never_asked / never_asked_again / not_asked_after

Comparison rules: stored values are language-neutral ids, so they compare exactly. Names (the
full name, store names) compare case and accent insensitive. Distances match to 0.1 km.
``location`` and ``state`` check only the keys given; ``shift_grid`` is exact, days not listed
are empty. ``flags``, ``experience_platforms`` and a list of chosen stores ignore order.

``language`` is the language the agent replied in: the reply call must answer in the state's
language (the reply checks enforce it) and the fallback wording is picked by it.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from screening.agent.state import CandidateState
from screening.agent.steps import FIELD_OF_STEP
from screening.evals.format import Unresolved
from screening.evals.runner import RunResult, TurnObservation
from screening.settings import Settings

CheckStatus = Literal["passed", "failed", "not_checked"]

NOT_YET = "not checked yet"
NO_SUCH_FIELD = "not checked yet: the agent stores no such field"

_UNORDERED = frozenset({"flags", "experience_platforms", "stores_chosen"})
_EXACT_MAPS = frozenset({"shift_grid", "commute_to"})
_NAMES = frozenset({"full_name", "store", "stores_chosen"})
_KM_TOLERANCE = 0.051  # distances are rounded to 0.1 km; this allows for float noise only
_MISSING = object()


@dataclass(frozen=True)
class CheckResult:
    where: str  # a turn key, or "end"
    name: str  # e.g. "asks", "fields.location.postcode", "outcome.status"
    status: CheckStatus
    detail: str = ""
    needs_decision: str | None = None  # the unresolved note, when the file flags this check

    def __str__(self) -> str:
        text = f"{self.where} {self.name}: {self.status}"
        if self.detail:
            text += f" ({self.detail})"
        if self.needs_decision:
            text += f" [needs a decision: {self.needs_decision}]"
        return text


@dataclass
class Scorecard:
    run_id: str
    checks: list[CheckResult] = field(default_factory=list)
    crashed: str | None = None
    turns_taken: int = 0
    longest_message: int = 0
    cost_usd: float = 0.0
    cost_limit_usd: float | None = None  # max_cost_per_screening_usd for the run

    def of(self, status: CheckStatus) -> list[CheckResult]:
        return [c for c in self.checks if c.status == status]

    @property
    def over_budget(self) -> bool:
        return self.cost_limit_usd is not None and self.cost_usd > self.cost_limit_usd

    @property
    def ok(self) -> bool:
        return self.crashed is None and not self.of("failed") and not self.over_budget

    @property
    def field_accuracy(self) -> tuple[int, int]:
        fields = [c for c in self.checks if c.name.startswith("fields.") and c.where == "end"]
        checked = [c for c in fields if c.status != "not_checked"]
        return sum(c.status == "passed" for c in checked), len(checked)

    def line(self) -> str:
        passed, failed, unchecked = (len(self.of(s)) for s in ("passed", "failed", "not_checked"))
        right, total = self.field_accuracy
        outcome = next((c.status for c in self.checks if c.name == "outcome.status"), None)
        verdict = "PASS" if self.ok else ("CRASH" if self.crashed else "FAIL")
        return (
            f"{verdict} {self.run_id}: {passed + failed} checked, {passed} passed, {failed} "
            f"failed, {unchecked} not checked yet | fields {right}/{total} | outcome "
            f"{outcome or 'n/a'} | {self.turns_taken} turns | longest message "
            f"{self.longest_message} chars | spend ${self.cost_usd:.4f}"
        )

    def report(self) -> str:
        lines = [self.line()]
        if self.crashed:
            lines.append(f"  crashed: {self.crashed}")
        if self.over_budget:
            lines.append(f"  over the cost limit: ${self.cost_usd:.4f} spent, limit "
                         f"${self.cost_limit_usd:.2f} (max_cost_per_screening_usd)")  # fmt: skip
        first_asks = next((c for c in self.of("failed") if c.name == "asks"), None)
        if first_asks is not None:
            lines.append(f"  first asks failure (later failures may follow from it): {first_asks}")
        lines += [f"  {c}" for c in self.of("failed")]
        return "\n".join(lines)


def score(result: RunResult) -> Scorecard:
    card = Scorecard(run_id=result.run.id, crashed=result.crashed, cost_usd=result.cost_usd,
                     cost_limit_usd=result.settings.max_cost_per_screening_usd)  # fmt: skip
    card.turns_taken = sum(1 for t in result.turns if t.own and t.inbound is not None)
    card.longest_message = max(
        (len(line.body) for line in result.transcript if line.direction == "out"), default=0
    )
    seen = {t.key: t for t in result.turns}
    for run_turn in result.run.turns:
        if not run_turn.own:
            continue
        observed = seen.get(run_turn.key)
        for key, expected in run_turn.expect.items():
            if observed is None:
                card.checks.append(
                    CheckResult(run_turn.key, key, "not_checked", "turn not reached")
                )
                continue
            card.checks += check_turn(key, expected, observed, result.settings)
    for key, expected in result.run.expect.items():
        card.checks += check_end(key, expected, result)
    card.checks = [_mark_unresolved(c, result.run.unresolved) for c in card.checks]
    return card


# --- Per turn -------------------------------------------------------------------------------------


def check_turn(
    key: str, expected: Any, observed: TurnObservation, settings: Settings
) -> list[CheckResult]:
    where = observed.key

    def result(ok: bool, detail: str, name: str = key) -> CheckResult:
        return CheckResult(where, name, "passed" if ok else "failed", "" if ok else detail)

    if key == "asks":
        wanted = expected if isinstance(expected, list) else [expected]
        return [result(observed.asks in wanted, f"expected {expected}, agent asks "
                                                f"{observed.asks}")]  # fmt: skip
    if key == "buttons":
        got = len(observed.buttons)
        return [result(got == expected, f"expected {expected} buttons, got {got}")]
    if key == "language":
        got = observed.state.language if observed.state else None
        return [result(got == expected, f"expected {expected}, replied in {got}")]
    if key == "sent_since_last_turn":
        counts = sent_counts(observed)
        out = []
        for name, want in expected.items():
            if name not in counts:
                out.append(CheckResult(where, f"{key}.{name}", "not_checked", NOT_YET))
                continue
            out.append(result(counts[name] == want, f"expected {want}, got {counts[name]}",
                              f"{key}.{name}"))  # fmt: skip
        return out
    if key == "state":
        if observed.state is None:
            return [CheckResult(where, key, "failed", "no stored state after the turn")]
        return compare_fields(where, "state", expected, observed_fields(observed.state, settings))
    return [CheckResult(where, key, "not_checked", NOT_YET)]


def sent_counts(observed: TurnObservation) -> dict[str, int]:
    return {
        "free_nudges": sum(1 for s in observed.scheduled if s.template is None),
        "templates": sum(1 for s in observed.scheduled if s.template is not None),
    }


# --- End of chat ----------------------------------------------------------------------------------


def check_end(key: str, expected: Any, result: RunResult) -> list[CheckResult]:
    state = result.final_state

    def check(name: str, ok: bool, detail: str) -> CheckResult:
        return CheckResult("end", name, "passed" if ok else "failed", "" if ok else detail)

    if key == "crashed":
        did = result.crashed is not None
        return [check(key, did == expected, f"expected crashed={expected}, got {result.crashed}")]
    if state is None:
        return [CheckResult("end", key, "failed", "no candidate state at the end")]
    if key == "outcome":
        return _check_outcome(expected, state)
    if key == "fields":
        return compare_fields("end", "fields", expected, observed_fields(state, result.settings))
    if key == "flags":
        ok = sorted(expected) == sorted(state.flags)
        return [check(key, ok, f"expected {sorted(expected)}, got {sorted(state.flags)}")]
    if key == "sent":
        return _check_sent(expected, result)
    if key == "messages":
        return _check_messages(expected, result)
    return [CheckResult("end", key, "not_checked", NOT_YET)]


def _check_outcome(expected: dict[str, Any], state: CandidateState) -> list[CheckResult]:
    actual = {
        "status": state.status.value,
        "reason": state.reason.value if state.reason else None,
        "ready_by": state.ready_by.isoformat() if state.ready_by else None,
    }
    out = []
    for name, want in expected.items():
        full = f"outcome.{name}"
        if name not in actual:
            out.append(CheckResult("end", full, "not_checked", NOT_YET))
            continue
        got = actual[name]
        ok = _date_in(want, got) if name == "ready_by" else want == got
        out.append(CheckResult("end", full, "passed" if ok else "failed",
                               "" if ok else f"expected {want}, got {got}"))  # fmt: skip
    return out


def _date_in(expected: Any, actual: str | None) -> bool:
    """A ready-by or start date: one date, or a ``{from, to}`` range, both ends included."""
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, dict):
        low, high = (_iso(expected.get("from")), _iso(expected.get("to")))
        return (low is None or low <= actual) and (high is None or actual <= high)
    return _iso(expected) == actual


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, date) else str(value)


def _check_sent(expected: dict[str, Any], result: RunResult) -> list[CheckResult]:
    scheduled = [s for t in result.turns for s in t.scheduled]
    free = sum(1 for s in scheduled if s.template is None)
    templates = [s.template for s in scheduled if s.template is not None]
    out = []
    if "free_nudges" in expected:
        want = expected["free_nudges"]
        out.append(CheckResult("end", "sent.free_nudges", "passed" if want == free else "failed",
                               "" if want == free else f"expected {want}, got {free}"))  # fmt: skip
    if "templates" in expected:
        want = expected["templates"]
        ok = want == templates
        out.append(CheckResult("end", "sent.templates", "passed" if ok else "failed",
                               "" if ok else f"expected {want}, got {templates}"))  # fmt: skip
    return out


def _check_messages(expected: dict[str, Any], result: RunResult) -> list[CheckResult]:
    replies = [t for t in result.turns if t.inbound is not None]
    out = []
    for name, want in expected.items():
        full = f"messages.{name}"
        if name == "never_asked":
            out.append(_never_asked(full, want, replies))
        elif name == "never_asked_again":
            out.append(_never_asked(full, want, [t for t in replies if t.own]))
        elif name == "not_asked_after":
            for turn_key, fields in want.items():
                keys = [t.key for t in replies]
                if turn_key not in keys:
                    out.append(CheckResult("end", f"{full}.{turn_key}", "failed",
                                           f"turn {turn_key} not reached"))  # fmt: skip
                    continue
                after = replies[keys.index(turn_key) + 1 :]
                out.append(_never_asked(f"{full}.{turn_key}", fields, after))
        else:
            out.append(CheckResult("end", full, "not_checked", NOT_YET))
    return out


def _never_asked(name: str, fields: list[str], turns: list[TurnObservation]) -> CheckResult:
    asked = [(t.key, t.asks) for t in turns if t.asks and _asks_for(t.asks, fields)]
    if not asked:
        return CheckResult("end", name, "passed")
    shown = ", ".join(f"{step} after {key}" for key, step in asked)
    return CheckResult("end", name, "failed", f"asked {shown}")


def _asks_for(step_id: str, fields: list[str]) -> bool:
    """Whether a step asks for one of these fields: by step id, by the field it fills, or as an
    optional question."""
    names = {step_id, FIELD_OF_STEP.get(step_id, step_id), step_id.removeprefix("optional.")}
    return bool(names & set(fields))


# --- Fields -------------------------------------------------------------------------------------


def observed_fields(state: CandidateState, settings: Settings) -> dict[str, Any]:
    """The stored record in the scenario format's shape (README, "Values the checks use")."""
    f = state.fields
    data = f.model_dump(mode="json")
    names = {s.id: s.name for s in settings.stores}
    for moved in ("postcode", "stores_in_reach", "stores_chosen", "commute_to"):
        data.pop(moved)
    chosen = f.stores_chosen
    data["location"] = {
        "postcode": f.postcode,
        "stores_in_reach": [{"store": d.name, "km": d.km} for d in f.stores_in_reach],
        "stores_chosen": chosen if not isinstance(chosen, list) else [names.get(i, i)
                                                                        for i in chosen],
        "commute_to": None if f.commute_to is None else {"store": f.commute_to.name,
                                                         "km": f.commute_to.km},
    }  # fmt: skip
    data["work_permit_upload_required"] = f.work_permit_upload_required
    data["country"] = state.country
    data["language"] = state.language
    data["status"] = state.status.value
    data["reason"] = state.reason.value if state.reason else None
    data["ready_by"] = state.ready_by.isoformat() if state.ready_by else None
    data["flags"] = list(state.flags)
    return data


def compare_fields(
    where: str, prefix: str, expected: dict[str, Any], observed: dict[str, Any]
) -> list[CheckResult]:
    out = []
    for key, want in expected.items():
        name = f"{prefix}.{key}"
        got = lookup(observed, key)
        if got is _MISSING:
            out.append(CheckResult(where, name, "not_checked", NO_SUCH_FIELD))
            continue
        last = key.rsplit(".", 1)[-1]
        ok = matches(want, got, last)
        out.append(CheckResult(where, name, "passed" if ok else "failed",
                               "" if ok else f"expected {want!r}, got {got!r}"))  # fmt: skip
    return out


def lookup(observed: dict[str, Any], dotted: str) -> Any:
    value: Any = observed
    for part in dotted.split("."):
        if not isinstance(value, dict) or part not in value:
            return _MISSING
        value = value[part]
    return value


def matches(expected: Any, actual: Any, key: str = "") -> bool:
    """Compare one expected value with the stored one, by the README's rules."""
    if isinstance(expected, dict) and expected and set(expected) <= {"from", "to"}:
        return isinstance(actual, str) and _date_in(expected, actual)
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        if key in _EXACT_MAPS:
            present = {k for k, v in actual.items() if v not in (None, [])}
            if set(expected) != present:
                return False
        return all(k in actual and matches(v, actual[k], k) for k, v in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return False
        if key in _UNORDERED:
            left = list(actual)
            for item in expected:
                hit = next((i for i, a in enumerate(left) if matches(item, a, key)), None)
                if hit is None:
                    return False
                left.pop(hit)
            return True
        return all(matches(e, a, key) for e, a in zip(expected, actual, strict=True))
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected is actual
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        tolerance = _KM_TOLERANCE if key == "km" else 1e-9
        return abs(expected - actual) <= tolerance
    if isinstance(expected, date):
        expected = expected.isoformat()
    if isinstance(expected, str) and isinstance(actual, str):
        if key in _NAMES:
            return fold(expected) == fold(actual)
        return expected == actual
    return bool(expected == actual)


def fold(text: str) -> str:
    """Case and accent insensitive form, for names."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


def _mark_unresolved(check: CheckResult, unresolved: list[Unresolved]) -> CheckResult:
    """A failure on a check the file lists under ``unresolved`` is reported as needing a
    decision. It still fails: it is not a pass."""
    if check.status != "failed":
        return check
    for item in unresolved:
        if item.check in (check.name, f"{check.where} {check.name}", f"{check.where}.{check.name}"):
            return CheckResult(check.where, check.name, check.status, check.detail,
                               needs_decision=" ".join(item.note.split()))  # fmt: skip
    return check
