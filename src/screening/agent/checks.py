"""Checks every reply before it is sent (docs/decisions/reply-checks-and-allowed-facts.md).

Each check returns a reason code or None. Its mode comes from ``reply_checks`` in settings:
off (skipped), shadow (recorded, nothing changes) or enforce (block, regenerate once, then the
pre-written wording). Invented facts are caught against ``AllowedFacts``, rebuilt from stored
data on every turn so it can never drift from the truth.

Known limit (in the decision): word checks catch definite phrases, not paraphrases. No judge
model covers those or the tone: a person reads the sample conversations.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import get_args

from screening.agent.dates import resolve_date
from screening.agent.redaction import has_id_number
from screening.agent.reply import Reply
from screening.agent.state import CandidateState
from screening.agent.steps import Step
from screening.agent.wording import Wording, reply_parts
from screening.settings import Settings
from screening.vocab import Country, Language, Status

PLACEHOLDERS = frozenset({"stores", "readback", "upload_link", "options", "grid", "chosen"})
_PLACEHOLDER_RE = re.compile(r"\{([a-z_]+)\}")
_NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?![\w])")
_COUNTING = {str(n) for n in range(11)}

# Identity documents and photo requests (WhatsApp boundary).
_ID_DOC_RE = re.compile(r"\b(DNI|NIE|NIF|TIE|CURP|INE|RFC|pasaporte|passport)\b", re.IGNORECASE)
_PHOTO_REQ_RE = re.compile(
    r"\b(env[ií]a(me)?|m[aá]nda(me)?|send( me)?|sube|upload|comparte|share)\b.{0,40}"
    r"\b(foto|fotos|photo|photos|imagen|picture|captura|selfie)\b",
    re.IGNORECASE,
)
# Words that mean "in this chat", so not the upload link. "Aquí tienes" and "here's" only
# introduce something.
_IN_CHAT_RE = re.compile(
    r"\b(aqu[ií](?!\s+(tienes|est[aá]n?|te|va)\b)|ac[aá]|chat|whatsapp|este mensaje|this message|"
    r"here(?!\s*('s|’s|is\b|are\b|you go)))\b",
    re.IGNORECASE,
)
_ID_NUMBER_WORD_RE = re.compile(r"\b(n[uú]mero|number)\b", re.IGNORECASE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
# Definite outcome statements; a recruiter signs off on any rejection first.
_REJECTION_RE = re.compile(
    r"(no (has sido|fuiste|eres) (seleccionad|apt|elegible)|has sido (rechazad|descartad)|"
    r"no cumples (los|con los) requisitos|no (puedes|podr[aá]s) trabajar con nosotros|"
    r"(you are|you're|you have been|you've been) (not (been )?(selected|eligible)|rejected)|"
    r"you (do not|don't) (qualify|meet the requirements)|not eligible)",
    re.IGNORECASE,
)
_HIRED_RE = re.compile(
    r"(est[aá]s contratad|te contratamos|quedas contratad|you'?re hired|you are hired|"
    r"you'?ve got the job|el puesto es tuyo)",
    re.IGNORECASE,
)
_CONDITIONAL_RE = re.compile(r"\b(si|if|unless|a menos que)\b[^.?!]{0,60}$", re.IGNORECASE)
# "No podemos avanzar" is fine once the outcome is not now, which they may be told at once.
_CANT_GO_ON_RE = re.compile(
    r"\bno (podemos|podr[ií]amos|vamos a poder|es posible) (avanzar|seguir|continuar)|"
    r"\b(can't|can’t|cannot|can not|won't be able to|unable to) "
    r"(move forward|go ahead|go forward|continue|proceed|carry on)|"
    r"\bleave it (there|here)\b|\b(dejarlo|lo dejamos|dejamos esto) (aqu[ií]|ah[ií])\b",
    re.IGNORECASE,
)
# Money means an amount. Naming the topic is fine: "a recruiter will tell you about the pay" is
# the honest answer. Amounts count in digits or words, with a currency, a rate or a pay word.
_TENS = "veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|twenty|thirty|forty|" \
        "fifty|sixty|seventy|eighty|ninety"  # fmt: skip
_COUNT_WORDS = (
    r"dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|"
    r"dieci\w+|veinti\w+|cien|ciento|\w*cient[oa]s|quinient[oa]s|mil|"
    r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|hundred|thousand|"
    rf"(?:{_TENS})(?:-\w+)?"
)
_AND_MORE = rf"(?:\s+(?:y\s+|and\s+)?(?:un|una|uno|one|medio|media|half|{_COUNT_WORDS})\b)*"
_AMOUNT = rf"(?:\d+(?:[.,]\d+)*|(?:{_COUNT_WORDS})\b{_AND_MORE})"
_CURRENCY = r"(?:€|\$|(?:eur|euros?|pesos?|mxn|usd|dollars?|d[oó]lares)\b)"
_RATE = r"(?:/|por|la|a la|cada|per|an|a)\s*(?:hora|hour)\b"
_PAY_WORD = (
    r"\b(?:salarios?|sueldos?|pagos?|pagamos|pagan|pagar[aá]n|cobrar[aá]s|cobras|ganar[aá]s|"
    r"wages?|salary|pay|pays|paid|earn)\b"
)
_MONEY_RE = re.compile(
    rf"(?<![\w.,]){_AMOUNT}\s*(?:{_CURRENCY}|{_RATE})|(?:€|\$)\s*{_AMOUNT}|"
    rf"\b(?:un|one|an?)\s+(?:euros?|d[oó]lar|dollar)\b|"
    rf"{_PAY_WORD}[^.?!\n]{{0,40}}?(?<!\w){_AMOUNT}",
    re.IGNORECASE,
)
# "A las 2 tiendas", "a las 3 o elegir" and "at 2 of these" count stores. "A las 8 o 9" is a time.
_NOT_COUNTING = (
    r"(?!\s+(?:tiendas?|stores?|of|de\s+(?:estas|esas|ellas|las)|"
    r"o\s+(?!a\b|\d)|or\s+(?!at\b|\d))\b)"
)
_TIME_RE = re.compile(
    r"(\b\d{1,2}[:.]\d{2}\b|\b\d{1,2}\s?(h|am|pm|hrs)\b|"
    rf"\b(?:a las|at) \d{{1,2}}\b{_NOT_COUNTING})",
    re.IGNORECASE,
)
_MONTH_WORDS = (
    r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
    r"january|february|march|april|may|june|july|august|september|october|november|december"
)
_DATE_RE = re.compile(
    rf"(\b\d{{1,2}}(?: de)? (?:{_MONTH_WORDS})\b(?:,?(?: del?)? 20\d{{2}}\b)?|"
    rf"\b(?:{_MONTH_WORDS}) \d{{1,2}}\b(?:,? 20\d{{2}}\b)?|"
    r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b)",
    re.IGNORECASE,
)
_URL_RE = re.compile(
    r"(https?://|www\.|\b[\w-]+\.(com|es|mx|app|net|org|io|link|ly)\b)", re.IGNORECASE
)
_RECRUITER_RE = re.compile(r"\b(recruiter|reclutador(a)?|seleccionador(a)?)\b", re.IGNORECASE)
_SECURE_LINK_RE = re.compile(r"\b(enlace|liga|link)\b", re.IGNORECASE)

# A country, or the nationality that goes with it.
_COUNTRY_RE: dict[Country, re.Pattern[str]] = {
    "ES": re.compile(r"\b(espa[nñ]a|espa[nñ]ol(a|es|as)?|spain|spanish)\b", re.IGNORECASE),
    "MX": re.compile(r"\b(m[eé]xico|mexican[oa]?s?)\b", re.IGNORECASE),
}

# "Estos puestos son en", right before a country, unless it says they're not there: "no en México",
# "no son en México", "aren't in Mexico".
_JOBS_ARE_IN = re.compile(
    r"\b(puestos?|trabajos?|vacantes?|jobs?|positions?|roles?)\b[^.?!\n]{0,25}\b(en|in)\s+$",
    re.IGNORECASE,
)
_NOT_IN = re.compile(r"(?:\b(?:no|not)|n['\u2019]t)(?:\s+\w+){0,2}\s+(?:en|in)\s+$", re.IGNORECASE)

# Shadow: words a message for each step is expected to use, besides its option labels.
_STEP_WORDS: dict[str, tuple[str, ...]] = {
    "full_name": ("nombre", "llamas", "name"),
    "age_18_plus": ("años", "edad", "age", "older", "18"),
    "right_to_work": ("nacionalidad", "ciudadan", "tarjeta", "citizen", "nationality", "card"),
    "location": ("vives", "código postal", "barrio", "colonia", "zona", "live", "postcode", "area"),
    "own_vehicle": ("vehículo", "moto", "coche", "carro", "vehicle"),
    "vehicle_type": ("vehículo", "moto", "coche", "carro", "ciclomotor", "vehicle", "car"),
    "licence_class": ("carnet", "licencia", "permiso", "licence", "license"),
    "insured_for_rider": ("seguro", "insurance", "insured"),
    "availability": ("jornada", "tiempo", "fines de semana", "full", "part", "weekend"),
    "shift_grid": ("días", "turnos", "días", "days", "shifts", "comida", "cena", "lunch", "dinner"),
    "start_date": ("empezar", "cuándo", "start", "when"),
    "experience": ("repartido", "experiencia", "apps", "experience", "delivered", "deliveries"),
}
# Common words that exist in one of the two languages only, so not "no", "me", "a" or "has".
_ES_WORDS = frozenset(
    ["el", "la", "de", "que", "y", "en", "los", "las", "por", "para", "con", "una", "tu", "tus",
     "es", "te", "qué", "cómo", "o", "más", "si", "sí", "gracias", "tienes", "puedes", "quieres",
     "cuándo", "dónde", "años", "correcto", "trabajar", "responde", "son", "del", "al", "un", "lo",
     "se", "está", "están", "estas", "este", "puesto", "puestos", "trabajo", "tienda", "tiendas",
     "cerca", "reclutador", "vale", "donde", "dejamos", "seguimos", "ejemplo", "dime", "cuánto"]
)  # fmt: skip
_EN_WORDS = frozenset(
    ["the", "and", "you", "your", "to", "of", "for", "with", "is", "are", "what", "how", "do",
     "have", "or", "thanks", "which", "when", "where", "would", "can", "like", "right", "work",
     "in", "on", "at", "an", "it", "we", "if", "this", "these", "that", "there", "job", "jobs",
     "store", "stores", "near", "recruiter", "let", "left", "off", "up", "tell", "example", "will"]
)  # fmt: skip
# Only Spanish opens a question or an exclamation, so one of these settles it at any length.
_ES_MARKS = ("¿", "¡")
# Two or more capitalised words in a row, with the small ones a Spanish name has between them.
_PROPER_NOUN_RE = re.compile(
    r"\b[A-ZÁÉÍÓÚÑ][\wáéíóúñü]*(?:\s+(?:(?:de|del|la|las|los|el|y)\s+)*[A-ZÁÉÍÓÚÑ][\wáéíóúñü]*)+"
)


@dataclass
class AllowedFacts:
    """Everything a reply may state, rebuilt from stored data each turn."""

    numbers: set[str] = field(default_factory=set)
    dates: set[date] = field(default_factory=set)
    times: set[str] = field(default_factory=set)
    words: set[str] = field(default_factory=set)
    job_facts: list[str] = field(default_factory=list)  # what the client lets us say, word for word
    pay: set[str] = field(default_factory=set)  # the amounts in them

    def snapshot(self) -> dict[str, list[str]]:
        return {
            "job_facts": list(self.job_facts),
            "numbers": sorted(self.numbers),
            "dates": sorted(d.isoformat() for d in self.dates),
            "times": sorted(self.times),
            "words": sorted(self.words),
        }


def _numbers_in(text: str) -> set[str]:
    return {_norm_number(n) for n in _NUMBER_RE.findall(text)}


def _norm_number(raw: str) -> str:
    value = raw.replace(",", ".")
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value.lstrip("0") or "0"


def build_allowed_facts(
    state: CandidateState,
    step: Step,
    settings: Settings,
    today: date,
    candidate_messages: Iterable[str],
) -> AllowedFacts:
    facts = AllowedFacts(numbers=set(_COUNTING))
    f = state.fields
    w = Wording.default()

    def add_text(text: str | None) -> None:
        if text:
            facts.numbers |= _numbers_in(text)
            facts.times |= {m.group(0).lower() for m in _TIME_RE.finditer(text)}

    for value in (f.postcode, f.full_name, f.licence_class):
        add_text(value)
    for value in (f.licence_years_held, f.experience_years):
        if value is not None:
            facts.numbers.add(_norm_number(f"{value:g}"))
    facts.numbers.add(str(settings.min_age[state.country]))
    facts.numbers.add(str(settings.start_date_max_days))
    for store in [*f.stores_in_reach, *([f.commute_to] if f.commute_to else [])]:
        facts.numbers.add(_norm_number(f"{store.km:g}"))
        facts.words.add(store.name)
    facts.numbers |= {str(n) for n in range(1, len(f.stores_in_reach) + 1)}
    for option in step.options:
        add_text(option)
        facts.words.add(w.option(option, state.language, state.country))

    dates = {today, today + timedelta(days=1)}
    for d in (f.start_date, state.ready_by):
        if d is not None:
            dates |= {d, d - timedelta(days=settings.start_date_max_days)}
    dates |= {p.ready_by for p in state.progress.plans.values() if p.ready_by}
    for key in ("ready_by", "start_date"):
        if isinstance(step.facts.get(key), str):
            dates.add(date.fromisoformat(step.facts[key]))
    facts.dates = dates
    for d in dates:
        facts.numbers |= {str(d.day), str(d.year)}

    for item in state.memory.items:
        add_text(item.interpretation)
        add_text(item.time_frame)
    for message in candidate_messages:
        add_text(message)
    for job_fact in settings.public_job_facts:
        add_text(job_fact)
        facts.job_facts.append(job_fact)
        facts.pay |= _pay_in(job_fact)
    if "retention_months" in step.facts:
        facts.numbers.add(str(step.facts["retention_months"]))
    return facts


def _pay_in(text: str) -> set[str]:
    """The amounts of money in a text: "9" for "9 €/hora", not the other numbers around it."""
    return {n for match in _MONEY_RE.finditer(text) for n in _numbers_in(match.group(0))}


@dataclass
class CheckResult:
    problems: list[str] = field(default_factory=list)
    shadow: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def _without_placeholders(text: str) -> str:
    return _PLACEHOLDER_RE.sub(" ", text)


def check_asks(reply: Reply, step: Step, **_: object) -> str | None:
    # The goodbye and the upload message are statements, so asking nothing is right there.
    allowed = ([], [step.id]) if step.id in ("done", "upload") else ([step.id],)
    return None if reply.asks in allowed else "asks_mismatch"


def placeholders_for(step: Step, state: CandidateState, settings: Settings) -> set[str]:
    """The placeholders code can fill in a reply for this step."""
    link = {"upload_link"} if step.upload_link else set()
    return set(PLACEHOLDERS & set(reply_parts(step, state, settings))) | link


def check_schema(
    reply: Reply, step: Step, state: CandidateState, settings: Settings, **_: object
) -> str | None:
    if not reply.text.strip():
        return "empty_text"
    unknown = set(_PLACEHOLDER_RE.findall(reply.text)) - placeholders_for(step, state, settings)
    return "unknown_placeholder" if unknown else None


def check_length(
    reply: Reply, step: Step, settings: Settings, max_chars: int | None = None, **_: object
) -> str | None:
    """``max_chars`` is what's left of the step's limit after a line code puts in front."""
    if max_chars is None:
        max_chars = settings.reply_max_chars_by_step.get(step.length_key, settings.reply_max_chars)
    return "too_long" if len(_without_placeholders(reply.text)) > max_chars else None


def check_upload_link(reply: Reply, step: Step, **_: object) -> str | None:
    """The upload step has to say how the documents go: with the link when there is one, and by
    saying a recruiter will send it when there isn't."""
    if step.id != "upload":
        return None
    if step.upload_link:
        return None if "{upload_link}" in reply.text else "upload_link_missing"
    said = _RECRUITER_RE.search(reply.text) and _SECURE_LINK_RE.search(reply.text)
    return None if said else "recruiter_link_missing"


