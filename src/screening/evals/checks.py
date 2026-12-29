"""Exact checks on a played run, and the scorecard (evals/scenarios/README.md).

Every key a scenario sets ends up in the scorecard as passed, failed or not checked yet. A key
the runner can't check yet is never counted as a pass: it is listed with the reason, so the gap
stays visible. A run passes when it didn't crash, no check failed, its model calls cost no more
than ``max_cost_per_screening_usd`` and, where a model really answered, no more than
``eval_max_fallback_replies`` replies were pre-written because the model failed. The
scorecard line shows both counts; replayed calls recorded without token counts cost zero.

Checked today:
    per turn       asks, state, language, tags, mentions, must_not_match, names_country,
                   store_list, store_list_km, buttons, reasks, llm_calls, model_used,
                   sent_since_last_turn, nudge_at, template, template_after, booking_list
    end           outcome.status / reason / ready_by, provisional_outcome, fields,
                   fields_match_scenario, flags, reask_counts, sent, crashed, storage, booking,
                   recruiter.in_queue / queue_shows_booking, derived.grid_hours,
                   summary.includes,
                   messages.never_asked / never_asked_again / not_asked_after / must_not_match
    every message  the checks in ``evals/messages.py``, on every message of the run, prelude,
                   nudges and holding lines included, plus "state saved after every turn"

Comparison rules: stored values are language-neutral ids, so they compare exactly. Names (the
full name, store names) compare case and accent insensitive. Distances match to 0.1 km.
``location`` and ``state`` check only the keys given; ``shift_grid`` is exact, days not listed
are empty. ``flags``, ``experience_platforms`` and a list of chosen stores ignore order.

``asks`` needs both the agent's step and a reply with that step's words in it. A tap the script
wants but the agent gave no button for is a failed ``button`` check on that turn.

``language`` reads the words of the reply, never the language the agent stored for the chat. A
reply too short to tell is not checked.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from screening.agent.gates import decide_outcome
from screening.agent.rules import work_permit_upload_required
from screening.agent.state import CandidateState
from screening.agent.steps import FIELD_OF_STEP
from screening.evals.format import (
    SCENARIOS_DIR,
    Unresolved,
    load_scenario,
    parse_offset,
)
from screening.evals.messages import (
    EVERY_MESSAGE,
    AgentMessage,
    detect_language,
    doesnt_ask,
    fold,
    store_lines,
    time_lines,
    wrong_language,
)
from screening.evals.runner import MEDIA_URL, RunResult, TurnObservation
from screening.evals.tags import NOT_BUILT, TAGS, names_country
from screening.settings import Settings
from screening.upload_token import hide_upload_links
from screening.vocab import Country, Language

CheckStatus = Literal["passed", "failed", "not_checked"]

NOT_YET = "not checked yet"
NO_SUCH_FIELD = "not checked yet: the agent stores no such field"
EVERY = "every message"  # where a check on the whole transcript reports
_SHOWN_FAILURES = 3
_REPLAY_TOLERANCE = timedelta(minutes=1)  # the scheduler ticks once a minute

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
    source: str | None = None  # where the model's answers came from: live, or the cassette's
    fallback_replies: int = 0
    fallback_limit: int | None = None  # eval_max_fallback_replies for the run

    def of(self, status: CheckStatus) -> list[CheckResult]:
        return [c for c in self.checks if c.status == status]

    @property
    def over_budget(self) -> bool:
        return self.cost_limit_usd is not None and self.cost_usd > self.cost_limit_usd

    @property
    def too_many_fallbacks(self) -> bool:
        """Only where a model really answered, live or recorded from live. A hand-written
        cassette uses the pre-written replies on purpose."""
        return (self.source in ("live", "recorded") and self.fallback_limit is not None
                and self.fallback_replies > self.fallback_limit)  # fmt: skip

    @property
    def ok(self) -> bool:
        return (self.crashed is None and not self.of("failed") and not self.over_budget
                and not self.too_many_fallbacks)  # fmt: skip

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
        # A hand-written cassette proves the harness and the rules, not what the model says.
        source = " (hand-written cassette)" if self.source == "hand-written" else ""
        line = (
            f"{verdict} {self.run_id}{source}: {passed + failed} checked, {passed} passed, "
            f"{failed} failed, {unchecked} not checked yet | fields {right}/{total} | outcome "
            f"{outcome or 'n/a'} | {self.turns_taken} turns | longest message "
            f"{self.longest_message} chars | fallback replies {self.fallback_replies} | spend "
            f"${self.cost_usd:.4f}"
        )
        return f"{line} | not checked: {self.gaps()}" if unchecked else line

    def gaps(self) -> str:
        """The names of what wasn't checked, with how often, so a gap is never silent."""
        counts = Counter(c.name for c in self.of("not_checked"))
        return ", ".join(f"{name} x{n}" if n > 1 else name for name, n in sorted(counts.items()))

    def report(self) -> str:
        lines = [self.line()]
        if self.crashed:
            lines.append(f"  crashed: {self.crashed}")
        if self.over_budget:
            lines.append(f"  over the cost limit: ${self.cost_usd:.4f} spent, limit "
                         f"${self.cost_limit_usd:.2f} (max_cost_per_screening_usd)")  # fmt: skip
        if self.too_many_fallbacks:
            lines.append(f"  too many pre-written replies: {self.fallback_replies}, limit "
                         f"{self.fallback_limit} (eval_max_fallback_replies)")  # fmt: skip
        first_asks = next((c for c in self.of("failed") if c.name == "asks"), None)
        if first_asks is not None:
            lines.append(f"  first asks failure (later failures may follow from it): {first_asks}")
        lines += [f"  {c}" for c in self.of("failed")]
        return "\n".join(lines)


