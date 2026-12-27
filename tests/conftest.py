"""Gedeelde hulpmiddelen. Tests werken in een tijdelijke map, nooit met echte gegevens."""

import shutil
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "tests"))


@pytest.fixture
def basismap(tmp_path):
    # Vaste proefinstellingen, zodat je config/ vrij kunt aanpassen zonder tests te breken.
    shutil.copytree(PROJECT / "tests" / "proefconfig", tmp_path / "config")
    return tmp_path


@pytest.fixture(autouse=True)
def nep_mac(monkeypatch):
    """Geen enkele test mag aan de echte Mac komen: niets openen, sluiten of harder zetten."""
    import modules.mac
    from nep_mac import NepMac
    monkeypatch.setattr(modules.mac, "Mac", NepMac)
    monkeypatch.setattr("kern.aanwezig.aanwezig", lambda binnen=60: True)


@pytest.fixture
def wijzig(basismap):
    """Past een regel in de tijdelijke instellingen aan."""
    def _wijzig(oud, nieuw):
        pad = basismap / "config" / "instellingen.ini"
        tekst = pad.read_text()
        assert oud in tekst, f"'{oud}' staat niet in instellingen.ini"
        pad.write_text(tekst.replace(oud, nieuw, 1))
    return _wijzig


WACHTWOORD = "proef-wachtwoord"  # bestaat alleen in de tests


@pytest.fixture
def maak_client(basismap):
    """Start een proef-Ultron. Roep wijzig() aan vóór maak_client()."""
    from fastapi.testclient import TestClient

    from kern.jarvis import bouw

    open_clients = []

    def _maak(ingelogd=True):
        jarvis = bouw(basismap)
        jarvis.login.stel_wachtwoord_in(WACHTWOORD)
        client = TestClient(jarvis.app, base_url="http://localhost")
        client.__enter__()
        open_clients.append(client)
        client.jarvis = jarvis

        async def niets(vraag, keuzes, situatie="", met_over=()):
            return None
        if lokaal := jarvis.ai.get("ai_lokaal"):
            lokaal.begrijp = niets  # nooit het echte model; een test kan dit zelf invullen
        if ingelogd:
            assert client.post("/api/login", json={"wachtwoord": WACHTWOORD}).status_code == 200
        return client

    yield _maak
    for client in open_clients:
        client.__exit__(None, None, None)
