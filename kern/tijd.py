"""Haalt een moment uit gewone taal (Engels en Nederlands): "tomorrow at five", "over tien minuten".

Dit doet de code en niet het AI-model, want een klein model rekent te vaak verkeerd met tijd.
"""

import re
from datetime import datetime, time, timedelta

GETALLEN = {w: i for i, rij in enumerate([
    (), ("one", "een", "één"), ("two", "twee"), ("three", "drie"), ("four", "vier"), ("five", "vijf"),
    ("six", "zes"), ("seven", "zeven"), ("eight", "acht"), ("nine", "negen"), ("ten", "tien"),
    ("eleven", "elf"), ("twelve", "twaalf"), ("thirteen", "dertien"), ("fourteen", "veertien"),
    ("fifteen", "vijftien"), ("sixteen", "zestien"), ("seventeen", "zeventien"),
    ("eighteen", "achttien"), ("nineteen", "negentien"), ("twenty", "twintig"),
]) for w in rij}
GETALLEN |= {"thirty": 30, "dertig": 30, "forty": 40, "veertig": 40, "fifty": 50, "vijftig": 50,
             "vijfentwintig": 25, "vijfenveertig": 45}
_WOORD = "|".join(sorted(GETALLEN, key=len, reverse=True))
GETAL = rf"(?:\d{{1,3}}|(?:twenty|thirty|forty|fifty)[ -](?:one|two|three|four|five|six|seven|eight|nine)|(?:{_WOORD}))"
UUR = rf"(?:\d{{1,2}}|(?:{_WOORD}))"

DAGEN = [("monday", "maandag"), ("tuesday", "dinsdag"), ("wednesday", "woensdag"), ("thursday", "donderdag"),
         ("friday", "vrijdag"), ("saturday", "zaterdag"), ("sunday", "zondag")]
MAANDEN = [("january", "januari"), ("february", "februari"), ("march", "maart"), ("april",), ("may", "mei"),
           ("june", "juni"), ("july", "juli"), ("august", "augustus"), ("september",), ("october", "oktober"),
           ("november",), ("december",)]
_DAG = "|".join(n for rij in DAGEN for n in rij)
_MAAND = "|".join(n for rij in MAANDEN for n in rij)

OCHTEND, MIDDAG, AVOND = "ochtend", "middag", "avond"
STANDAARD = {None: time(9), OCHTEND: time(9), MIDDAG: time(14), AVOND: time(20)}
DAGDEEL = {
    "morning": OCHTEND, "ochtend": OCHTEND, "afternoon": MIDDAG, "middag": MIDDAG,
    "evening": AVOND, "night": AVOND, "avond": AVOND, "tonight": AVOND, "vanavond": AVOND,
    "vanmiddag": MIDDAG, "vanochtend": OCHTEND, "vanmorgen": OCHTEND,
    "'s ochtends": OCHTEND, "'s morgens": OCHTEND, "'s middags": MIDDAG, "'s avonds": AVOND,
}

DUUR = re.compile(
    rf"\b(?:in|over|within|binnen)\s+(?:(?P<vast>half an hour|(?:een )?half ?uur|(?:a |an )?quarter of an hour|"
    rf"(?:een )?kwartier|anderhalf uur|an hour and a half)|(?P<n>{GETAL}|an?|een)\s*"
    rf"(?P<maat>seconds?|seconden?|minutes?|mins?|minuten|minuut|minuutjes|hours?|uur|uren|days?|dagen|dag|weeks?|weken)"
    rf"(?P<half> and a half)?(?:\s+(?:and|en)\s+(?P<n2>{GETAL})\s*(?:minutes?|minuten))?)\b", re.I)
VAST = {"half an hour": 30, "half uur": 30, "halfuur": 30, "quarter of an hour": 15, "kwartier": 15,
        "anderhalf uur": 90, "an hour and a half": 90}

DATUM = re.compile(
    rf"\b(?:(?:on|for|op|by)\s+)?(?:the\s+)?(?:(?P<d1>\d{{1,2}})(?:st|nd|rd|th|e)?\s+(?:of\s+)?(?P<m1>{_MAAND})"
    rf"|(?P<m2>{_MAAND})\s+(?:the\s+)?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?)\b", re.I)
DAG = re.compile(
    rf"\b(?:(?:on|for|by|op)\s+)?(?:(?P<over>(?:the )?day after tomorrow|overmorgen)|(?P<morgen>tomorrow|morgen)"
    rf"|(?P<nu>today|vandaag|tonight|vanavond|vanmiddag|vanochtend|vanmorgen|this (?:morning|afternoon|evening))"
    rf"|(?P<volgende>next |volgende )?(?P<week>{_DAG})|(?P<weekverder>next week|volgende week))"
    rf"(?:\s*(?P<deel>morning|afternoon|evening|night|ochtend|middag|avond))?\b", re.I)
