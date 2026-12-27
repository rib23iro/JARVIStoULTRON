"""De Mac bedienen, altijd met een nagebootste Mac (zie nep_mac.py)."""

import asyncio

import pytest
from nep_mac import NepMac

from kern.agenten import Kaart, Verzoek, rechtzetting
from kern.ongedaan import Ongedaan
from modules.mac import Bediening, getal


class Gesprek:
    def __init__(self):
        self.mac, self.berichten = NepMac(), []
        self.b = Bediening(self.mac, Ongedaan(), wacht=0)

    def __call__(self, zin):
        self.berichten.append({"role": "user", "content": zin})
        a = asyncio.run(self.b.direct(self.berichten))
        self.berichten.append({"role": "assistant", "content": str(a or "chat")})
        return a


@pytest.fixture
def zeg():
    return Gesprek()


@pytest.mark.parametrize("zin, stand", [
    ("Volume to 30", 30), ("Ultron, set the volume to 45 percent, please", 45), ("turn the volume up to sixty five", 65), ("volume 20%", 20),
    ("turn it down to 25", 25), ("max volume to 100", 38), ("louder", 50), ("a bit louder please", 44), ("Turn it up a bit", 44), ("turn the volume down", 26),
    ("make it quieter", 26), ("volume up", 50), ("lower the volume by 10", 28), ("volume to half", 50), ("Can you turn it down a little?", 32), ("much louder", 63), ("I can barely hear you", 50)])
def test_volume(zeg, zin, stand):
    zeg(zin)
    assert zeg.mac.stand == (stand, False)


def test_dempen_en_ongedaan(zeg):
    assert zeg("mute") == "Muted." and zeg.mac.stand == (38, True)
    assert zeg("mute the sound").startswith("It is already")
    assert zeg("undo that") == "Undone. The volume is back at 38." and zeg.mac.stand == (38, False)
    assert zeg("undo") == "There is nothing for me to undo."
    assert zeg("what's the volume?") == "The volume is at 38."


def test_zegt_eerlijk_dat_het_niet_lukte(zeg):
    zeg.mac.kapot = {"volume", "com.spotify.client"}
    assert "did not change" in zeg("volume to 80")
    assert "do not see it" in zeg("open Spotify")
    zeg.mac.stand = None
    assert "cannot change" in zeg("louder")
    assert not len(zeg.b.ongedaan)


@pytest.mark.parametrize("zin, app", [
    ("Open Spotify", "Spotify"), ("Ultron, can you open Chrome for me?", "Google Chrome"), ("launch the calculator", "Rekenmachine"),
    ("open the Word app", "Microsoft Word"), ("fire up photo booth", "Photo Booth"), ("open calendar", "Agenda")])
def test_openen(zeg, zin, app):
    assert zeg(zin) == f"{app} is open." and app in zeg.mac.open_namen
    zeg("undo that")
    zeg("yes")                                           # bij een browser vraagt hij het eerst
    assert app not in zeg.mac.open_namen


def test_al_open_blijft_open_na_ongedaan(zeg):
    assert "already open" in zeg("open notes")
    zeg("undo that")
    assert "Notities" in zeg.mac.open_namen


def test_onduidelijke_naam(zeg):
    assert zeg("open football manager") == "Which one should I open: Football Manager 26 or Football Manager 27?"
    assert zeg("Football Manager 27") == "Football Manager 27 is open."
    assert zeg("open spotifi") == "Do you mean Spotify?"
    zeg("yes")
    assert "Spotify" in zeg.mac.open_namen
    assert "cannot find an app called Photoshop" in zeg("open Photoshop")


def test_sluiten_en_weer_openen(zeg):
    assert zeg("close Notes") == "Notities is closed."
    assert zeg("undo that") == "Undone. Notities is open again." and "Notities" in zeg.mac.open_namen
    assert zeg("close Spotify") == "Spotify is not open."


def test_onbewaard_werk_wordt_nooit_geforceerd(zeg):
    zeg.mac.koppig = {"com.apple.Notes"}
    assert "still open" in zeg("quit notes") and "Notities" in zeg.mac.open_namen and not len(zeg.b.ongedaan)


def test_bellen_vraagt_altijd_eerst(zeg):
    assert zeg("close Safari") == "You might be in a call. Shall I close Safari?"
    zeg("no")
    assert "Safari" in zeg.mac.open_namen
    zeg("close Safari")
    zeg("what a day")
    zeg("yes")
    assert "Safari" in zeg.mac.open_namen
    zeg("close Safari and Notes")
    assert {"Safari", "Notities"} <= zeg.mac.open_namen
    zeg("yes")
    assert not {"Safari", "Notities"} & zeg.mac.open_namen
    zeg("undo that")
    assert {"Safari", "Notities"} <= zeg.mac.open_namen


