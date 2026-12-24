"""Modules kunnen uit of kapot zijn zonder de rest mee te nemen."""


def test_module_uitzetten(maak_client, wijzig):
    wijzig("ai_claude = aan", "ai_claude = uit")
    client = maak_client()
    assert list(client.jarvis.ai) == ["ai_lokaal"]
    assert client.get("/api/gesprekken").status_code == 200


def test_kapotte_module_breekt_de_rest_niet(maak_client, wijzig):
    wijzig("model = claude-haiku-5-5", "model = onbekend-model")
    client = maak_client()
    status = client.get("/api/status").json()
    assert "ai_claude" in status["modulefouten"]
    assert [a["naam"] for a in status["ai"]] == ["ai_lokaal"]


def test_sleutel_komt_nooit_in_de_browser(maak_client, basismap):
    (basismap / ".env").write_text("ANTHROPIC_API_KEY=geheim-proefje\n")
    client = maak_client()
    for pad in ["/api/status", "/api/gesprekken", "/", "/app.js", "/.env", "/../.env"]:
        assert "geheim-proefje" not in client.get(pad).text