def check_country_named(reply: Reply, step: Step, state: CandidateState, **_: object) -> str | None:
    """The first question about where they are says which country the jobs are in: it was guessed
    from their number, and this is where they can correct it."""
    if not step.name_country:
        return None
    w = Wording.default()
    names = [w.label("countries", state.country, x, state.country) for x in get_args(Language)]
    text = reply.text.lower()
    return None if any(name.lower() in text for name in names) else "country_not_named"


def check_other_country(
    reply: Reply, step: Step, state: CandidateState, facts: AllowedFacts, **_: object
) -> str | None:
    """The right to work question is about one country. Right after a switch the chat so far is
    still about the old one, and a "sí" to a question about it would be stored for the new one. So
    once the other country comes up, the question itself has to name the right one and only that:
    "Sorry, I asked about Mexico by mistake. Can you work in Spain?" is fine. Their own name can
    be a country's ("Ana España"), so that comes out first. In any other message, only saying the
    jobs are in the other country is wrong."""
    text = _without_placeholders(reply.text)
    for own in [*(state.fields.full_name or "").split(), *facts.words]:
        text = re.sub(rf"\b{re.escape(own)}\b", " ", text, flags=re.IGNORECASE)
    other: Country = "MX" if state.country == "ES" else "ES"
    for match in _COUNTRY_RE[other].finditer(text):
        lead = text[: match.start()]
        if _JOBS_ARE_IN.search(lead) and not _NOT_IN.search(lead):
            return "other_country_named"
    if step.id != "right_to_work" or not _COUNTRY_RE[other].search(text):
        return None
    question = " ".join(s for s in _SENTENCE_RE.split(text) if "?" in s)
    right = _COUNTRY_RE[state.country].search(question) and not _COUNTRY_RE[other].search(question)
    return None if right else "other_country_named"