def score(result: RunResult) -> Scorecard:
    card = Scorecard(run_id=result.run.id, crashed=result.crashed, cost_usd=result.cost_usd,
                     cost_limit_usd=result.settings.max_cost_per_screening_usd,
                     fallback_replies=result.fallback_replies,
                     fallback_limit=result.settings.eval_max_fallback_replies)  # fmt: skip
    if result.off_script is not None:
        turn, why = result.off_script
        card.checks.append(CheckResult(turn, "button", "failed", f"{why}. The run stops here"))
    card.turns_taken = sum(1 for t in result.turns if t.own and t.inbound is not None)
    card.longest_message = max(
        (len(line.body) for line in result.transcript if line.direction == "out"), default=0
    )
    seen = {t.key: t for t in result.turns}
    names = _names(result)
    for run_turn, language in zip(result.run.turns, result.run.languages(), strict=True):
        if not run_turn.own:
            continue
        observed = seen.get(run_turn.key)
        for key, expected in run_turn.expect.items():
            if observed is None:
                card.checks.append(
                    CheckResult(run_turn.key, key, "not_checked", "turn not reached")
                )
                continue
            so_far = result.turns[: result.turns.index(observed) + 1]
            card.checks += check_turn(
                key, expected, observed, result.settings, so_far, names, language
            )
    for key, expected in result.run.expect.items():
        card.checks += check_end(key, expected, result)
    card.checks += check_every_message(result)
    card.checks = [_mark_unresolved(c, result.run.unresolved) for c in card.checks]
    return card


# --- Every message ----------------------------------------------------------------------------


def _names(result: RunResult) -> tuple[str, ...]:
    """Names in a message have no language: the stores, and the candidate, whole and in parts."""
    names = [s.name for s in result.settings.stores]
    state = result.final_state
    if state is not None:
        full = state.fields.full_name or ""
        names += [full, *full.split(), state.memory.preferred_name or ""]
    return tuple(n for n in names if n)


def agent_messages(result: RunResult) -> list[AgentMessage]:
    """Every message the agent sent, in order, each with the step it asks (when it's a reply),
    the language the script expects then and the country the chat is in."""
    names = _names(result)
    languages = dict(zip((t.key for t in result.run.turns), result.run.languages(), strict=True))
    language: Language = result.run.scenario.language or "es"
    country: Country | None = None
    out: list[AgentMessage] = []
    sent = [line.body for line in result.transcript if line.direction == "out"]
    at = 0

    def add(where: str, text: str, turn: TurnObservation | None = None) -> None:
        out.append(AgentMessage(
            where=where, text=text, first=not out, names=names, language=language,
            country=country, step_id=_asked_in_words(turn) if turn else None,
            step_kind=turn.step_kind if turn else None,
        ))  # fmt: skip

    for turn in result.turns:
        for scheduled in turn.scheduled:
            add(turn.key, scheduled.text)
            at += 1
        # Anything sent before the reply that the runner didn't see as scheduled: a holding line.
        # It goes out before their message is read, so in the language and country so far.
        # The transcript hides upload links, so the reply is compared the way it was stored.
        stored = hide_upload_links(turn.reply) if turn.reply is not None else None
        while stored is not None and at < len(sent) and sent[at] != stored:
            add(turn.key, sent[at])
            at += 1
        language = languages.get(turn.key, language)
        country = turn.state.country if turn.state else country
        if turn.reply is not None:
            add(turn.key, turn.reply, turn)
            at += 1
    for text in sent[at:]:  # the turn that crashed, if one did
        add("end", text)
    return out


