import asyncio

import pytest

from kern.agenten import JA, NEE, Agent, Functie, rechtzetting, voer_uit, wat_kan_hij
from kern.ai import AIFout


class Kiezer:
    def __init__(self, keuze):
        self.keuze, self.gevraagd = keuze, None

    async def begrijp(self, vraag, keuzes, situatie="", met_over=()):
        self.gevraagd = keuzes
        return self.keuze and (self.keuze, "")


def agent(direct=lambda b: None, doe=lambda v: "Gedaan"):
    return {"thee": Agent("Thee", "Tea", direct, [Functie("make_tea", "Make tea", doe)])}


def vraag(tekst, agenten, ai):
    return asyncio.run(voer_uit(agenten, [{"role": "user", "content": tekst}], ai))


def test_zekere_vraag_gaat_zonder_model():
    ai = Kiezer("make_tea")
    assert vraag("tea", agent(direct=lambda b: "Direct"), ai) == ("Thee", "Direct")
    assert ai.gevraagd is None


def test_model_leest_elke_andere_zin():
    assert vraag("I am parched", agent(), Kiezer("make_tea")) == ("Thee", "Gedaan")


def test_functie_die_nu_niet_kan_wordt_niet_aangeboden():
    a = agent()
    a["thee"].functies += [Functie("pour", "Pour", lambda v: "Geschonken", kan_nu=lambda b: False)]
    ai = Kiezer("pour")
    assert vraag("hello", a, ai) is None and list(ai.gevraagd) == ["make_tea"]


def test_andere_functie_als_de_eerste_niet_past():
    a = agent(doe=lambda v: None)
    a["thee"].functies[0].anders = "coffee"
    a["thee"].functies += [Functie("coffee", "Coffee", lambda v: "Koffie", anders="make_tea")]
    assert vraag("hello", a, Kiezer("make_tea")) == ("Thee", "Koffie")


def test_verzonnen_onderwerp_telt_niet():
    gekregen = []

    class Verzinner:
        def __init__(self, over): self.over = over
        async def begrijp(self, vraag, keuzes, situatie="", met_over=()): return "make_tea", self.over
    a = agent(doe=lambda v: gekregen.append(v.over) or "ok")
    vraag("I never understood volcanoes", a, Verzinner("volcanoes"))
    vraag("I never understood volcanoes", a, Verzinner("the Eiffel Tower"))
    assert gekregen == ["volcanoes", ""]


@pytest.mark.parametrize("zin, ja, nee", [("Yes please", True, False), ("Sure, go ahead", True, False), ("No thanks", False, True),
                                          ("Never mind", False, True), ("yes and no", False, False), ("no idea what that is", False, False)])
def test_ja_en_nee(zin, ja, nee):
    assert bool(JA.match(zin)) is ja and bool(NEE.match(zin)) is nee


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
    "I\u2019ll wake you at 7.", "Milk is added to your shopping list.",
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
    assert label == "Ultron" and "Tea" not in antwoord and antwoord.beeld["stappen"] == [{"kop": "Thee", "tekst": "Tea"}]
    assert vraag("What can you do with old tea bags?", agent(), Kiezer(None)) is None
