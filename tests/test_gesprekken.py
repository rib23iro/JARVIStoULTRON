import json
import time

import pytest

from kern.ai import AIFout
from modules.gesprekken import kies_geschiedenis


class NepAI:
    label, betaald, geschiedenis_tekens = "Nep", False, 1000

    def __init__(self, stukken=("Good ", "evening."), wacht=0, fout=None):
        self.stukken, self.wacht, self.fout, self.gezien = stukken, wacht, fout, None

    async def status(self):
        return None

    async def antwoord(self, systeem, berichten):
        import asyncio
        self.gezien = (systeem, berichten)
        for stuk in self.stukken:
            yield stuk
            await asyncio.sleep(self.wacht)
        if self.fout:
            raise AIFout(self.fout)


def stuur(client, tekst="Hallo", **extra):
    r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, **extra})
    assert r.status_code == 200, r.text
    return [json.loads(regel) for regel in r.text.splitlines()]


@pytest.fixture
def client(maak_client):
    c = maak_client()
    c.ai = c.jarvis.ai["ai_lokaal"] = NepAI()
    return c


def test_chatten_en_bewaren(client):
    delen = stuur(client)
    nr = delen[0]["gesprek"]["id"]
    assert [d.get("stuk") for d in delen[1:-1]] == ["Good ", "evening."]
    assert delen[-1] == {"klaar": True}
    stuur(client, "Nog iets", gesprek_id=nr)
    g = client.get(f"/api/gesprekken/{nr}").json()
    assert [b["rol"] for b in g["berichten"]] == ["user", "assistant"] * 2
    assert g["bezig"] is False
    assert len(client.ai.gezien[1]) == 3  # het eerdere gesprek ging mee


def test_persoonlijkheid_en_taal(client):
    stuur(client)
    systeem = client.ai.gezien[0]
    assert "butler" in systeem and "Always answer in English" in systeem
    assert "clothing brand" not in systeem  # merk.md is nog leeg


def test_gesproken_vraag_en_klok(client):
    stuur(client)
    assert "read aloud" not in client.ai.gezien[0] and "It is now" in client.ai.gezien[0]
    stuur(client, gesproken=True)
    assert "read aloud" in client.ai.gezien[0]


def test_nooit_vanzelf_naar_betaald(client):
    betaald = NepAI()
    client.jarvis.ai["ai_claude"] = betaald
    client.jarvis.ai["ai_lokaal"] = NepAI(stukken=(), fout="Ollama draait niet.")
    assert {"fout": "Ollama draait niet."} in stuur(client)
    assert betaald.gezien is None


def test_opnieuw_proberen(client):
    client.jarvis.ai["ai_lokaal"] = NepAI(stukken=(), fout="Kapot")
    nr = stuur(client)[0]["gesprek"]["id"]
    client.jarvis.ai["ai_lokaal"] = NepAI()
    stuur(client, "", gesprek_id=nr, opnieuw=True)
    g = client.get(f"/api/gesprekken/{nr}").json()
    assert [b["rol"] for b in g["berichten"]] == ["user", "assistant"]
    r = client.post("/api/berichten", json={"ai": "ai_lokaal", "gesprek_id": nr, "opnieuw": True})
    assert r.status_code == 409


def test_stoppen_bewaart_wat_er_al_was(client):
    from concurrent.futures import ThreadPoolExecutor

    client.jarvis.ai["ai_lokaal"] = NepAI(stukken=("Half",) + ("",) * 200, wacht=0.05)
    with ThreadPoolExecutor() as pool:
        bezig = pool.submit(stuur, client)
        for _ in range(100):
            if (l := client.get("/api/gesprekken").json()) and client.get(f"/api/gesprekken/{l[0]['id']}").json()["concept"]:
                break
            time.sleep(0.02)
        nr = l[0]["id"]
        r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": "x", "gesprek_id": nr})
        assert r.status_code == 409
        client.post(f"/api/gesprekken/{nr}/stop")
        assert bezig.result(timeout=5)[-1] == {"klaar": True}
    g = client.get(f"/api/gesprekken/{nr}").json()
    assert g["berichten"][-1]["tekst"] == "Half" and not g["bezig"]


def test_verwijderen(client):
    nr = stuur(client)[0]["gesprek"]["id"]
    assert client.delete(f"/api/gesprekken/{nr}").status_code == 200
    assert client.get(f"/api/gesprekken/{nr}").status_code == 404
    with client.jarvis.opslag.verbinding() as db:
        assert db.execute("SELECT COUNT(*) FROM berichten").fetchone()[0] == 0


def test_geschiedenis_past_en_begint_met_gebruiker():
    b = [{"role": r, "content": c * 10} for r, c in [("user", "a"), ("assistant", "b"), ("user", "c")]]
    assert kies_geschiedenis(b, 100) == b
    assert [x["content"][0] for x in kies_geschiedenis(b, 25)] == ["c"]
    assert kies_geschiedenis([b[0], b[2]], 100)[0]["content"] == "a" * 10 + "\n\n" + "c" * 10
    with pytest.raises(AIFout, match="too long"):
        kies_geschiedenis(b, 5)


def test_een_nieuw_gesprek_weet_het_vorige_nog(maak_client):
    client = maak_client()
    gezien = []

    async def antwoord(systeem, berichten):
        gezien[:] = [b["content"] for b in berichten]
        yield f"Answer {len(gezien)}."
    client.jarvis.ai["ai_lokaal"].antwoord = antwoord

    def zeg(tekst, gesprek=None, gesproken=True):
        r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, "gesprek_id": gesprek, "gesproken": gesproken})
        return json.loads(r.text.splitlines()[0])["gesprek"]["id"]

    eerste = zeg("My cat is called Tom")
    zeg("What is my cat called?")
    assert gezien == ["My cat is called Tom", "Answer 1.", "What is my cat called?"]
    zeg("typed question", gesproken=False)      # een nieuw getypt gesprek begint leeg
    assert gezien == ["typed question"]
    client.delete(f"/api/gesprekken/{eerste}")   # gewist is ook hier vergeten
    zeg("And now?")
    assert "My cat is called Tom" not in gezien
    for n in range(15):
        zeg(f"line {n}")
    assert len(gezien) <= 21 and gezien[-1] == "line 14"
