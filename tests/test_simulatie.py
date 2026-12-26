import asyncio
import json
import re
from pathlib import Path

import pytest

from kern.agenten import Verzoek
from modules.simulatie import DOET, GETEKEND, Simulatie, bouw, enkelvoud, in_opdracht, ontleed, zoek_vorm


class NepModel:
    def __init__(self, vormen=None):
        self.vormen, self.gevraagd = vormen or {}, []

    async def vat_samen(self, opdracht, tekst, max_tokens=0, vorm=None):
        self.gevraagd.append(tekst)
        return json.dumps({"objects": [{"name": n, "looks_like": v} for n, v in self.vormen.items()]})


class Praat:
    def __init__(self, vormen=None):
        self.model = NepModel(vormen)
        self.sim, self.berichten = Simulatie(ai=lambda: self.model), []

    def zeg(self, tekst):
        self.berichten.append({"role": "user", "content": tekst})
        antwoord = asyncio.run(self.sim.direct(self.berichten))
        self.berichten.append({"role": "assistant", "content": str(antwoord)})
        self.obj = {o["naam"]: o for o in antwoord.beeld["objecten"]} if hasattr(antwoord, "beeld") and "objecten" in antwoord.beeld else {}
        self.beeld = getattr(antwoord, "beeld", None)
        return antwoord


@pytest.mark.parametrize("vraag, verwacht, waar", [
    ("Show me a rocket launching from the ground into space", {"rocket": "opstijgen"}, "nacht"),
    ("simulate the moon orbiting the earth while the earth orbits the sun", {"moon": "baan", "earth": "baan", "sun": "stil"}, "ruimte"),
    ("Can you make a visual of a volcano erupting next to the sea?", {"volcano": "ontploffen", "sea": "stil"}, "zee"),
    ("show me a red ball bouncing between two walls", {"ball": "stuiteren", "wall": "stil"}, "land"),
    ("I want to see a dog chasing a cat", {"dog": "volgen", "cat": "rijden"}, "land"),
    ("make a visual of the Titanic sinking", {"titanic": "zinken"}, "zee"),
    ("show me a rocket flying to the moon", {"rocket": "naar", "moon": "stil"}, "nacht"),
    ("simulate a car driving to the left of a tree", {"car": "rijden", "tree": "stil"}, "land"),
    ("draw an atom", {"atom": "stil", "electron": "baan"}, "leeg"),
])
def test_scene_uit_een_beschrijving(vraag, verwacht, waar):
    p = Praat()
    p.zeg(vraag)
    assert {n: o["doet"] for n, o in p.obj.items()} == verwacht
    assert p.beeld["achtergrond"] == waar and not p.model.gevraagd   # hier is het model niet voor nodig


def test_wie_draait_om_wie():
    p = Praat()
    p.zeg("simulate the moon orbiting the earth while the earth orbits the sun")
    assert p.obj["moon"]["doel"] == p.obj["earth"]["id"] and p.obj["earth"]["doel"] == p.obj["sun"]["id"]


def test_twee_autos_botsen_op_elkaar():
    p = Praat()
    p.zeg("simulate two cars crashing")
    links, rechts = p.beeld["objecten"]
    assert (links["doel"], rechts["doel"]) == (rechts["id"], links["id"]) and links["x"] < rechts["x"]


def test_aanpassen():
    p = Praat()
    p.zeg("show me a ball bouncing")
    maat = p.obj["ball"]["maat"]
    p.zeg("make the ball bigger")
    assert p.obj["ball"]["maat"] > maat
    p.zeg("Ultron, make it blue")
    assert p.obj["ball"]["kleur"] == "#4aa3ff"
    p.zeg("add a cat")
    p.zeg("slower")
    assert set(p.obj) == {"ball", "cat"} and p.beeld["tempo"] < 1
    p.zeg("remove the ball")
    assert set(p.obj) == {"cat"}
    assert p.zeg("what is two plus two") is None      # een gewone vraag
    p.zeg("Who won?")
    assert p.zeg("faster") is None                    # het gesprek gaat al over iets anders


