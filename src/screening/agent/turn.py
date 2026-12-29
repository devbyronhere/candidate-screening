"""One turn: read the message, update the state, pick the step, word it, check it, send it.

    extract ─fail─► "give me a moment", state unchanged, turn saved for retry (stalled)
       │ok
    apply + decide (code) ─► reply ─fail─► pre-written wording for the step
                               │ok
                             checks ─fail─► regenerate once ─fail─► pre-written wording

The whole turn shares ``turn_budget_seconds`` (docs/decisions/model-timeouts-and-fallback.md).
The input state is never changed in place: a failed turn leaves the stored state as it was.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal

from screening.agent import booking
from screening.agent.call_reply import call_context
from screening.agent.checks import (
    FIX_HINTS,
    PLACEHOLDERS,
    build_allowed_facts,
    check_reply,
    placeholders_for,
)
from screening.agent.common_answers import asks_to_stop
from screening.agent.documents import missing_documents
from screening.agent.extraction import Extraction, MemoryOp, empty_extraction
from screening.agent.gateway import Attempt, ExtractRequest, ModelGateway, ReplyRequest
from screening.agent.machine import (
    Applied,
    Inbound,
    apply_extraction,
    finalise_outcome,
    mark_asked,
    next_step,
    step_answered,
)
from screening.agent.redaction import redact, redact_all, was_redacted
from screening.agent.reply import Reply
from screening.agent.state import UNREAD_FLAG, CandidateState, Gate, MemoryItem
from screening.agent.steps import Step, is_pre_written
from screening.agent.wording import (
    OpeningLine,
    Wording,
    button_labels,
    example_day,
    fallback_text,
    reply_parts,
)
from screening.clock import Clock, Stopwatch, local_date
from screening.settings import Settings
from screening.vocab import Country, Status


@dataclass(frozen=True)
class HistoryMessage:
    role: Literal["candidate", "agent"]
    text: str


@dataclass
class TraceStep:
    name: str
    ms: int
    result: str


@dataclass
class TurnResult:
    state: CandidateState
    text: str
    buttons: list[str] = field(default_factory=list)
    step: Step | None = None
    stalled: bool = False  # extraction failed all the way; retry this turn later
    alert: bool = False
    used_fallback: bool = False
    shadow: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    trace: list[TraceStep] = field(default_factory=list)
    allowed_facts: dict[str, list[str]] | None = None
    applied: Applied | None = None
    opening: str = ""  # what code put first in ``text``, such as "don't send your ID number"
    questions: list[str] = field(default_factory=list)  # what they asked us
    silent: bool = False  # nothing goes to the candidate


async def run_turn(
    state: CandidateState,
    inbound: Inbound,
    history: Sequence[HistoryMessage],
    gateway: ModelGateway,
    settings: Settings,
    clock: Clock,
    *,
    upload_link: str | None = None,
    uploaded: Collection[str] = (),
    desk: booking.CallDesk | None = None,
    returning: bool = False,
    held: frozenset[Gate] = frozenset(),
    missed: Mapping[int, str] | None = None,
    on_slow: Callable[[str], Awaitable[None]] | None = None,
) -> TurnResult:
    """Run one turn. ``on_slow`` sends the holding message if the turn runs long.
    ``returning`` means the candidate is back after a pause, so the reply opens with a recap.
    ``uploaded`` is which documents are in. ``desk`` books the recruiter call; without one, a
    recruiter arranges it.
    ``held`` is for ``apply_extraction``: the gates a changed answer can't undo.
    ``missed`` is their earlier messages nobody could read, by stored id. They're read for an
    opt-out only."""
    stopwatch = Stopwatch()
    holding = None if state.progress.opted_out else _start_holding(state, settings, on_slow)
    try:
        return await _run(
            state, inbound, history, gateway, settings, clock, stopwatch, upload_link, uploaded,
            desk, returning, held, missed,
        )  # fmt: skip
    finally:
        if holding is not None:
            holding.cancel()


async def _run(
    state: CandidateState,
    inbound: Inbound,
    history: Sequence[HistoryMessage],
    gateway: ModelGateway,
    settings: Settings,
    clock: Clock,
    stopwatch: Stopwatch,
    upload_link: str | None,
    uploaded: Collection[str],
    desk: booking.CallDesk | None,
    returning: bool,
    held: frozenset[Gate],
    missed: Mapping[int, str] | None,
) -> TurnResult:
    trace: list[TraceStep] = []
    attempts: list[Attempt] = []
    today = local_date(clock, settings.country_timezones[state.country])
    # The store already took ID numbers out. Doing it again here covers any other caller and any
    # message stored before that rule, so none can reach the model.
    inbound = replace(inbound, text=redact(inbound.text))
    recent = [
        HistoryMessage(m.role, redact(m.text))
        for m in list(history)[-settings.chat_history_max_messages :]
    ]
    chat = [{"role": m.role, "text": m.text} for m in recent]

    def mark(name: str, started: float, result: str) -> None:
        trace.append(TraceStep(name, int((stopwatch.elapsed() - started) * 1000), result))

    # 1. Read the message. A tap with no text needs no model, and nor does one on an older
    # question: its label is no answer to this one. A clear STOP never waits for the model either:
    # ``apply_extraction`` reads it, so it works when the model is down.
    started = stopwatch.elapsed()
    extraction: Extraction
    old_tap = inbound.button_id is not None and step_answered(state, inbound) is None
    read_by_code = (old_tap and state.last_step) or asks_to_stop(inbound.text)
    if inbound.text.strip() and not read_by_code:
        result = await gateway.extract(
            _extract_request(state, inbound, chat, today),
            stopwatch.remaining(settings.turn_budget_seconds),
        )
        attempts += result.attempts
        if result.value is None:
            mark("extract", started, result.failure or "failed")
            return TurnResult(
                state=state,
                text=on_its_own("hold", state),
                stalled=True,
                silent=state.progress.opted_out,
                alert=result.alert,
                attempts=attempts,
                trace=trace,
            )
        extraction = result.value
    else:
        extraction = empty_extraction()
    mark("extract", started, "ok")

    # An opt-out in an earlier message we couldn't read still counts. Nothing else in those is
    # taken: they answered a question we may since have asked again.
    unread: list[int] = []
    stop = state.progress.opted_out or asks_to_stop(inbound.text)
    for id_, text in () if stop else (missed or {}).items():
        if extraction.opt_out:
            break
        started = stopwatch.elapsed()
        earlier = await gateway.extract(
            replace(_extract_request(state, Inbound(text=redact(text)), chat, today), asked=None),
            stopwatch.remaining(settings.turn_budget_seconds),
        )
        attempts += earlier.attempts
        mark("extract_missed", started, "ok" if earlier.value else earlier.failure or "failed")
        if earlier.value is None:
            unread.append(id_)
        elif earlier.value.opt_out:
            extraction = extraction.model_copy(update={"opt_out": True})

    # 2. Update the state and decide, all in code.
    started = stopwatch.elapsed()
    new_state = state.model_copy(deep=True)
    says_something = bool(inbound.text.strip() or inbound.button_id or inbound.pin)
    _note_unread(new_state, unread, settings, readable=says_something and not old_tap)
    applied = apply_extraction(
        new_state,
        extraction,
        inbound,
        settings,
        lambda country: local_date(clock, settings.country_timezones[country]),
        held,
    )
    if new_state.progress.opted_out:  # whatever the unread ones say, it can't ask for more
        _forget_unread(new_state)
        # A recruiter was to write to them about the call, and now nobody should.
        new_state.set_flag(booking.UPLOADS_DONE_FAILED_FLAG, False)
    if new_state.country != state.country:  # the photos we have are for the one they've left
        uploaded = ()
    apply_memory_ops(new_state, extraction.memory_ops, clock.now(), settings)
    today = local_date(clock, settings.country_timezones[new_state.country])
    unbooked = booking.settle(new_state, state, inbound, extraction, applied, desk, settings,
                              returning=returning)  # fmt: skip
    if new_state.status is Status.QUALIFIED and not missing_documents(
        new_state, uploaded, settings
    ):  # what they changed was the last thing missing, so go straight on to the call
        new_state.status = Status.VERIFIED
    step = next_step(new_state, settings, today, uploaded)
    if step.kind == "outcome":
        finalise_outcome(new_state, settings, today, uploaded)
    step = booking.offer(step, new_state, desk, settings, unbooked)
    kept = booking.keep_call(new_state, applied.call, desk, clock.now())
    step = booking.tell_call(step, new_state, desk, clock.now(), change=applied.call_change,
                             kept=kept)  # fmt: skip
    if applied.other_country and not new_state.progress.opted_out:
        openings = ["other_country.recruiter_looks", *step.facts.get("openings", [])]
        step = step.model_copy(update={"facts": step.facts | {"openings": openings}})
    if applied.other_nationality and step.id == "right_to_work":
        step = step.model_copy(update={"kind": "reask", "reask_reason": "other_nationality"})
    if step.upload_link and not upload_link:
        # No link to give: from here on nothing offers one, and the wording says a recruiter
        # sends it.
        step = step.model_copy(update={"upload_link": False})
    mark("decide", started, step.id)
    # "Let's pick up where we left off" only when there's something left to pick up, and never in
    # front of news of our own, such as the call they just booked.
    news = "openings" in step.facts
    returning = returning and step.kind not in ("outcome", "waiting") and not news

    # After STOP they get one goodbye, whatever they write next.
    if applied.silent or new_state.progress.goodbye_sent:
        return TurnResult(
            state=new_state, text="", attempts=attempts, trace=trace, applied=applied, silent=True
        )

    # 3. Word the reply, check it, regenerate once, then fall back.
    candidate_texts = [m.text for m in recent if m.role == "candidate"] + [inbound.text]
    facts = build_allowed_facts(new_state, step, settings, today, candidate_texts)
    parts = reply_parts(step, new_state, settings)
    opening = _opening_line(new_state, step, inbound)
    # Consent to keep their details is always the agreed wording, so code puts it after the reply.
    consent = f"\n{parts['keep_me']}" if "keep_me" in parts else ""
    # The limit is for the message as they get it, so what code adds counts and the model gets
    # what's left. Only the upload link doesn't.
    limit = settings.reply_max_chars_by_step.get(step.length_key, settings.reply_max_chars)
    if applied.skipped:
        line = Wording.default().text("question_skipped", new_state.language, new_state.country)
        opening = f"{opening} {line}".strip()
    inserted = sum(len(parts[key]) for key in PLACEHOLDERS if key in parts)
    max_chars = limit - len(opening) - inserted - len(consent)
    # Nothing left to ask, so there's nothing for the model to word, and left to itself it
    # promises things ("a recruiter will write"). A question of theirs still gets a real reply.
    they_asked = [q.strip() for q in extraction.questions if q.strip()]
    if applied.call_change:  # "can I change it?" is answered by what we say about it
        they_asked = []
    just_booked = state.progress.call_slot is None and new_state.progress.call_slot is not None
    goodbye = step.id == "done" and (
        new_state.progress.opted_out or not they_asked or just_booked or kept  # says the time
    )
    # Not eligible is a draft until a recruiter signs off, so its message is never the model's to
    # word: it says a recruiter will review, and nothing that reads as a no.
    draft = step.outcome == Status.NOT_ELIGIBLE
    # The same goes for a second outcome with nothing left to ask, for asking which country they
    # want to work in, for the first right to work question about a new one (the chat so far is
    # about the old one, and the model has followed that) and for asking again after an answer we
    # couldn't use, which has to say so.
    told_again = step.id == "done" and step.kind == "outcome"
    new_country = step.id == "right_to_work" and new_state.progress.ask_right_to_work_afresh
    not_understood = applied.not_understood == step.id
    asked_again = not_understood or applied.dont_know == step.id
    pre_written = (
        goodbye or draft or told_again or new_country or asked_again
        or step.id == "work_country" or max_chars <= 0 or is_pre_written(step)
        or applied.other_country  # left to itself, the model would say they've moved
        or step.reask_reason == "other_nationality"  # has to say why we ask again
    )  # fmt: skip
    code_opening: OpeningLine | None = None
    if asked_again:
        code_opening = "not_understood" if not_understood else "dont_know"
    elif new_country and applied.country_changed:
        code_opening = "country_switched"
    request = _reply_request(
        new_state,
        step,
        parts,
        facts.snapshot(),
        chat,
        inbound,
        max_chars,
        returning,
        settings,
        they_asked=they_asked,
        question_skipped=applied.skipped,
    )
    reply: Reply | None = None
    problems: list[str] = []
    shadow: list[str] = []
    alert = False
    for round_ in () if pre_written else (1, 2):
        started = stopwatch.elapsed()
        result = await gateway.reply(request, stopwatch.remaining(settings.turn_budget_seconds))
        attempts += result.attempts
        alert = alert or result.alert
        if result.value is None:
            mark(f"reply_{round_}", started, result.failure or "failed")
            break
        checked = check_reply(
            result.value, step, new_state, facts, settings, today, max_chars=max_chars
        )
        shadow += checked.shadow
        mark(f"checks_{round_}", started, "ok" if checked.ok else ",".join(checked.problems))
        if checked.ok:
            reply = result.value
            problems = []
            break
        problems = checked.problems
        request = _with_fix(request, problems)

    used_fallback = reply is None and not pre_written
    if reply is not None:
        raw = _with_ai_notice(_without_stray_emoji(reply.text, new_state, step), new_state)
        if len(raw) > max(max_chars, len(reply.text)):  # too long with the notice added
            raw = fallback_text(step, new_state, bool(they_asked))  # which opens with it too
            used_fallback = True
        else:
            raw += consent
    else:
        raw = fallback_text(
            step, new_state, bool(they_asked), code_opening, example_day(today, settings)
        )
        if returning:
            recap = Wording.default().text("recap_prefix", new_state.language, new_state.country)
            raw = f"{recap} {raw}"
    text = _fill(raw, parts, upload_link)
    text = f"{opening} {text}".strip()
    if step.upload_link:
        new_state.progress.upload_link_sent = True
    mark_asked(new_state, step)
    new_state.progress.goodbye_sent = new_state.progress.opted_out
    return TurnResult(
        state=new_state,
        text=text,
        buttons=button_labels(step, new_state, settings),
        step=step,
        alert=alert,
        used_fallback=used_fallback,
        shadow=shadow,
        problems=problems,
        attempts=attempts,
        trace=trace,
        allowed_facts=facts.snapshot() if settings.trace_store_allowed_facts else None,
        applied=applied,
        opening=opening,
        questions=they_asked,
    )


# "IA" or "AI" in capitals only: "ai" is part of too many words, and "ia" of none we'd write.
_SAYS_AI_RE = re.compile(r"\b(?:IA|AI)\b|(?i:inteligencia artificial|artificial intelligence)")
_GREETING_RE = re.compile(
    r"^\s*¡?(?:hola|buenas|hi|hello|hey)\b[^.!?¿]{0,80}[.!]\s*", re.IGNORECASE
)


def _with_ai_notice(text: str, state: CandidateState) -> str:
    """The first message always says it comes from an AI, whoever wrote it. When the text doesn't,
    the pre-written notice takes the place of its greeting. Later messages come back untouched."""
    if state.last_step is not None or _SAYS_AI_RE.search(text):
        return text
    notice = Wording.default().text("ai_notice", state.language, state.country)
    return f"{notice} {_GREETING_RE.sub('', text)}"


_EMOJI_RE = re.compile(
    r"\s*[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]"
    r"[\uFE0F\u200D\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF]*"
)


def _without_stray_emoji(text: str, state: CandidateState, step: Step) -> str:
    """One emoji at most, and only in the hello and the outcome (docs/design.md, section 6). Taken
    out rather than sent back to the model: the words are fine without it."""
    keep = 1 if state.last_step is None or step.kind == "outcome" else 0
    seen = 0

    def swap(match: re.Match[str]) -> str:
        nonlocal seen
        seen += 1
        return match.group(0) if seen <= keep else ""

    return _EMOJI_RE.sub(swap, text).strip()


def on_its_own(key: str, state: CandidateState) -> str:
    """A pre-written line sent as a whole message, which can be the first one they ever get."""
    return _with_ai_notice(Wording.default().text(key, state.language, state.country), state)


def _note_unread(
    state: CandidateState, unread: Sequence[int], settings: Settings, *, readable: bool
) -> None:
    """Count this turn's failed tries at earlier messages. One that has run out is left to a
    recruiter, so it can't cost a call every turn or hold up the chat for good. ``readable`` is
    whether what they've just sent says something: that ends the quiet after giving up."""
    p = state.progress
    if readable:
        p.wait_for_them = False
    tries = {id_: p.unread_tries.get(id_, 0) + 1 for id_ in unread}
    p.unread_tries = {i: n for i, n in tries.items() if n < settings.missed_message_max_tries}
    if given_up := [i for i in tries if i not in p.unread_tries]:
        p.never_read += given_up
        p.wait_for_them = True
    state.set_flag(UNREAD_FLAG, bool(p.unread_tries or p.never_read))


