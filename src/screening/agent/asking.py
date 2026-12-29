"""Whether a message sent after the outcome tells us something, only asks, or could be either
(docs/decisions/outcomes-and-statuses.md).

The model already leaves a question's fields empty. This is for when it doesn't: reopening a
qualified chat over "¿puedo seguir sin carnet?" is worse than reading a little more carefully.

Each sentence is cut into parts: at commas, at "¿", and where a question starts with neither, since
many people type "ya no tengo carnet puedo seguir?". Then each part is one of:

    talk     "hola", "una pregunta"
    what-if  "si pierdo el carnet", "qué pasa si..."
    asks     "puedo seguir sin carnet", "pasa algo"
    tells    "al final no tengo carnet", "I lost my licence"
    other    none of those
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from screening.text import fold

Reading = Literal["tells", "asks", "unclear"]
_Part = Literal["what_if", "asks", "tells", "other"]

_YES = re.compile(r"\bsí\b", re.IGNORECASE)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?\n]*")

_TALK = frozenset(
    ["hola", "buenas", "buenos", "tardes", "dias", "noches", "oye", "oiga", "perdona", "perdon",
     "disculpa", "mira", "una", "otra", "pregunta", "duda", "vale", "ok", "okay", "va", "bueno",
     "pues", "gracias", "muchas", "y", "pero", "entonces", "hi", "hey", "hello", "sorry", "so",
     "and", "but", "well", "thanks", "question", "one", "quick", "just", "a"]
)  # fmt: skip

# Ends a sentence and asks about all of it: "puedo seguir sin carnet, ¿verdad?".
_TAG = re.compile(r"(?:o )?no|verdad|no es (?:asi|verdad)|cierto|correcto|right|correct|or not")
# These only ask for a nod, so what comes before still counts: "no tengo carnet, ¿vale?".
_NOD = re.compile(r"vale|ok|okay|eh")

_ASKING_WORD = (
    r"(?:cuant[oa]s?|cual(?:es)?|quien|por que|para que|donde|adonde|what|how|where|who|which|why)"
)
_WHAT_IF = re.compile(
    r"y si (?=\w)|(?:y )?que pasa(?:ria)? si\b|what if\b|what (?:happens|would happen) if\b|"
    r"imagina que\b|imagine\b|suponiendo\b|en caso de\b|in case\b"
)
# Only in a question. "si cuanto tiempo..." is a "sí" with no accent.
_IF = re.compile(rf"(?:si|if) (?!{_ASKING_WORD}\b)(?=\w)")

# Starts a question, wherever it is in the sentence.
_OPENS = (
    r"(?:se )?(?:puedo|puede|pueden|podeis|podria|podriais|podre)|hay|habria|pasa algo|"
    r"que (?:pasa|pasaria|hago|tengo que|necesito|hay)|(?:es|seria|supone) (?:un|algun) problema|"
    r"algun problema|importa|sirve|hace falta|necesito|tengo que|deberia|debo|any problem|"
    r"(?:can|could|may|should|do|does|am|is|are|will|would) (?:i|you|it|that|this|there)|"
    rf"{_ASKING_WORD}"
)
# With another question after them, these can be an offer: "puedo empezar ya, ¿cuánto pagan?".
_MAYBE_OFFERS = re.compile(r"(?:puedo|podria|podre|tengo que|necesito)\b")
_ASKS = re.compile(
    # At the start of a part these ask too. "Cuando" and "como" don't: "como ya no tengo carnet".
    rf"(?:{_OPENS}|que (?!no\b|ya\b|al\b)|cuando (?!no\b|ya\b)|when )(?:\b|(?<= ))"
)
# After these it isn't a new question: "no puedo", "dime si puedo".
_RUN_ON = re.compile(rf"(?<!\bno )(?<!\bnot )(?<!\bsi )(?<!\bif )(?<!\bque )\b(?:{_OPENS})\b")
_AFTER_YES = re.compile(rf"(?<=^si )(?:{_ASKING_WORD})\b")
_INDIRECT = re.compile(
    r"\b(?:saber|no se|dime|decirme|pregunt\w+|know|wonder\w*|tell me|ask)\b.*\b(?:si|if|whether)\b"
)

# About themselves, in the first person, or a yes or a no.
_TELLS = re.compile(
    r"(?:si|yes|no|ya no)\b|.*\b(?:yo|me|mi|mis|tengo|he|soy|estoy|vivo|puedo|perdi|vendi|saque|"
    r"compre|consegui|renove|cambie|cumplo|cumpli|trabajo|empiezo|prefiero|quiero|sigo|voy|tuve|"
    r"i|my|we)\b"
)
# A change inside a part that started as a question: "puedo seguir ya no tengo carnet".
_CHANGE_INSIDE = re.compile(
    r"\b(?:(?:ya )?no tengo|he perdido|perdi|me han|i lost|i have no|i don.?t have)\b"
)


def read(text: str) -> Reading:
    """What the whole message does. One clear statement is enough for "tells"."""
    # The accent is all that tells "sí tengo" from "si tengo", so it's read before accents go.
    text = _YES.sub("yes", unicodedata.normalize("NFC", text))
    readings = [r for s in _SENTENCE.findall(text) if (r := _read_sentence(s)) is not None]
    for reading in ("tells", "unclear", "asks"):
        if reading in readings:
            return reading
    return "tells"


def _read_sentence(sentence: str) -> Reading | None:
    """None when there's nothing in it but small talk."""
    parts = [p for p in re.split(r"[¿,;:]", sentence) if fold(p).strip(" ?.!¡")]
    folded = [re.sub(r"\s*[?.!¡]+\s*$", "", fold(p)).lstrip("¡ ") for p in parts]
    question = "?" in sentence
    if question and len(folded) > 1 and _NOD.fullmatch(folded[-1]):
        folded, question = folded[:-1], False
    tag = question and len(folded) > 1 and _TAG.fullmatch(folded[-1]) is not None
    if tag:
        folded = folded[:-1]
    if question:
        folded = [piece for part in folded for piece in _cut(part)]
    said = [p for part in folded if (p := _without_talk(part))]
    if not said:
        return None
    if question:
        return _read_question(said, tag)
    # "Puedo empezar ya" with no question mark is an offer, so only these ask.
    indirect = all(_INDIRECT.search(p) for p in said)
    return "asks" if indirect or _WHAT_IF.match(said[0]) else "tells"


