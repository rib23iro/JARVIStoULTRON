"""Simulatie: "Show me a rocket launching into space" wordt een bewegend beeld.

De code herkent de voorwerpen en wat ze doen, en bepaalt waar alles staat. Alleen voor onbekende woorden
helpt het gratis lokale model ("Titanic" lijkt op een "ship"). Tekenen en bewegen gebeurt in web/simulatie.js.
Daarna kun je het aanpassen: "make the rocket bigger", "add a second moon", "slower".
Uit te zetten: simulatie = uit onder [modules].
"""

import copy
import json
import re
import unicodedata

from kern.agenten import Agent, Functie, HoudBeeld, MetBeeld, meld_tussendoor
from modules.uitleg import BEURS, EIGEN_ONDERWERPEN

_BELEEFD = r"^\W*(?:(?:hey|so|ok|okay|and|now|please|can you|could you|would you|will you|i want you to|ultron)\W+)*"
_BEELD = r"(?:visual|visuali[sz]ation|simulation|animation|drawing|scene)"
MAAK = re.compile(
    _BELEEFD + r"(?:(?P<zeker>(?:simulate|visuali[sz]e|animate|draw|sketch)(?: (?:for )?(?:me|us))?"
    rf"|(?:(?:show|give|make|create|build|generate)(?: me| us)?|i (?:want|would like|need)(?: to see)?) (?:a |an |the )?{_BEELD}"
    r"(?: (?:of|with|where|showing|about|for))?)"
    r"|(?:show (?:me|us)|i (?:want|would like) to see)(?! (?:how|why|what|when|where|who|(?:a |an |the |some )?(?:pictures?|photos?|images?)|more)\b))"
    r"\s+(?P<rest>.+)$", re.I | re.S)
EIGEN = re.compile(r"\b(?:my|mine|our|you|your|yourself|this|that|these|those|again|weather|time|reminders?|news|score)\b", re.I)

KLEUREN = {"red": "#ff3042", "orange": "#ff9a3c", "yellow": "#ffd84d", "green": "#4fd88a", "blue": "#4aa3ff", "purple": "#a978ff",
           "pink": "#ff8ac4", "white": "#f4f4f6", "gray": "#9a9ca6", "grey": "#9a9ca6", "black": "#3a3b42", "brown": "#a8714a",
           "gold": "#f2be5a", "golden": "#f2be5a", "silver": "#c9ccd6"}
MATEN = {"tiny": .45, "small": .7, "little": .7, "big": 1.5, "large": 1.5, "giant": 2.1, "huge": 2.1, "massive": 2.1, "enormous": 2.1}
GETALLEN = {"a": 1, "an": 1, "one": 1, "another": 1, "second": 1, "third": 1, "extra": 1, "single": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "couple": 2, "few": 3, "several": 4, "some": 3, "many": 6, "lots": 6}

# Wat iets doet -> (woorden, zin voor op het scherm; {o} = het andere voorwerp)
DOET = {
    "baan": (r"orbit\w*|circl\w+|revolv\w+", "goes around {o}"),
    "opstijgen": (r"launch\w*|ris(?:e|es|ing)|ascend\w*|lift\w*", "takes off and speeds up"),
    "vallen": (r"fall\w*|drop(?:s|ping|ped)|plummet\w*", "falls faster and faster, pulled by gravity"),
    "stuiteren": (r"bounc\w+", "bounces, a little lower each time"),
    "springen": (r"jump\w*|hop(?:s|ping)|danc(?:e|es|ing)", "jumps up and comes back down"),
    "slingeren": (r"swing\w*|sway\w*", "swings back and forth"),
    "draaien": (r"spin\w*|rotat\w+|turning|turns", "spins around its axis"),
    "ontploffen": (r"explod\w+|explosion|erupt\w*|burst\w*|blow(?:s|ing)", "bursts out in all directions"),
    "botsen": (r"collid\w+|crash\w*|hit(?:s|ting)?|fight\w*|battl\w+|attack\w*|smash\w*", "speeds towards {o} and hits it"),
    "volgen": (r"chas\w+|follow\w*|hunt\w*", "goes after {o}"),
    "zweven": (r"float\w*|hover\w*|drift\w*", "floats gently"),
    "groeien": (r"grow\w*|expand\w*", "grows"),
    "krimpen": (r"shrink\w*", "shrinks"),
    "kloppen": (r"puls\w+|beat(?:s|ing)?|pump\w*", "beats in a steady rhythm"),
    "branden": (r"burn\w*", "burns"),
    "zinken": (r"sink\w*", "slowly sinks"),
    "naar": (r"(?!)", "travels to {o}"),     # rijden of vliegen, gevolgd door "to the ..."
    "rijden": (r"fl(?:y|ies|ying)|driv(?:e|es|ing)|walk\w*|run(?:s|ning)?|rid(?:e|es|ing)|sail\w*|mov(?:e|es|ing)|rac(?:es|ing)|travel\w*"
               r"|swim\w*|roll\w*|cross\w*|go(?:es|ing)", "moves across the scene"),
}
DOET_RE = {naam: re.compile(rf"(?:{woorden})$") for naam, (woorden, _) in DOET.items()}
MET_DOEL = {"baan", "botsen", "volgen", "naar"}

