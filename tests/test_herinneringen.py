import time
from datetime import datetime, timedelta

import pytest
from test_gesprekken import NepAI, stuur

NU = datetime(2026, 12, 25, 15, 0)


@pytest.fixture
def client(maak_client):
    c = maak_client()
    c.ai = c.jarvis.ai["ai_lokaal"] = NepAI()
    c.h = c.jarvis.herinneringen
    c.h.klok = lambda: NU
    return c


def zeg(client, *vragen):
    nr, antwoord = None, ""
    for v in vragen:
        delen = stuur(client, v, gesprek_id=nr)
        nr, antwoord = delen[0]["gesprek"]["id"], "".join(d.get("stuk", "") for d in delen)
    return antwoord


def gezet(client):
    return [(r["tekst"], r["moment"][8:16]) for r in client.h.komend()]


@pytest.mark.parametrize("vraag, verwacht", [
    ("Remind me at five to call Sam.", ("call Sam", "25T17:00")),
    ("Remind me to call Sam at 5 p.m.", ("call Sam", "25T17:00")),
    ("Can you remind me tomorrow at nine to call my mum, please?", ("call my mum", "26T09:00")),
    ("Please remind me in ten minutes about the oven.", ("the oven", "25T15:10")),
    ("Remind me that I have a meeting on Monday at 10", ("I have a meeting", "28T10:00")),
    ("Remind me to cancel my gym reminder at six", ("cancel my gym reminder", "25T18:00")),
    ("Set a reminder for 5 to buy 3 apples", ("buy 3 apples", "25T17:00")),
    ("Set a timer for 10 minutes", ("time is up", "25T15:10")),
    ("Set a reminder for tomorrow at 9 to order fabric", ("order fabric", "26T09:00")),
    ("Wake me up at 7 a.m.", ("time to wake up", "26T07:00")),
    ("Don't let me forget to post on Instagram tonight", ("post on Instagram", "25T20:00")),
    ("Herinner me om vijf uur aan de tandarts", ("de tandarts", "25T17:00")),
    ("Herinner me eraan om Sam te bellen over tien minuten", ("Sam te bellen", "25T15:10")),
])
def test_zetten(client, vraag, verwacht):
    assert "I will remind you" in zeg(client, vraag)
    assert gezet(client) == [verwacht]
    assert client.ai.gezien is None  # het AI-model komt er niet aan te pas


def test_antwoord_en_bron(client):
    delen = stuur(client, "Remind me tomorrow at nine to call my mum")
    assert delen[1] == {"bron": "Reminders",
                        "stuk": "Very good. I will remind you tomorrow at 09:00: call your mum."}
    g = client.get(f"/api/gesprekken/{delen[0]['gesprek']['id']}").json()
    assert g["berichten"][-1]["ai"] == "Reminders" and g["ai"] == "ai_lokaal"


@pytest.mark.parametrize("vraag, tekst", [
    ("Could you possibly give me a reminder at 8 to call Lisa?", "call Lisa"),
    ("Let me know at four that the pizza is ready", "the pizza is ready"),
    ("I need to be alerted at six about the laundry", "the laundry"),
    ("I must not forget to buy milk at six", "buy milk"),
])
def test_model_herkent_een_omweg(client, vraag, tekst):
    begrijpt(client, "set_reminder")
    assert "I will remind you" in zeg(client, vraag)
    assert gezet(client)[0][0] == tekst


def begrijpt(client, functie, over=""):
    async def begrijp(vraag, keuzes, situatie="", met_over=()):
        return (functie, over) if functie in keuzes else None
    client.ai.begrijp = begrijp


def test_noemt_iets_met_een_tijd_dan_vraagt_hij_het_eerst(client):
    begrijpt(client, "set_reminder", "pick up my sister")
    zin = "I have to pick up my sister tomorrow at six"
    assert zeg(client, zin).startswith("Shall I remind you tomorrow at") and gezet(client) == []
    assert "not changed anything" in zeg(client, zin, "No thanks") and gezet(client) == []
    assert "I will remind you" in zeg(client, zin, "Yes please")
    assert gezet(client)[0][0] == "pick up my sister"


