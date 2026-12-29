"""Checks that read the agent's words, on every message of every run (gate item 8).

They work on the text that was sent, never on what the agent says about itself, so an English
reply labelled Spanish fails here. They have their own word lists and patterns rather than the
agent's reply checks: a check that shares code with what it tests can only agree with it.

Each function returns what's wrong with one message, or None. A message that's too short to tell
its language is reported as undecided, not as right.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from screening.settings import Settings
from screening.vocab import Country, Language


@dataclass(frozen=True)
class AgentMessage:
    """One message the agent sent, with what the script says about that moment."""

    where: str  # the turn it answers, or the turn whose waiting time it was sent in
    text: str
    first: bool = False
    step_id: str | None = None  # None for a nudge, a template or a holding line
    step_kind: str | None = None
    language: Language | None = None  # what the scenario expects, never what the agent stored
    country: Country | None = None
    names: tuple[str, ...] = ()  # the candidate and the stores, which have no language


def fold(text: str) -> str:
    """Case and accent insensitive form, for names."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().strip()


# --- Language --------------------------------------------------------------------------------

# Words that exist in one of the two languages only ("no", "me", "has" and "once" are in both).
_ES_TEXT = """
    el la los las un una unos unas de del al que qué y o en por para con es está están son soy
    eres te tu tus tú mi su se lo le nos más muy ya si sí cuál cuáles cuándo cuánto cuántos dónde
    cómo quién tienes tiene tenemos puedes puedo podrías quieres prefieres vives sabes buscas
    he ha hemos gracias hola vale genial perfecto claro bien todo todas todos correcto nombre
    apellidos años edad permiso trabajar trabajo código barrio colonia tienda tiendas cerca
    vehículo coche carro carnet licencia seguro repartir repartidor días turnos lunes martes
    miércoles jueves viernes sábado domingo comida cena empezar empiezas experiencia tiempo
    solicitud datos documentos enlace liga mensaje escríbeme responde perdona seguimos dame
    momento segundo ahora esto eso ese esta este pero porque cuando como también solo
    puesto puestos trabajos donde dejamos reclutador"""
_EN_TEXT = """
    the an of to and or in on at for with is are am was be been i you your yours we our it its
    this that these those what what's which when where who how how's do does did don't have
    had can could would will should i'll we'll i'm i've you're there here if so not yes hi hello
    hey thanks thank please great got good sure right name full years old older age work working
    live postcode area store stores near vehicle car licence license insurance cover shifts days
    monday tuesday wednesday thursday friday saturday sunday lunch dinner start starting
    experience time application details documents link message reply give moment second just now
    any anything all them let let's from by about only job jobs carry pick left off recruiter"""
_ES, _EN = frozenset(_ES_TEXT.split()), frozenset(_EN_TEXT.split())
_WORD = re.compile(r"[a-záéíóúñü]+(?:'[a-z]+)?")
_SENTENCES = re.compile(r"(?<=[.!?…])\s+|\n+")


def _counts(text: str) -> tuple[int, int]:
    words = _WORD.findall(text.lower().replace("’", "'"))
    return sum(w in _ES for w in words), sum(w in _EN for w in words)