# Zelf getekend: naam -> (tekening, maat, plek)
GETEKEND = {
    "sun": ("zon", 1.7, "lucht"), "star": ("zon", 1.2, "lucht"), "earth": ("aarde", 1.0, "ruimte"), "moon": ("maan", .5, "lucht"),
    "mercury": ("planeet:#a9a29a", .42, "ruimte"), "venus": ("planeet:#e6c27a", .6, "ruimte"), "mars": ("planeet:#d9603b", .5, "ruimte"),
    "jupiter": ("planeet:#d8a978", 1.15, "ruimte"), "saturn": ("saturnus:#e0c58a", 1.0, "ruimte"), "uranus": ("planeet:#8fd8e0", .8, "ruimte"),
    "neptune": ("planeet:#4f74e8", .8, "ruimte"), "pluto": ("planeet:#c9b8a6", .35, "ruimte"), "planet": ("planeet:#8d8f98", .8, "ruimte"),
    "asteroid": ("rots", .45, "ruimte"), "meteor": ("rots", .5, "lucht"), "rock": ("rots", .6, "grond"), "black hole": ("zwart_gat", 1.5, "ruimte"),
    "galaxy": ("stelsel", 2.2, "ruimte"), "ball": ("bal", .6, "grond"), "marble": ("bal", .4, "grond"), "balloon": ("ballon", .9, "lucht"),
    "pendulum": ("slinger", 1.4, "lucht"), "atom": ("kern", .8, "los"), "nucleus": ("kern", .8, "los"), "electron": ("elektron", .3, "los"),
    "volcano": ("vulkaan", 2.4, "grond"), "mountain": ("berg", 2.6, "grond"), "wall": ("muur", 1.6, "grond"), "fire": ("vuur", 1.1, "grond"),
    "rain": ("regen", 1, "weer"), "snow": ("sneeuw", 1, "weer"), "lightning": ("bliksem", 1, "weer"), "cloud": ("wolk", 1.3, "lucht"),
    "box": ("doos", .9, "grond"), "cube": ("doos", .9, "grond"), "wave": ("zee", 1, "zee"), "smoke": ("rook", 1, "grond"),
    "building": ("flat", 2.2, "grond"),
}
# Andere namen voor hetzelfde, en namen van emoji die anders heten dan je zou zeggen.
ANDERS = {
    "car": "automobile", "plane": "airplane", "aeroplane": "airplane", "jet": "airplane", "boat": "sailboat", "spaceship": "rocket", "spacecraft": "rocket",
    "person": "pedestrian", "man": "pedestrian", "woman": "pedestrian", "people": "pedestrian", "wizard": "mage", "witch": "mage", "titanic": "ship", "castle": "european castle", "snowman": "snowman without snow", "clock": "alarm clock", "alien": "extraterrestrial alien", "boy": "pedestrian", "girl": "pedestrian", "human": "pedestrian",
    "guy": "pedestrian", "child": "pedestrian", "kid": "pedestrian", "bike": "bicycle", "truck": "delivery truck", "lorry": "delivery truck", "house": "house building", "home": "house building",
    "skyscraper": "building", "tower": "building", "tree": "deciduous tree", "forest": "evergreen tree", "heart": "beating heart", "blood": "drop of blood",
    "dna": "dna double helix", "ufo": "flying saucer", "tornado": "cloud with tornado", "flame": "fire", "campfire": "fire", "raindrop": "rain", "raining": "rain",
    "snowflake": "snow", "snowing": "snow", "storm": "lightning", "thunder": "lightning", "football": "soccer ball", "basketball": "basketball and hoop",
    "comet": "meteor", "stone": "rock", "boulder": "rock", "ocean": "wave", "sea": "wave", "lake": "wave", "water": "wave", "river": "wave", "world": "earth",
    "globe": "earth", "train": "steam locomotive", "lion": "lion face", "motorcycle": "racing motorcycle", "motorbike": "racing motorcycle", "shark": "shark",
    "apple": "red apple", "flower": "tulip", "horse": "horse", "bee": "honeybee", "dinosaur": "t-rex", "sheep": "sheep", "lava": "fire", "hill": "mountain", "bomb": "bomb",
    "phone": "mobile phone", "computer": "personal computer", "satellite": "satellite", "submarine": "ship",
}
LUCHT = {"airplane", "helicopter", "bird", "eagle", "flying saucer", "satellite", "butterfly", "honeybee", "bat", "dove of peace", "owl", "parrot",
         "cloud with tornado", "parachute", "kite", "rocket ship"}
WATER = {"sailboat", "ship", "speedboat", "fish", "tropical fish", "shark", "whale", "spouting whale", "dolphin", "octopus", "blowfish", "crab", "ferry", "canoe", "surfer"}
LOS = {"beating heart", "drop of blood", "dna double helix", "microbe", "brain", "bone", "tooth", "eye", "gear"}
GROOT = {"house building": 1.9, "deciduous tree": 1.6, "evergreen tree": 1.6, "palm tree": 1.6, "elephant": 1.7, "whale": 1.8, "ship": 1.9, "sailboat": 1.4, "rocket": 1.3,
         "airplane": 1.3, "steam locomotive": 1.6, "beating heart": 2, "sauropod": 2, "t-rex": 2, "ant": .4, "honeybee": .45, "mouse": .5, "butterfly": .5, "drop of blood": .5}

VULWOORDEN = set("""the of and with while then where which is are was be being it its their his her in on at to into onto from by for as up down off out over
under above below next near beside between behind inside around front top back through across towards toward away against left right side ground sky space air
floor night day very really slowly quickly fast slow both each other there middle center lot lots of who that's going gets get look looks like something thing things
background scene simulation animation visual how full forth together outer inner underwater take takes taking blasting blast lifts dark deep high low straight
speed speeds circle circles having has have made making make show showing bright hot cold old new beautiful nice cool realistic about past along""".split())