def check_id_requests(reply: Reply, **_: object) -> str | None:
    """Sentence by sentence, so an upload link somewhere in the message doesn't excuse asking for
    a photo in the chat. A sentence may name a document only when it sends them to the link and
    nowhere else. The number itself is never asked for, link or not."""
    for sentence in _SENTENCE_RE.split(reply.text):
        names_id = _ID_DOC_RE.search(sentence) is not None
        if not names_id and not _PHOTO_REQ_RE.search(sentence):
            continue
        to_the_link = "{upload_link}" in sentence and not _IN_CHAT_RE.search(sentence)
        if not to_the_link or (names_id and _ID_NUMBER_WORD_RE.search(sentence)):
            return "id_request"
    return None


def check_id_numbers(reply: Reply, **_: object) -> str | None:
    return "id_number" if has_id_number(_without_placeholders(reply.text)) else None


def check_outcome_before_signoff(reply: Reply, step: Step, **_: object) -> str | None:
    text = reply.text
    if _HIRED_RE.search(text):
        return "outcome_hired"
    if step.outcome != Status.NOT_NOW and _CANT_GO_ON_RE.search(text):
        return "outcome_rejection"
    for match in _REJECTION_RE.finditer(text):
        before = text[: match.start()]
        quoted = before.count('"') % 2 == 1 or before.count("“") > before.count("”")
        if not _CONDITIONAL_RE.search(before) and not quoted:
            return "outcome_rejection"
    return None


