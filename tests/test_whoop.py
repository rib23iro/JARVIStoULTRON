"""Whoop, met een nagebootste WHOOP. Geen internet en geen echte sleutels."""

import json
import stat
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from modules import whoop
from modules.whoop import NIET_BEWAARD, VRAAG, ADVIESVRAAG


def utc(dagen_geleden=0):
    return (datetime.now(timezone.utc) - timedelta(days=dagen_geleden)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class NepWhoop:
    def __init__(self):
        self.verzoeken, self.herstel, self.fout = [], 64, None
        self.geweigerd = False

    def __call__(self, verzoek: httpx2.Request) -> httpx2.Response:
        self.verzoeken.append(verzoek)
        pad = verzoek.url.path
        if pad.endswith("/oauth2/token"):
            if self.geweigerd:
                return httpx2.Response(400, json={"error": "invalid_grant"})
            nr = len(self.tokenverzoeken())
            return httpx2.Response(200, json={"access_token": f"a{nr}", "refresh_token": f"v{nr}", "expires_in": 3600})
        if pad.endswith("/user/access"):
            return httpx2.Response(204)
        if self.fout:
            return httpx2.Response(self.fout)
        if pad.endswith("/recovery"):
            records = [{"score_state": "SCORED", "created_at": utc(), "score": {
                "recovery_score": self.herstel, "resting_heart_rate": 52.0, "hrv_rmssd_milli": 71.4}}]
        elif pad.endswith("/sleep"):
            slaap = {"score_state": "SCORED", "end": utc(), "nap": False, "score": {
                "sleep_performance_percentage": 85.0, "stage_summary": {
                    "total_in_bed_time_milli": 8 * 3600_000, "total_awake_time_milli": 48 * 60_000}}}
            records = [{**slaap, "nap": True}, slaap]
        else:
            records = [{"score_state": "SCORED", "start": utc(), "score": {"strain": 8.43}}]
        return httpx2.Response(200, json={"records": records})

    def tokenverzoeken(self):
        return [v for v in self.verzoeken if v.url.path.endswith("/oauth2/token")]


@pytest.fixture
def nep(monkeypatch):
    nep, echt = NepWhoop(), whoop.start
    monkeypatch.setattr(whoop, "start", lambda jarvis: echt(jarvis, transport=httpx2.MockTransport(nep)))
    return nep


@pytest.fixture
def client(nep, basismap, maak_client):
    (basismap / ".env").write_text("WHOOP_CLIENT_ID=proef-id\nWHOOP_CLIENT_SECRET=proef-geheim\n")
    return maak_client()


def koppel(client):
    r = client.get("/api/whoop/koppel", follow_redirects=False)
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    return client.get(f"/api/whoop/callback?code=abc&state={state}")


def vraag(client, tekst):
    r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst})
    delen = [json.loads(x) for x in r.text.splitlines()]
    gesprek = delen[0]["gesprek"]["id"]
    bewaard = client.get(f"/api/gesprekken/{gesprek}").json()["berichten"][-1]["tekst"]
    vraag.kaart = json.dumps(next((d["beeld"] for d in delen if "beeld" in d), None))
    return "".join(d.get("stuk", "") for d in delen), bewaard


def paneel(client):
    return next(p for p in client.get("/api/info").json()["panelen"] if p["naam"] == "whoop")


def test_koppelen_vraagt_alleen_leesrechten(client, basismap):
    r = client.get("/api/whoop/koppel", follow_redirects=False)
    q = parse_qs(urlsplit(r.headers["location"]).query)
    assert q["scope"] == ["offline read:recovery read:sleep read:cycles"]
    assert len(q["state"][0]) == 8 and q["client_id"] == ["proef-id"]
    assert "proef-geheim" not in r.headers["location"]


def test_na_koppelen_staat_alleen_de_sleutel_op_schijf(client, nep, basismap):
    assert paneel(client)["regels"][0]["link"] == "/api/whoop/koppel"
    assert "Whoop is connected" in koppel(client).text
    bestand = basismap / "data" / "whoop.json"
    assert stat.S_IMODE(bestand.stat().st_mode) == 0o600
    body = parse_qs(nep.tokenverzoeken()[0].content.decode())
    assert body["grant_type"] == ["authorization_code"] and body["client_secret"] == ["proef-geheim"]


def test_callback_zonder_eigen_verzoek_doet_niets(client, nep, basismap):
    assert client.get("/api/whoop/callback?code=abc&state=verzonne").status_code == 400
    assert not nep.verzoeken and not (basismap / "data" / "whoop.json").exists()