def _emoji() -> dict[str, str]:
    """Alle tekens die een naam hebben, zoals 'dog' en 'delivery truck'. Zo kent hij honderden voorwerpen."""
    uit = {}
    for van, tot in ((0x1F300, 0x1F64F), (0x1F680, 0x1F6FF), (0x1F900, 0x1FAFF)):
        for code in range(van, tot + 1):
            naam = unicodedata.name(chr(code), "").lower()
            if naam and not re.search(r"\b(?:sign|symbol|squared|button|arrow|modifier|selector|clock face|ornament|ballot|crosses|asterisk|mood|bubble|speech|hand|finger)\b|^(?:black|white|heavy|circled|dingbat)\b", naam):
                uit.setdefault(naam, chr(code))
    uit |= {unicodedata.name(x).lower(): x for x in "⚽⚾⛄⛪⛲⛺⚓⏰⌚"}
    uit |= {"sailboat": "\u26f5", "airplane": "\u2708\ufe0f", "astronaut": "\U0001f468\u200d\U0001f680", "farmer": "\U0001f468\u200d\U0001f33e",
            "doctor": "\U0001f468\u200d\u2695\ufe0f", "firefighter": "\U0001f468\u200d\U0001f692"}
    return uit


EMOJI = _emoji()
# 'truck' vindt ook 'fire truck'; alleen het laatste woord telt, en de kortste naam wint.
_LAATSTE: dict[str, str] = {}
for _naam in sorted(EMOJI, key=len, reverse=True):
    if "face" not in _naam and "with" not in _naam:
        _LAATSTE[_naam.split()[-1]] = _naam


def enkelvoud(woord: str) -> str:
    vast = {"people": "person", "men": "man", "women": "woman", "children": "child", "mars": "mars", "bus": "bus", "gas": "gas", "mice": "mouse", "geese": "goose", "wolves": "wolf", "leaves": "leaf"}
    if woord in vast:
        return vast[woord]
    if woord.endswith("ies") and len(woord) > 4:
        return woord[:-3] + "y"
    if re.search(r"(?:ch|sh|x|ss|o)es$", woord):
        return woord[:-2]
    return woord[:-1] if woord.endswith("s") and not woord.endswith(("ss", "us", "is")) and len(woord) > 3 else woord


def zoek_vorm(naam: str) -> dict | None:
    """'dogs' -> hoe het eruitziet, hoe groot het is en waar het hoort. None als hij het niet kent."""
    for n in (naam, enkelvoud(naam)):
        n = ANDERS.get(n, n)
        if n in GETEKEND:
            teken, maat, plek = GETEKEND[n]
            return {"teken": teken, "maat": maat, "plek": plek}
        if n in VULWOORDEN or n in KLEUREN or n in GETALLEN or n in MATEN:
            continue
        if n := (n if n in EMOJI else _LAATSTE.get(n)):
            plek = "lucht" if n in LUCHT else "zee" if n in WATER else "los" if n in LOS else "grond"
            return {"teken": "emoji", "emoji": EMOJI[n], "maat": GROOT.get(n, 1.0), "plek": plek}
    return None


ABSTRACT = re.compile(r"(?<!sta)tion$|(?:ism|ness|ity|cracy|omy)$|^(?:love|time|money|quantum|life|death|idea)$")  # dat kun je niet zien


def wat_doet(woord: str) -> str | None:
    return next((naam for naam, r in DOET_RE.items() if r.match(woord)), None)


