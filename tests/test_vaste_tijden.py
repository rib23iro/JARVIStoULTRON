"""Vaste tijden, stille uren en de briefing, met een nagebootste klok. Zondag 27 december 2026, 15:00, tenzij anders."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest

from kern.aanbod import Aanbod
from modules.briefing import Deel
from modules.vaste_tijden import dagzin, vind_dagen


class Dag:
    """Een proef-Ultron waarvan je de klok zelf verzet."""

    def __init__(self, client):
        self.client, self.j = client, client.jarvis
        self.h, self.v, self.b = self.j.herinneringen, self.j.vaste_tijden, self.j.briefing
        self.hier, self.gesprek, self.kaart, self.bron = True, None, None, ""
        self.klok = lambda: self.nu
        self.zet("2026-12-27 15:00")
        self.h.klok = self.v.klok = self.klok
        self.v.aanwezig = lambda: self.hier

    def zet(self, moment):
        self.nu = datetime.fromisoformat(moment)

    def __call__(self, tekst):
        r = self.client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, "gesprek_id": self.gesprek})
        delen = [json.loads(x) for x in r.text.splitlines()]
        self.gesprek = delen[0]["gesprek"]["id"]
        self.kaart = next((d["beeld"] for d in delen if "beeld" in d), None)
        self.bron = next((d["bron"] for d in delen if "bron" in d), "")
        return "".join(d.get("stuk", "") for d in delen)

    def hoort(self):
        """Wat hij nu hardop zegt."""
        return [r["tekst"] for r in self.h.te_zeggen() + self.v.verlopen()]

    @property
    def scherm(self):
        return [r["tekst"] for r in self.h.ongezien()]


@pytest.fixture
def dag(maak_client, monkeypatch):
    # De achtergrondtaken kijken alleen bij het starten; anders zijn ze de test soms voor.
    for module in ("herinneringen", "vaste_tijden"):
        monkeypatch.setattr(f"modules.{module}.ELKE_SECONDEN", 3600)
    monkeypatch.setattr("modules.briefing.KIJK_ELKE", 3600)
    client = maak_client()

    async def antwoord(systeem, berichten):
        yield "chat"
    client.jarvis.ai["ai_lokaal"].antwoord = antwoord
    return Dag(client)


# ---------- Vaste tijden ----------
@pytest.mark.parametrize("zin, wat, dagen, tijd", [
    ("Every weekday at four, remind me to pack orders", "pack orders", "01234", "16:00"),
    ("Remind me every day at nine to drink water", "drink water", "0123456", "09:00"),
    ("Remind me to check the stock every Monday and Thursday at half past ten", "check the stock", "03", "10:30"),
    ("Ultron, can you remind me every morning at eight to stretch?", "stretch", "0123456", "08:00"),
    ("remind me every evening to lock the door", "lock the door", "0123456", "20:00"),
    ("Wake me up every weekday at seven", "time to wake up", "01234", "07:00"),
    ("On Fridays at 5 pm remind me to post the new drop", "post the new drop", "4", "17:00"),
    ("Remind me at weekends at eleven to call my mum", "call my mum", "56", "11:00"),
    ("remind me every day except Sunday at 9:15 to ship orders", "ship orders", "012345", "09:15"),
    ("Set an alarm every Tuesday night at ten", "this is your alarm", "1", "22:00")])
def test_zetten(dag, zin, wat, dagen, tijd):
    antwoord = dag(zin)
    assert antwoord.startswith("Very good. I will remind you"), antwoord
    (rij,) = dag.v.rijen()
    assert (rij["tekst"], rij["dagen"], rij["tijd"]) == (wat, dagen, tijd)
    assert "not remind" in dag("undo that") and not dag.v.rijen()


@pytest.mark.parametrize("zin", ["Remind me every other day at five to drink water", "remind me every 20 minutes to stand up",
                                 "Remind me every month to pay rent", "remind me every week to clean"])
def test_wat_niet_kan_zegt_hij_eerlijk(dag, zin):
    assert "not set anything" in dag(zin) and not dag.v.rijen() and not dag.h.komend()


def test_vraagt_door_als_de_tijd_ontbreekt(dag):
    assert dag("Remind me every day to drink water") == "When should I remind you?"
    assert "every day at 09:00: drink water" in dag("at nine")


@pytest.mark.parametrize("zin", ["I drink coffee every day", "Every Monday I feel tired", "What should I post every day?", "Do people remind you every day?",
                                 "my shop is closed on Sundays"])
def test_geen_vaste_tijd(dag, zin):
    assert dag(zin) == "chat" and not dag.v.rijen()


def test_gaat_elke_werkdag_af_en_niet_in_het_weekend(dag):
    dag("Every weekday at four, remind me to pack orders")
    dag.zet("2026-12-27 16:00")                         # zondag
    assert dag.hoort() == []
    dag.zet("2026-12-28 15:59")
    assert dag.hoort() == []
    dag.zet("2026-12-28 16:00")
    assert dag.hoort() == ["pack orders"] and dag.hoort() == []
    dag.zet("2026-12-29 16:01")
    assert dag.hoort() == ["pack orders"] and dag.scherm == ["pack orders"]   # de oude melding vervalt


def test_vandaag_al_voorbij_telt_pas_morgen(dag):
    dag("Remind me every day at nine to drink water")
    assert dag.hoort() == []
    dag.zet("2026-12-28 09:00")
    assert dag.hoort() == ["drink water"]


def test_mac_sliep(dag):
    dag("Remind me every day at nine to drink water")
    dag.zet("2026-12-28 09:40")
    dag.hier = False                                    # even wakker geworden, maar je bent er niet
    assert dag.hoort() == [] and dag.scherm == []
    dag.hier = True
    assert dag.hoort() == ["drink water"]
    dag.zet("2026-12-31 11:00")                         # drie dagen dicht, meer dan een uur te laat
    assert dag.hoort() == [] and dag.scherm == ["drink water"]


def test_lijst_en_stoppen(dag):
    assert "no set times" in dag("What are my set times?")
    dag("Every weekday at four, remind me to pack orders")
    assert "on weekdays at 16:00, pack orders" in dag("What are my set times?")
    dag("Remind me every Sunday at ten to call my mum")
    assert dag("what repeats?") == "You have 2 set times. The next one is tomorrow at 16:00."
    assert {"kop": "Every Sunday at 10:00", "tekst": "call your mum"} in dag.kaart["stappen"]
    dag("Remind me tomorrow at five to call Sam")
    assert "1 reminder, and 2 that repeat" in dag("What are my reminders?") and len(dag.kaart["stappen"]) == 3
    assert dag("Stop the one about packing orders") == "Shall I stop reminding you on weekdays at 16:00: pack orders?"
    dag("no")
    assert len(dag.v.rijen()) == 2
    dag("Cancel the reminder about packing the orders")
    assert "will not remind" in dag("yes") and [r["tekst"] for r in dag.v.rijen()] == ["call my mum"]
    dag("undo that")
    assert len(dag.v.rijen()) == 2
    assert "ones that repeat are still on" in dag("Cancel all my reminders")
    assert not dag.h.komend() and len(dag.v.rijen()) == 2
    assert dag("I don't want the packing reminder every day anymore").startswith("Shall I stop reminding you on weekdays")
    dag("no")
    assert dag("stop the music") == "chat" and dag("I don't want the blue hoodie") == "chat"


def test_eenmalig_gaat_voor_als_dat_beter_past(dag):
    dag("Remind me every day at nine to drink water")
    dag("Remind me tomorrow at five to call Sam")
    assert "cancelled the reminder" in dag("Cancel the reminder to call Sam") and len(dag.v.rijen()) == 1


def test_gok_van_het_model_vraagt_eerst(dag):
    async def kiest(vraag, keuzes, situatie="", met_over=()):
        return ("set_reminder", "pack orders") if "set_reminder" in keuzes else None
    dag.j.ai["ai_lokaal"].begrijp = kiest
    assert dag("I have to pack orders every weekday at four") == "Shall I remind you on weekdays at 16:00: pack orders?"
    assert not dag.v.rijen()
    dag("yes")
    assert len(dag.v.rijen()) == 1


def test_dagen():
    assert vind_dagen("every weekday morning at eight") == ("01234", "in the morning at eight")
    assert [dagzin(d) for d in ("0123456", "01234", "56", "02", "024")] == [
        "every day", "on weekdays", "at weekends", "every Monday and Wednesday", "every Monday, Wednesday and Friday"]


# ---------- Stille uren ----------
@pytest.mark.parametrize("zin, van, tot", [
    ("Quiet hours from eleven to seven", "23:00", "07:00"), ("set my quiet hours to 10 pm until 6:30 am", "22:00", "06:30"),
    ("change quiet hours to 23:30 - 9:00", "23:30", "09:00"), ("make my quiet hours start at ten thirty", "22:30", "08:00"),
    ("quiet hours until nine", "22:00", "09:00"), ("quiet hours between midnight and eight in the morning", "00:00", "08:00"),
    ("can you make it quiet from nine to six", "21:00", "06:00")])
def test_stille_uren_zetten(dag, zin, van, tot):
    assert f"from {van} to {tot}" in dag(zin), dag.v.stilte.zin()
    assert dag("undo that") == "Undone. Your quiet hours are from 22:00 to 08:00."


def test_stille_uren_uit_en_aan(dag):
    assert "22:00 to 08:00" in dag("what are my quiet hours?")
    assert "off" in dag("turn off quiet hours") and dag.v.stilte.grenzen is None
    assert "already off" in dag("no quiet hours please")
    dag("turn quiet hours back on")
    assert dag.v.stilte.zin() == "22:00 to 08:00"
    assert dag("quiet hours are important for sleep, right") != "" and dag.v.stilte.zin() == "22:00 to 08:00"


def test_in_stille_uren_alleen_wat_je_zelf_op_die_tijd_zette(dag):
    assert "inside your quiet hours" in dag("Remind me every day at 23:00 to go to bed")
    dag("Remind me today at 23:00 to take out the bins")
    dag("Remind me today at 21:00 to call Sam")
    dag.zet("2026-12-27 23:00")                         # de Mac sliep vanaf negen uur
    assert dag.hoort() == ["take out the bins"]
    assert set(dag.scherm) == {"go to bed", "take out the bins", "call Sam"}


@pytest.mark.parametrize("zin, tot", [
    ("Be quiet for two hours", "17:00"), ("don't disturb me until five", "17:00"), ("Ultron, please stay silent for 45 minutes", "15:45"),
    ("do not disturb me for an hour and a half", "16:30"), ("leave me alone for a while", "16:00"), ("be quiet until I say so", "03:00")])
def test_even_stil(dag, zin, tot):
    assert f"{tot}." in dag(zin)
    assert f"{dag.v.stilte.tijdelijk(dag.nu):%H:%M}" == tot
    assert "speak up again" in dag("you can talk again") and not dag.v.stilte.nu(dag.nu)


def test_even_stil_bewaart_het_voor_daarna(dag):
    dag("Remind me every day at 15:30 to drink water")
    dag("Remind me at 16:00 to call Sam")
    dag("Remind me at 16:10 to ship the parcel")
    dag("Be quiet for two hours")
    for tijd in ("15:30", "16:00", "16:10"):
        dag.zet(f"2026-12-27 {tijd}")
        assert dag.hoort() == []
    assert dag.scherm == ["drink water", "call Sam", "ship the parcel"]
    dag.h.gezien(next(r["id"] for r in dag.h.ongezien() if r["tekst"] == "call Sam"))   # 'Got it' geklikt
    dag.zet("2026-12-27 17:00")
    assert sorted(dag.hoort()) == ["drink water", "ship the parcel"] and dag.hoort() == []


def test_gewoon_stil_zijn_is_iets_anders(dag):
    for zin in ("be quiet", "it was quiet in the shop", "I need some quiet time ideas for my kids"):
        dag(zin)
    assert not dag.v.stilte.nu(dag.nu)


# ---------- Briefing ----------
def whoop(dag, slaap=True, herstel=True, dagen=0):
    d = (dag.nu - timedelta(days=dagen)).date()

    async def cijfers():
        return {"slaap": {"minuten": 432, "procent": 85, "dag": d} if slaap else None,
                "herstel": {"procent": 64, "hartslag": 52, "hrv": 71, "dag": d} if herstel else None, "inspanning": None}
    dag.j.whoop.gekoppeld, dag.j.whoop.cijfers = (lambda: True), cijfers


def bewaard(dag):
    return dag.client.get(f"/api/gesprekken/{dag.gesprek}").json()["berichten"][-1]["tekst"]


def test_briefing_met_alles(dag):
    dag("Remind me every weekday at four to pack orders")
    dag("Remind me tomorrow at eleven to call the printer")
    dag("Remind me tomorrow at eight to email Marco")
    dag.zet("2026-12-28 08:00")
    dag.hoort()
    dag.zet("2026-12-28 09:00")
    whoop(dag)
    tekst = dag("Brief me")
    assert tekst == ("You slept 7 hours and 12 minutes, and your recovery is 64 percent. You have two reminders today, the first at 11:00. "
                     "Still open from earlier today: email Marco.")
    kaart = json.dumps(dag.kaart)
    assert "71 milliseconds" in kaart and "85%" in kaart and "pack orders" in kaart and "64" not in kaart and "7 hours" not in kaart
    assert "64" not in bewaard(dag) and "7 hours" not in bewaard(dag) and "two reminders" in bewaard(dag)
    assert not dag.j.scherm.beelden
    assert "cleared" in dag("I did that already") and dag.scherm == []


def test_briefing_zonder_whoop_en_zonder_herinneringen(dag):
    assert dag("What's my day looking like?") == "You have no reminders for the rest of today."
    dag.zet("2026-12-28 09:00")
    whoop(dag, dagen=1)                                 # nog niets van vannacht: geen oude cijfers voorlezen
    assert dag("catch me up").startswith("WHOOP has no sleep for last night yet.")


def test_kapot_onderdeel_houdt_de_rest_niet_tegen(dag):
    async def stuk(nu):
        raise ValueError("kapot")

    async def omzet(nu):
        return Deel("You sold three hoodies yesterday.", [("Black hoodie", "3 sold")])
    dag.j.brief_delen |= {"calendar": (20, stuk), "sales": (30, omzet)}
    assert dag("brief me").startswith("You sold three hoodies yesterday. You have no reminders")
    assert {"kop": "Calendar", "tekst": "Could not be read just now"} in dag.kaart["stappen"]


@pytest.mark.parametrize("zin, tijd", [("Give me my brief at nine", "09:00"), ("move my morning brief to 7:30 am", "07:30"), ("brief me at ten in the morning", "10:00"),
                                       ("offer my brief from half past eight", "08:30"), ("set the briefing to five pm", "17:00")])
def test_tijd_van_de_briefing(dag, zin, tijd):
    dag(zin)
    assert dag.v.waarde("brief_tijd") == tijd
    dag("undo that")
    assert dag.v.waarde("brief_tijd") == "uit"          # zo staat het in de proefinstellingen


def test_briefing_in_stille_uren_waarschuwt(dag):
    assert "08:00 at the earliest" in dag("Give me my brief at seven")
    dag("I don't want the morning brief anymore")
    assert dag.v.waarde("brief_tijd") == "uit"
    assert "from 08:00" in dag("turn my brief back on")


def test_wanneer_hij_zelf_begint(dag):
    dag("Give me my brief at eight")
    uitkomst = {}
    for tijd in ("28 07:59", "28 08:00", "28 11:59", "28 12:00", "28 23:00"):
        dag.zet(f"2026-12-{tijd}")
        uitkomst[tijd] = dag.b.mag_nu()
    assert list(uitkomst.values()) == [False, True, True, False, False]
    dag.zet("2026-12-28 08:30")
    dag("be quiet for an hour")
    assert not dag.b.mag_nu()
    dag("you can talk again")
    assert dag.b.aanbod() == "Good morning. Shall I give you your brief?"
    assert not dag.b.mag_nu()                           # één keer per dag
    dag.zet("2026-12-29 08:30")
    assert dag.b.mag_nu()
    dag("brief me")
    assert not dag.b.mag_nu()                           # zelf gevraagd telt ook


def test_goedemorgen(dag):
    dag("Give me my brief at eight")
    assert dag("Good morning") == "chat"                # het is middag
    dag.zet("2026-12-28 08:30")
    assert dag("Good morning, Ultron") == "Good morning. Shall I give you your brief?"
    assert dag("yes please") == "You have no reminders today."
    assert dag("Good morning") == "chat"


class NepStem:
    def __init__(self):
        self.gezegd = []

    def reden(self):
        return ""

    def hardop(self, tekst):
        self.gezegd.append(tekst)


def test_hij_biedt_hem_zelf_aan(dag):
    spreker = NepStem()
    dag.j.stem = (None, spreker)
    dag("Give me my brief at eight")
    dag.zet("2026-12-28 08:05")
    dag.hier = False
    assert not asyncio.run(dag.b.bied_aan()) and not spreker.gezegd
    dag.hier = True
    with dag.j.opslag.verbinding() as db:               # je bent net met hem in gesprek
        db.execute("UPDATE berichten SET tijd = '2026-12-28T08:04:30'")
    assert not asyncio.run(dag.b.bied_aan())
    dag.zet("2026-12-28 08:10")
    assert asyncio.run(dag.b.bied_aan()) and spreker.gezegd == ["Good morning. Shall I give you your brief?"]
    assert dag.j.aanbod.actief() and not asyncio.run(dag.b.bied_aan())


@pytest.mark.parametrize("tekst, uitkomst", [
    ("yes", "BRIEF"), ("Yes, please.", "BRIEF"), ("sure, go ahead", "BRIEF"), ("No, thanks.", ""), ("not now", ""),
    ("okay", None), ("right", None), ("yes I told him the price", None), ("no way, he said that", None), ("", None)])
def test_alleen_een_duidelijk_ja(tekst, uitkomst):
    a = Aanbod(klok=lambda: 100.0)
    a.begin("BRIEF")
    a.gevraagd()
    assert a.antwoord(tekst) == uitkomst
    assert a.actief() is (uitkomst is None)


def test_ja_telt_maar_even():
    t = [100.0]
    a = Aanbod(klok=lambda: t[0])
    assert not a.actief()
    a.begin("BRIEF")
    a.gevraagd()
    t[0] = 112.0
    assert not a.actief() and a.actief(seconden=3)      # je begon op tijd te praten


def test_lukt_praten_niet_dan_wacht_hij_ook_niet_op_ja(dag):
    class Kapot(NepStem):
        def hardop(self, tekst):
            raise RuntimeError("geen geluid")
    dag.j.stem = (None, Kapot())
    dag("Give me my brief at eight")
    dag.zet("2026-12-28 08:05")
    with dag.j.opslag.verbinding() as db:
        db.execute("UPDATE berichten SET tijd = '2026-12-27T08:00:00'")
    with pytest.raises(RuntimeError):
        asyncio.run(dag.b.bied_aan())
    assert not dag.j.aanbod.actief()


@pytest.mark.parametrize("stil, slot, hier", [(5, "No", True), (300, "No", False), (5, "Yes", False), (None, "No", False)])
def test_achter_de_mac(monkeypatch, stil, slot, hier):
    monkeypatch.undo()                                  # de echte functie, met een nagebootste Mac
    from kern import aanwezig
    monkeypatch.setattr(aanwezig, "_ioreg", lambda *wat: f'"HIDIdleTime" = {stil * 10**9}' if stil and "IOHIDSystem" in wat else f'"IOConsoleLocked" = {slot}')
    assert aanwezig.aanwezig() is hier


def test_whoop_cijfers_gaan_niet_naar_het_model(dag):
    gezien = []

    async def antwoord(systeem, berichten):
        gezien.append(systeem + json.dumps(berichten))
        yield "chat"
    dag.j.ai["ai_lokaal"].antwoord = antwoord
    whoop(dag)
    assert "64 percent" in dag("brief me")
    dag("what do you think of hoodies")
    assert gezien and "64 percent" not in gezien[-1] and "7 hours" not in gezien[-1] and "Whoop figures were here" in gezien[-1]


@pytest.mark.parametrize("zin", ["Hey Ultron, be quiet for two hours", "Hey Ultron, quiet hours from eleven to seven"])
def test_stil_zijn_is_geen_stop(dag, zin):
    luisteraar = dag.j.stem[0]
    luisteraar.pad.parent.mkdir(parents=True, exist_ok=True)
    luisteraar.pad.touch()
    luisteraar.versta = lambda geluid: zin
    r = dag.client.post("/api/stem/luister?wekwoord=1", content=b"\0\0" * 100).json()
    assert r["tekst"].startswith(("be quiet for two hours", "quiet hours from")) and not r["afscheid"]
