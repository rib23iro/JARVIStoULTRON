"""Uitleg met beeld. Wikipedia wordt nagebootst: geen echt internet."""

import asyncio
import json

import httpx2
import pytest

from kern.agenten import MetBeeld, Verzoek
from kern.scherm import Scherm
from modules.uitleg import EIGEN_ONDERWERPEN, Uitleg, onderwerp, titels, zinnen


class NepWiki:
    def __init__(self, titel="Volcano", plaatje="https://thumb.wikimedia.org/x.jpg", kapot=False, alleen_zoeken=False, leeg=0):
        self.alleen_zoeken, self.leeg, self.gezocht = alleen_zoeken, leeg, 0
        self.titel, self.plaatje, self.kapot = titel, plaatje, kapot
        self.gevraagd = []
        self.transport = httpx2.MockTransport(self._antwoord)

    def _antwoord(self, verzoek):
        self.gevraagd.append(str(verzoek.url))
        if self.kapot:
            raise httpx2.ConnectError("geen internet", request=verzoek)
        if verzoek.url.host != "en.wikipedia.org":
            return httpx2.Response(200, content=b"plaatje", headers={"content-type": "image/jpeg"})
        if "titles" in verzoek.url.params:
            namen = verzoek.url.params["titles"].split("|")
            normaal = [{"from": n, "to": n[0].upper() + n[1:]} for n in namen]
            if not ({"volcano", "volcanoes"} & set(namen)) or self.alleen_zoeken:
                return httpx2.Response(200, json={"query": {"normalized": normaal, "pages": [
                    {"title": n["to"], "missing": True} for n in normaal]}})
            doorverwijzing = {"normalized": normaal, "redirects": [{"from": "Volcanoes", "to": "Volcano"}]}
        else:
            self.gezocht += 1
            if self.gezocht <= self.leeg:
                return httpx2.Response(200, json={"batchcomplete": True})
            doorverwijzing = {}
        return httpx2.Response(200, json={"query": {**doorverwijzing, "pages": [{
            "title": self.titel, "description": "Opening in the crust",
            "extract": "A volcano (from Latin) is a vent in the crust. Lava can escape through it. Ash can too.",
            "thumbnail": {"source": self.plaatje}, "fullurl": "https://en.wikipedia.org/wiki/Volcano",
        }]}})


def kort_en_anders(antwoord):
    """De afspraak: hooguit twee zinnen om te zeggen, en die staan niet ook nog op de kaart."""
    assert len(zinnen(antwoord)) <= 2 and len(antwoord) < 260 and antwoord.beeld["stappen"]
    for stap in antwoord.beeld["stappen"]:
        assert stap["tekst"] not in antwoord and antwoord not in stap["tekst"]


def vraag(uitleg, tekst):
    return asyncio.run(uitleg.direct([{"role": "user", "content": tekst}]))


@pytest.mark.parametrize("tekst, verwacht", [
    ("Explain how the stock market works", "stock market"),
    ("Explain to me how the earth rotates around the sun.", "earth rotates around sun"),
    ("Ultron, can you tell me about volcanoes?", "volcanoes"),
    ("How does a jet engine work?", "jet engine"),
    ("What time is it?", None),
    ("Remind me to explain the plan at five", None),
    ("How are you", "you"),  # wordt later afgewezen omdat het over 'you' gaat
])
def test_onderwerp(tekst, verwacht):
    assert onderwerp(tekst) == verwacht


@pytest.mark.parametrize("tekst, scene", [
    ("Explain to me how the earth rotates around the sun", "aarde"),
    ("Explain how the stock market works", "beurs"),
    ("How do stocks work?", "beurs"),
])
def test_eigen_animatie_zonder_internet(tekst, scene):
    nep = NepWiki()
    antwoord = vraag(Uitleg(transport=nep.transport), tekst)
    assert antwoord.beeld["scene"] == scene
    kort_en_anders(antwoord)
    assert antwoord == EIGEN_ONDERWERPEN[scene]["gesproken"] and "gesproken" not in antwoord.beeld
    assert not nep.gevraagd