def test_state_werkt_maar_een_keer(client, nep):
    r = client.get("/api/whoop/koppel", follow_redirects=False)
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    client.cookies.clear()  # zo komt de browser terug van WHOOP
    assert client.get(f"/api/whoop/callback?code=abc&state={state}").status_code == 200
    assert client.get(f"/api/whoop/callback?code=abc&state={state}").status_code == 400


def test_antwoord_wordt_niet_bewaard(client):
    koppel(client)
    antwoord, bewaard = vraag(client, "Ultron, what's my recovery?")
    assert antwoord.startswith("Your recovery is 64 percent") and "52" not in antwoord
    kaart = vraag.kaart
    assert "52 beats" in kaart and "71 milliseconds" in kaart and "64" not in kaart
    assert not client.jarvis.scherm.beelden and "64" not in client.jarvis.scherm.situatie([{"role": "user", "content": "x"}])
    assert bewaard == NIET_BEWAARD


def test_slaap_en_inspanning(client):
    koppel(client)
    assert "7 hours and 12 minutes" in vraag(client, "How did I sleep?")[0]
    assert "strain is 8.4 out of 21" in vraag(client, "What is my strain today?")[0]
    alles = vraag(client, "Whoop")[0]
    assert "Recovery" in alles and "slept" in alles and "strain" in alles
    assert "do not give health advice" in vraag(client, "Why is my recovery low?")[0]


def test_paneel_toont_meters_en_onthoudt_ze_even(client, nep):
    koppel(client)
    regels = paneel(client)["regels"]
    assert [(r["naam"], r["waarde"]) for r in regels] == [("Recovery", "64%"), ("Sleep", "85%"), ("Strain", "8.4")]
    aantal = len(nep.verzoeken)
    paneel(client)
    vraag(client, "What is my recovery?")
    assert len(nep.verzoeken) == aantal


def test_sleutel_wordt_vernieuwd(client, nep, basismap):
    koppel(client)
    bestand = basismap / "data" / "whoop.json"
    bestand.write_text(json.dumps({"toegang": "oud", "vernieuw": "v-oud", "tot": 0}))
    assert "64 percent" in vraag(client, "What is my recovery?")[0]
    body = parse_qs(nep.tokenverzoeken()[-1].content.decode())
    assert body["grant_type"] == ["refresh_token"] and body["refresh_token"] == ["v-oud"]
    assert json.loads(bestand.read_text())["vernieuw"] == "v2"


def test_ingetrokken_toegang_vraagt_opnieuw_koppelen(client, nep, basismap):
    koppel(client)
    (basismap / "data" / "whoop.json").write_text(json.dumps({"toegang": "x", "vernieuw": "y", "tot": 0}))
    nep.geweigerd = True
    assert "Connect Whoop again" in vraag(client, "What is my recovery?")[0]
    client.jarvis.whoop._cache = None
    assert paneel(client)["regels"][0]["link"] == "/api/whoop/koppel"


@pytest.mark.parametrize("status,tekst", [(500, "Try again in a minute"), (429, "too many requests")])
def test_storing_geeft_geen_verzonnen_cijfers(client, nep, status, tekst):
    koppel(client)
    nep.fout = status
    assert tekst in vraag(client, "What is my recovery?")[0]
    assert all(r["deel"] is None for r in paneel(client)["regels"])


def test_ontkoppelen(client, nep, basismap):
    koppel(client)
    assert "disconnected" in vraag(client, "Ultron, disconnect my Whoop")[0]
    assert not (basismap / "data" / "whoop.json").exists()
    assert nep.verzoeken[-1].method == "DELETE"


def test_zonder_sleutels(nep, maak_client):
    client = maak_client()
    assert "not connected" in vraag(client, "What is my recovery?")[0]
    assert paneel(client)["regels"][0]["naam"] == "Keys missing"
    assert client.get("/api/whoop/koppel").status_code == 400


def test_uitzetten(nep, wijzig, maak_client):
    wijzig("whoop = aan", "whoop = uit")
    client = maak_client()
    assert "Whoop" in client.get("/api/info").json()["nog_niet_gekoppeld"]


@pytest.mark.parametrize("tekst", [
    "What's my recovery?", "Ultron, how did I sleep?", "what is my strain", "Show me my HRV", "recovery",
    "How recovered am I?", "Wat is mijn herstel?", "Hoe heb ik geslapen?", "How much did I sleep last night?"])
def test_herkent_vragen(tekst):
    assert VRAAG.search(tekst) and not ADVIESVRAAG.search(tekst)


@pytest.mark.parametrize("tekst", [
    "How can I improve my sleep?", "Write a poem about sleep", "What is recovery in marketing?",
    "Give me ideas for a sleep collection", "What is my schedule?"])
def test_laat_gewone_vragen_met_rust(tekst):
    assert not VRAAG.search(tekst) or ADVIESVRAAG.search(tekst)