def ontleed(tekst: str, extra: dict | None = None) -> tuple[list[dict], list[str]]:
    """De voorwerpen in volgorde, met wat ze doen, en de woorden die hij niet kent."""
    tekst = re.sub(r"\b(?:tak(?:e|es|ing)|lift(?:s|ing)?|blast(?:s|ing)?) ?off\b", "launching", tekst.lower())
    tekst = re.sub(r"\b(?:go|goes|going|mov(?:e|es|ing)|fl(?:y|ies|ying)|rotat(?:e|es|ing)|spin(?:s|ning)?|turn(?:s|ing)?|run(?:s|ning)?) (?:a)?round (?=\w)", "orbiting ", tekst)
    tekst = re.sub(r"\b(?:go|goes|going|fl(?:y|ies|ying)|shoot(?:s|ing)?|mov(?:e|es|ing)) up(?:wards?)?\b", "launching", tekst)
    tekst = tekst.replace("solar system", "sun mercury venus earth mars jupiter saturn uranus neptune")
    w = re.findall(r"[a-z0-9']+(?:-[a-z]+)?", tekst)
    delen, onbekend, i = [], [], 0          # delen: ("ding", …), ("doet", …) en losse woorden
    aantal, kleur, maat = None, None, 1.0
    while i < len(w):
        for n in (3, 2, 1):                 # langste naam eerst: 'hot air balloon'
            naam = " ".join(w[i:i + n])
            volgende = w[i + 1] if i + 1 < len(w) else ""
            if n == 1 and (naam in KLEUREN and (naam not in ("orange",) or zoek_vorm(volgende)) or wat_doet(naam) or naam in VULWOORDEN):
                continue
            if (n == 1 or len(w[i:i + n]) == n) and (vorm := zoek_vorm(naam) or (extra or {}).get(naam)):
                meer = enkelvoud(w[i + n - 1]) != w[i + n - 1]
                delen.append(("ding", {**vorm, "naam": " ".join([*w[i:i + n - 1], enkelvoud(w[i + n - 1])]), "kleur": kleur, "maat": vorm["maat"] * maat,
                                       "aantal": 1 if vorm["plek"] in ("weer", "zee") and vorm["teken"] != "emoji" else aantal or (3 if meer else 1)}))
                aantal, kleur, maat = None, None, 1.0
                i += n
                break
        else:
            woord = w[i]
            if woord in GETALLEN or woord.isdigit():
                aantal = min(10, max(1, int(woord))) if woord.isdigit() else GETALLEN[woord]
            elif woord in KLEUREN:
                kleur = KLEUREN[woord]
            elif woord in MATEN:
                maat = MATEN[woord]
            elif doet := wat_doet(woord):
                delen.append(("doet", doet))
            else:
                delen.append(("woord", woord))
                if woord not in VULWOORDEN and len(woord) > 2 and not ABSTRACT.search(woord):
                    onbekend.append(woord)
            i += 1

    dingen = [d for soort, d in delen if soort == "ding"]
    for k, (soort, wat) in enumerate(delen):
        vorig = next((d for s, d in reversed(delen[:k]) if s == "ding"), None)
        volgend = next((d for s, d in delen[k + 1:] if s == "ding"), None)
        if soort == "doet":
            direct = k + 1 < len(delen) and delen[k + 1][0] == "ding" and not (k and delen[k - 1][0] == "ding")
            voor_volgend = vorig is None or (direct and wat not in MET_DOEL)   # 'a bouncing ball'
            wie = volgend if voor_volgend else vorig
            if wie is not None and "doet" not in wie:
                wie["doet"] = wat
                if not voor_volgend and volgend is not None and volgend is not wie:
                    wie["doel"] = volgend["naam"]
        elif soort == "woord" and vorig and volgend and vorig is not volgend:
            erna = next((d for d in delen[k + 1:] if d != ("woord", "the")), None)
            if wat in ("to", "towards", "toward") and vorig.get("doet") in ("rijden", "opstijgen") and erna and erna[0] == "ding":
                vorig["doet"], vorig["doel"] = "naar", volgend["naam"]
            elif wat == "around" and "doet" not in vorig:
                vorig["doet"], vorig["doel"] = "baan", volgend["naam"]
            elif wat in ("on", "above", "over", "under", "below", "inside", "between") and "doet" not in vorig:
                vorig["bij"], vorig["ligging"] = volgend["naam"], {"over": "above", "below": "under"}.get(wat, wat)
        elif soort == "woord" and wat in ("left", "right") and vorig and vorig.get("doet") in ("rijden", None) and k and delen[k - 1][1] != "the" or \
                soort == "woord" and wat == "left" and vorig and vorig.get("doet") == "rijden":
            vorig["kant"] = wat
    uit = []
    for d in dingen:                         # 'the earth' twee keer genoemd is één aarde
        oud = next((o for o in uit if o["naam"] == d["naam"]), None)
        if oud:
            for sleutel in ("doet", "doel", "bij", "ligging", "kant", "kleur"):
                if d.get(sleutel) and not oud.get(sleutel):
                    oud[sleutel] = d[sleutel]
        else:
            uit.append(d)
    return uit, onbekend


OPDRACHT = ("List the visible physical objects in the description, no actions and no ideas. 'name' is the word from the description. "
            "'looks_like' is one simple, common English noun for something with the same shape, for example ship, car, person, dog, house, "
            "tree, ball, rocket, bird or box.")


async def vraag_model(ai, tekst: str, onbekend: list[str]) -> dict[str, dict]:
    """Alleen voor woorden die de code niet kent: 'ferrari' lijkt op een 'car'. Geeft per woord de vorm."""
    woorden = list(dict.fromkeys(onbekend))[:6]
    if not hasattr(ai, "vat_samen"):
        return {}
    schema = {"type": "object", "required": ["objects"], "properties": {"objects": {"type": "array", "maxItems": len(woorden), "items": {
        "type": "object", "required": ["name", "looks_like"], "properties": {"name": {"enum": woorden}, "looks_like": {"type": "string"}}}}}}
    try:
        lijst = json.loads(await ai.vat_samen(OPDRACHT, tekst, 160, vorm=schema) or "{}").get("objects", [])
        lijst = [(o["name"], re.findall(r"[a-z-]+", str(o["looks_like"]).lower())) for o in lijst]
    except (ValueError, TypeError, KeyError, AttributeError):
        return {}
    uit = {}
    for woord, lijkt in lijst:
        if woord in woorden and woord not in uit:
            uit[woord] = next((v for x in (" ".join(lijkt), *reversed(lijkt)) if (v := zoek_vorm(x))),
                              {"teken": "onbekend", "maat": 1.0, "plek": "grond"})
    return uit


def achtergrond(tekst: str, dingen: list[dict]) -> str:
    tekst, plekken = tekst.lower(), {d["plek"] for d in dingen}
    if re.search(r"\b(?:underwater|under water|under the sea)\b", tekst):
        return "onderwater"
    if "zee" in plekken:
        return "zee"
    if re.search(r"\bspace\b", tekst) and not any(d.get("doet") == "opstijgen" for d in dingen) or "ruimte" in plekken and "grond" not in plekken:
        return "ruimte"
    if any(d.get("doet") == "baan" for d in dingen) and "grond" not in plekken:
        return "ruimte" if plekken & {"ruimte", "lucht"} else "leeg"
    hemel = {d["naam"] for d in dingen if d["plek"] == "ruimte" or d["teken"] in ("maan", "zon")}
    if any(d.get("doet") == "opstijgen" or d.get("doet") == "naar" and d.get("doel") in hemel for d in dingen):
        return "nacht"
    if plekken & {"grond", "weer"}:
        return "nacht" if "night" in tekst else "land"
    return "land" if "lucht" in plekken and len(dingen) > 1 else "leeg"