@pytest.mark.parametrize("zin", ["close Finder", "close Ultron", "quit Terminal", "close yourself"])
def test_nooit_sluiten(zeg, zin):
    voor = zeg.mac.open_namen
    assert zeg(zin)
    zeg("yes")
    assert zeg.mac.open_namen == voor


def test_alles_behalve(zeg):
    zeg("open Spotify")
    assert "have not closed anything" in zeg("close everything except Banana")
    vraag = zeg("Close everything except Spotify")
    assert isinstance(vraag, Kaart) and len(vraag.beeld["stappen"]) == 2 and "Safari" in zeg.mac.open_namen
    zeg("yes")
    assert zeg.mac.open_namen == {"Spotify", "Finder", "Terminal", "Ultron"}
    zeg("undo that")
    assert {"Safari", "Notities"} <= zeg.mac.open_namen


def test_twee_dingen_tegelijk(zeg):
    assert zeg("Open Spotify and set the volume to 30") == "Spotify is open. The volume is now 30."
    zeg("undo that")
    assert zeg.mac.stand == (38, False) and "Spotify" in zeg.mac.open_namen


@pytest.mark.parametrize("zin", [
    "I'm closing the shop early", "I open the shop at nine", "open the shop at nine", "close it", "close the screen", "open my notes", "start the clock",
    "start a timer", "What is the volume of a sphere?", "our sales volume is up to 30", "close to my house", "open to ideas", "is Spotify any good?",
    "should I close my shop on Sunday?", "that music is loud", "close the deal", "go back", "put it back on", "mute colours look good", "What does Discord cost?"])
def test_doet_niets(zeg, zin):
    voor = zeg.mac.open_namen
    assert zeg(zin) is None
    assert zeg.mac.open_namen == voor and not zeg.mac.gezet


def test_gok_van_het_model_vraagt_eerst(zeg):
    v = lambda z: Verzoek(z, "", [])
    assert asyncio.run(zeg.b.begrepen_sluit(v("I'm done with Notes, get rid of it"))) == "Shall I close Notities?"
    assert asyncio.run(zeg.b.begrepen_sluit(v("I'm closing the shop early"))) is None
    assert asyncio.run(zeg.b.begrepen_open(v("I need Spotify right now"))) == "Shall I open Spotify?"
    assert zeg.mac.open_namen == {"Finder", "Safari", "Notities", "Terminal", "Ultron"}
    assert zeg.b.begrepen_volume(v("I can barely hear you")) == "The volume is now 50."
    assert zeg.b.begrepen_volume(v("the sound quality of vinyl is nice")) is None


def test_getal():
    assert [getal(x) for x in ("30", "sixty-five", "a hundred", "banana", "twenty")] == [30, 65, 100, None, 20]


def test_ongedaan_voor_notities_en_herinneringen(maak_client):
    client = maak_client()
    j = client.jarvis
    j.geheugen._weg = lambda pad: pad.unlink()

    def zeg(tekst, gesprek=[None]):
        import json
        r = [json.loads(x) for x in client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, "gesprek_id": gesprek[0]}).text.splitlines()]
        gesprek[0] = r[0]["gesprek"]["id"]
        return "".join(d.get("stuk", "") for d in r)
    feiten = lambda: [n.tekst for n in j.geheugen.notities()]
    zeg("Remember that my supplier needs three weeks")
    zeg("no, four weeks")
    assert "three weeks" in zeg("undo that") and feiten() == ["My supplier needs three weeks."]
    zeg("undo that")
    assert not feiten()
    zeg("Remember that Sam likes tea")
    zeg("forget what I said about Sam")
    zeg("yes")
    assert not feiten() and "back" in zeg("undo that") and feiten() == ["Sam likes tea."]
    zeg("Remind me tomorrow at nine to call Sam")
    zeg("Cancel the reminder to call Sam")
    assert not j.herinneringen.komend()
    zeg("undo that")
    assert len(j.herinneringen.komend()) == 1
    assert "What can" not in zeg("undo that")


def test_valse_beweringen():
    assert rechtzetting("I've opened Spotify for you.") and rechtzetting("I have closed the app.")
    assert not rechtzetting("I'm open to that idea.") and not rechtzetting("I would open with a joke.")