@pytest.mark.parametrize("gezocht, verwacht", [
    ("volcano is burst", ["volcano is burst", "volcano"]),
    ("black holes form", ["black holes form", "black holes", "black"]),
    ("history of rome", ["history of rome"]),
])
def test_titels(gezocht, verwacht):
    assert titels(gezocht) == verwacht


def test_verkeerd_verstane_vraag_vindt_toch_het_onderwerp():
    nep = NepWiki()  # zo verstond hij de eigenaar echt, en toen kwam er geen scherm
    antwoord = vraag(Uitleg(transport=nep.transport), "explain to me how volcano is burst.")
    assert antwoord.beeld["titel"] == "Volcano" and antwoord.beeld["plaatje"]
    assert nep.gezocht == 0


def test_leeg_zoekantwoord_nog_een_keer():
    nep = NepWiki(alleen_zoeken=True, leeg=1)
    uitleg = Uitleg(transport=nep.transport)
    uitleg.wacht = 0
    assert vraag(uitleg, "Tell me about volcanoes").beeld["titel"] == "Volcano"
    assert nep.gezocht == 2


def test_wikipedia():
    nep = NepWiki()
    antwoord = vraag(Uitleg(transport=nep.transport), "Tell me about volcanoes")
    kort_en_anders(antwoord)
    assert antwoord == "A volcano is a vent in the crust."
    assert antwoord.beeld["titel"] == "Volcano"
    assert antwoord.beeld["plaatje"] == "/api/uitleg/plaatje/1"
    assert [s["tekst"] for s in antwoord.beeld["stappen"]] == ["Lava can escape through it.", "Ash can too."]


@pytest.mark.parametrize("tekst", [
    "How are you", "Explain that again", "Tell me about my brand",
    "Explain why the code that I wrote for the shop keeps failing every time",
])
def test_gewoon_gesprek_gaat_niet_naar_wikipedia(tekst):
    nep = NepWiki()
    assert vraag(Uitleg(transport=nep.transport), tekst) is None
    assert not nep.gevraagd


@pytest.mark.parametrize("nep", [NepWiki(kapot=True), NepWiki(titel="Something else", alleen_zoeken=True)])
def test_geen_antwoord_dan_het_ai_model(nep):
    assert vraag(Uitleg(transport=nep.transport), "Tell me about volcanoes") is None


@pytest.mark.parametrize("contact, verwacht", [
    ("", "Ultron/1.0 (private single-user assistant) httpx2"),
    ("https://example.org", "Ultron/1.0 (https://example.org) httpx2"),
])
def test_contact_alleen_als_je_het_zelf_invult(contact, verwacht):
    namen = []
    nep = NepWiki()
    transport = httpx2.MockTransport(lambda v: namen.append(v.headers["user-agent"]) or nep._antwoord(v))
    vraag(Uitleg(contact=contact, transport=transport), "Tell me about volcanoes")
    assert set(namen) == {verwacht}


def test_wikipedia_uit():
    nep = NepWiki()
    assert vraag(Uitleg(wikipedia=False, transport=nep.transport), "Tell me about volcanoes") is None
    assert not nep.gevraagd


def test_plaatje_van_een_ander_adres_wordt_niet_opgehaald():
    nep = NepWiki(plaatje="http://127.0.0.1:11434/api/tags")
    antwoord = vraag(Uitleg(transport=nep.transport), "Tell me about volcanoes")
    assert antwoord.beeld["plaatje"] is None
    assert len(nep.gevraagd) == 1