def bouw(tekst: str, dingen: list[dict], tempo: float = 1.0, waar: str | None = None) -> dict:
    """Zet elk voorwerp op een logische plek. x en y lopen van 0 tot 1; y = 0 is de grond."""
    dingen = copy.deepcopy(dingen)
    namen = {d["naam"]: d for d in dingen}
    if "atom" in namen and "electron" not in namen:
        dingen.append({**zoek_vorm("electron"), "naam": "electron", "aantal": 3, "kleur": None})
    kern = next((n for n in ("sun", "star", "black hole", "atom", "nucleus") if n in namen), None)
    for d in dingen:
        if d["teken"] == "elektron" and "doet" not in d and kern:
            d["doet"], d["doel"] = "baan", kern
        elif d["plek"] == "ruimte" and "doet" not in d and "sun" in namen and d["naam"] != "sun" and d["teken"] != "stelsel":
            d["doet"], d["doel"] = "baan", "sun"
        elif d["naam"] == "moon" and "doet" not in d and "earth" in namen:
            d["doet"], d["doel"] = "baan", "earth"
        d.setdefault("doet", {"vulkaan": "ontploffen", "vuur": "branden", "slinger": "slingeren", "stelsel": "draaien", "ballon": "zweven"}.get(d["teken"], "stil"))
        if d["doet"] in MET_DOEL and (d.get("doel") not in {x["naam"] for x in dingen} or d.get("doel") == d["naam"]):
            ander = next((x for x in dingen if x["naam"] != d["naam"] and x["plek"] not in ("weer", "zee")), None)
            if ander:
                d["doel"] = ander["naam"]
            elif d["doet"] == "botsen":
                d["doet"] = "onderling" if d["aantal"] > 1 else "rijden"
            elif d["doet"] == "baan":
                d["doet"] = "draaien"
            else:
                d["doet"] = "rijden"
        if d["doet"] == "zinken" and d["plek"] == "grond":
            d["plek"] = "zee"
    # Twee dingen die om elkaar draaien kan niet: de grootste blijft staan.
    for d in dingen:
        ander = next((x for x in dingen if x["naam"] == d.get("doel")), None)
        if d["doet"] == "baan" and ander and ander["doet"] == "baan" and ander.get("doel") == d["naam"]:
            grootste = max(d, ander, key=lambda x: x["maat"])
            grootste["doet"] = "draaien"
            grootste.pop("doel", None)

    for d in dingen:                         # wie achterna gezeten wordt, rent zelf ook
        doel = next((x for x in dingen if x["naam"] == d.get("doel")), None)
        if d["doet"] == "volgen" and doel and doel["doet"] == "stil":
            doel["doet"] = "rijden"
    los = [{**d, "nr": i} for d in dingen for i in range(d["aantal"])][:16]
    waar = waar or achtergrond(tekst, dingen)
    eerste = {}
    for n, o in enumerate(los):
        o["id"] = n
        eerste.setdefault(o["naam"], n)
    banen: dict[int, int] = {}
    vast = [o for o in los if o["doet"] != "baan" and o["plek"] not in ("weer",) and o["teken"] != "zee"]
    muren = [o for o in vast if o["teken"] == "muur"]
    for k, o in enumerate(muren):
        o["x"], o["y"] = (.12 + .76 * k / max(1, len(muren) - 1)) if len(muren) > 1 else .8, 0
    gewoon = [o for o in vast if o not in muren]
    for k, o in enumerate(gewoon):
        o["x"] = (k + 1) / (len(gewoon) + 1) if len(gewoon) > 1 else .5
        hoog = {"grond": 0, "zee": 0, "lucht": .72, "ruimte": .5, "los": .5}[o["plek"]]
        o["y"] = .5 if waar in ("ruimte", "leeg") else hoog
        if waar == "onderwater":
            o["y"] = .15 + .6 * ((k * 0.37) % 1)
        if o["doet"] == "vallen":
            o["y"] = .85
    for o in los:
        if o["doet"] == "onderling":         # 'two cars crashing': om en om van links en rechts
            o["doet"], o["doel"], o["x"] = "botsen", los[eerste[o["naam"]] + (1 if o["nr"] == 0 else 0)]["id"], .12 if o["nr"] == 0 else .88
            continue
        doel = eerste.get(o.get("doel"))
        o["doel"] = doel if doel != o["id"] else None
        if o["doet"] == "baan":
            banen[doel] = banen.get(doel, 0) + 1
            o["baan"] = banen[doel]
        elif o["doet"] in ("botsen", "volgen") and doel is not None:
            o["x"], los[doel]["x"] = .12, max(.62, los[doel].get("x", .5))
            if o["plek"] == "lucht" or los[doel]["plek"] in ("lucht", "ruimte"):
                o["y"] = max(o.get("y", 0), los[doel].get("y", 0))
        elif o["doet"] == "naar" and doel is not None:
            o["x"], los[doel]["x"] = .14, max(.72, los[doel].get("x", .5))
            if los[doel]["plek"] == "ruimte" and waar == "nacht":
                los[doel]["y"] = .72
        elif doel is not None and o["doet"] == "vallen":
            o["x"] = los[doel].get("x", .5)
        bij = eerste.get(o.get("bij"))
        if bij is not None and bij != o["id"] and o["doet"] in ("stil", "zweven", "draaien", "branden", "ontploffen"):
            o["op"], o["x"] = bij, los[bij].get("x", .5)
            if o["ligging"] == "between":
                o["x"], o["y"] = .5, o.get("y", 0)
                o.pop("op")
        for weg in ("bij", "aantal"):
            o.pop(weg, None)
    return {"objecten": los, "achtergrond": waar, "tempo": tempo}