def test_korter_is_voor_het_antwoord():
    p = Praat()
    p.zeg("show me a ball bouncing")
    assert p.zeg("make it shorter") is None


@pytest.mark.parametrize("vraag", ["show me the Roman Empire", "show me how the stock market works", "show me my reminders", "show me a picture of a dog",
                                   "how do rockets work", "show me the weather", "what is a dog"])
def test_niet_voor_de_simulatie(vraag):
    assert Praat().zeg(vraag) is None


def test_model_helpt_met_een_onbekend_woord():
    p = Praat({"ferrari": "car", "past": "house"})
    p.zeg("simulate a ferrari driving past a castle")
    assert p.obj["ferrari"]["emoji"] == "\U0001f697" and p.obj["ferrari"]["doet"] == "rijden" and set(p.obj) == {"ferrari", "castle"}


def test_onbekende_vorm_wordt_eerlijk_gemeld():
    p = Praat({"zorgblat": "zzz"})
    assert "no drawing for zorgblat" in p.zeg("simulate a zorgblat")
    assert p.obj["zorgblat"]["teken"] == "onbekend"


def test_niets_te_zien():
    p = Praat()
    assert "only simulate things you can see" in p.zeg("visualize inflation") and p.beeld is None


def test_model_uit_of_onzin():
    s = Simulatie(ai=lambda: None)
    assert "only simulate" in asyncio.run(s.direct([{"role": "user", "content": "simulate a blorp"}]))


def test_niet_te_veel_en_altijd_op_het_scherm():
    dingen, _ = ontleed("ten dogs and ten cats and ten cars with a tree")
    scene = bouw("x", dingen)
    assert len(scene["objecten"]) == 16
    assert all(0 <= o["x"] <= 1 for o in scene["objecten"] if "x" in o)


def test_enkelvoud_en_vormen():
    assert [enkelvoud(w) for w in ("cars", "mars", "boxes", "people", "bus", "butterflies")] == ["car", "mars", "box", "person", "bus", "butterfly"]
    assert zoek_vorm("the") is None and zoek_vorm("dogs")["emoji"]


def test_de_pagina_kan_alles_tekenen():
    js = (Path(__file__).parent.parent / "web/simulatie.js").read_text()
    for teken, _, plek in GETEKEND.values():
        naam = teken.split(":")[0]
        assert plek == "weer" or naam == "zee" or re.search(rf"^    {naam}\(", js, re.M), naam
    for doet in DOET:
        assert f'"{doet}"' in js, doet


@pytest.mark.parametrize("zin, opdracht", [
    ("could the rocket be a bit larger?", "make the rocket bigger"), ("hmm I'd rather have it in blue", "make it blue"),
    ("the rocket is too small", "make the rocket bigger"), ("it's going too fast", "slower"),
    ("I don't need the tree", "remove the tree"), ("there should also be a moon", "add a moon"),
    ("maybe put a dog in there too", "add a dog"), ("I'd like to see a red car with it as well", "add a red car with it"),
    ("I like it", None), ("could the rocket spin", "let the rocket spin"),
])
def test_aanpassen_in_gewone_taal(zin, opdracht):
    dingen, _ = ontleed("a rocket next to a tree")
    assert in_opdracht(zin, dingen) == opdracht


@pytest.mark.parametrize("zin, over, naam", [
    ("I'd love to see a whale jumping out of the sea", "", "whale"), ("what would a dog on the moon look like", "a dog on the moon", "dog")])
def test_nieuw_beeld_in_gewone_taal(zin, over, naam):
    assert asyncio.run(Praat().sim.nieuw(Verzoek(zin, over, []))).onderwerp == naam


def test_niet_te_tekenen_gaat_naar_de_uitleg():
    assert asyncio.run(Praat().sim.nieuw(Verzoek("I want to see the Roman Empire", "Roman Empire", []))) is None