def _forget_unread(state: CandidateState) -> None:
    p = state.progress
    p.unread_tries, p.never_read, p.wait_for_them = {}, [], False
    state.set_flag(UNREAD_FLAG, False)


def _opening_line(state: CandidateState, step: Step, inbound: Inbound) -> str:
    """What code says before the reply when part of the message was taken out or can't be read, so
    it's said every time, whatever the model writes. Empty for an ordinary message."""
    if was_redacted(inbound.text):
        # Pre-written, so it's said every time and never asks for the number. Only someone who
        # qualified gets the link itself, which follows in the reply: until then we have no reason
        # to hold their documents. After that no link is coming, so none is mentioned.
        if step.upload_link:
            key = "id_boundary.link"
        elif not state.progress.outcome_told or state.status is Status.QUALIFIED:
            key = "id_boundary.no_link"
        else:
            key = "id_boundary.after"
        return Wording.default().text(key, state.language, state.country)
    if inbound.media_count:
        w, key = Wording.default(), f"media.{inbound.attachment}"
        if state.progress.outcome_told and w.has(f"{key}.after"):
            key = f"{key}.after"  # "if you go through to the next step" is behind them
        return w.text(key, state.language, state.country)
    return ""


def _start_holding(
    state: CandidateState,
    settings: Settings,
    on_slow: Callable[[str], Awaitable[None]] | None,
) -> asyncio.Task[None] | None:
    if on_slow is None:
        return None
    text = on_its_own("holding", state)

    async def send_later() -> None:
        await asyncio.sleep(settings.holding_message_after_seconds)
        await on_slow(text)

    return asyncio.create_task(send_later())