def zin(d: dict, dingen: list[dict]) -> str:
    n = d["aantal"]
    naam = d["naam"] + ("s" if n > 1 and not d["naam"].endswith("s") else "")
    if d["doet"] == "stil":
        if any(x.get("doel") == d["naam"] and x["doet"] == "baan" for x in dingen):
            return f"The {naam} is in the middle, and the rest goes around it."
        return f"There are {n} {naam} in the scene." if n > 1 else f"The {naam} stays in place."
    wat = DOET[d["doet"]][1].format(o="the " + (d.get("doel") or "other object"))
    if d["doet"] == "botsen" and not d.get("doel") or d["doet"] == "botsen" and d.get("doel") == d["naam"]:
        return f"The {naam} speed towards each other and crash."
    if d["teken"] == "vulkaan":
        wat = "erupts and throws out glowing lava"
    if d["teken"] in ("regen", "sneeuw"):
        wat = "falls from the clouds"
    return f"The {naam}: each one {wat}." if n > 1 else f"The {naam} {wat}."


SNELHEID = re.compile(r"^(?:(?:make|let|play) (?:it|that|everything|the (?:simulation|animation|visual))?\s*(?:go )?|speed it |slow it |go )?(?:a (?:bit|little|lot) |much )?"
                      r"(?P<hoe>faster|slower|quicker|up|down|slow down|speed up)$")
WEG = re.compile(r"^(?:remove|delete|take away|get rid of|without|lose) (?:the |all |one )?(?P<wat>.+)$")
ERBIJ = re.compile(r"^(?:(?:and )?(?:also )?(?:add|put|give me|include)|now with|with) (?P<wat>.+)$")
VERANDER = re.compile(r"^(?:make|let|turn|paint|change|have) (?P<wat>.+)$")


# Gewone taal ("could the rocket be a bit larger") omzetten naar een opdracht die _pas_aan() kent.
TE = ((r"\btoo (?:big|large|huge|tall)\b", "smaller"), (r"\btoo (?:small|tiny|little)\b", "bigger"),
      (r"\btoo (?:fast|quick(?:ly)?)\b", "slower"), (r"\btoo slow(?:ly)?\b", "faster"))
MAAT = ((r"\b(?:bigger|larger|taller|huge|giant|enormous|gigantic|massive|enlarge|grow)\b", "bigger"), (r"\b(?:smaller|tinier|tiny|shrink)\b", "smaller"))
TEMPO = ((r"\b(?:faster|quicker|speed (?:it |that |things |everything )?up|more speed)\b", "faster"), (r"\b(?:slower|more slowly|slow(?:ed)? (?:it |that |things |everything )?down)\b", "slower"))
WEG_VRIJ = re.compile(r"\b(?:remove|delete|get rid of|without|lose|take (?:away|out)|take .+ (?:away|out)|(?:do not|don't|no longer) (?:want|need|like)|no more)\b")
HIERVAN = re.compile(r"\b(?:it|its|this|that|them|picture|image|visual|animation|simulation|scene|drawing|background|colou?rs?)\b", re.I)
ERBIJ_VRIJ = re.compile(r"\b(?:add|throw in|also|another|extra|include|put|as well|there (?:be|was|were|should|could)|with|missing|needs|too)\b")
NIEUW_DING = re.compile(r"\b(?:a|an|another|some|one|two|three|four|five|more|extra)\s+(?!(?:bit|little|lot)\b)[a-z].*")


def in_opdracht(vraag: str, dingen: list[dict]) -> str | None:
    """'hmm, the rocket is too small' -> 'make the rocket bigger'. None als de code het niet zeker weet."""
    t = vraag.lower().replace("\u2019", "'").strip(" .?!")
    woorden = {enkelvoud(w) for w in re.findall(r"[a-z]+", t)}
    ding = next((d["naam"] for d in dingen if set(d["naam"].split()) & woorden), None)
    for lijst in (TE, MAAT, TEMPO):
        for patroon, hoe in lijst:
            if re.search(patroon, t):
                return f"make the {ding} {hoe}" if ding else hoe if hoe in ("faster", "slower") else f"make it {hoe}"
    if WEG_VRIJ.search(t):
        return f"remove the {ding}" if ding else None
    if ERBIJ_VRIJ.search(t) and (m := NIEUW_DING.search(t)):
        wat = re.sub(r"(?:\W+(?:too|as well|please|also|there|in there|in it|to it|to that|to this|to the (?:picture|scene|visual)))+$", "", m[0])
        wat = re.sub(r"^a (?:few|couple of|bunch of)\b", "three", wat)
        nieuw, _ = ontleed(re.sub(r"^(?:another|some|more|extra)\b", "a", wat))
        if nieuw or not ding:
            return f"add {re.sub(r'^(?:another|some|more|extra)', 'a', wat)}"
    if kleur := next((w for w in re.findall(r"[a-z]+", t) if w in KLEUREN), None):
        return f"make {'the ' + ding if ding else 'it'} {kleur}"
    if ding and (m := re.search(rf"\b{ding}s?\b (?P<rest>.+)$", t)):
        return f"let the {ding} {re.sub(r'^(?:to|should|could|must|can|be) ', '', m['rest'])}"
    return None


