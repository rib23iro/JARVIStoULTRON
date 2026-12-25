import time

import pytest
from conftest import WACHTWOORD

from modules.login import COOKIE, Login
from modules.opslag import Opslag


@pytest.fixture
def login(tmp_path):
    l = Login(Opslag(tmp_path), dagen=1, max_pogingen=3, blokkade_minuten=5)
    l.stel_wachtwoord_in(WACHTWOORD)
    return l


def test_goed_en_fout_wachtwoord(login):
    assert login.log_in("fout")[0] is None
    token, _ = login.log_in(WACHTWOORD)
    assert login.is_geldig(token)
    assert not login.is_geldig("verzonnen")
    login.log_uit(token)
    assert not login.is_geldig(token)


def test_wachtwoord_en_token_staan_niet_leesbaar_opgeslagen(login):
    token, _ = login.log_in(WACHTWOORD)
    inhoud = login.opslag.pad.read_bytes()
    assert WACHTWOORD.encode() not in inhoud
    assert token.encode() not in inhoud


def test_blokkade_na_te_veel_pogingen(login, monkeypatch):
    for _ in range(3):
        login.log_in("fout")
    token, wacht = login.log_in(WACHTWOORD)
    assert token is None and wacht > 0  # ook het goede wachtwoord moet nu wachten
    straks = time.time() + 301
    monkeypatch.setattr(time, "time", lambda: straks)
    assert login.log_in(WACHTWOORD)[0]


def test_nieuw_wachtwoord_logt_iedereen_uit(login):
    token, _ = login.log_in(WACHTWOORD)
    login.stel_wachtwoord_in("een-ander-wachtwoord")
    assert not login.is_geldig(token)
    with pytest.raises(ValueError):
        login.stel_wachtwoord_in("kort")


def test_sessie_verloopt(login, monkeypatch):
    token, _ = login.log_in(WACHTWOORD)
    morgen = time.time() + 86401
    monkeypatch.setattr(time, "time", lambda: morgen)
    assert not login.is_geldig(token)


def test_alles_onder_api_is_dicht_zonder_login(maak_client):
    client = maak_client(ingelogd=False)
    # De callback van Whoop controleert zelf een eenmalige code, zie tests/test_whoop.py.
    open_ = {"/api/login", "/api/ingelogd", "/api/whoop/callback"}
    routes = [r for r in client.app.routes if getattr(r, "path", "").startswith("/api/")]
    assert len(routes) > len(open_)
    for route in routes:
        if route.path in open_:
            continue
        for methode in route.methods:
            pad = route.path.replace("{gesprek_id}", "1")
            assert client.request(methode, pad).status_code == 401, f"{methode} {pad} staat open!"


def test_cookie_is_veilig(maak_client):
    client = maak_client(ingelogd=False)
    gewoon = client.post("/api/login", json={"wachtwoord": WACHTWOORD}).headers["set-cookie"].lower()
    assert "httponly" in gewoon and "samesite=strict" in gewoon and "secure" not in gewoon
    https = client.post(
        "/api/login", json={"wachtwoord": WACHTWOORD}, headers={"x-forwarded-proto": "https"}
    )
    assert "secure" in https.headers["set-cookie"].lower()


def test_vreemde_websites_en_namen_worden_geweigerd(maak_client):
    client = maak_client()
    assert client.post("/api/uitloggen", headers={"origin": "https://kwaad.example"}).status_code == 403
    assert client.get("/api/ingelogd", headers={"host": "kwaad.example"}).status_code == 403
    assert client.post("/api/uitloggen", headers={"origin": "http://localhost"}).status_code == 200
    assert COOKIE not in client.cookies