def _extract_request(
    state: CandidateState, inbound: Inbound, chat: list[dict[str, str]], today: Any
) -> ExtractRequest:
    asked = None
    step_id = step_answered(state, inbound)
    if step_id:
        p = state.progress
        options = p.clarify_availability if step_id == "availability" else p.clarify_options
        asked = {"id": step_id, "options": options or []}
    known = state.fields.model_dump(mode="json", exclude={"stores_in_reach", "commute_to"})
    return ExtractRequest(
        message=inbound.text,
        asked=asked,
        known={k: v for k, v in known.items() if v is not None},
        history=chat,
        today=today.isoformat(),
        country=state.country,
        language=state.language,
        memory=[
            redact_all(i.model_dump(mode="json", include={"id", "interpretation", "time_frame"}))
            for i in state.memory.items
            if i.status == "open"
        ],
        call=call_context(state, step_id),
    )


def _reply_request(
    state: CandidateState,
    step: Step,
    parts: dict[str, str],
    facts: dict[str, list[str]],
    chat: list[dict[str, str]],
    inbound: Inbound,
    max_chars: int,
    returning: bool,
    settings: Settings,
    they_asked: list[str],
    question_skipped: bool,
) -> ReplyRequest:
    memory = redact_all(state.memory.model_dump(mode="json", exclude={"next_item_number"}))
    memory["items"] = [i for i in memory["items"] if i["status"] == "open"]
    return ReplyRequest(
        step=json.loads(step.model_dump_json(exclude={"facts"}))
        | {
            "facts": json.loads(json.dumps(step.facts, default=str)),
            "first_message": state.last_step is None,
            "returning": returning,
            "question_skipped": question_skipped,
        }
        | _previous_country(state),
        parts=parts,
        placeholders=sorted(placeholders_for(step, state, settings)),
        allowed_facts=facts,
        memory=memory,
        history=[*chat, {"role": "candidate", "text": inbound.shown}],
        language=state.language,
        country=state.country,
        max_chars=max_chars,
        they_asked=redact_all(they_asked),
    )