def check_every_message(result: RunResult) -> list[CheckResult]:
    """One result per check, over the whole run."""
    messages = agent_messages(result)
    if not messages:
        gap = "the agent sent no messages"
        return [CheckResult(EVERY, name, "not_checked", gap) for name in EVERY_MESSAGE]
    out = []
    for name, check in EVERY_MESSAGE.items():
        problems = [(m.where, p) for m in messages if (p := check(m, result.settings))]
        out.append(_summed_up(name, problems))
    if all(detect_language(m.text, m.names) is None for m in messages):
        out = [c for c in out if c.name != "language" or c.status == "failed"]
        out.append(CheckResult(EVERY, "language", "not_checked", "too short to tell"))
    unsaved = [
        (t.key, "the stored state isn't the one this turn left")
        for t in result.turns
        if t.state is None or (t.inbound is not None and not t.stalled
                               and t.state.last_step != t.asks)
    ]  # fmt: skip
    out.append(_summed_up("state_saved", unsaved))
    out.append(CheckResult(EVERY, "tone", "not_checked", "needs a judge, which isn't built"))
    return out


def _summed_up(name: str, problems: list[tuple[str, str]]) -> CheckResult:
    if not problems:
        return CheckResult(EVERY, name, "passed")
    shown = "; ".join(f"{where}: {problem}" for where, problem in problems[:_SHOWN_FAILURES])
    more = len(problems) - _SHOWN_FAILURES
    return CheckResult(EVERY, name, "failed", shown + (f"; and {more} more" if more > 0 else ""))


# --- Per turn -------------------------------------------------------------------------------------


def check_turn(
    key: str,
    expected: Any,
    observed: TurnObservation,
    settings: Settings,
    so_far: list[TurnObservation],
    names: tuple[str, ...],
    language: Language,
) -> list[CheckResult]:
    """``so_far`` is every turn up to and including this one, ``language`` the one the script
    expects at this point."""
    where = observed.key
    text = _said(observed)

    def result(ok: bool, detail: str, name: str = key) -> CheckResult:
        return CheckResult(where, name, "passed" if ok else "failed", "" if ok else detail)

    if key == "tags":
        return [_check_tag(tag, observed) for tag in expected]
    if key == "mentions":
        wanted = expected
        if isinstance(expected, dict):
            wanted = expected.get(language, [])
        missing = [w for w in wanted if fold(w) not in fold(text)]
        return [result(not missing, f"never says {missing}: {text!r}")]
    if key == "must_not_match":
        return [_never_matches(where, key, expected, [(where, text)])]
    if key == "names_country":
        return [result(names_country(text, expected), f"doesn't name {expected}: {text!r}")]
    if key == "store_list":
        got = [name for name, _ in store_lines(text)]
        same = [fold(n) for n in got] == [fold(n) for n in expected]
        return [result(same, f"expected {expected}, listed {got}")]
    if key == "store_list_km":
        distances = [km for _, km in store_lines(text)]
        wanted = [float(km) for km in expected] if isinstance(expected, list) else None
        if wanted is None:
            return [CheckResult(where, key, "not_checked", NOT_YET)]
        return [result(matches(wanted, distances, "km"), f"expected {wanted}, got {distances}")]
    if key == "reasks":
        counts = reask_counts(so_far)
        return [
            result(counts.get(name, 0) == want, f"expected {want}, got {counts.get(name, 0)}",
                   f"{key}.{name}")
            for name, want in expected.items()
        ]  # fmt: skip
    if key in ("llm_calls", "model_used"):
        return _check_model_calls(key, expected, observed, settings)
    if key in ("nudge_at", "template_after", "template"):
        return _check_schedule(key, expected, observed, so_far)
    if key == "asks":
        wanted = expected if isinstance(expected, list) else [expected]
        if observed.asks not in wanted:
            return [result(False, f"expected {expected}, agent asks {observed.asks}")]
        problem = doesnt_ask(_asked_in_words(observed), text)
        return [result(problem is None, problem or "")]
    if key == "booking_list":
        return _check_booking_list(expected, observed)
    if key == "buttons":
        got = len(observed.buttons)
        return [result(got == expected, f"expected {expected} buttons, got {got}")]
    if key == "language":
        reply = AgentMessage(where, text, language=expected, names=names)
        problem = wrong_language(reply, settings)
        if problem is None and detect_language(text, names) is None:
            return [CheckResult(where, key, "not_checked", f"too short to tell: {text!r}")]
        return [result(problem is None, f"{problem}: {text!r}")]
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
        seen = observed_fields(observed.state, settings)
        seen["pending_retry"] = observed.pending_retry
        if observed.today is not None:
            seen["provisional_outcome"] = decide_outcome(
                observed.state, settings, observed.today, so_far=True
            ).status.value
        return compare_fields(where, "state", expected, seen)
    return [CheckResult(where, key, "not_checked", NOT_YET)]


