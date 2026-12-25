"""Uitleg met beeld. Wikipedia wordt nagebootst: geen echt internet."""

import asyncio
import json

import httpx2
import pytest

from modules.uitleg import EIGEN_ONDERWERPEN, Uitleg, onderwerp


class NepWiki:
    def __init__(self, titel="Volcano", plaatje="https://upload.wikimedia.org/x.jpg", kapot=False):
        self.titel, self.plaatje, self.kapot = titel, plaatje, kapot
        self.gevraagd = []
        self.transport = httpx2.MockTransport(self._antwoord)

    def _antwoord(self, verzoek):
        self.gevraagd.append(str(verzoek.url))
        if self.kapot:
            raise httpx2.ConnectError("geen internet", request=verzoek)
        if verzoek.url.host != "en.wikipedia.org":
            return httpx2.Response(200, content=b"plaatje", headers={"content-type": "image/jpeg"})
        return httpx2.Response(200, json={"query": {"pages": [{
            "title": self.titel, "description": "Opening in the crust",
            "extract": "A volcano (from Latin) is a vent in the crust. Lava can escape through it. Ash can too.",
            "thumbnail": {"source": self.plaatje}, "fullurl": "https://en.wikipedia.org/wiki/Volcano",
        }]}})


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
    assert antwoord == " ".join(s["tekst"] for s in EIGEN_ONDERWERPEN[scene]["stappen"])
    assert len(antwoord) < 2000  # zoveel kan de stem in één keer
    assert not nep.gevraagd


def test_wikipedia():
    nep = NepWiki()
    antwoord = vraag(Uitleg(transport=nep.transport), "Tell me about volcanoes")
    assert antwoord == "A volcano is a vent in the crust. Lava can escape through it. Ash can too."
    assert antwoord.beeld["titel"] == "Volcano"
    assert antwoord.beeld["plaatje"] == "/api/uitleg/plaatje/1"
    assert len(antwoord.beeld["stappen"]) == 3


@pytest.mark.parametrize("tekst", [
    "How are you", "Explain that again", "Tell me about my brand",
    "Explain why the code that I wrote for the shop keeps failing every time",
])
def test_gewoon_gesprek_gaat_niet_naar_wikipedia(tekst):
    nep = NepWiki()
    assert vraag(Uitleg(transport=nep.transport), tekst) is None
    assert not nep.gevraagd


@pytest.mark.parametrize("nep", [NepWiki(kapot=True), NepWiki(titel="Something else")])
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
