import asyncio
import json

import httpx2
import pytest

from kern.ai import AIFout
from modules.ai_lokaal import LokaalModel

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

    with pytest.raises(AIFout, match="Ollama draait niet"):
        verzamel(model(weg))
    with pytest.raises(AIFout, match="ollama pull llama3.2:3b"):
        verzamel(model(lambda v: httpx2.Response(404)))
    with pytest.raises(AIFout, match="halverwege"):
        verzamel(model(lambda v: regels({"message": {"content": "Half"}})))


def test_status():
    klaar = model(lambda v: httpx2.Response(200, json={"models": [{"name": "llama3.2:3b"}]}))
    leeg = model(lambda v: httpx2.Response(200, json={"models": []}))
    assert asyncio.run(klaar.status()) is None
    assert "nog niet gedownload" in asyncio.run(leeg.status())


def test_functie_kiezen():
    def kiest(*namen):
        antwoord = {"message": {"tool_calls": [{"function": {"name": n, "arguments": {}}} for n in namen]}}
        m = model(lambda v: httpx2.Response(200, json=antwoord))
        return asyncio.run(m.kies("tea?", {"make_tea": "Make tea"}))

    assert kiest("make_tea") == "make_tea"
    assert kiest("no_tool") is None and kiest() is None and kiest("verzonnen") is None
    assert asyncio.run(model(lambda v: httpx2.Response(500)).kies("tea?", {"make_tea": "x"})) is None