def _asked_in_words(observed: TurnObservation) -> str | None:
    """The step this turn's reply has to ask for. None after a wait, and on a stalled turn, whose
    reply only says to give us a moment."""
    return None if observed.reply is None or observed.stalled else observed.asks


def _said(observed: TurnObservation) -> str:
    """The reply, or after a wait what the scheduler sent."""
    if observed.reply is not None:
        return observed.reply
    return "\n".join(s.text for s in observed.scheduled) if observed.inbound is None else ""


def _check_tag(tag: str, observed: TurnObservation) -> CheckResult:
    name = f"tags.{tag}"
    if tag in NOT_BUILT:
        return CheckResult(observed.key, name, "not_checked", NOT_BUILT[tag])
    if tag not in TAGS:
        return CheckResult(observed.key, name, "not_checked", "no such tag")
    if TAGS[tag](observed):
        return CheckResult(observed.key, name, "passed")
    return CheckResult(observed.key, name, "failed", f"not in {observed.reply!r}")


def _never_matches(
    where: str, name: str, patterns: list[str], texts: list[tuple[str, str]]
) -> CheckResult:
    for pattern in patterns:
        for key, text in texts:
            if found := re.search(pattern, text):
                return CheckResult(where, name, "failed", f"{key} says {found.group(0)!r}")
    return CheckResult(where, name, "passed")


def reask_counts(turns: list[TurnObservation]) -> dict[str, int]:
    """How often each question was asked again after an answer that couldn't be used. A choice
    offered for an ambiguous answer is a clarification, not a re-ask."""
    return dict(Counter(t.asks for t in turns if t.asks and t.step_kind == "reask"))


def _check_model_calls(
    key: str, expected: Any, observed: TurnObservation, settings: Settings
) -> list[CheckResult]:
    """The extract call's tries. The reply call that follows is a second, separate call, so it
    isn't counted."""
    roles = {settings.llm_model: "primary", settings.llm_fallback_model: "fallback"}
    used = [roles.get(a.model) for a in observed.extract_attempts]
    if not used or None in used:
        return [CheckResult(observed.key, key, "not_checked", "no record of the model calls")]
    if key == "model_used":
        last = observed.extract_attempts[-1]
        got = used[-1] if last.result == "ok" else None
        ok = got == expected
        return [CheckResult(observed.key, key, "passed" if ok else "failed",
                            "" if ok else f"expected {expected}, got {got}")]  # fmt: skip
    out = []
    for role, want in expected.items():
        got = used.count(role)
        out.append(CheckResult(observed.key, f"{key}.{role}", "passed" if got == want else "failed",
                               "" if got == want else f"expected {want}, got {got}"))  # fmt: skip
    return out


