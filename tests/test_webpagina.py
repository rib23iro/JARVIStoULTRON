import json

import pytest
from conftest import PROJECT

from kern.instellingen import InstellingFout


def test_pagina_en_app_bestanden(maak_client):
    client = maak_client(ingelogd=False)
    assert "Jarvis" in client.get("/").text
    manifest = json.loads(client.get("/manifest.webmanifest").text)
    assert manifest["display"] == "standalone"
    for icoon in manifest["icons"]:
        assert client.get(icoon["src"]).content.startswith(b"\x89PNG")
    assert client.get("/bestaat-niet").status_code == 404
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]


def test_service_worker_bewaart_geen_gesprekken():
    tekst = (PROJECT / "web" / "sw.js").read_text()
    assert 'startsWith("/api/")' in tekst


def test_uiterlijk_volgt_de_instellingen(maak_client, wijzig):
    wijzig("kleur = blauw", "kleur = goud")
    wijzig("animaties = aan", "animaties = uit")
    css = maak_client(ingelogd=False).get("/uiterlijk.css")
    assert css.headers["content-type"].startswith("text/css")
    assert "242 190 90" in css.text and "--beweging:0" in css.text


def test_onbekende_kleur_geeft_duidelijke_uitleg(maak_client, wijzig):
    wijzig("kleur = blauw", "kleur = paars")
    with pytest.raises(InstellingFout, match="blauw, cyaan"):
        maak_client()
