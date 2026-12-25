"""Korter: het laatste antwoord in één of twee zinnen."""

import json

import pytest

from modules.korter import KORTER


@pytest.mark.parametrize("zin", [
    "shorter.", "Shorter, please", "make it shorter", "Can you make that a bit shorter?", "that's too long", "Keep it short",
    "summarize that", "give me the short version", "Can you shorten your answer?", "say it in one sentence", "Korter",
])
def test_herkent(zin):
    assert KORTER.match(zin)


@pytest.mark.parametrize("zin", [
    "Is a mile shorter than a kilometer?", "How long is too long?", "Make a short film script", "Why are winter days shorter?",
    "Summarize the news",
])
def test_andere_vragen(zin):
    assert not KORTER.match(zin)


@pytest.fixture
def vraag(maak_client):
    client = maak_client()
    ai = client.jarvis.ai["ai_lokaal"]
    client.gekregen = []

    async def vat_samen(opdracht, tekst, max_tokens=0):
        client.gekregen.append(tekst)
        return "Short answer."

    async def antwoord(systeem, berichten):
        yield "A long answer about Rome."

    ai.vat_samen, ai.antwoord = vat_samen, antwoord

    def _vraag(tekst, gesprek=None):
        r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, "gesprek_id": gesprek})
        delen = [json.loads(x) for x in r.text.splitlines()]
        client.houd = any(d.get("houd_beeld") for d in delen)
        return delen[0]["gesprek"]["id"], "".join(d.get("stuk", "") for d in delen)

    return client, _vraag


def test_maakt_het_vorige_antwoord_korter(vraag):
    client, stel = vraag
    gesprek, _ = stel("Good evening")
    assert stel("Shorter", gesprek)[1] == "Short answer."
    assert client.gekregen == ["A long answer about Rome."]
    assert client.houd  # het beeld blijft open
    stel("And in Egypt?", gesprek)
    assert not client.houd


def test_niets_om_in_te_korten(vraag):
    client, stel = vraag
    assert "nothing to shorten" in stel("Shorter")[1]
    assert not client.gekregen
