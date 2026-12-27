"""Terug, dicht, iets opnieuw tonen: het scherm bedienen door te praten."""

import json

import pytest

from kern.agenten import MetBeeld
from kern.scherm import Scherm


@pytest.fixture
def praat(maak_client):
    client = maak_client()
    ai = client.jarvis.ai["ai_lokaal"]

    async def antwoord(systeem, berichten):
        yield "Good "
        yield "evening."
    ai.antwoord = antwoord
    client.gesprek = None

    def zeg(tekst, scherm="", stap=0, begrepen=None):
        async def begrijp(vraag, keuzes, situatie="", met_over=()):
            client.keuzes, client.situatie = keuzes, situatie
            return (begrepen, "") if begrepen in keuzes else None
        ai.begrijp = begrijp
        r = client.post("/api/berichten", json={"ai": "ai_lokaal", "tekst": tekst, "gesprek_id": client.gesprek, "scherm": scherm, "stap": stap})
        delen = [json.loads(x) for x in r.text.splitlines()]
        client.gesprek = delen[0]["gesprek"]["id"]
        uit = {k: v for d in delen for k, v in d.items()}
        uit["tekst"] = "".join(d.get("stuk", "") for d in delen)
        uit["titel"] = uit.get("beeld", {}).get("titel")
        return uit
    zeg.client = client
    return zeg


RAKET, BEURS = "a rocket launching into space", "How the stock market works"


@pytest.fixture
def twee(praat):
    praat("Show me a rocket launching into space")
    assert praat("Explain how the stock market works", "beeld")["titel"]
    return praat


@pytest.mark.parametrize("zin", ["go to the previous screen", "Go back.", "Take me back to the previous visual, please", "previous screen",
                                 "Show me the last visual again", "Can you open the last animation?"])
def test_terug_naar_het_vorige(twee, zin):
    assert twee(zin, "beeld")["titel"] == RAKET


def test_helemaal_terug_is_het_infoscherm(twee):
    twee("go back", "beeld")
    assert twee("go back", "beeld")["scherm"] == {"doe": "info"}


def test_dicht_en_weer_terug(twee):
    beurs = twee.client.jarvis.scherm.huidig.titel
    assert twee("close it", "beeld")["scherm"] == {"doe": "dicht"}
    assert twee("show me the last visual again", "info")["titel"] == beurs
    assert twee("could you put that away", "beeld", begrepen="close_screen")["scherm"] == {"doe": "dicht"}
    assert twee("go back", "info")["titel"] == beurs


def test_op_naam_ook_in_een_nieuw_gesprek(twee):
    twee.client.gesprek = None
    assert twee("I want to see that rocket thing one more time", "info", begrepen="show_earlier_visual")["titel"] == RAKET


def test_vraagt_welke(twee):
    uit = twee("bring back the one with the elephant", "info", begrepen="show_earlier_visual")
    assert "not sure which one" in uit["tekst"] and "beeld" not in uit
    assert twee("the rocket one", "info")["titel"] == RAKET
    twee("bring back the one with the elephant", "info", begrepen="show_earlier_visual")
    assert "Never mind" in twee("no thanks", "info")["tekst"]


def test_nog_niets_getoond(praat):
    assert "not shown you anything" in praat("show me the last visual again", "info")["tekst"]
    assert "nothing to go back to" in praat("go back", "info")["tekst"]
    praat("hello", "info")
    assert "show_earlier_visual" not in praat.client.keuzes and "next_step" not in praat.client.keuzes


def test_stappen_en_pauze(twee):
    stappen = twee.client.jarvis.scherm.huidig.beeld["stappen"]
    uit = twee("next step", "beeld", stap=0)
    assert uit["scherm"] == {"doe": "stap", "stap": 1} and uit["tekst"] == stappen[1]["tekst"]
    assert "last step" in twee("next", "beeld", stap=len(stappen) - 1)["tekst"]
    assert "first step" in twee("previous step", "beeld", stap=0)["tekst"]
    assert twee("pause", "beeld")["scherm"] == {"doe": "pauze"}
    assert twee("continue", "beeld")["scherm"] == {"doe": "verder"}
    assert twee("continue", "info")["tekst"] == "Good evening."    # zonder beeld gaat dat over het gesprek
    assert twee("play it again", "beeld")["beeld"]["opnieuw"]


def test_herhalen(praat):
    assert "not said anything" in praat("say that again")["tekst"]
    praat("hello")
    uit = praat("Sorry, what did you say?")
    assert uit["tekst"] == "Good evening." and uit["houd_beeld"]


def test_afscheid_in_eigen_woorden(praat):
    assert praat("I'm heading to bed", "info", begrepen="goodbye")["scherm"] == {"doe": "afscheid"}


