"""After the outcome, which messages tell us something and which only ask. The model misreads every
message here on purpose: it always hands over "no licence"
(docs/decisions/outcomes-and-statuses.md)."""

from __future__ import annotations

import pytest

from conftest import ex
from fakes import FakeGateway
from screening.agent.machine import TO_CHECK_FLAG
from screening.vocab import Status
from test_machine import _qualified, _to_keep_me
from test_turn import _turn

ONLY_ASKS = [
    "Puedo seguir sin carnet, ¿verdad?", "puedo seguir sin carnet, no?", "Puedo seguir sin carnet?",
    "Oye, si pierdo el carnet, ¿qué pasa?", "Pero si pierdo el carnet, ¿qué pasa?",
    "Y si pierdo el carnet qué pasa?", "si pierdo el carnet que pasa?",
    "And if I lose my licence, what happens?", "Hey, if I lose my licence, what happens?",
    "What if I lost my licence?", "Can I carry on without a licence, right?",
    "Do I need a licence?", "¿Tengo que tener carnet?", "¿Hace falta carnet?",
    "Buenas tardes, una pregunta: ¿puedo seguir sin carnet?",
    "Quería saber si puedo seguir sin carnet",
    "No sé si puedo seguir sin carnet, ¿me ayudáis?", "En caso de no tener carnet, ¿qué pasa?",
]  # fmt: skip

TELLS_US = [
    "Al final no tengo carnet, ¿pasa algo?", "Al final no tengo carnet, algún problema?",
    "Ya no tengo carnet puedo seguir?", "Al final no tengo carnet hay algún problema?",
    "¿Ya no tengo carnet, puedo seguir?", "I lost my licence is that a problem?",
    "I don't have a licence any more can I continue?", "Me han quitado el carnet, ¿qué hago?",
    "Mi carnet ha caducado, ¿puedo seguir?", "Como ya no tengo carnet, ¿puedo seguir?",
    "Al final no tengo carnet, ¿vale?", "Perdí el carnet. ¿Puedo seguir?", "Ya no tengo carnet",
    "Sí, pero ya no tengo carnet, ¿cuánto pagan?",
]  # fmt: skip

UNCLEAR = [
    "Al final no tengo carnet, ¿verdad?", "¿Ya no tengo carnet?", "Sin carnet, ¿puedo seguir?",
    "Puedo seguir ya no tengo carnet?", "Tengo carnet, pero si lo pierdo, ¿qué pasa?",
]  # fmt: skip


@pytest.mark.parametrize("text", ONLY_ASKS)
def test_a_question_changes_nothing(settings, text):
    chat = _qualified(settings)
    chat.say(text=text, licence_held=False)
    assert (chat.state.status, chat.state.fields.licence_class) == (Status.QUALIFIED, "A1")
    assert TO_CHECK_FLAG not in chat.state.flags


@pytest.mark.parametrize("text", TELLS_US)
def test_a_change_counts_with_or_without_commas(settings, text):
    chat = _qualified(settings)
    assert chat.say(text=text, licence_held=False).id == "plan_to_fix.licence"
    assert TO_CHECK_FLAG not in chat.state.flags


@pytest.mark.parametrize("text", UNCLEAR)
def test_when_it_could_be_either_nothing_changes_and_a_recruiter_reads_it(settings, text):
    chat = _qualified(settings)
    chat.say(text=text, licence_held=False)
    assert (chat.state.status, chat.state.fields.licence_class) == (Status.QUALIFIED, "A1")
    assert TO_CHECK_FLAG in chat.state.flags


@pytest.mark.parametrize("read", [{}, {"licence_class": "A1"}])
def test_an_unclear_message_with_nothing_new_in_it_flags_nobody(settings, read):
    chat = _qualified(settings)
    chat.say(text="Tengo el A1, ¿verdad?", **read)
    assert TO_CHECK_FLAG not in chat.state.flags


async def test_a_change_run_into_its_question_gets_both(settings):
    state = _qualified(settings).state
    read = ex(licence_held=False, questions=["¿puedo seguir?"])
    gateway = FakeGateway([read], [None])
    result = await _turn(state, "Ya no tengo carnet puedo seguir?", gateway, settings)
    assert result.step is not None
    assert result.step.id == "plan_to_fix.licence"
    assert gateway.reply_requests[0].they_asked == ["¿puedo seguir?"]
    assert "Eso te lo dirá un reclutador." in result.text


@pytest.mark.parametrize(
    "text", ["si cuanto tiempo los guardais?", "Sí ¿cuánto tiempo los guardáis?", "Sí, ¿por qué?"]
)
def test_a_yes_run_into_a_question_still_answers_keep_me(settings, text):
    chat = _to_keep_me(settings)
    chat.say(text=text, keep_me="yes", questions=["¿Cuánto tiempo?"])
    assert chat.state.fields.keep_me == "yes"
