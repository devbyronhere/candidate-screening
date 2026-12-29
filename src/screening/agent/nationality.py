"""Which nationality a message claims: one that's citizenship where the job is, or only one from the
other country (docs/decisions/right-to-work-and-age.md).

"Soy mexicano" in a chat about Spain gets read as "citizen" by the model, and a citizen is never
asked for a photo of their permit. The nationalities are a setting. "Soy mexicano y español" claims
one that counts, "soy mexicano y hablo español" doesn't. When it can't tell, it says it doesn't: one
more question costs less than a permit nobody saw.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from screening.settings import Settings
from screening.text import fold
from screening.vocab import Country

_CLAUSE = re.compile(r"[.,;:!?¿¡\n]+")
_AND = r"(?:y|e|and|pero|but)"

# What goes in front of a nationality of their own: "soy", "con pasaporte", "I'm a".
_OWN = (
    r"(?:soy|im|i am|am|tambien|also|nacionalidad(?: es)?|ciudadan[oa]|ciudadania|pasaporte"
    r"|nacionalizad[oa]|naturali[sz]ed|nationality(?: is)?|citizenship)"
    r"(?: (?:un|una|a|an|also|both|tambien|ciudadan[oa]))*"
)
_NOUN_AFTER = r"(?:citizen|citizenship|nationality|national|passport)"
# "Tarjeta española" never matches. In English the noun comes last, so this rules it out.
_NOT_A_PERMIT = r"(?! (?:permit|card|visa|residen|work))"
# Words that can open an answer without changing whose nationality it is: "sí, tengo la española".
_OPENS = (
    r"(?:(?:si|yes|yeah|yep|claro|pues|bueno|hola|hi|yo|i|tengo|have|soy|im|am|con|with|la|las|una"
    r"|the|a|an|y|and|tambien|also|both|nacionalidad) )*"
)

# Before the claim, in the same part of the sentence, these take it back.
_NOT = re.compile(r"\b(?:no|not|nor|ni|sin|without|never|nunca)(?: \w+){0,3} ?$")
_SOMEONE_ELSE = re.compile(
    r"\b(?:mis?|my) (?!nacionalidad|ciudadania|pasaporte|nationality|citizenship|passport)"
)
# Anywhere in that part: they've applied for it and don't have it yet.
_NOT_YET = re.compile(
    r"\b(?:tramit\w*|solicit\w*|pidiendo|pedi|pedido|esperando|espera|proceso|pronto"
    r"|quiero (?:la|sacar\w*|pedir|tener)"
    r"|appl(?:y|ied|ying)|waiting|pending|process|soon|getting)\b"
)

# "Español" is a language too. After one of these it is one, up to three words later.
_LANGUAGE_AHEAD = (
    r"(?:habl\w+|speak\w*|spoke|idiomas?|lenguas?|languages?|fluent(?:ly)?|bilingue|bilingual"
    r"|nativ[oe]|entiend\w+|entender|understand|aprend\w+|learn\w*|se|know|domino|nivel|escribo|leo"
    r"|clases?|classes|profesora?|maestr[oa]|teach\w*|prefier\w+|prefer)"
    r"(?: (?!soy\b|im\b|i\b|am\b|tengo\b|have\b|nacionalidad\b|ciudadan|y\b|e\b|and\b|pero\b|but\b)"
    r"\w+){0,3}?"
)
_LANGUAGE_AFTER = r"(?:speak\w*|language|nativ[oe]|fluid[oa]|fluent\w*|lessons|classes)"
_OTHER_LANGUAGE = r"(?:ingles|english|catalan|gallego|euskera|valenciano|arabe|arabic)"


def claimed_nationality(
    text: str,
    country: Country,
    settings: Settings,
    *,
    names: Iterable[str | None] = (),
    answering: bool = False,
) -> Literal["here", "other"] | None:
    """ "here" when they claim a citizenship that lets them work in ``country``, "other" when the
    only nationality named is one that needs a permit there, None when they claim neither.

    ``names`` are their own, so "Alemán" as a surname isn't one. ``answering`` is right after we
    asked which they have, when "la española" on its own is a claim."""
    words = settings.nationality_words
    spain, mexico = [*words["ES"], *words["EU"]], words["MX"]
    ours, theirs = (spain, mexico) if country == "ES" else (mexico, spain)
    here, away = _any(ours), _any(theirs)
    said = _plain(text)
    for name in filter(None, names):
        said = re.sub(rf"\b{re.escape(_plain(name))}\b", " ", said)
    said = " ".join(_without_languages(said, _any(spain)).split())

    # "Doble nacionalidad" on its own. With the other one straight after it, the pair may well be
    # "mexicana y argentina", so the second one has to be named.
    both = re.compile(rf"\b{_any(settings.dual_nationality_words)}\b(?!,? {away}\b)")
    pair = rf"(?:{away} {_AND} {_OPENS}{here}|{here} {_AND} {_OPENS}{away})"
    claims = [
        rf"\b{_OWN} {here}\b",
        rf"\b{here} {_NOUN_AFTER}\b",
        # Whose they are has to be clear: "soy hija de mexicano y española" isn't about them.
        rf"(?:^{_OPENS}|\b{_OWN} ){pair}\b",
    ]
    if answering:
        # Not "la de España", which can be the card.
        alone = _any(w for w in ours if not _plain(w).startswith(("de ", "from ")))
        claims.append(rf"^{_OPENS}{alone}(?=$| (?:{_AND}|too|also|tambien)\b)")
    claim = re.compile("|".join(f"(?:{c}){_NOT_A_PERMIT}" for c in claims))

    start = 0
    for end in [*(m.start() for m in _CLAUSE.finditer(said)), len(said)]:
        part = said[start:end].strip(" .,;:!?¿¡\n")
        if any(_stands(part, m) for m in claim.finditer(part)):
            return "here"
        start = end
    if any(_stands(said, m) for m in both.finditer(said)):
        return "here"
    return "other" if re.search(rf"\b{away}\b", said) else None


def _any(words: Iterable[str]) -> str:
    longest_first = sorted(map(_plain, words), key=len, reverse=True)
    return f"(?:{'|'.join(map(re.escape, longest_first))})"


def _plain(text: str) -> str:
    """Folded, with no apostrophes, and "mexicano-español" as "mexicano y español"."""
    text = re.sub(r"['\u2019]", "", fold(text))
    return re.sub(r"(?<=\w)[-/](?=\w)", " y ", text)


def _without_languages(said: str, nationality: str) -> str:
    """ "Hablo inglés y español" names no nationality."""
    language = f"(?:{nationality}|{_OTHER_LANGUAGE})"
    joined = r"(?:,? (?:y|e|o|and|or|tambien|also) |, )(?:el |en )?"
    several = rf"(?:el |en |de |of )?{language}\b(?:{joined}{language}\b)*"
    return re.sub(
        rf"\b{_LANGUAGE_AHEAD} {several}"
        rf"|\b(?:en|in) {language}\b"
        rf"|\b(?:mi|my) {language}\b(?! {_NOUN_AFTER})"
        rf"|\b{language} {_LANGUAGE_AFTER}\b"
        rf"|\b{language} (?:y|e|and) {_OTHER_LANGUAGE}\b"
        rf"|\b{_OTHER_LANGUAGE} (?:y|e|and) {language}\b",
        " ",
        said,
    )


def _stands(said: str, claim: re.Match[str]) -> bool:
    before = _CLAUSE.split(said[: claim.start()])[-1]
    after = _CLAUSE.split(said[claim.end() :])[0]
    return not (
        _NOT.search(before) or _SOMEONE_ELSE.search(before) or _NOT_YET.search(before + after)
    )
