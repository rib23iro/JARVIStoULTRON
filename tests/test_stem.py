"""Zonder echte microfoon, model of stem: die zijn hier nagebootst."""

import pytest

from modules.stem import Wekwoord, schoon_gehoord, schoon_om_te_spreken

WEKWOORD = Wekwoord(["Ultron", "Altron"])


@pytest.mark.parametrize("gehoord, opdracht", [
    ("Hey Ultron, what time is it?", "what time is it?"),
    ("hey, Ultron. Hoe laat is het?", "Hoe laat is het?"),
    ("Sounds good, see you there. Hey Ultron, what time is it?", "what time is it?"),
    ("Okay Ultron, tell me a joke", "tell me a joke"),
    ("Hey Ultron.", ""),
    ("Hey Altron, wat nu?", "wat nu?"),
])
def test_wekwoord(gehoord, opdracht):
    assert WEKWOORD.zoek(gehoord) == (True, opdracht)


@pytest.mark.parametrize("gehoord", [
    "The service was great", "Hey Alton, how are you?", "Hey, all done?", "I was talking about Ultron yesterday", "Ultron is my assistant", "It is okay, Ultron works fine", "", "Ultronisch",
])
def test_niet_voor_ultron(gehoord):
    assert WEKWOORD.zoek(gehoord) == (False, "")


def test_schoonmaken():
    assert schoon_gehoord("[BLANK_AUDIO] (music) Hello  there") == "Hello there"
    assert schoon_om_te_spreken("**Tea** [[slnc 9000]] at `five`") == "Tea slnc 9000 at five"
    assert "print" not in schoon_om_te_spreken("Look: ```python\nprint(1)\n``` done")


class NepLuisteraar:
    def __init__(self, tekst):
        self.tekst = tekst

    def __call__(self, geluid):
        return self.tekst


@pytest.fixture
def client(maak_client):
    c = maak_client()
    c.luisteraar, c.spreker = c.jarvis.stem
    c.luisteraar.pad.parent.mkdir(parents=True)
    c.luisteraar.pad.touch()
    return c


def luister(client, gehoord, wekwoord=False):
    client.luisteraar.versta = NepLuisteraar(gehoord)
    return client.post(f"/api/stem/luister{'?wekwoord=1' if wekwoord else ''}", content=b"\0\0" * 100).json()


def test_wekken(client):
    assert luister(client, "Hey Ultron, tea please", True) == {"tekst": "tea please", "gewekt": True, "afscheid": ""}
    assert luister(client, "Hey Ultron, Ultron!", True) == {"tekst": "", "gewekt": True, "afscheid": ""}


def test_zonder_naam_als_hij_iets_verwacht(client):
    assert luister(client, "And tomorrow?") == {"tekst": "And tomorrow?", "gewekt": False, "afscheid": ""}
    assert luister(client, "Hey Ultron, tea please")["tekst"] == "tea please"  # mag wel
    for geruis in ("", "...", "Thanks for watching!", "you"):
        assert luister(client, geruis)["tekst"] == ""


@pytest.mark.parametrize("gehoord", [
    "Goodbye.", "Okay, thank you, that's all.", "That will be all for now.", "Stop listening", "Hey Ultron, go to sleep",
    "Tot straks!", "Dat is alles, bedankt.",
])
def test_afscheid(client, gehoord):
    assert luister(client, gehoord)["afscheid"]


@pytest.mark.parametrize("gehoord", [
    "Is that all?", "How do you say goodbye in French?", "Thank you.", "That's all I know about Tokyo, tell me more",
    "Stop the timer", "Remind me to say goodbye at five",
])
def test_geen_afscheid(client, gehoord):
    assert luister(client, gehoord)["afscheid"] == "" and luister(client, gehoord)["tekst"] == gehoord


def test_wat_niet_voor_ultron_is_wordt_vergeten(client):
    client.luisteraar.versta = NepLuisteraar("my secret plans")
    r = client.post("/api/stem/luister?wekwoord=1", content=b"\0\0" * 100)
    assert r.json() == {"tekst": "", "gewekt": False, "afscheid": ""}
    assert client.get("/api/gesprekken").json() == []
    assert b"secret plans" not in client.jarvis.opslag.pad.read_bytes()


def test_te_lange_of_kapotte_opname(client):
    assert client.post("/api/stem/luister", content=b"\0" * (31 * 32000)).status_code == 413
    assert client.post("/api/stem/luister", content=b"\0").status_code == 400


def test_spreken(client):
    client.spreker.spreek = lambda tekst: b"RIFF" + tekst.encode()
    r = client.post("/api/stem/spreek", json={"tekst": "**Good** evening."})
    assert r.headers["content-type"] == "audio/wav" and r.content == b"RIFFGood evening."
    assert client.post("/api/stem/spreek", json={"tekst": "***"}).status_code == 204


