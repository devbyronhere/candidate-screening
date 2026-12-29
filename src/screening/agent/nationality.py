"""Which nationality a message claims: one that's citizenship where the job is, or only one from the
other country (docs/decisions/right-to-work-and-age.md).

"Soy mexicano" in a chat about Spain gets read as "citizen" by the model, and a citizen is never
asked for a photo of their permit. The nationalities are a setting.

A citizenship only counts when every word in front of it is one we know: "soy mexicano y tengo la
nacionalidad española". With anything else there, like "casado con una ciudadana española" or "me
falta la nacionalidad española", it may be somebody else's, or one they don't have. We don't try to
list those. It doesn't count, since one more question costs less than a permit nobody saw.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from screening.settings import Settings
from screening.text import fold
from screening.vocab import Country

_AND = r"(?:y|e|and|pero|but)"
_I_AM = r"(?:soy|im|am)"
_I_HAVE = r"(?:tengo|have)"
# A new part starts at punctuation, and at "y soy", "and I have".
_NEW_PART = re.compile(
    rf"[.,;:!?¿¡\n]+| {_AND} (?=(?:(?:yo|i|tambien|also) )*(?:{_I_AM}|{_I_HAVE})\b)"
)

_PAPER = r"(?:nacionalidad(?:es)?|ciudadania|pasaportes?|passports?|nationality|citizenship)"
_PERSON = r"(?:ciudadan[oa]|citizen|national)"
_ARTICLE = r"(?:el|la|las|los|un|una|the|a|an)"
# The only words that can come before a citizenship of their own, besides nationalities.
_KNOWN = (
    rf"{_I_AM}|{_I_HAVE}|{_ARTICLE}|{_AND}|{_PAPER}|{_PERSON}|yo|i|es|is|my|mi(?= {_PAPER})"
    r"|si|yes|yeah|yep|claro|que|pues|bueno|hola|hi|gracias|thanks|tambien|also|both|dos|doble|dual"
    r"|nacionalizad[oa]|naturali[sz]ed"
    # "Con pasaporte español", never "con una española".
    rf"|(?:con|with)(?= (?:{_ARTICLE} |doble |dual )?(?:{_PAPER}|$))"
)
# "Tarjeta española" never matches. In English the noun comes last, so this rules it out.
_A_PERMIT = re.compile(r" (?:permit|card|visa|residen|work)")
# What can follow one: nothing, or a word that doesn't change whose it is.
_ENDS = re.compile(rf"$| (?:{_AND}|too|also|tambien)\b")
_ENDS_AFTER_A_VERB = re.compile(r" (?:desde|since|por|through)\b")

# They've applied for it, or say after naming it that they don't have it.
_NOT_YET = re.compile(
    r"\b(?:tramit\w*|solicit\w*|pidiendo|pedi\w*|esperando|espera|proceso|pronto|pend\w+|falta"
    r"|todavia no|aun no|no la tengo|not yet|dont have"
    r"|appl(?:y|ied|ying)|waiting|process|soon|getting)\b"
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
    dual = _any(settings.dual_nationality_words)
    said = _plain(text)
    for name in filter(None, names):
        said = re.sub(rf"\b{re.escape(_plain(name))}\b", " ", said)
    said = " ".join(_without_languages(said, _any(spain)).split())

    other = re.search(rf"\b{_any(theirs)}\b", said) is not None
    known = re.compile(rf"\b(?:{dual}|{_any([*ours, *theirs])}|{_KNOWN})(?!\w)")
    # "Doble nacionalidad" counts on its own. With the other one straight after it, the pair may
    # well be "mexicana y argentina", so the second one has to be named.
    said = re.sub(rf"\b({dual})\W+(?={_any(theirs)}\b)", r"\1 ", said)
    counts = re.compile(rf"\b(?:{dual}(?! {_any(theirs)}\b)|{_any(ours)})\b")

    all_known = True  # nothing so far that could make "ciudadana española" about somebody else
    parts = _parts(said)
    for part, following in zip(parts, [*parts, ""][1:], strict=True):
        for claim in counts.finditer(part):
            before, after = part[: claim.start()], part[claim.end() :]
            if known.sub("", before).strip() or _NOT_YET.search(f"{after} {following}"):
                continue
            verb = re.search(rf"\b(?:{_I_AM}|{_I_HAVE})\b", before)
            if (verb or (all_known and (other or answering))) and _is_theirs(
                before, claim.group(), after, verb=verb is not None
            ):
                return "here"
        all_known = all_known and not known.sub("", part).strip()
    return "other" if other else None


def _is_theirs(before: str, nationality: str, after: str, *, verb: bool) -> bool:
    """Whether the words right around it leave it as a citizenship, and as their own."""
    if _A_PERMIT.match(after):
        return False
    if nationality.startswith(("de ", "from ")) and re.search(rf"\b{_ARTICLE} $", before):
        return False  # "la de España" can be the card
    if re.search(rf"\b{_I_AM} (?:(?:tambien|also) )?$", before):
        return True  # "soy española", whatever comes next
    noun = re.match(rf" (?:{_PAPER}|{_PERSON})\b", after)
    if re.search(rf"\b(?:con|with) (?:{_ARTICLE} )?$", before) and not (
        noun and re.match(rf" {_PAPER}\b", after)
    ):
        return False  # "con una española"
    rest = after[noun.end() :] if noun else after
    return bool(_ENDS.match(rest) or (verb and _ENDS_AFTER_A_VERB.match(rest)))


def _parts(said: str) -> list[str]:
    return [part.strip() for part in _NEW_PART.split(said) if part.strip()]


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
        rf"|\b(?:mi|my) {language}\b(?! (?:{_PAPER}|{_PERSON})\b)"
        rf"|\b{language} {_LANGUAGE_AFTER}\b"
        rf"|\b{language} (?:y|e|and) {_OTHER_LANGUAGE}\b"
        rf"|\b{_OTHER_LANGUAGE} (?:y|e|and) {language}\b",
        " ",
        said,
    )