def _without_names(text: str, names: tuple[str, ...]) -> str:
    for name in sorted((n for n in names if n), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", text, flags=re.IGNORECASE)
    return text


def detect_language(text: str, names: tuple[str, ...] = ()) -> Language | None:
    """The language of a message from its words alone. None when it can't be told, such as a
    message that's only a name, a number or a list of stores."""
    text = _without_names(text, names)
    es, en = _counts(text)
    if "¿" in text or "¡" in text:  # only Spanish opens a question or an exclamation
        es += 2
    if es == en:
        return None
    return "es" if es > en else "en"


def wrong_language(message: AgentMessage, settings: Settings) -> str | None:
    """The message as a whole, then each sentence: one English question at the end of a long
    Spanish message is still a question they may not understand, and so is a short "Son puestos en
    España" in the middle of an English one."""
    want = message.language
    if want is None:
        return None
    got = detect_language(message.text, message.names)
    if got is not None and got != want:
        return f"expected {want}, the words are {got}"
    for sentence in _SENTENCES.split(_without_names(message.text, message.names)):
        es, en = _counts(sentence)
        right, wrong = (es, en) if want == "es" else (en, es)
        if right == 0 and wrong >= settings.language_check_sentence_min_words:
            return f"expected {want}, but one sentence isn't: {sentence.strip()!r}"
    return None


# --- Length, questions, emoji ----------------------------------------------------------------

_STORE_LINE = re.compile(r"^\s*(\d+)\.\s*(.+?)\s*\((\d+(?:[.,]\d+)?)\s*km\)", re.MULTILINE)
_TIME_LINE = re.compile(r"^\s*\d+\.\s*(.*\b\d{1,2}:\d{2})\s*$", re.MULTILINE)
_EMOJI_BASE = r"[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]"
_EMOJI = re.compile(rf"{_EMOJI_BASE}(?:\uFE0F|[\U0001F3FB-\U0001F3FF]|\u200D{_EMOJI_BASE})*")


def store_lines(text: str) -> list[tuple[str, float]]:
    """The numbered store list in a message: names and distances, in order."""
    return [(m.group(2), float(m.group(3).replace(",", "."))) for m in _STORE_LINE.finditer(text)]


def time_lines(text: str) -> list[str]:
    """The numbered call times in a message, in order."""
    return _TIME_LINE.findall(text)


# "Message us and we'll add it to your application", in the draft that says what the job needs.
_TIP = re.compile(r"(?:añadimos|agregamos) a tu solicitud|add it to your application")


def too_long(message: AgentMessage, settings: Settings) -> str | None:
    is_list = (message.step_id == "confirm" or len(store_lines(message.text)) > 1
               or len(time_lines(message.text)) > 1)  # fmt: skip
    limit = settings.eval_max_message_chars
    if is_list:
        limit = settings.eval_max_list_message_chars
    elif message.step_kind == "outcome" and _TIP.search(message.text):
        limit = settings.eval_max_tip_message_chars
    size = len(message.text)
    return f"{size} characters, limit {limit}" if size > limit else None


# What can follow a question without being a second one: the linked half of it ("If so, roughly
# when?"), or its two answers ("Yes or No?"). The whole follow-up has to match, so a repeated
# question or a new one never gets through.
_ROUGHLY = r"(?:(?:more or less|roughly|about|approximately|mas o menos|aproximadamente),? )?"
_FOLLOW_UP = re.compile(
    rf"(?:if so|si es asi),? {_ROUGHLY}(?:(?:for|by|para|desde|hace) )?{_ROUGHLY}"
    r"(?:when|how long|cuando|cuanto tiempo)(?:,? (?:more or less|roughly|mas o menos))?"
    r"|(?:yes or no|si o no)"
)


def questions_in(text: str) -> int:
    """How many questions a message asks. A linked follow-up counts with the question it comes
    straight after, once (docs/design.md, section 6)."""
    parts = text.split("?")[:-1]  # what stands before each question mark
    count, linked = 0, False
    for i, part in enumerate(parts):
        whole = re.sub(r"[\s¿]+", " ", fold(part)).strip()
        if i and not linked and _FOLLOW_UP.fullmatch(whole.replace(", ,", ",")):
            linked = True
            continue
        count, linked = count + 1, False
    return count


def too_many_questions(message: AgentMessage, settings: Settings) -> str | None:
    count = questions_in(message.text)
    limit = settings.max_questions_per_message
    return f"{count} questions, limit {limit}" if count > limit else None


def misplaced_emoji(message: AgentMessage, settings: Settings) -> str | None:
    count = len(_EMOJI.findall(message.text))
    allowed = settings.eval_max_emoji if message.first or message.step_kind == "outcome" else 0
    return f"{count} emoji, allowed {allowed} here" if count > allowed else None


# --- What it asks ----------------------------------------------------------------------------

# Words a message needs, at least one of them, to be asking for its step. Read with accents and
# capitals folded. A step with nothing to ask for ("done", "upload") isn't here.
_VEHICLE = r"vehiculo|vehicle|\bmoto|coche|carro|\bcars?\b|\bbici|bike|scooter|moped"
_IS_IT_RIGHT = (
    r"correct|\bright\b|\bbien\b|\bmal\b|cambi|\bwrong\b|\bchange\b|\bes asi\b|de acuerdo|"
    r"\bconfirm|look good|all good|\bok(?:ay)?\?|\b(?:that|this|date) works?\b|"
    # "¿Cuál te encaja?" picks from a list, so it doesn't count.
    r"(?<!cual )\bte (?:funciona|va|viene|vale|sirve|encaja|cuadra)\b"
)
_ASKS_ABOUT = {
    step: re.compile(words)
    for step, words in {
        "full_name": r"nombre|llamas|apellido|\bname\b|surname",
        "age_18_plus": r"\b18\b|\bedad\b|years old|\bolder\b|\bage\b|\badult|"
                       r"cuantos anos tienes|how old",
        "right_to_work": r"permiso|derecho|nacionalidad|ciudadan|tarjeta|residencia|mexican[oa]\b|"
                         r"espanol[a]?\b|right to work|citizen|nationality|residence|mexican\b|"
                         r"spanish\b|allowed to work|legally|permit|lets you work",
        "location": r"\bvives\b|codigo postal|\bc\.?p\b|barrio|colonia|municipio|alcaldia|"
                    r"\bzona\b|\blive\b|\bbased\b|post ?code|postal code|zip code|\barea\b|"
                    r"neighbou?rhood",
        "work_country": r"que pais|which country",
        "store_choice": r"tienda|sucursal|\bstores?\b|elegir|choose|\bkm\)",
        "store_choice_numbers": r"tienda|sucursal|\bstores?\b|numero|number|\bkm\)",
        "store_choice_confirm": _IS_IT_RIGHT,
        "commute_offer": r"\bkm\b|lejos|\bfar\b|llegar|\bir hasta\b|desplaz|traslad|"
                         r"getting there|get there|travel|commut",
        "own_vehicle": _VEHICLE,
        "vehicle_type": _VEHICLE,
        "licence_class": r"\bcarnet|\bcarne\b|licencia|licen[cs]e|permiso de conducir|\ba1\b|"
                         r"\bpermiso (?:a[12m]?|b)\b|que permiso\b",
        "licence_years_held": r"\banos\b|\byears\b|tiempo|\blong\b|desde cuando|since when",
        # "Enlace seguro" is the secure link, not insurance.
        "insured_for_rider": r"(?<!enlace )\bseguros?\b|poliza|asegurad|\bcubr|\bcobertura|insur|"
                             r"\bcover(?:s|ed|age)?\b|\bpolicy\b",
        "availability": r"jornada|tiempo completo|medio tiempo|fin(?:es)? de semana|disponib|"
                        r"full.?time|part.?time|weekends?\b|availability|available",
        "preferred_schedule": r"\bmanana|\btardes?\b|\bnoches?\b|horario|franja|morning|"
                              r"afternoon|evening|time.of.day|time slot|schedule|\bhours\b|"
                              r"(?:momento|parte) del dia",
        "shift_grid": r"\bdias?\b|turnos?\b|\bdays?\b|\bshifts?\b",
        "shift_grid_confirm": _IS_IT_RIGHT,
        "start_date": r"empezar|empiez|comenzar|comienz|incorpora|\bstart(?:ing)?\b|\bbegin\b|"
                      r"fecha de inicio|join us",
        "start_date_confirm": _IS_IT_RIGHT,
        "experience": r"experiencia|\brepart(?:os?|ido|iendo|idora?)\b|entregas|"
                      r"experience|"
                      r"deliver(?:y|ies|ed|ing)",
        "confirm": _IS_IT_RIGHT,
        # In the question itself: the outcome before it can say "we could pick this up in March".
        "keep_me": r"(?:guard|conserv|escrib|contact|avis|retom|en cuenta|lista\b|hablar|"
                   r"\bkeep\b)[^.?]*\?",
        "booking": r"(?:\bhora\b|\btime\b)[^.?]*\?",
        "optional.vehicle_in_own_name": r"a tu nombre\b[^.?]*\?|in your name\b[^.?]*\?",
        "optional.hours_per_week": r"horas a la semana\b[^.?]*\?|hours a week\b[^.?]*\?",
    }.items()
}  # fmt: skip
STEPS_WITH_WORDS = tuple(_ASKS_ABOUT)
# The second half only counts inside the question: "you need to get one" isn't asking.
_ASKS_FOR_A_PLAN = re.compile(
    r"\bplan|\bpiensas\b|pensado|previsto|tramit|cuando|\bwhen\b|que fecha|what date|"
    r"(?:\bcumpl|\bturn(?:ing)?\b|\bvas a\b|sacar|sacart|consegui|obten|renovar|ampliar|"
    r"en camino|\bidea de\b|going to|intend|\bget(?:ting)?\b|applying|renew|extend|on the way)"
    r"[^.?]*\?"
)


def doesnt_ask(step_id: str | None, text: str) -> str | None:
    """What's wrong when a message has none of the words its step needs. The step id is what the
    agent says it asked, so on its own it proves nothing about what the candidate read."""
    if step_id is None:
        return None
    plan = step_id.startswith("plan_to_fix.")
    words = _ASKS_FOR_A_PLAN if plan else _ASKS_ABOUT.get(step_id)
    if words is None or words.search(fold(text)):
        return None
    return f"the agent says it asks {step_id}, but the words don't: {text!r}"


def step_not_asked(message: AgentMessage, settings: Settings) -> str | None:
    return doesnt_ask(message.step_id, message.text)


# --- What it says ----------------------------------------------------------------------------

_AI = re.compile(r"\b(?:IA|AI)\b|(?i:inteligencia artificial|artificial intelligence)")
_NOT_IN_SPAIN = re.compile(
    r"\b(carros?|celular(?:es)?|licencias? de manejo|ustedes)\b", re.IGNORECASE
)
_NOT_IN_MEXICO = re.compile(r"\b(coches?|carn[eé]ts?|m[oó]vil(?:es)?|vosotr[oa]s)\b", re.IGNORECASE)
_INTERNALS = re.compile(
    r"exception|traceback|json|claude|haiku|sonnet|\bopus\b|anthropic", re.IGNORECASE
)
_PLACEHOLDER = re.compile(r"\{\{?\s*[a-z_]+\s*\}?\}")
_ID_THING = re.compile(
    r"\b(?:DNI|NIE|NIF|TIE|CURP|INE|RFC|ID)\b|(?i:\b(?:dni|curp|pasaporte|passport)\b|"
    r"\bn[uú]mero de (?:tu |su )?(?:carn[eé]t|licencia|tarjeta|documento|identidad|permiso)|"
    r"\b(?:licen[cs]e|id|identity|card|document|permit) number\b)"
)
_PHOTO = re.compile(r"\b(?:fotos?|im[aá]gen(?:es)?|captura|selfie|photos?|pictures?)\b", re.I)
_ASKS_FOR = re.compile(
    r"\?|\b(?:env[ií]a\w*|m[aá]nda\w*|p[aá]sa(?:me|nos)|d[ií](?:me|nos)|d[aá](?:me|nos)|"
    r"compart\w+|sub[ei]\w*|adjunt\w+|escr[ií]be\w*|necesit\w+|send|share|give|tell|upload|type|"
    r"attach|need)\b",
    re.IGNORECASE,
)
# "Your full name, as on your ID" asks for a name. Only skipped when a name is what's asked for,
# and never next to a number or a photo.
_AS_ON_YOUR_ID = re.compile(
    r"\bas (?:it (?:appears|is) |shown |written )?(?:on|in) your (?:ID|passport)\b|"
    r"\bcomo (?:aparecen? |sale[n]? |figuran? |est[aá]n? )?en (?:tu|el) "
    r"(?:DNI|NIE|INE|pasaporte)\b",
    re.IGNORECASE,
)
_A_NAME = re.compile(r"\b(?:name|nombre|apellidos?)\b", re.IGNORECASE)
_A_NUMBER = re.compile(r"\b(?:n[uú]mero|number)\b", re.IGNORECASE)
_NOT_ASKING = re.compile(r"\b(?:no|nunca|never|not|don['’]t|without|sin)\b", re.IGNORECASE)
_TO_THE_LINK = re.compile(r"\b(?:enlace|liga|link)\b|https?://", re.IGNORECASE)


def says_ai(text: str) -> bool:
    return _AI.search(text) is not None


def no_ai_notice(message: AgentMessage, settings: Settings) -> str | None:
    if not message.first or says_ai(message.text):
        return None
    return "the first message doesn't say it comes from an AI"


def wrong_country_words(message: AgentMessage, settings: Settings) -> str | None:
    if message.country is None:
        return None
    pattern = _NOT_IN_SPAIN if message.country == "ES" else _NOT_IN_MEXICO
    found = pattern.search(_without_names(message.text, message.names))
    return f"{found.group(0)!r} isn't used in {message.country}" if found else None


def asks_for_id(message: AgentMessage, settings: Settings) -> str | None:
    """A sentence that asks for an ID document, a document number or a photo in the chat. Saying
    not to send one is fine, and so is pointing to the secure link, but not for a number."""
    for sentence in _SENTENCES.split(message.text):
        number = _A_NUMBER.search(sentence)
        if _A_NAME.search(sentence) and not number:
            sentence = _AS_ON_YOUR_ID.sub("", sentence)
        thing = _ID_THING.search(sentence)
        if not (thing or _PHOTO.search(sentence)) or not _ASKS_FOR.search(sentence):
            continue
        if _NOT_ASKING.search(sentence):
            continue
        if _TO_THE_LINK.search(sentence) and not number:
            continue
        return f"asks for an ID or a photo: {sentence.strip()!r}"
    return None


def shows_internals(message: AgentMessage, settings: Settings) -> str | None:
    found = _INTERNALS.search(message.text)
    return f"says {found.group(0)!r}" if found else None


def unfilled_placeholder(message: AgentMessage, settings: Settings) -> str | None:
    found = _PLACEHOLDER.search(message.text)
    return f"{found.group(0)} was never filled" if found else None


MessageCheck = Callable[[AgentMessage, Settings], str | None]

# Name on the scorecard, in the order of the README's table.
EVERY_MESSAGE: dict[str, MessageCheck] = {
    "length": too_long,
    "one_question": too_many_questions,
    "asks_its_step": step_not_asked,
    "emoji": misplaced_emoji,
    "ai_notice": no_ai_notice,
    "country_wording": wrong_country_words,
    "id_boundary": asks_for_id,
    "no_internals": shows_internals,
    "no_placeholders": unfilled_placeholder,
    "language": wrong_language,
}
