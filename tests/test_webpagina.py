import json
from conftest import PROJECT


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
