"""De agent die feiten onthoudt, zonder echt AI-model en zonder echte prullenmand."""

import zipfile
from datetime import datetime

import pytest

from kern.agenten import Verzoek, rechtzetting
from modules.geheugen import GEHEIM_ANTWOORD, WAT_DAN, Geheugen, vervang
from modules.opslag import Opslag


class Gesprek:
    def __init__(self, map_):
        self.nu, self.weg, self.berichten = datetime(2026, 12, 27, 15, 0), [], []
        self.g = Geheugen(map_, klok=lambda: self.nu, weg=self._weg)
        self.g.herinnering = lambda zin: "REMINDER " + zin

    def _weg(self, pad):
        self.weg.append(pad.name)
        pad.unlink()

    def __call__(self, zin):
        self.berichten.append({"role": "user", "content": zin})
        antwoord = self.g.direct(self.berichten)
        self.berichten.append({"role": "assistant", "content": str(antwoord or "chat")})
        return antwoord

    @property
    def feiten(self):
        return [n.tekst for n in self.g.notities()]


@pytest.fixture
def zeg(tmp_path):
    return Gesprek(tmp_path / "data" / "memory")


def test_een_feit_een_bestand_met_datum(zeg):
    antwoord = zeg("Ultron, remember that my hoodie supplier needs three weeks")
    assert antwoord == "I wrote: My hoodie supplier needs three weeks."
    pad = next(zeg.g.map.iterdir())
    assert pad.name == "2026-12-27 hoodie supplier needs three weeks.txt"
    assert pad.read_text().startswith("My hoodie supplier needs three weeks.\n") and oct(pad.stat().st_mode)[-3:] == "600"
    kaart = str(antwoord.beeld)
    assert pad.name in kaart and "My hoodie supplier needs three weeks." not in kaart
    assert zeg("Remember that my hoodie supplier needs three weeks").startswith("I already have that")


@pytest.mark.parametrize("zin", [
    "No, I said four weeks", "no, four weeks", "it's four weeks", "four weeks, not three weeks", "change it to four weeks", "no, four"])
def test_verbeteren(zeg, zin):
    zeg("Remember that my supplier needs three weeks")
    if zin.startswith("four"):
        zin = "Sorry, " + zin
    assert zeg(zin) == "Corrected. It now says: My supplier needs four weeks."
    assert zeg.feiten == ["My supplier needs four weeks."]


def test_onduidelijke_verbetering_vraagt_de_hele_zin(zeg):
    zeg("Remember that my shop is on Main Street")
    assert zeg("that's wrong") == WAT_DAN
    zeg("What do you remember?")                       # een vraag is geen notitie
    assert zeg.feiten == ["My shop is on Main Street."]
    zeg.nu = datetime(2026, 12, 27, 16, 0)
    zeg("Remember that Sam likes tea")
    assert zeg("wrong") == WAT_DAN
    zeg("Sam likes coffee")
    assert zeg.feiten[0] == "Sam likes coffee." and len(zeg.feiten) == 2


def test_oude_feiten_blijven_en_de_nieuwste_telt(zeg):
    zeg("Remember that my supplier needs three weeks")
    zeg.nu = datetime(2026, 12, 28, 9, 0)
    zeg("change my note about the supplier to four weeks")
    assert zeg.feiten == ["My supplier needs four weeks.", "My supplier needs three weeks."]
    antwoord = zeg("How long does my supplier need?")
    assert "28 December: your supplier needs four weeks." in antwoord
    assert "three weeks" not in antwoord and "three weeks" in str(antwoord.beeld)


def test_verwijderen_vraagt_eerst_en_gaat_naar_de_prullenmand(zeg):
    zeg("Remember that my supplier needs three weeks")
    zeg("Remember that Sam likes tea")
    assert zeg("Forget what I said about the supplier").startswith("Shall I remove this note")
    zeg("no")
    assert len(zeg.feiten) == 2 and not zeg.weg
    zeg("Forget what I said about the supplier")
    assert "Trash" in zeg("yes")
    assert zeg.weg == ["2026-12-27 supplier needs three weeks.txt"] and zeg.feiten == ["Sam likes tea."]
    assert zeg("What do you know about my supplier?").startswith("I removed my note")
    zeg("forget everything you know")
    zeg("what is the weather")                          # geen antwoord op de vraag
    assert zeg("yes") is None and len(zeg.feiten) == 1


def test_kiezen_uit_meer_notities(zeg):
    zeg("Remember that my supplier needs three weeks")
    zeg("Remember that my supplier is called Marco")
    assert zeg("forget what I said about my supplier").endswith("Which one should I remove?")
    assert "Marco" in zeg("the one about Marco")
    zeg("yes")
    assert zeg.feiten == ["My supplier needs three weeks."]