def test_beeld_gaat_naar_de_pagina_voor_de_tekst(maak_client):
    client = maak_client()
    r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": "Explain how the stock market works"})
    delen = [json.loads(x) for x in r.text.splitlines()]
    soorten = [k for d in delen for k in d]
    assert soorten.index("beeld") < soorten.index("stuk")
    assert client.get("/api/uitleg/plaatje/99").status_code == 404


def test_plaatje_alleen_na_login(maak_client):
    assert maak_client(ingelogd=False).get("/api/uitleg/plaatje/1").status_code == 401


def test_uit_te_zetten(maak_client, wijzig):
    wijzig("uitleg = aan", "uitleg = uit")
    client = maak_client()
    assert "uitleg" not in client.jarvis.agenten


class NepRome(NepWiki):
    """Een onderwerp, plus een artikel dat precies over de vraag gaat."""
    LANG = {"Roman Empire": "The empire ruled many lands around the Mediterranean Sea for centuries and had many emperors in that time, "
                            "who lived in the city of Rome.",
            "Food in ancient Rome": "== Supply ==\nThe Romans imported grain by ship from Egypt and North Africa, and farms around the "
                                    "city grew vegetables as food for its many markets.\n== References ==\n" + "Food book. " * 30}

    def _antwoord(self, verzoek):
        p = verzoek.url.params
        self.gevraagd.append(str(verzoek.url))
        if verzoek.url.host != "en.wikipedia.org":
            return httpx2.Response(200, content=b"plaatje", headers={"content-type": "image/jpeg"})
        pagina = lambda t, i=0: {"title": t, "index": i, "extract": f"{t} is a topic. It is old.",
                                 "fullurl": "https://en.wikipedia.org/wiki/X", "thumbnail": {"source": self.plaatje}}
        if "titles" in p and "exintro" not in p:
            return httpx2.Response(200, json={"query": {"pages": [{"extract": self.LANG[p["titles"]]}]}})
        if "titles" in p:
            return httpx2.Response(200, json={"query": {
                "normalized": [{"from": "Roman Empire", "to": "Roman Empire"}], "pages": [pagina("Roman Empire")]}})
        return httpx2.Response(200, json={"query": {"pages": [pagina("Food in ancient Rome", 1), pagina("Unrelated", 2)]}})


class NepAI:
    def __init__(self, antwoord):
        self.antwoord, self.gelezen = antwoord, ""

    async def vat_samen(self, opdracht, tekst, max_tokens=0):
        self.gelezen = tekst
        return self.antwoord


ROME = "explain to me how the Roman Empire found food."


def test_beantwoordt_precies_de_vraag():
    nep, ai = NepRome(), NepAI("Here is the answer:\n\n1. Grain came by ship. Farms grew vegetables. And then it was cut o")
    antwoord = vraag(Uitleg(transport=nep.transport, ai=lambda: ai), ROME)
    kort_en_anders(antwoord)
    assert antwoord == "Grain came by ship." and antwoord.beeld["stappen"][0]["tekst"] == "Farms grew vegetables."
    assert antwoord.beeld["titel"] == "Food in ancient Rome" and "Summary" in antwoord.beeld["onder"]
    assert "imported grain" in ai.gelezen and "Food book" not in ai.gelezen


@pytest.mark.parametrize("ai", [NepAI("NO ANSWER."), NepAI(None)])
def test_niet_gevonden_zegt_hij_eerlijk(ai):
    antwoord = vraag(Uitleg(transport=NepRome().transport, ai=lambda: ai), ROME)
    assert antwoord.startswith("I could not find exactly that") and antwoord.beeld["titel"] == "Roman Empire"


def test_algemene_vraag_gebruikt_het_model_niet():
    ai = NepAI("Should not be used.")
    antwoord = vraag(Uitleg(transport=NepRome().transport, ai=lambda: ai), "what can you tell me about the Roman Empire?")
    assert antwoord == "Roman Empire is a topic." and not ai.gelezen


