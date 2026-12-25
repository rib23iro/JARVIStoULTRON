"""Test met een nagebootste Anthropic-server: kost niets en gaat niet het internet op."""

import asyncio
import json

import anthropic
import httpx2
import pytest

from kern.ai import AIFout
from modules.ai_claude import ClaudeModel
from modules.opslag import Opslag

VRAAG = [{"role": "user", "content": "Hi"}]


def stroom(stop="end_turn"):
    delen = [
        {"type": "message_start", "message": {"id": "m", "type": "message", "role": "assistant",
         "model": "claude-haiku-5-5", "content": [], "stop_reason": None, "stop_sequence": None,
         "usage": {"input_tokens": 1000, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Good evening."}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
         "usage": {"output_tokens": 2000}},
        {"type": "message_stop"},
    ]
    tekst = "".join(f"event: {d['type']}\ndata: {json.dumps(d)}\n\n" for d in delen)
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=tekst)


def maak(tmp_path, antwoorder, limiet=5.0):
    client = anthropic.AsyncAnthropic(
        api_key="nep", base_url="http://nep", max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(antwoorder)),
    )
    return ClaudeModel(Opslag(tmp_path), "nep", "claude-haiku-5-5", "low", 8000, 40000,
                       limiet, (0.10, 0.50), client)


def verzamel(m):
    async def _doe():
        return "".join([s async for s in m.antwoord("SYS", VRAAG)])
    return asyncio.run(_doe())


def test_antwoord_en_kosten(tmp_path):
    gezien = {}

    def server(verzoek):
        gezien.update(json.loads(verzoek.content))
        return stroom()

    m = maak(tmp_path, server)
    assert verzamel(m) == "Good evening."
    assert gezien["model"] == "claude-haiku-5-5" and gezien["system"] == "SYS"
    assert gezien["output_config"] == {"effort": "low"}
    assert m.verbruikt() == pytest.approx(0.0011)  # 1000 x 0,10 + 2000 x 0,50 per miljoen


def test_maandlimiet_stopt_voor_er_iets_verstuurd_wordt(tmp_path):
    aanroepen = []

    def server(verzoek):
        aanroepen.append(1)
        return stroom()

    m = maak(tmp_path, server, limiet=0.001)
    verzamel(m)
    with pytest.raises(AIFout, match="maandlimiet"):
        verzamel(m)
    assert len(aanroepen) == 1


def test_afgebroken_antwoord_telt_ook_mee(tmp_path):
    m = maak(tmp_path, lambda v: stroom())

    async def _breek_af():
        bron = m.antwoord("SYS", VRAAG)
        await bron.__anext__()
        await bron.aclose()

    asyncio.run(_breek_af())
    assert m.verbruikt() > 0


def test_zonder_sleutel(tmp_path):
    m = ClaudeModel(Opslag(tmp_path), "", "claude-haiku-5-5", "low", 8000, 40000, 5, (0.1, 0.5))
    assert "geen API-sleutel" in asyncio.run(m.status())


@pytest.mark.parametrize("code, tekst, verwacht", [
    (401, "x", "API-sleutel"), (404, "x", "bestaat niet"), (429, "x", "te veel verzoeken"),
    (400, "Your credit balance is too low", "tegoed"), (529, "x", "later opnieuw"),
])
def test_begrijpelijke_fouten(tmp_path, code, tekst, verwacht):
    fout = {"type": "error", "error": {"type": "x", "message": tekst}}
    with pytest.raises(AIFout, match=verwacht):
        verzamel(maak(tmp_path, lambda v: httpx2.Response(code, json=fout)))


def test_weigering(tmp_path):
    with pytest.raises(AIFout, match="niet beantwoorden"):
        verzamel(maak(tmp_path, lambda v: stroom("refusal")))


def test_kostenpaneel(tmp_path):
    m = maak(tmp_path, lambda v: stroom(), limiet=0.001)
    assert m.info_paneel()["regels"][0]["stand"] == "goed"
    verzamel(m)
    regel = m.info_paneel()["regels"][0]
    assert regel["deel"] == 100 and regel["stand"] == "fout"
