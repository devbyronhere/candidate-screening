"""Whether a message only names a nationality that isn't citizenship where the job is
(docs/decisions/right-to-work-and-age.md).

"Soy mexicano" in a chat about Spain gets read as "citizen" by the model, and a citizen is never
asked for a photo of their permit. The nationalities are a setting. This decides whether the message
also claims one that counts here: "soy mexicano y español" does, "soy mexicano y hablo español"
doesn't. When it can't tell, it says no claim, and we ask again: one more question costs less than a
permit nobody saw.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from screening.settings import Settings
from screening.text import fold
from screening.vocab import Country

_CLAUSE = re.compile(r"[.,;:!?\n]+")

# What goes in front of a nationality of their own: "soy", "con pasaporte", "I'm a".
_OWN = (
    r"(?:soy|im|i am|am|tambien|also|nacionalidad(?: es)?|ciudadan[oa]|ciudadania|pasaporte"
    r"|nationality(?: is)?|citizenship)(?: (?:un|una|a|an|also|both|tambien|ciudadan[oa]))*"
)
_NOUN_AFTER = r"(?:citizen|citizenship|nationality|national|passport)"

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


def _any(words: Iterable[str]) -> str:
    return (
        "(?:" + "|".join(re.escape(_plain(w)) for w in sorted(words, key=len, reverse=True)) + ")"
    )


def _plain(text: str) -> str:
    """Folded, with no apostrophes, and "mexicano-español" as "mexicano y español"."""
    text = re.sub(r"['\u2019]", "", fold(text))
    return re.sub(r"(?<=\w)[-/](?=\w)", " y ", text)


def only_the_other_nationality(text: str, country: Country, settings: Settings) -> bool:
    """Whether they name a nationality that needs a permit to work in ``country``, and none that
    doesn't. False when they name none at all."""
    words = settings.nationality_words
    here = _any([*words["ES"], *words["EU"]] if country == "ES" else words["MX"])
    away = _any(words["MX"] if country == "ES" else [*words["ES"], *words["EU"]])
    said = _plain(text)
    if re.search(rf"\b{away}\b", said) is None:
        return False
    both = _any(settings.dual_nationality_words)
    and_here = rf"{away} (?:y|e|and|pero|but) (?:{_OWN} )?{here}"
    claim = re.compile(
        rf"\b(?:{_OWN} {here}|{here} {_NOUN_AFTER}|{and_here})\b"
        # "Doble nacionalidad" on its own. With the other one straight after it, the pair may well
        # be "mexicana y argentina", so the second one has to be named.
        rf"|\b{both}\b(?!,? {away}\b)"
    )
    # Matched with the commas in, so "doble nacionalidad, mexicana" is seen as one thing.
    return not any(_stands(said, m) for m in claim.finditer(said))


def _stands(said: str, claim: re.Match[str]) -> bool:
    before = _CLAUSE.split(said[: claim.start()])[-1]
    after = _CLAUSE.split(said[claim.end() :])[0]
    return not (
        _NOT.search(before) or _SOMEONE_ELSE.search(before) or _NOT_YET.search(before + after)
    )