def test_ontbrekend_model_en_uitzetten(maak_client, wijzig):
    client = maak_client()
    assert "speech model is missing" in client.get("/api/stem").json()["reden"]
    assert client.post("/api/stem/luister", content=b"\0\0").status_code == 503
    wijzig("stem = aan", "stem = uit")
    assert maak_client().get("/api/stem").status_code == 404


def test_luistert_niet_naar_zijn_eigen_herinnering(client):
    client.luisteraar.versta = NepLuisteraar("Ultron, remind me at five to call Sam")
    client.spreker.hoorde_zichzelf = lambda seconden: True
    r = client.post("/api/stem/luister?wekwoord=1", content=b"\0\0" * 100)
    assert r.json() == {"tekst": "", "gewekt": False, "afscheid": ""}


def test_gesprek_met_vrienden_wordt_genegeerd(client):
    assert client.get("/api/stem").json()["altijd_naam"] is True
    assert client.get("/api/stem").json()["antwoord_zonder_naam"] is True
    for zin in ("Remind me at five to call Sam", "That's all", "Did you see the match?"):
        assert luister(client, zin, True) == {"tekst": "", "gewekt": False, "afscheid": ""}
    assert luister(client, "Hey Ultron, that's all", True)["afscheid"]


@pytest.mark.parametrize("gehoord, verwacht", [
    ("Ultron, what time is it?", (True, "what time is it?")), ("Altron what time is it?", (True, "what time is it?")),
    ("Hey Ultron, tea", (True, "tea")), ("Ultron.", (True, "")),
    ("I think Ultron is funny", (False, "")), ("What time is it?", (False, "")), ("Ultra cheap tickets", (False, "")),
])
def test_op_het_infoscherm_is_de_naam_genoeg(gehoord, verwacht):
    assert WEKWOORD.zoek(gehoord, kort=True) == verwacht


def test_infoscherm_openen_vraagt_om_hey(client):
    client.luisteraar.versta = NepLuisteraar("Ultron, tea please")
    adres = "/api/stem/luister?wekwoord=1"
    assert client.post(adres, content=b"\0\0" * 100).json()["gewekt"] is False
    assert client.post(adres + "&kort=1", content=b"\0\0" * 100).json()["tekst"] == "tea please"


@pytest.mark.parametrize("gehoord, tekst", [
    ("Ultron, stop.", ""), ("Ultron, stop talking please.", ""), ("Ultron, that's enough", ""), ("Ultron, wait.", ""),
    ("through trade networks and markets Ultron stop", ""),          # zijn eigen stem ervoor
    ("grain from Egypt, Ultron, shorter.", "shorter."),
    ("Ultron, how did they get water?", "how did they get water?"),
    ("supported agriculture. Ultron, how did they get water?", "how did they get water?"),
])
def test_onderbreken_terwijl_hij_praat(client, gehoord, tekst):
    client.luisteraar.versta = NepLuisteraar(gehoord)
    r = client.post("/api/stem/luister?wekwoord=1&kort=1&tijdens=1", content=b"\0\0" * 100).json()
    assert (r["gewekt"], r["tekst"]) == (True, tekst)


@pytest.mark.parametrize("gehoord", [
    "Stop!", "No, stop it, that hurts", "Shorter please", "I asked Ultron something funny", "The food came from trade networks.",
    "Tell Ultron to stop the music at five",
])
def test_praten_met_vrienden_onderbreekt_hem_niet(client, gehoord):
    client.luisteraar.versta = NepLuisteraar(gehoord)
    r = client.post("/api/stem/luister?wekwoord=1&kort=1&tijdens=1", content=b"\0\0" * 100).json()
    assert r == {"tekst": "", "gewekt": False, "afscheid": ""}


def test_zijn_eigen_stem_onderbreekt_hem_niet(client):
    client.spreker.spreek = lambda tekst: b"RIFF"
    client.post("/api/stem/spreek", json={"tekst": "Farmers were on a quest to obtain food. They grew their own crops."})
    def tijdens(gehoord):
        client.luisteraar.versta = NepLuisteraar(gehoord)
        return client.post("/api/stem/luister?wekwoord=1&kort=1&tijdens=1", content=b"\0\0" * 100).json()
    assert not tijdens("Ultron, quest to obtain food. They grew their own crops.")["gewekt"]  # zo ging het echt mis
    assert tijdens("They grew their own crops. Ultron, stop.")["gewekt"]
    assert tijdens("Ultron, what crops did they grow in Egypt?")["tekst"] == "what crops did they grow in Egypt?"


@pytest.mark.parametrize("gehoord, tekst", [
    ("through the propelling nozzle Ultron tell me about black holes", "tell me about black holes"),
    ("the nozzle Ultron stop", ""), ("something unclear", ""),
])
def test_vraag_na_het_onderbreken(client, gehoord, tekst):
    client.luisteraar.versta = NepLuisteraar(gehoord)
    r = client.post("/api/stem/luister?wekwoord=1&kort=1&tijdens=1&gestopt=1", content=b"\0\0" * 100).json()
    assert (r["gewekt"], r["tekst"]) == (True, tekst)