def test_aanpassen_is_geen_nieuw_scherm(praat):
    praat("Show me a ball bouncing")
    praat("Show me a rocket launching into space", "beeld")
    uit = praat("hmm I'd rather have it in blue", "beeld", begrepen="change_visual")
    assert uit["beeld"]["objecten"][0]["kleur"] == "#4aa3ff" and uit["tekst"] == "The rocket is blue now."
    assert praat("go back", "beeld")["titel"] == "a ball bouncing"
    praat("could the ball be a bit larger", "beeld", begrepen="change_visual")   # weer aanpasbaar na terug
    assert praat.client.jarvis.scherm.huidig.onderwerp == "ball"
    assert "not sure what you would like to change" in praat("do something with it", "beeld", begrepen="change_visual")["tekst"]
    praat("hello", "info")
    assert "change_visual" not in praat.client.keuzes


def test_praten_over_het_beeld_laat_het_staan(twee):
    assert twee("wow, that is beautiful", "beeld")["houd_beeld"]
    assert "houd_beeld" not in twee("I had pasta for lunch", "beeld")
    assert "stock market" in twee.client.situatie.lower()


def test_niet_te_veel_bewaren(praat):
    for d in ("cat", "dog", "ball", "car", "tree", "rocket", "house", "bird", "fish", "moon"):
        praat(f"draw a {d}")
    s = praat.client.jarvis.scherm
    assert len(s.beelden) == 8 and s.huidig.onderwerp == "moon"


@pytest.mark.parametrize("zin", ["I went back to my old school", "Is the window closed?", "What is the next step in my career?",
                                 "How do I pause a contract?", "back pain is annoying"])
def test_gewone_zinnen(twee, zin):
    uit = twee(zin, "beeld")
    assert "scherm" not in uit and "beeld" not in uit


@pytest.mark.parametrize("zin, functie", [("do they ever stop", "previous_step"), ("turn off the lights", "go_back"), ("what day is it", "main_screen"),
                                          ("how much is 15 percent of 80", "shorter"), ("I need to close a deal tomorrow", "change_visual")])
def test_misverstand_van_het_model_doet_niets(praat, zin, functie):
    praat("Explain how the stock market works")
    praat("Show me a rocket launching into space", "beeld")
    uit = praat(zin, "beeld", begrepen=functie)
    assert functie in praat.client.keuzes and uit["tekst"] == "Good evening." and "scherm" not in uit and "beeld" not in uit


def test_iets_terugzetten_is_geen_nieuw_beeld(twee):
    assert twee("put the rocket back on", "info", begrepen="new_visual")["titel"] == RAKET
    assert len(twee.client.jarvis.scherm.beelden) == 2


def test_terugzetten_voegt_niets_toe(praat):
    praat("Show me a rocket launching into space")
    praat("close it", "beeld")
    uit = praat("put the rocket back on", "info", begrepen="new_visual")
    assert uit["titel"] == RAKET and len(uit["beeld"]["objecten"]) == 1


def test_vervolgvraag_is_hetzelfde_scherm():
    s = Scherm()
    for tekst, over in (("a", "Rome"), ("b", "Volcano"), ("c", "Volcano")):
        s.onthoud(MetBeeld(tekst, {"titel": over, "scene": "wiki", "stappen": []}, onderwerp=over))
    assert [b.antwoord for b in s.beelden] == ["a", "c"]


def test_nog_eens_alleen_als_je_dat_vraagt(praat):
    praat("Give me two names")
    assert "houd_beeld" not in praat("What about the second one?", begrepen="repeat_answer")
    assert praat("I didn't catch that", begrepen="repeat_answer")["houd_beeld"]


def test_een_kaart_is_geen_scherm_om_naar_terug_te_gaan(twee):
    uit = twee("What can you do?", "info")
    assert uit["beeld"]["scene"] == "kaart" and len(uit["beeld"]["stappen"]) > 4
    assert len(twee.client.jarvis.scherm.beelden) == 2
    assert twee("next step", "kaart")["tekst"] == "Good evening."
    assert twee("close it", "kaart")["scherm"] == {"doe": "dicht"}
    assert twee("go back", "kaart")["scherm"] == {"doe": "info"}


def test_bel_mijn_vader_is_geen_beeld(twee):
    assert twee("call my dad", "info", begrepen="show_earlier_visual")["tekst"] == "Good evening."


def test_winkel_sluiten_is_geen_afscheid(praat):
    assert "scherm" not in praat("I'm closing the shop early", begrepen="goodbye")
    assert praat("I'm done for today", begrepen="goodbye")["scherm"]