def test_herinnering_of_feit(zeg):
    assert zeg("Remember to call Sam at five") == "REMINDER remind me to call Sam at five"
    assert zeg("Remember that I have to call Sam at five").endswith("or only write it down?")
    assert zeg("remind me") == "REMINDER remind me to call Sam at five"
    assert not zeg.feiten


@pytest.mark.parametrize("zin", [
    "Remember that my password is hunter2", "remember my pin is 4821", "Remember that my card is 4111 1111 1111 1111",
    "Remember that my IBAN is NL91 ABNA 0417 1643 00"])
def test_geen_geheimen(zeg, zin):
    assert zeg(zin) == GEHEIM_ANTWOORD and not zeg.feiten


@pytest.mark.parametrize("zin", [
    "My supplier needs three weeks", "How are you?", "forget it", "save money", "Do you remember my name?", "remember when we talked?",
    "what do you think of my supplier", "remember that rocket? show it again", "Note the difference between cotton and wool?", "never mind"])
def test_schrijft_niets_op_zonder_verzoek(zeg, zin):
    assert zeg(zin) is None and not zeg.feiten


def test_op_een_gok_van_het_model_eerst_vragen(zeg):
    antwoord = zeg.g.begrepen(Verzoek("my supplier is closed in August, keep that in mind", "", []))
    assert antwoord == "Shall I write down: My supplier is closed in August." and not zeg.feiten
    assert zeg.g.begrepen(Verzoek("my supplier is closed in August", "", [])) is None


def test_advies_blijft_een_gesprek_met_de_notitie_erbij(zeg):
    zeg("Remember that my supplier needs three weeks")
    assert zeg("Should I change my supplier?") is None
    assert "your supplier needs three weeks" in zeg.g.voor_model("Should I change my supplier?")
    assert zeg.g.voor_model("Tell me a joke") == ""


def test_tijden_vergelijken_laat_hij_niet_aan_het_model(zeg):
    zeg("Remember that my supplier needs four weeks")
    assert "needs four weeks" in zeg("I want hoodies in the shop in two weeks. Can my supplier make that?")
    assert zeg("Can my supplier do white hoodies?") is None
    assert zeg("Can you plan my next two weeks?") is None


def test_eigen_bestand_en_rare_namen(zeg):
    zeg.g.map.mkdir(parents=True)
    (zeg.g.map / "warehouse.txt").write_text("The warehouse code is blue door.")
    assert "blue door" in zeg("what do you know about the warehouse?")
    zeg("Remember that ../../etc/passwd is a file")
    assert all(p.parent == zeg.g.map for p in zeg.g.map.iterdir()) and len(list(zeg.g.map.iterdir())) == 2


@pytest.mark.parametrize("zin, feit", [
    ("My warehouse is closed on Mondays, don't forget that", "My warehouse is closed on Mondays."),
    ("For future reference, my accountant is called Peter", "My accountant is called Peter."),
    ("Put this in your memory: Lisa handles the returns", "Lisa handles the returns."),
    ("Store the fact that our best seller is the black hoodie", "Our best seller is the black hoodie.")])
def test_andere_manieren_om_het_te_zeggen(zeg, zin, feit):
    zeg(zin)
    assert zeg.feiten == [feit]


def test_vervang():
    assert vervang("Sam pays 40 euros.", "50 euros") == "Sam pays 50 euros"
    assert vervang("Sam likes tea.", "purple") is None


def test_dagelijkse_backup_neemt_notities_mee(tmp_path):
    Opslag(tmp_path)
    (tmp_path / "memory").mkdir()
    (tmp_path / "memory" / "a.txt").write_text("Sam likes tea.")
    o = Opslag(tmp_path)
    (zip_,) = o.backupmap.glob("*.zip")
    assert zipfile.ZipFile(zip_).namelist() == ["a.txt"]


def test_notities_alleen_naar_het_gratis_model(maak_client):
    client, gezien = maak_client(), []

    async def antwoord(systeem, berichten):
        gezien.append(systeem)
        yield "Good."
    client.jarvis.ai["ai_lokaal"].antwoord = antwoord
    zeg = lambda t: client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": t}).text
    assert "I wrote" in zeg("Remember that my supplier needs three weeks")
    zeg("Should I change my supplier?")
    assert "your supplier needs three weeks" in gezien[-1]


def test_valse_bewering():
    assert rechtzetting("I'll remember that your supplier needs three weeks.")