class Simulatie:
    def __init__(self, ai=lambda: None, scherm=None):
        self._ai = ai
        self._scherm = scherm
        self._vorige = None   # alleen in het geheugen: (antwoord, tekst, dingen, tempo)

    async def direct(self, berichten):
        vraag = " ".join(berichten[-1]["content"].split()).strip(" .?!")
        # Ook na "shorter" kun je het beeld nog aanpassen.
        vorigen = [b["content"] for b in berichten[:-1] if b["role"] == "assistant"][-2:]
        terug = re.search(r"\b(?:back|again)\b", vraag, re.I)   # 'put the rocket back on' is geen extra raket
        if not terug and self._vorige and (self._vorige[0] in vorigen or self.te_zien()):
            if antwoord := await self._pas_aan(re.sub(_BELEEFD, "", vraag, flags=re.I).lower()):
                return antwoord
        gevonden = MAAK.match(vraag)
        if not gevonden or len(gevonden["rest"]) > 300 or EIGEN.search(gevonden["rest"]):
            return None
        rest = re.sub(r"^(?:how|what it looks like when|what happens when) ", "", gevonden["rest"], flags=re.I)
        if BEURS.search(rest):
            eigen = EIGEN_ONDERWERPEN["beurs"]
            return MetBeeld(" ".join(s["tekst"] for s in eigen["stappen"]), {"scene": "beurs", **eigen})
        dingen, onbekend = ontleed(rest)
        if not dingen and not gevonden["zeker"]:
            return None      # 'show me the Roman Empire': daar weet Wikipedia meer van
        if onbekend:
            dingen = await self._met_model(rest, onbekend) or dingen
        if not dingen:
            return ("I can only simulate things you can see, and I found none in your description. Try for example: "
                    "simulate two planets orbiting a star.")
        return self._toon(rest, dingen, 1.0, f"Here is {self._netjes(rest)}.")

    def te_zien(self) -> bool:
        return bool(self._vorige and self._scherm and self._scherm.open and self._scherm.huidig.beeld["scene"] == "simulatie")

    async def nieuw(self, verzoek):
        """Het AI-model denkt dat je iets wilt zien. De beschrijving komt uit je eigen zin."""
        vraag = " ".join(verzoek.vraag.split()).strip(" .?!")
        # 'put the rocket back on' is geen nieuwe raket
        if re.search(r"\b(?:back|again|earlier)\b", vraag, re.I) and self._scherm and self._scherm.beelden:
            return self._scherm.zoek_terug(vraag)
        gevonden = re.search(r"\b(?:see|show|draw|picture|imagine|simulate|animate|visual(?:ize)?(?: of)?|animation of|look at)(?: me| us)?\s+(?P<rest>(?:what |how )?.+)$", vraag, re.I)
        rest = gevonden["rest"] if gevonden else verzoek.over
        rest = re.sub(r"^(?:what (?:it looks like when |it would look like if )?|how |it if |when |if )", "", rest, flags=re.I)
        rest = re.sub(r"(?:\W+(?:looks like|please|for me|would look like))+$", "", rest, flags=re.I)
        if not rest or EIGEN.search(rest):
            rest = verzoek.over
        if not rest or EIGEN.search(rest):
            return None
        dingen, onbekend = ontleed(rest)
        if not dingen:
            return None        # daar weet Wikipedia misschien meer van
        if onbekend:
            dingen = await self._met_model(rest, onbekend) or dingen
        return self._toon(rest, dingen, 1.0, f"Here is {self._netjes(rest)}.")

    async def wijzig(self, verzoek):
        """Iets aan het beeld veranderen, in je eigen woorden."""
        if opdracht := in_opdracht(verzoek.vraag, self._vorige[2]):
            if antwoord := await self._pas_aan(opdracht):
                return antwoord
        s = self._scherm   # 'I want the volcano instead': dat is geen wijziging maar een beeld van eerder
        if s and any(b is not s.huidig and b.onderwerp.lower() in verzoek.vraag.lower() for b in s.beelden):
            return s.zoek_terug(verzoek.vraag)
        if not HIERVAN.search(verzoek.vraag) and not any(d["naam"] in verzoek.vraag.lower() for d in self._vorige[2]):
            return None     # dit ging niet over het beeld
        return HoudBeeld("I am not sure what you would like to change. The size, a colour, the speed, or something in the picture?")

    async def _met_model(self, tekst, onbekend):
        meld_tussendoor("Let me build that.")
        return ontleed(tekst, await vraag_model(self._ai(), tekst, onbekend))[0]

    @staticmethod
    def _netjes(tekst):
        tekst = tekst.strip(" .")
        return tekst if re.match(r"(?:a|an|the)\b", tekst, re.I) else f"your scene: {tekst}"

    @staticmethod
    def _namen(origineel, regel):
        """'the titanic' -> 'the Titanic', en planeten zonder 'the'."""
        for w in re.findall(r"\b[A-Z][a-z]+\b", origineel):
            regel = re.sub(rf"\b{w.lower()}\b", w, regel)
        regel = re.sub(r"\b[Tt]he (mercury|venus|mars|jupiter|saturn|uranus|neptune|pluto)\b", lambda m: m[1].capitalize(), regel, flags=re.I)
        return regel

    def _toon(self, tekst, dingen, tempo, antwoord, waar=None, vervangt=False):
        beeld = bouw(tekst, dingen, tempo, waar)
        groepen = {}
        for o in beeld["objecten"]:
            groepen.setdefault(o["naam"], []).append(o)
        namen = {o["id"]: o["naam"] for o in beeld["objecten"]}
        stappen = [{"kop": n.capitalize(), "naam": n,
                    "tekst": self._namen(tekst, zin({**os[0], "aantal": len(os), "doel": namen.get(os[0].get("doel"))},
                                              [{**o, "doel": namen.get(o.get("doel"))} for o in beeld["objecten"]]))} for n, os in groepen.items()]
        vreemd = [d["naam"] for d in dingen if d["teken"] == "onbekend"]
        if vreemd:
            antwoord += f" I have no drawing for {' and '.join(vreemd)}, so I used a simple shape."
        feiten = [("You asked for", tekst), ("Change it", "\u201cUltron, slower\u201d, \u201cmake the " + next((d for d in dingen if d["plek"] not in ("weer", "zee")), dingen[0])["naam"] + " bigger\u201d or \u201cadd a moon\u201d"),
                  ("Good to know", "This shows the idea. It is not exact and not to scale.")]
        self._vorige = nu = (antwoord, tekst, dingen, tempo, waar)

        def herstel():
            self._vorige = nu

        return MetBeeld(antwoord, {
            "scene": "simulatie", "titel": tekst if len(tekst) < 46 else tekst[:44].rsplit(" ", 1)[0] + "…", "onder": "Simulation from your description",
            "stappen": stappen, "feiten": [{"kop": k, "waarde": w} for k, w in feiten], **beeld},
            onderwerp=next((d for d in dingen if d["plek"] not in ("weer", "zee")), dingen[0])["naam"], vervangt=vervangt, herstel=herstel)

    async def _pas_aan(self, vraag):
        _, tekst, dingen, tempo, waar = self._vorige
        dingen = copy.deepcopy(dingen)
        if m := SNELHEID.match(vraag):
            snel = m["hoe"] in ("faster", "quicker", "up", "speed up")
            return self._toon(tekst, dingen, min(4, max(.2, tempo * (1.7 if snel else .55))), "Faster." if snel else "Slower.", waar, True)
        if EIGEN.search(vraag):
            return None

        def zoek(stuk):
            woorden = [enkelvoud(w) for w in re.findall(r"[a-z]+", stuk)]
            raak = [d for d in dingen if set(d["naam"].split()) & set(woorden)]
            return raak or (dingen[:1] if re.search(r"\b(?:it|them)\b", stuk) else [])

        if m := WEG.match(vraag):
            weg = zoek(m["wat"])
            if not weg or len(weg) == len(dingen):
                return "I cannot remove that, because nothing would be left." if weg else None
            return self._toon(tekst, [d for d in dingen if d not in weg], tempo, f"I removed the {weg[0]['naam']}.", waar, True)
        if m := ERBIJ.match(vraag):
            nieuw, onbekend = ontleed(m["wat"])
            if onbekend:
                nieuw = await self._met_model(m["wat"], onbekend)
            if not nieuw:
                return None
            toegevoegd = []
            for d in nieuw:
                oud = next((o for o in dingen if o["naam"] == d["naam"]), None)
                if oud and toegevoegd and d["naam"] == toegevoegd[0].get("doel"):
                    continue          # 'add a moon around the earth': de aarde staat er al
                if oud:
                    oud["aantal"] = min(10, oud["aantal"] + d["aantal"])
                else:
                    dingen.append(d)
                toegevoegd.append(d)
            return self._toon(tekst, dingen, tempo, f"I added {toegevoegd[0]['naam']}." if toegevoegd[0]["plek"] == "weer" else f"I added the {toegevoegd[0]['naam']}.", waar, True)
        if m := VERANDER.match(vraag):
            stuk, raak = m["wat"], zoek(m["wat"])
            if not raak or re.match(r"(?:it|that) (?:a (?:bit|little) )?shorter", stuk):  # dat gaat over het antwoord
                return None
            woorden, d = re.findall(r"[a-z]+", stuk), raak[0]
            factor = 1.5 if re.search(r"\b(?:bigger|larger|taller|big|huge)\b", stuk) else .65 if re.search(r"\b(?:smaller|shorter|tiny|small)\b", stuk) else None
            kleur = next((KLEUREN[w] for w in woorden if w in KLEUREN), None)
            doet = next((x for w in woorden if (x := wat_doet(w))), None)
            if "around" in woorden:
                doet = "baan"
            elif "to" in woorden and doet == "rijden" and len(raak) > 1:
                doet = "naar"
            is_nu = f"The {d['naam']} {'are' if d['aantal'] > 1 else 'is'}"
            zin = f"I changed the {d['naam']}."
            if factor:
                zin = f"{is_nu} {'bigger' if factor > 1 else 'smaller'} now."
                d["maat"] = min(5, max(.2, d["maat"] * factor))
            elif kleur:
                zin = f"{is_nu} {next(w for w in woorden if w in KLEUREN)} now."
                d["kleur"] = kleur
            elif re.search(r"\b(?:faster|slower)\b", stuk):
                d["vaart"] = d.get("vaart", 1) * (1.7 if "faster" in woorden else .55)
            elif doet:
                d["doet"] = doet
                d["doel"] = raak[1]["naam"] if len(raak) > 1 else None
                d.pop("kant", None)
                if "left" in woorden:
                    d["kant"] = "left"
            else:
                return None
            return self._toon(tekst, dingen, tempo, zin, waar, True)
        return None


def start(jarvis) -> None:
    simulatie = Simulatie(ai=lambda: jarvis.ai.get("ai_lokaal"), scherm=jarvis.scherm)  # nooit het betaalde model
    jarvis.agenten["simulatie"] = Agent(
        label="Simulator",
        kan="Simulate a scene you describe, such as 'Show me a rocket launching into space', and change it: 'make the rocket bigger'.",
        direct=simulatie.direct,
        functies=[
            Functie("change_visual", "change something in the picture on the screen: its colour, size or speed, or add or remove something",
                    simulatie.wijzig, lambda b: simulatie.te_zien()),
            Functie("new_visual", "the user would like to see a new scene, drawing or animation of something they describe",
                    simulatie.nieuw, met_over=True, anders="explain"),
        ],
    )