def _previous_country(state: CandidateState) -> dict[str, str]:
    """Once they've moved country, every later reply is told so: the chat it reads still says the
    jobs are in the old one."""
    was = state.progress.previous_country
    if was is None:
        return {}
    name = Wording.default().label("countries", was, state.language, state.country)
    return {"previous_country": name}


def _with_fix(request: ReplyRequest, problems: list[str]) -> ReplyRequest:
    country: Country = "ES" if request.country == "ES" else "MX"
    name = Wording.default().label("countries", country, "en", country)
    hints = [
        FIX_HINTS.get(p, p).replace("{country}", name).replace("{step_id}", request.step["id"])
        for p in problems
    ]
    return ReplyRequest(**{**request.__dict__, "fix": hints})


_LISTS = ("stores", "readback")


def _fill(text: str, parts: dict[str, str], upload_link: str | None) -> str:
    """Swap placeholders for code-built text, after the checks (so links can't trip them)."""
    values = {k: parts[k] for k in PLACEHOLDERS if k in parts}
    if upload_link:
        values["upload_link"] = upload_link
    for key in _LISTS:  # a list starts and ends on its own line, wherever the model put it
        text = re.sub(rf"(?<=\S)[ \t]*\{{{key}\}}", f"\n{{{key}}}", text)
        text = re.sub(rf"\{{{key}\}}[ \t]*(?=\S)", f"{{{key}}}\n", text)
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def apply_memory_ops(
    state: CandidateState, ops: Sequence[MemoryOp], now: datetime, settings: Settings
) -> None:
    """Add, update or resolve memory items by id. Ids are given by code, never the model."""
    memory = state.memory
    by_id = {item.id: item for item in memory.items}
    for op in ops:
        if op.op == "add" and op.interpretation:
            item = MemoryItem(
                id=f"m{memory.next_item_number}",
                words=None if op.flag == "sensitive" else op.words,
                interpretation=op.interpretation[: settings.memory_note_max_chars],
                field=op.field,
                time_frame=op.time_frame,
                flag=op.flag,
                asked=state.last_step,
                created_at=now,
                updated_at=now,
            )
            memory.next_item_number += 1
            memory.items.append(item)
            by_id[item.id] = item
        elif op.id in by_id:
            item = by_id[op.id]
            if op.op == "resolve":
                item.status = "resolved"
            elif op.interpretation:
                item.interpretation = op.interpretation[: settings.memory_note_max_chars]
                item.time_frame = op.time_frame or item.time_frame
            item.updated_at = now
    _trim_memory(state, settings.memory_max_items)


def _trim_memory(state: CandidateState, limit: int) -> None:
    """Over the limit, drop the oldest resolved items first, then the oldest open ones that
    aren't pinned. Pinned and never-drop items stay."""
    items = state.memory.items
    while len(items) > limit:
        droppable = [i for i in items if not i.pinned and not i.never_drop]
        if not droppable:
            return
        resolved = [i for i in droppable if i.status == "resolved"]
        items.remove((resolved or droppable)[0])