def check_invented_money(reply: Reply, facts: AllowedFacts, **_: object) -> str | None:
    """An amount of money has to be one the client approved in a job fact. An amount in words can't
    be compared with it, so it's always blocked."""
    for match in _MONEY_RE.finditer(_without_placeholders(reply.text)):
        amounts = _numbers_in(match.group(0))
        if not amounts or amounts - facts.pay:
            return "invented_money"
    return None


def check_invented_times(reply: Reply, facts: AllowedFacts, **_: object) -> str | None:
    for match in _TIME_RE.finditer(_without_placeholders(reply.text)):
        if match.group(0).lower() not in facts.times:
            return "invented_time"
    return None


def check_invented_dates(
    reply: Reply, facts: AllowedFacts, today: date, settings: Settings, **_: object
) -> str | None:
    for match in _DATE_RE.finditer(_without_placeholders(reply.text)):
        resolved = resolve_date(match.group(0), today, settings)
        if resolved is None or resolved.value not in facts.dates:
            return "invented_date"
    return None


def check_invented_urls(reply: Reply, **_: object) -> str | None:
    return "invented_url" if _URL_RE.search(_without_placeholders(reply.text)) else None


def check_step_words(reply: Reply, step: Step, state: CandidateState, **_: object) -> str | None:
    words = _STEP_WORDS.get(step.id)
    if not words or step.kind in ("outcome", "waiting"):
        return None
    text = reply.text.lower()
    w = Wording.default()
    labels = [w.option(o, state.language, state.country).lower() for o in step.options]
    hit = any(word in text for word in words) or any(lbl in text for lbl in labels)
    return None if hit or "{options}" in reply.text else "step_words_missing"