def test_stop_is_geen_afscheid_en_geen_timer(client):
    assert luister(client, "Ultron, stop listening", True) == {"tekst": "", "gewekt": False, "afscheid": ""}  # zonder hey
    assert luister(client, "Hey Ultron, stop listening", True)["afscheid"]
    assert luister(client, "Stop the timer")["tekst"] == "Stop the timer"


def test_antwoorden_zonder_naam_is_uit_te_zetten(maak_client, wijzig):
    wijzig("antwoord_zonder_naam = aan", "antwoord_zonder_naam = uit")
    assert maak_client().get("/api/stem").json()["antwoord_zonder_naam"] is False


@pytest.mark.parametrize("gehoord, verwacht", [
    ("Ultron, stop. " * 40 + "Ultron, sto", "Ultron, stop."),              # de foto van de eigenaar
    ("stop. " + "Ultron, stop. " * 40 + "Ultron, stop", "stop. Ultron,"),
    ("Ultron, " * 60, "Ultron,"),
    ("Ultron, what time is it? " + "Ultron, stop. " * 30, "Ultron, what time is it?"),
    ("Ultron, stop, stop, stop!", "Ultron, stop,"),
    ("Ultron, stop. Ultron, stop.", "Ultron, stop. Ultron, stop."),
    ("Ultron, call 06 11 11 11 11", "Ultron, call 06 11 11 11 11"),
    ("Ultron, show me a very very big rocket", "Ultron, show me a very very big rocket"),
    ("", ""),
])
def test_vastgelopen_spraakherkenning(gehoord, verwacht):
    assert schoon_gehoord(gehoord) == verwacht


@pytest.mark.parametrize("gehoord", ["Ultron, stop. " * 40 + "Ultron, sto", "stop. " + "Ultron, stop. " * 40 + "Ultron, stop", "Ultron, stop, stop, stop!",
                                     "Ultron, stop. Ultron, stop.", "Hey Ultron, stop. Stop it. Ultron, stop!", "Stop, Ultron", "Okay, enough, Ultron."])
def test_vaak_stop_is_gewoon_stop(maak_client, gehoord):
    client = maak_client()
    client.luisteraar = client.jarvis.stem[0]
    client.luisteraar.reden = lambda: None
    client.luisteraar.versta = lambda geluid: schoon_gehoord(gehoord)
    r = client.post("/api/stem/luister?wekwoord=1&kort=1", content=b"\0\0" * 16000).json()
    assert r["gewekt"] and r["tekst"] == ""
    # ook midden in zijn eigen zin, en als hij je antwoord zonder naam verwacht
    assert client.post("/api/stem/luister", content=b"\0\0" * 16000).json()["tekst"] == ""


@pytest.mark.parametrize("zin", ["stop the car", "Ultron", "", "stop, what time is it", "how do I stop a leak"])
def test_dit_is_geen_stop(zin):
    assert not Wekwoord(["Ultron"]).is_stop(zin)


def test_stop_zonder_naam_tijdens_een_belgesprek_doet_niets(maak_client):
    client = maak_client()
    luisteraar = client.jarvis.stem[0]
    luisteraar.reden, luisteraar.versta = lambda: None, lambda geluid: "Stop, that is so funny"
    assert client.post("/api/stem/luister?wekwoord=1&kort=1", content=b"\0\0" * 16000).json() == {"tekst": "", "gewekt": False, "afscheid": ""}


@pytest.mark.parametrize("gehoord, tekst", [
    ("Yes, please.", "Give me my brief"), ("Good morning. Shall I give you your brief? Yes.", "Give me my brief"), ("Hey Ultron, yes.", "Give me my brief"),
    ("Good morning, shall I give you your brief, yes.", "Give me my brief"), ("Good morning, shall I give you your brief", ""),
    ("Not now.", ""), ("Yeah, I told him that yesterday.", ""), ("Okay.", ""), ("Shall I give you your brief?", "")])
def test_kort_antwoord_als_hij_zelf_begon(client, gehoord, tekst):
    client.jarvis.aanbod.begin("Give me my brief")
    client.jarvis.aanbod.gevraagd()
    uit = luister(client, gehoord, wekwoord=True)
    assert uit["tekst"] == tekst and uit["gewekt"] is bool(tekst)


def test_zonder_aanbod_betekent_ja_niets(client):
    assert not luister(client, "Yes, please.", wekwoord=True)["gewekt"]


def test_kort_antwoord_is_uit_te_zetten(maak_client, wijzig):
    wijzig("antwoord_zonder_naam = aan", "antwoord_zonder_naam = uit")
    client = maak_client()
    client.luisteraar, client.spreker = client.jarvis.stem
    client.luisteraar.pad.parent.mkdir(parents=True)
    client.luisteraar.pad.touch()
    client.jarvis.aanbod.begin("Give me my brief")
    client.jarvis.aanbod.gevraagd()
    assert not luister(client, "Yes, please.", wekwoord=True)["gewekt"]
    assert luister(client, "Yes, Ultron.", wekwoord=True)["tekst"] == "Give me my brief"
