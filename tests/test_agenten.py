import asyncio
import re

import pytest

from kern.agenten import Agent, Functie, rechtzetting, voer_uit, wat_kan_hij
from kern.ai import AIFout


class Kiezer:
    def __init__(self, keuze):
        self.keuze, self.gevraagd = keuze, None

    async def kies(self, vraag, keuzes):
        self.gevraagd = keuzes
        return self.keuze


def agent(direct=lambda b: None, doe=lambda v: "Gedaan"):
    return {"thee": Agent("Thee", "Tea", direct, re.compile("tea"), [Functie("make_tea", "Make tea", doe)])}


def vraag(tekst, agenten, ai):
    return asyncio.run(voer_uit(agenten, [{"role": "user", "content": tekst}], ai))


def test_zekere_vraag_gaat_zonder_model():
    ai = Kiezer("make_tea")
    assert vraag("tea", agent(direct=lambda b: "Direct"), ai) == ("Thee", "Direct")
    assert ai.gevraagd is None


def test_model_kiest_alleen_bij_twijfel():
    ai = Kiezer("make_tea")
    assert vraag("some tea perhaps", agent(), ai) == ("Thee", "Gedaan")
    ai.gevraagd = None
    assert vraag("hello", agent(), ai) is None and ai.gevraagd is None  # gewoon gesprek blijft snel


@pytest.mark.parametrize("keuze", [None, "bestaat_niet"])
def test_geen_keuze_is_een_gesprek(keuze):
    assert vraag("tea", agent(), Kiezer(keuze)) is None


def test_model_zonder_keuze_functie_en_lange_tekst():
    assert vraag("tea", agent(), object()) is None
    assert vraag("tea " * 200, agent(direct=lambda b: "Direct"), Kiezer("make_tea")) is None


def test_kapotte_agent_doet_niet_alsof():
    def kapot(_):
        raise RuntimeError("stuk")
    with pytest.raises(AIFout, match="Thee agent could not do this"):
        vraag("tea", agent(doe=kapot), Kiezer("make_tea"))


def test_model_weet_wat_er_kan():
    assert "- Tea" in wat_kan_hij(agent()) and wat_kan_hij({}) == ""


@pytest.mark.parametrize("tekst", [
    "I've added milk to your shopping list.", "I shall set a reminder for you at 18:00.",
    "Certainly. I will remind you at five.", "Your alarm has been set.", "I have just sent the email.",
    "I\u2019ll wake you at 7.",
])
def test_valse_bewering_wordt_rechtgezet(tekst):
    assert "not actually done" in rechtzetting(tekst)


@pytest.mark.parametrize("tekst", [
    "I cannot set a reminder that way.", "I have no access to your shopping list.", "Tokyo is the capital of Japan.",
    "You could add milk to your list yourself.", "I would suggest you order fabric early.", "I am Ultron.",
    "I have not added anything.", "I will explain how alarm clocks work.",
])
def test_eerlijk_antwoord_blijft_zoals_het_is(tekst):
    assert rechtzetting(tekst) == ""


def test_wat_kun_je():
    label, antwoord = vraag("What can you do for me?", agent(), Kiezer(None))
    assert label == "Ultron" and "Tea" in antwoord
    assert vraag("What can you do with old tea bags?", agent(), Kiezer(None)) is None