DEEL = re.compile(r"(?:\b(?:in the|at)\s+(?P<a>morning|afternoon|evening|night)\b"
                  r"|(?P<b>'s (?:ochtends|morgens|middags|avonds))\b)", re.I)

_AMPM = r"(?P<ap>[ap]\.?\s?m\b\.?)"
_VOOR = r"(?:\b(?:at|by|around|before|om|tegen|rond|voor)\s+(?:about\s+)?)"
KLOK = [re.compile(p, re.I) for p in (
    rf"{_VOOR}?\b(?P<u>\d{{1,2}}):(?P<m>\d{{2}})(?:\s*{_AMPM}|\s*uur\b|\s*o'?clock\b)?",
    rf"{_VOOR}(?P<u>\d{{1,2}})[.h](?P<m>\d{{2}})\b(?:\s*{_AMPM}|\s*uur\b)?",
    rf"{_VOOR}?\b(?P<u>{UUR})\s*{_AMPM}",
    rf"{_VOOR}?\bhalf past\s+(?P<halfna>{UUR})\b(?:\s*{_AMPM})?",
    rf"{_VOOR}?\b(?:a )?quarter (?P<kw>past|to)\s+(?P<u>{UUR})\b(?:\s*{_AMPM})?",
    rf"{_VOOR}?\bkwart (?P<kw>over|voor)\s+(?P<u>{UUR})\b",
    rf"\bom\s+half\s+(?P<halfvoor>{UUR})\b",
    rf"\bhalf\s+(?P<halfvoor>een|één|twee|drie|vier|vijf|zes|zeven|acht|negen|tien|elf|twaalf)\b",
    rf"{_VOOR}?\bhalf\s+(?P<halfna>{UUR})\b",
    rf"{_VOOR}?\b(?P<min>{GETAL})\s+(?:minutes? )?(?P<rel>past|to)\s+(?P<u>{UUR})\b(?:\s*{_AMPM})?",
    rf"{_VOOR}?\b(?P<min>vijf|tien|twintig|5|10|20)\s+(?P<rel>over|voor)\s+(?P<u>{UUR})\b",
    rf"{_VOOR}?\b(?P<u>{UUR})\s*(?:o'?clock|uur)\b(?:\s*{_AMPM})?",
    rf"{_VOOR}?\b(?P<vast>noon|midday|midnight|middernacht)\b",
    rf"{_VOOR}(?P<u>{UUR})\s+(?P<mw>(?:twenty|thirty|forty|fifty)[ -](?:five)|ten|fifteen|twenty|thirty|forty|fifty)\b"
    r"(?!\s*(?:minutes|people|times))",
    rf"{_VOOR}(?P<u>{UUR})\b(?!\s*(?:%|percent|euros?|dollars?|minutes?|minuten|hours?|days?|dagen|people|times|places))",
)]


def getal(tekst: str) -> int:
    tekst = tekst.lower().strip()
    if tekst.isdigit():
        return int(tekst)
    return sum(GETALLEN[d] for d in re.split(r"[ -]", tekst))


def _klok(m: re.Match) -> tuple[int, int, str | None, bool] | None:
    """(uur, minuut, am/pm, zeker) - zeker als het geen twijfel laat tussen ochtend en avond."""
    g = m.groupdict()
    if vast := g.get("vast"):
        return (12 if vast.lower() in ("noon", "midday") else 0), 0, None, True
    uur = getal(g.get("u") or g.get("halfna") or g.get("halfvoor"))
    minuut = 0
    if g.get("m"):
        minuut = int(g["m"])
    elif g.get("mw"):
        minuut = getal(g["mw"])
    elif g.get("halfna"):
        minuut = 30
    elif g.get("halfvoor"):
        minuut = -30
    elif g.get("kw"):
        minuut = 15 if g["kw"].lower() in ("past", "over") else -15
    elif g.get("rel"):
        minuut = getal(g["min"]) * (1 if g["rel"].lower() in ("past", "over") else -1)
    if uur > 24 or not -60 < minuut < 60:
        return None
    ap = (g.get("ap") or "").lower()[:1] or None
    if ap and not 1 <= uur <= 12:
        ap = None
    zeker = uur > 12 or uur == 0 or (g.get("u") or "").startswith("0")
    return uur % 24, minuut, ap, zeker


def kloktijd(tekst: str) -> tuple[int, int, str | None, bool] | None:
    """Alleen een kloktijd: 'eleven', '23:30', 'seven in the morning'. (uur, minuut, am/pm of None, zeker)"""
    tekst = tekst.replace("\u2019", "'").strip()
    for patroon in KLOK:
        if (m := patroon.search(f"at {tekst}")) and (klok := _klok(m)):
            uur, minuut, ap, zeker = klok
            if not ap and not zeker and (d := DEEL.search(tekst)):
                deel = DAGDEEL[(d["a"] or d["b"]).lower()]
                ap = "a" if deel == OCHTEND or uur == 12 or "night" in d[0].lower() and uur < 6 else "p"
            return uur, minuut, ap, zeker
    return None