def test_vraagt_wanneer_en_onthoudt_wat(client):
    begrijpt(client, "set_reminder", "call mom")
    zin = "make sure I call mom, would you"
    assert zeg(client, zin).endswith("When should I remind you?")
    begrijpt(client, "")
    zeg(client, "Good evening")
    begrijpt(client, "set_reminder", "call mom")
    assert "I will remind you" in zeg(client, zin, "tomorrow at five")
    assert gezet(client)[0][0] == "call mom"


def test_model_verwijdert_nooit_vanzelf(client):
    zeg(client, "Remind me tomorrow at nine to call Sam")
    begrijpt(client, "cancel_reminder")
    zin = "I already spoke to Sam, so that one can go"
    assert zeg(client, zin).startswith("Shall I cancel") and len(gezet(client)) == 1
    zeg(client, zin, "no")
    assert len(gezet(client)) == 1
    assert "Done" in zeg(client, zin, "yes") and gezet(client) == []


def test_valse_bewering_in_gesprek(client):
    client.ai.stukken = ("I've added milk ", "to your list.")
    assert "not actually done" in zeg(client, "Add milk to my shopping list")


def test_doorvragen(client):
    assert zeg(client, "Remind me to call Sam").startswith("When")
    assert zeg(client, "Remind me at five") == "What should I remind you about?"
    assert gezet(client) == []
    zeg(client, "Remind me to call Sam", "Five")
    zeg(client, "Remind me at six", "Call my mum.")
    zeg(client, "Set a reminder", "Feed the cat", "Tomorrow at 8.")
    zeg(client, "Remind me today at 9 am to stretch", "At 10 pm")
    assert gezet(client) == [("call Sam", "25T17:00"), ("Call my mum", "25T18:00"),
                             ("stretch", "25T22:00"), ("Feed the cat", "26T08:00")]


def test_van_gedachten_veranderen(client):
    assert "not changed anything" in zeg(client, "Remind me to call Sam", "Never mind")
    assert zeg(client, "Remind me to call Sam", "What is the capital of Japan?") == "Good evening."
    assert gezet(client) == []


@pytest.mark.parametrize("vraag", [
    "Remind me what the capital of Japan is", "How do I set a good example?", "I forgot my keys", "Tell me a joke",
])
def test_gewoon_gesprek(client, vraag):
    assert zeg(client, vraag) == "Good evening." and gezet(client) == []
    assert "Remind me at five" in client.ai.gezien[0]  # het model weet wat er wel kan


def test_herhalen_kan_eerlijk_nog_niet(client):
    assert "have not set anything" in zeg(client, "Remind me every other day at five to drink water")
    assert gezet(client) == []


def test_tonen_en_annuleren(client):
    assert zeg(client, "What are my reminders?") == "You have no upcoming reminders."
    for v in ("Remind me at five to call Sam", "Remind me at six to order fabric", "Remind me at 8 to call Lisa"):
        zeg(client, v)
    assert zeg(client, "Which reminders do I have?") == "You have 3 reminders. The first one is today at 17:00."
    assert "17:00: call Sam" in zeg(client, "Cancel the reminder to call Sam")
    assert "order fabric" in zeg(client, "Cancel my reminder", "The six o'clock one")
    assert len(gezet(client)) == 1
    assert "cancelled" in zeg(client, "Cancel my reminder") and gezet(client) == []


def test_twijfel_verwijdert_niets(client):
    zeg(client, "Remind me at five to call Sam")
    zeg(client, "Remind me at six to call Lisa")
    assert zeg(client, "Delete the reminder about the dentist").endswith("Which one should I cancel?")
    assert len(gezet(client)) == 2
    assert "all 2" in zeg(client, "Cancel all my reminders") and gezet(client) == []