def check_language(
    reply: Reply, state: CandidateState, facts: AllowedFacts, settings: Settings, **_: object
) -> str | None:
    """The message as a whole, then each sentence on its own: "Son puestos en España." in the middle
    of an English message is lost in the count of the whole."""
    if reply.language != state.language:
        return "wrong_language"
    text = _without_names(_without_placeholders(reply.text), state, facts)
    if state.language == "en" and any(mark in text for mark in _ES_MARKS):
        return "wrong_language"

    def mostly_the_other(part: str, min_words: int) -> bool:
        tokens = re.findall(r"[^\W\d]+", part.lower())
        es = sum(t in _ES_WORDS for t in tokens)
        en = sum(t in _EN_WORDS for t in tokens)
        right, wrong = (es, en) if state.language == "es" else (en, es)
        return wrong >= min_words and wrong > settings.language_check_min_ratio * right

    if len(text) >= settings.language_check_min_chars and mostly_the_other(
        text, settings.language_check_min_words
    ):
        return "wrong_language"
    sentences = _SENTENCE_RE.split(text)
    least = settings.language_check_sentence_min_words
    return "wrong_language" if any(mostly_the_other(s, least) for s in sentences) else None


def _without_names(text: str, state: CandidateState, facts: AllowedFacts) -> str:
    """The text without what's spelt the same in both languages: people, places, stores, delivery
    apps and the options and licences we list. A place they named isn't on any list of ours, so any
    run of capitalised words goes too ("Las Rozas de Madrid")."""
    w = Wording.default()
    names = [*facts.words, *w.labels("platforms"), *w.labels("countries"),
             state.fields.full_name or "", *(state.fields.full_name or "").split(),
             state.memory.preferred_name or ""]  # fmt: skip
    for name in sorted({n for n in names if n}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", text, flags=re.IGNORECASE)
    return _PROPER_NOUN_RE.sub(" ", text)


def check_other_numbers(reply: Reply, facts: AllowedFacts, **_: object) -> str | None:
    found = _numbers_in(_without_placeholders(reply.text))
    return "unknown_number" if found - facts.numbers else None


CHECKS: dict[str, Callable[..., str | None]] = {
    "schema_": check_schema,
    "asks": check_asks,
    "length": check_length,
    "id_requests": check_id_requests,
    "id_numbers": check_id_numbers,
    "outcome_before_signoff": check_outcome_before_signoff,
    "invented_money": check_invented_money,
    "invented_times": check_invented_times,
    "invented_dates": check_invented_dates,
    "invented_urls": check_invented_urls,
    "upload_link": check_upload_link,
    "country_named": check_country_named,
    "other_country": check_other_country,
    "step_words": check_step_words,
    "language": check_language,
    "other_numbers": check_other_numbers,
}


def check_reply(
    reply: Reply,
    step: Step,
    state: CandidateState,
    facts: AllowedFacts,
    settings: Settings,
    today: date,
    *,
    max_chars: int | None = None,
) -> CheckResult:
    result = CheckResult()
    for name, check in CHECKS.items():
        mode = getattr(settings.reply_checks, name)
        if mode == "off":
            continue
        problem = check(
            reply=reply, step=step, state=state, facts=facts, settings=settings, today=today,
            max_chars=max_chars,
        )  # fmt: skip
        if problem is None:
            continue
        (result.problems if mode == "enforce" else result.shadow).append(problem)
    return result


# What the second try is told. Code fills in {country} and {step_id}; {upload_link} stays as it is.
FIX_HINTS = {
    "empty_text": "Write a short message.",
    "unknown_placeholder": "Use only the placeholders you were given.",
    "asks_mismatch": "Ask only for the given step, and set asks to exactly that step id.",
    "too_long": "Make it a little shorter.",
    "id_request": "Don't ask for ID documents, ID numbers or photos in the chat. If you were given "
    "{upload_link}, a sentence that mentions a document must point to that link and nowhere else.",
    "id_number": "Don't repeat ID numbers.",
    "outcome_hired": "Don't say they are hired; a recruiter decides.",
    "outcome_rejection": "Don't tell them they are rejected or that we can't go ahead; a "
    "recruiter reviews first.",
    "invented_money": "Don't give any amount of money. If they asked about pay, "
    "say a recruiter will answer that.",
    "invented_time": "Don't mention times that weren't given to you.",
    "invented_date": "Only mention dates from the allowed facts.",
    "invented_url": "Never write a URL; use {upload_link} only where given.",
    "upload_link_missing": "Give them {upload_link}, exactly as written, to upload documents.",
    "recruiter_link_missing": "There is no link to give yet. Say a recruiter will send them a "
    "secure link to upload their documents.",
    "country_not_named": "Say in passing which country the jobs are in, using country_name.",
    "other_country_named": "The jobs for this candidate are in {country}. Ask only the question "
    "for the step {step_id}, and don't name any other country or its nationality.",
    "wrong_language": "Write the whole message in the given language, whatever the chat so far "
    "or the candidate's name looks like.",
}