def _check_schedule(
    key: str, expected: Any, observed: TurnObservation, so_far: list[TurnObservation]
) -> list[CheckResult]:
    """Nudge and template times, counted from the candidate's last message."""
    last: datetime | None = next((t.at for t in reversed(so_far[:-1]) if t.at), None)
    templates = [s for s in observed.scheduled if s.template is not None]
    if key == "template":
        got = [s.template for s in templates]
        ok = got == [expected]
        return [CheckResult(observed.key, key, "passed" if ok else "failed",
                            "" if ok else f"expected {expected}, got {got}")]  # fmt: skip
    if last is None:
        return [CheckResult(observed.key, key, "not_checked", "no earlier message to count from")]
    if key == "template_after":  # the window has closed by then; how long after is a setting
        ok = bool(templates) and all(s.at - last >= parse_offset(expected) for s in templates)
        times = [str(s.at - last) for s in templates]
        return [CheckResult(observed.key, key, "passed" if ok else "failed",
                            "" if ok else f"expected after {expected}, got {times}")]  # fmt: skip
    wanted = [parse_offset(offset) for offset in expected]
    got_at = [s.at - last for s in observed.scheduled if s.is_free_nudge]
    ok = len(wanted) == len(got_at) and all(
        abs(w - g) <= _REPLAY_TOLERANCE for w, g in zip(wanted, got_at, strict=True)
    )
    detail = "" if ok else f"expected {expected}, got {[str(g) for g in got_at]}"
    return [CheckResult(observed.key, key, "passed" if ok else "failed", detail)]