def _op_dag(dag: datetime, uur: int, minuut: int) -> datetime:
    return datetime.combine(dag.date(), time(0)) + timedelta(hours=uur, minutes=minuut)


def vind_tijd(tekst: str, nu: datetime) -> tuple[datetime | None, str]:
    """(moment, tekst zonder de tijd). Geen tijd gevonden: (None, tekst).
    Het moment kan voorbij zijn als er letterlijk een voorbije tijd staat."""
    tekst = tekst.replace("’", "'")
    rest = tekst

    def knip(m):
        nonlocal rest
        rest = f"{rest[:m.start()]} \x00 {rest[m.end():]}"  # \x00: hier stond een tijd

    basis = nu
    dag = deel = None
    vandaag = False
    if m := DUUR.search(rest):
        maat = (m["maat"] or "").lower()
        if m["vast"]:
            minuten = VAST[re.sub(r"^(een|an?) (?=half ?uur|quarter|kwartier)", "", m["vast"].lower())]
        else:
            n = 1 if m["n"].lower() in ("a", "an", "een") else getal(m["n"])
            per = 1 / 60 if maat[0] == "s" else 1 if maat[0] == "m" else 60 if maat[0] in "hu" else 1440 if maat[0] == "d" else 10080
            minuten = (n + (0.5 if m["half"] else 0)) * per + (getal(m["n2"]) if m["n2"] else 0)
        knip(m)
        if maat[:1] not in ("d", "w"):
            return nu + timedelta(minutes=minuten), rest
        basis = nu + timedelta(minutes=minuten)
        dag = basis
    elif m := DATUM.search(rest):
        maandnaam = (m["m1"] or m["m2"]).lower()
        maand = next(i for i, rij in enumerate(MAANDEN, 1) if maandnaam in rij)
        for jaar in range(nu.year, nu.year + 5):  # 29 februari bestaat niet elk jaar
            try:
                dag = datetime(jaar, maand, int(m["d1"] or m["d2"]))
            except ValueError:
                continue
            if dag.date() >= nu.date():
                break
        else:
            return None, tekst
        knip(m)
    elif m := DAG.search(rest):
        woord = (m["nu"] or "").lower()
        deel = DAGDEEL.get(woord) or DAGDEEL.get(woord.removeprefix("this ")) or DAGDEEL.get((m["deel"] or "").lower())
        if m["over"]:
            dag = nu + timedelta(days=2)
        elif m["morgen"]:
            dag = nu + timedelta(days=1)
        elif m["weekverder"]:
            dag = nu + timedelta(days=7)
        elif m["week"]:
            nummer = next(i for i, rij in enumerate(DAGEN) if m["week"].lower() in rij)
            dag = nu + timedelta(days=(nummer - nu.weekday()) % 7)
            if m["volgende"] and dag.date() == nu.date():
                dag += timedelta(days=7)
        else:
            dag, vandaag = nu, True
        knip(m)
    if m := DEEL.search(rest):
        deel = DAGDEEL[(m["a"] or m["b"]).lower()]
        knip(m)

    klok = None
    for patroon in KLOK:
        for m in patroon.finditer(rest):
            if klok := _klok(m):
                knip(m)
                break
        if klok:
            break

    if klok is None:
        if dag is None:
            return (None, tekst)
        if basis is not nu:  # "in two days" zonder kloktijd
            return basis, rest
        t = STANDAARD[deel]
        moment = _op_dag(dag, t.hour, t.minute)
        if vandaag and moment <= nu:
            return (None, tekst) if deel is None else (moment, rest)
        if moment <= nu:
            moment += timedelta(days=7)
        return moment, rest

    uur, minuut, ap, zeker = klok
    if ap:
        uren = [uur % 12 + (12 if ap == "p" else 0)]
    elif zeker or uur == 0:
        uren = [uur]
    elif deel:
        uren = [uur % 12 + (0 if deel == OCHTEND and uur != 12 else 12)]
        if deel == OCHTEND and uur == 12:
            uren = [12]
        if deel == AVOND and uur == 12:
            uren = [24]
    else:
        uren = [uur % 12, uur % 12 + 12]

    if dag is not None and not vandaag:
        if len(uren) == 2:  # "Friday at three": overdag tussen 7 en 19 uur
            uren = [next(u for u in uren if 7 <= u < 19)]
        moment = _op_dag(dag, uren[0], minuut)
        if moment <= nu:
            moment += timedelta(days=7)  # vandaag is die weekdag, maar het is al later
        return moment, rest
    kandidaten = [_op_dag(nu + timedelta(days=d), u, minuut) for d in ((0,) if vandaag else (0, 1)) for u in uren]
    komend = [k for k in kandidaten if k > nu]
    wakker = [k for k in komend if time(7) <= k.time() < time(23)]
    if len(uren) == 2 and wakker:
        return min(wakker), rest
    return (min(komend) if komend else max(kandidaten)), rest
