import asyncio
import json

import httpx2
import pytest

from kern.ai import AIFout
from modules.ai_lokaal import TAAK, LokaalModel

VRAAG = [{"role": "user", "content": "Hi"}]


def model(antwoorder):
    return LokaalModel("llama3.2:3b", "http://ollama", 4096, 8000, transport=httpx2.MockTransport(antwoorder))


def verzamel(m):
    async def _doe():
        return [s async for s in m.antwoord("SYS", VRAAG)]
    return asyncio.run(_doe())


def regels(*delen):
    return httpx2.Response(200, text="\n".join(json.dumps(d) for d in delen))


def test_antwoord_in_stukjes():
    gezien = {}

    def ollama(verzoek):
        gezien.update(json.loads(verzoek.content))
        return regels({"message": {"content": "Good "}}, {"message": {"content": "evening."}},
                      {"message": {"content": ""}, "done": True, "done_reason": "stop"})

    assert verzamel(model(ollama)) == ["Good ", "evening."]
    assert gezien["messages"][0] == {"role": "system", "content": "SYS"}
    assert gezien["options"]["num_ctx"] == 4096
    assert gezien["messages"][-1]["content"].startswith("Hi\n\n(Reply in English")
    assert VRAAG == [{"role": "user", "content": "Hi"}]  # de bewaarde vraag blijft schoon


def test_begrijpelijke_fouten():
    def weg(verzoek):
        raise httpx2.ConnectError("weg")

    with pytest.raises(AIFout, match="Ollama is not running"):
        verzamel(model(weg))
    with pytest.raises(AIFout, match="ollama pull llama3.2:3b"):
        verzamel(model(lambda v: httpx2.Response(404)))
    with pytest.raises(AIFout, match="halfway"):
        verzamel(model(lambda v: regels({"message": {"content": "Half"}})))


def test_status():
    klaar = model(lambda v: httpx2.Response(200, json={"models": [{"name": "llama3.2:3b"}]}))
    leeg = model(lambda v: httpx2.Response(200, json={"models": []}))
    assert asyncio.run(klaar.status()) is None
    assert "not downloaded yet" in asyncio.run(leeg.status())


def test_begrijpen():
    def kiest(inhoud, code=200, met_over=("make_tea",)):
        m = model(lambda v: httpx2.Response(code, json={"message": {"content": inhoud}}))
        return asyncio.run(m.begrijp("I am parched", {"make_tea": "Make tea"}, "On the screen now: no visual.", met_over))

    assert kiest('{"action": "make_tea", "about": "tea"}') == ("make_tea", "tea")
    for niets in ('{"action": "chat", "about": ""}', '{"action": "verzonnen"}', "onzin", "[]", ""):
        assert kiest(niets) is None
    assert kiest('{"action": "make_tea", "abo', met_over=()) == ("make_tea", "")   # het onderwerp was niet nodig
    assert kiest("{}", 500) is None


@pytest.mark.parametrize("zin, taak", [
    ("email my supplier", True), ("Can you turn off the lights?", True), ("add milk to my list", True),
    ("is my hoodie too expensive at 60 euros?", False), ("Do you prefer Instagram or TikTok?", False), ("why?", False),
    ("should I order more hoodies?", False), ("what do you think?", False)])
def test_alleen_bij_een_opdracht_zegt_hij_dat_hij_het_niet_kan(zin, taak):
    assert bool(TAAK.match(zin)) is taak