def test_afgaan_precies_een_keer(client):
    zeg(client, "Remind me at five to call my mum")
    assert client.h.neem_verlopen() == []
    client.h.klok = lambda: NU + timedelta(hours=2)
    rijen = client.h.neem_verlopen()
    assert client.h.aankondiging(rijen) == "Your reminder: call your mum."
    assert client.h.neem_verlopen() == []
    [m] = client.get("/api/herinneringen/meldingen").json()
    assert m["tekst"] == "call my mum" and m["tijd"] == "17:00"
    client.post(f"/api/herinneringen/{m['id']}/gezien")
    assert client.get("/api/herinneringen/meldingen").json() == []


@pytest.mark.parametrize("uren, verwacht", [
    (3, "Your reminder: call Sam. I am late with this one; it was meant for 17:00."),
    (20, "Your reminder: call Sam. I am late with this one; it was meant for Friday at 17:00."),
])
def test_te_laat_wordt_gezegd(client, uren, verwacht):
    zeg(client, "Remind me at five to call Sam")
    client.h.klok = lambda: NU + timedelta(hours=uren)
    assert client.h.aankondiging(client.h.neem_verlopen()) == verwacht


def test_spreekt_vanzelf_op_tijd(maak_client, wijzig):
    wijzig("hardop = uit", "hardop = aan")
    client = maak_client()
    gezegd = []
    client.jarvis.stem[1].hardop = gezegd.append
    client.jarvis.stem[1].reden = lambda: None
    with client.jarvis.opslag.verbinding() as db:
        db.execute("INSERT INTO herinneringen (tekst, moment, gemaakt) VALUES ('tea', ?, '')",
                   (datetime.now().isoformat(),))
    einde = time.time() + 6
    while not gezegd and time.time() < einde:
        time.sleep(0.05)
    assert gezegd == ["Your reminder: tea."]


def test_paneel_en_uitzetten(client, maak_client, wijzig):
    zeg(client, "Remind me at five to call Sam")
    p = {x["naam"]: x for x in client.get("/api/info").json()["panelen"]}["herinneringen"]
    assert p["regels"][0]["naam"] == "call Sam" and p["regels"][0]["waarde"] == "Today at 17:00"
    wijzig("herinneringen = aan", "herinneringen = uit")
    uit = maak_client()
    uit.jarvis.ai["ai_lokaal"] = NepAI()
    assert zeg(uit, "Remind me at five to call Sam") == "Good evening."
    assert uit.get("/api/herinneringen/meldingen").status_code == 404


@pytest.mark.parametrize("zin, over", [("I forgot my keys this morning", "remind to find keys"), ("Email my supplier", "email the supplier"),
                                       ("We are open until ten", "")])
def test_misverstand_van_het_model_zet_niets(client, zin, over):
    begrijpt(client, "set_reminder", over)
    zeg(client, zin)
    assert gezet(client) == []


def test_biedt_aan_en_doet_het_na_ja(client):
    zin = "I have to call the bank tomorrow at ten"
    assert zeg(client, zin).endswith("call the bank?") and gezet(client) == []
    assert "I will remind you" in zeg(client, zin, "yes please")
    assert gezet(client)[0][0] == "call the bank"


@pytest.mark.parametrize("zin", ["I need to close a deal tomorrow", "Should I call at ten?", "I had to leave at six yesterday", "I have to laugh at that",
                                 "I have to work every day at nine"])
def test_biedt_niet_alles_aan(client, zin):
    assert zeg(client, zin) == "Good evening." and gezet(client) == []


def test_ja_op_een_aanbod_van_het_model(client):
    client.ai.stukken = ("That sounds busy. ", "Would you like me to remind you?")
    assert zeg(client, "I need to close a deal tomorrow", "Yes, please").endswith("When should I remind you?")
    assert "I will remind you" in zeg(client, "I need to close a deal tomorrow", "Yes, please", "tomorrow at nine")
    assert gezet(client)[0][0] == "close a deal"
    assert zeg(client, "Busy week", "yes") == "What should I remind you about?"
    zeg(client, "Busy week", "yes", "call my mum", "tomorrow at five")
    assert ("call my mum", "26T17:00") in gezet(client)