def _read_question(parts: list[str], tag: bool) -> Reading:
    kinds = [_kind(p) for p in parts]
    if kinds[0] == "what_if":
        return "asks"
    if tag:
        return "asks" if kinds[-1] == "asks" and "tells" not in kinds else "unclear"
    # The last part is the question, whatever its words. What comes before it is what they tell us.
    *before, last = kinds
    if "tells" in before:
        return "unclear" if "what_if" in kinds else "tells"
    offers = any(_MAYBE_OFFERS.match(p) for p in parts[:-1])
    if "other" in before or offers or any(_changes_inside(p) for p in parts):
        return "unclear"
    return "unclear" if last == "tells" and not before else "asks"


def _changes_inside(part: str) -> bool:
    change = _CHANGE_INSIDE.search(part)
    return change is not None and not re.search(r"\b(?:si|if)\b", part[: change.start()])


def _cut(part: str) -> list[str]:
    """In two where a question starts with no comma or "¿" before it."""
    for match in (_AFTER_YES.search(part), *_RUN_ON.finditer(part)):
        if match is None or not (start := part[: match.start()].strip()):
            continue
        told = _without_talk(start)
        if not told:
            continue
        if _kind(told) in ("asks", "what_if"):
            return [part]
        return [start, part[match.start() :]]
    return [part]


def _without_talk(part: str) -> str:
    """The part from its first word that says something, keeping the "y" of "y si"."""
    words = part.split()
    while words and words[0] in _TALK and not _WHAT_IF.match(" ".join(words)):
        words = words[1:]
    return " ".join(words)


def _kind(part: str) -> _Part:
    """What a part of a sentence with a question in it does."""
    if _WHAT_IF.match(part) or _IF.match(part):
        return "what_if"
    if _ASKS.match(part) or _INDIRECT.search(part):
        return "asks"
    return "tells" if _TELLS.match(part) else "other"