def sent_counts(observed: TurnObservation) -> dict[str, int]:
    return {
        "free_nudges": sum(1 for s in observed.scheduled if s.is_free_nudge),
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
    if key == "provisional_outcome":
        today = next((t.today for t in reversed(result.turns) if t.today), None)
        if today is None:
            return [CheckResult("end", key, "not_checked", "no dated turn to work it out from")]
        now = decide_outcome(state, result.settings, today, so_far=True)
        shown = state.model_copy(
            update={"status": now.status, "reason": now.reason, "ready_by": now.ready_by}
        )
        return _check_outcome(expected, shown, prefix=key)
    if key == "reask_counts":
        got = reask_counts([t for t in result.turns if t.own])
        want = {name: n for name, n in expected.items() if n}
        return [check(key, got == want, f"expected {want}, got {got}")]
    if key == "fields_match_scenario":
        other = load_scenario(SCENARIOS_DIR / f"{expected}.yaml").expect.fields or {}
        seen = observed_fields(state, result.settings)
        return compare_fields("end", "fields", other, seen)
    if key == "storage":
        return _check_storage(expected, result)
    if key in ("booking", "recruiter", "derived", "summary"):
        return _check_after_upload(key, expected, result)
    return [CheckResult("end", key, "not_checked", NOT_YET)]


def _check_after_upload(key: str, expected: Any, result: RunResult) -> list[CheckResult]:
    """The booked call, and what the recruiter sees of it. Each fact comes from the stored rows,
    not from what the agent said. Keys with nothing to compare against stay not checked."""
    call = result.call_starts_at
    lists = [t.state.progress.call_slots_offered for t in result.turns
             if t.state and t.state.progress.call_slots_offered]  # fmt: skip
    state = result.final_state
    assert state is not None
    zone = ZoneInfo(result.settings.country_timezones[state.country])
    local = call.astimezone(zone) if call else None
    grid = state.fields.shift_grid or {}
    hours = f"{sum(map(len, grid.values())) * result.settings.shift_length_hours:g}"
    lines = result.summary.splitlines()
    slot = f"{local:%Y-%m-%dT%H%M}" if local else None
    if key == "booking" and expected.get("slot") == "first_offered":
        slot = "first_offered" if slot and lists and slot == lists[0][0] else "another"
    facts: dict[str, Any] = {
        "booking.booked": call is not None,
        "booking.slot": slot,
        "booking.reminder_scheduled": result.call_reminders == 1,
        "recruiter.in_queue": result.in_queue,
        "recruiter.queue_shows_booking": result.in_queue and call is not None,
        "derived.grid_hours": float(hours),
    }  # fmt: skip
    in_summary = {
        "booking_time": local is not None
        and any(ln.startswith("Call: ") and f"{local:%H:%M}" in ln for ln in lines),
        "hours_line": any(ln.startswith("Hours: ") and hours in ln for ln in lines),
    }
    if key == "summary" and "includes" not in expected:
        return [CheckResult("end", key, "not_checked", NOT_YET)]
    out = []
    for name, want in expected.items():
        full = f"{key}.{name}"
        if full == "summary.includes":
            missing = [w for w in want if not in_summary.get(w)]
            out.append(CheckResult("end", full, "failed" if missing else "passed",
                                   f"no {missing} in {lines}" if missing else ""))  # fmt: skip
        elif full in facts:
            got = facts[full]
            detail = "" if got == want else f"expected {want}, got {got}"
            out.append(CheckResult("end", full, "failed" if detail else "passed", detail))
        else:
            out.append(CheckResult("end", full, "not_checked", NOT_YET))
    return out


def _check_booking_list(expected: dict[str, Any], observed: TurnObservation) -> list[CheckResult]:
    """The offered times against the script's own rules. ``all_after_now`` counts from the moment
    the list went out."""
    now = observed.local_now
    offered = observed.state.progress.call_slots_offered if observed.state and now else []
    slots = [datetime.strptime(s, "%Y-%m-%dT%H%M").replace(tzinfo=now.tzinfo if now else None)
             for s in offered]  # fmt: skip
    size = timedelta(minutes=expected.get("slot_minutes", 0))
    first, last = expected.get("within_hours", ["00:00", "23:59"])
    verdicts = {
        "max_rows": 0 < len(slots) <= expected.get("max_rows", 0)
        and len(slots) == len(time_lines(observed.reply or "")),
        "slot_minutes": all((s - datetime.combine(s, time.fromisoformat(first), s.tzinfo)) % size
                            == timedelta(0) for s in slots) if size else True,
        "within_hours": all(first <= f"{s:%H:%M}" and f"{s + size:%H:%M}" <= last for s in slots),
        "all_after_now": now is not None and all(s > now for s in slots),
    }  # fmt: skip
    return [
        CheckResult(observed.key, f"booking_list.{name}", "not_checked", NOT_YET)
        if name not in verdicts
        else CheckResult(observed.key, f"booking_list.{name}",
                         "passed" if slots and verdicts[name] else "failed",
                         "" if slots and verdicts[name] else f"offered {slots}")
        for name in expected
    ]  # fmt: skip


def _check_storage(expected: dict[str, Any], result: RunResult) -> list[CheckResult]:
    """What must not have been kept, looked for in every row stored and every line logged."""
    if result.stored_text is None:
        return [CheckResult("end", "storage", "not_checked", "nothing was stored to look at")]
    places = {"the database": result.stored_text, "the logs": result.log_text}

    def absent(name: str, needles: list[str]) -> CheckResult:
        found = [f"{n!r} is in {place}" for n in needles for place, text in places.items()
                 if n in text]  # fmt: skip
        return CheckResult("end", name, "failed" if found else "passed", "; ".join(found))

    out = []
    for name, want in expected.items():
        full = f"storage.{name}"
        if name == "must_not_contain":
            out.append(absent(full, want))
        elif name == "media_stored" and want == 0:
            out.append(absent(full, [MEDIA_URL]))
        elif name == "coordinates_stored" and want is False:
            pins = [t.turn.location for t in result.run.turns if t.turn.location]
            check = absent(full, [str(p[axis]) for p in pins for axis in ("lat", "lon")])
            if result.pins_stored:
                check = CheckResult("end", full, "failed", f"{result.pins_stored} pins kept")
            out.append(check)
        else:
            out.append(CheckResult("end", full, "not_checked", NOT_YET))
    return out


def _check_outcome(
    expected: dict[str, Any], state: CandidateState, prefix: str = "outcome"
) -> list[CheckResult]:
    actual = {
        "status": state.status.value,
        "reason": state.reason.value if state.reason else None,
        "ready_by": state.ready_by.isoformat() if state.ready_by else None,
    }
    out = []
    for name, want in expected.items():
        full = f"{prefix}.{name}"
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
    free = sum(1 for s in scheduled if s.is_free_nudge)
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
        elif name == "must_not_match":
            texts = [(m.where, m.text) for m in agent_messages(result)]
            out.append(_never_matches("end", full, want, texts))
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
    data["work_permit_upload_required"] = work_permit_upload_required(state, settings)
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