@pytest.mark.parametrize("tekst", ["How is the weather today?", "Why are you called Ultron?"])
def test_geen_uitlegvraag(tekst):
    nep = NepWiki()
    assert vraag(Uitleg(transport=nep.transport), tekst) is None and not nep.gevraagd


def test_beurskrach_is_niet_de_beursanimatie():
    nep = NepWiki(kapot=True)
    assert vraag(Uitleg(transport=nep.transport), "How did the stock market crash in 1929?") is None and nep.gevraagd


def met_beeld(nep, ai=None, titel="Volcano"):
    scherm = Scherm()
    scherm.onthoud(MetBeeld("A volcano is a vent.", {"titel": titel, "scene": "wiki", "stappen": []}))
    return Uitleg(transport=nep.transport, ai=lambda: ai, scherm=scherm)


@pytest.mark.parametrize("tekst", ["And why do they erupt?", "who built it?", "How hot is it inside?", "when did that happen?", "what about their size?"])
def test_vervolgvraag_gaat_over_het_beeld(tekst):
    nep, ai = NepRome(), NepAI("Rome had many markets.")
    antwoord = vraag(met_beeld(nep, ai, "Roman Empire"), tekst)
    assert "Roman" in nep.gevraagd[0] and (antwoord is None or antwoord.onderwerp == "Roman Empire")


@pytest.mark.parametrize("tekst", ["What time is it?", "how did they do that", "What do you think of it?", "Do I need it?", "I like it"])
def test_geen_vervolgvraag(tekst):
    nep = NepRome()
    u = met_beeld(nep) if "they" not in tekst else Uitleg(transport=nep.transport)
    assert vraag(u, tekst) is None and not nep.gevraagd


@pytest.mark.parametrize("zin, over, zoekt", [
    ("I never understood how volcanoes work", "", "volcanoes"), ("I'm curious about volcanoes", "", "volcanoes"),
    ("volcanoes, what are they exactly", "volcanoes", "volcanoes")])
def test_begrepen_als_uitlegvraag(zin, over, zoekt):
    nep = NepWiki()
    antwoord = asyncio.run(Uitleg(transport=nep.transport).begrepen(Verzoek(zin, over, [])))
    assert antwoord.beeld["titel"] == "Volcano" and zoekt in nep.gevraagd[0]


def test_begrepen_zonder_onderwerp():
    nep = NepWiki()
    assert asyncio.run(Uitleg(transport=nep.transport).begrepen(Verzoek("I wonder about my life", "", []))) is None and not nep.gevraagd


def test_vertel_meer():
    class Lang(NepRome):
        LANG = {"Roman Empire": "\n".join(f"Paragraph {n} tells something about the empire, " + "and more " * 15 for n in range(6))}
    ai = NepAI("The army was large.")
    u = met_beeld(Lang(), ai, "Roman Empire")
    antwoord = vraag(u, "Tell me more")
    assert antwoord == "The army was large." and antwoord.vervangt
    assert "Paragraph 1" in ai.gelezen and "Paragraph 0" not in ai.gelezen
    vraag(u, "tell me more about it")
    assert "Paragraph 4" in ai.gelezen and "Paragraph 1" not in ai.gelezen
    assert "about all I have" in vraag(u, "tell me more")


def test_zoeken_mislukt_maar_het_artikel_is_er():
    class ZonderZoeken(NepRome):
        def _antwoord(self, verzoek):
            return httpx2.Response(403) if "gsrsearch" in verzoek.url.params else super()._antwoord(verzoek)
    antwoord = vraag(Uitleg(transport=ZonderZoeken().transport, ai=lambda: NepAI("It ruled for centuries.")), "How did the Roman Empire have many emperors?")
    assert antwoord == "It ruled for centuries."


def test_een_antwoord_van_een_zin_houdt_toch_een_kaart():
    antwoord = vraag(Uitleg(transport=NepRome().transport, ai=lambda: NepAI("Grain came by ship.")), ROME)
    kort_en_anders(antwoord)
