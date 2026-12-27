"""Uitleg met beeld: "Explain how the stock market works". Ultron vertelt het en toont het op een eigen scherm.

Een paar onderwerpen hebben een eigen animatie met een vaste, nagekeken tekst. Al het andere komt
uit Wikipedia (gratis, geen account): "Tell me about X" letterlijk, en bij een echte vraag ("How did X ...")
vat het gratis AI-model de stukken samen die erbij passen. Dat staat dan ook op het scherm.
Uit te zetten: uitleg = uit onder [modules]; alleen Wikipedia: wikipedia = uit onder [uitleg].
"""

import asyncio
import logging
import math
import re
from collections import OrderedDict
from urllib.parse import urlsplit

import httpx2
from fastapi import HTTPException, Response

from kern.agenten import Agent, Functie, MetBeeld, meld_tussendoor

log = logging.getLogger("jarvis")

WIKI = "https://en.wikipedia.org/w/api.php"
PLAATJES_VAN = ("upload.wikimedia.org", "thumb.wikimedia.org")
SOORTEN = ("image/jpeg", "image/png", "image/webp", "image/gif")
MAX_PLAATJE = 4_000_000
BEWAAR_PLAATJES = 10  # meer dan kern/scherm.py aan beelden bewaart

_BELEEFD = r"^\W*(?:(?:hey|so|ok|okay|and|please|can you|could you|would you|will you|ultron)\W+)*"
VRAAG = re.compile(
    _BELEEFD + r"(?:"
    r"(?:explain|show)(?: to)?(?: me| us)?(?: about)?"
    r"|(?:tell|teach) (?:me|us)(?: more| something| everything)? about"
    r"|(?:give me )?(?:some )?(?:more )?information (?:about|on)"
    r"|i (?:want|would like) to (?:know|learn)(?: more)? about"
    r"|i(?:'ve| have)? (?:never|always|still don't|don't) (?:really |quite |fully )?(?:understood|understand|wondered|got|get|knew|know)(?: about)?(?= (?:how|why|what (?:causes?|happens?)) )"
    r"|i(?:'m| am| was)? (?:also )?(?:really |just |very |always )?(?:curious|wonder(?:ing)?)(?: (?:about|to know))?"
    r"|(?:help me (?:to )?understand|walk me through|teach (?:me|us))(?: (?:something |a (?:bit|little) )?about)?"
    r"|leg (?:me |mij )?(?:eens )?uit"
    r"|what (?:can|could) you tell (?:me|us) about|what do you know about"
    r"|(?:do|can|could) you (?:know|explain)(?: to me)?(?: about)?"
    r"|(?=(?:how|why) (?:does|do|did|is|are|was|were|can) )|(?=what (?:causes?|caused|happens?|happened) )"
    r")\s*(?P<rest>.+)$", re.I | re.S)
# Gaat het over jezelf of over iets van eerder, dan is het een gewoon gesprek.
EIGEN = re.compile(r"\b(?:i|me|my|mine|we|our|you|your|yourself|this|that|these|those|it|them|again|"
                   r"weather|today|tonight|tomorrow|yesterday)\b", re.I)
SPECIFIEK = re.compile(r"\b(?:how|why|what (?:causes?|caused|happens?|happened))\b", re.I)
AARDE = re.compile(r"(?=.*\bearth\b)(?=.*\b(?:sun|orbit\w*|rotat\w*|spin\w*|revolv\w*)\b)", re.I)
BEURS = re.compile(r"\b(?:stock ?markets?|stock exchanges?|share market|(?:stocks|shares) work)\b", re.I)


# Een vervolgvraag over wat er te zien is: "and why do they erupt?", "who built it?"
_NAAR = r"(?:it|they|them|he|she|him|her|that|this|those|these|its|their|his)"
VERVOLG = re.compile(
    r"^\W*(?:(?:hey|so|ok|okay|and|but|please|well|also|ultron)\W+)*"
    r"(?:(?:can|could|do) you (?:tell me|explain|know)(?: to me)?\W+)?"
    r"(?:how|why|what|when|where|who|which)\b"
    rf"(?:(?: (?!i\b|you\b|we\b)\w+){{0,2}} (?:does|do|did|is|are|was|were|can|could|will|would|has|have) {_NAAR}\b.*"
    rf"|(?: (?!i\b|you\b|we\b|my\b|your\b)\w+){{1,4}} {_NAAR}\W*$|(?: about)? {_NAAR}\b.*)", re.I | re.S)
GEEN_VERVOLG = re.compile(r"\b(?:i|me|my|mine|we|our|you|your|time|day|date|weather|late|today|tonight|tomorrow)\b", re.I)
MEER = re.compile(
    _BELEEFD + r"(?:(?:tell|show|teach) (?:me|us) (?:(?:a (?:bit|little)|some|something|even) )?more(?: (?:facts?|info(?:rmation)?|details?))?|give (?:me|us) (?:some )?more(?: (?:facts?|info(?:rmation)?|details?))?|what else (?:can|could) you tell (?:me|us)|(?:go on|more|more details?|what else|anything else)|"
    r"i(?:'d| would) (?:like|love) to (?:know|hear) more|i want to (?:know|hear) more)(?: (?:about|on) (?:it|that|this|them|those))?(?:\W+please)?\W*$", re.I)


def onderwerp(vraag: str) -> str | None:
    """'Explain to me how the earth rotates around the sun' -> 'earth rotates around sun'"""
    gevonden = VRAAG.match(" ".join(vraag.split()))
    if not gevonden:
        return None
    rest = gevonden["rest"].strip(" .?!")
    rest = re.sub(r"(?: to me| for me|,? please)+$", "", rest, flags=re.I)
    rest = re.sub(r"^(?:how|what|why) (?:(?:does|do|did|is|are|was|were|can) )?", "", rest, flags=re.I)
    rest = re.sub(r"^(?:a |an |the |some )?(?:pictures?|photos?|images?) of ", "", rest, flags=re.I)
    rest = re.sub(r"^(?:caused?|causes|makes?|happen(?:s|ed)?(?: (?:when|if|to|during|in|inside))?) ", "", rest, flags=re.I)
    rest = re.sub(r"\b(?:the|a|an)\b", "", rest, flags=re.I)
    rest = re.sub(r"\s+(?:works?|is|are)$", "", " ".join(rest.split()), flags=re.I)
    return rest or None


def _stappen(*paren):
    return [{"kop": kop, "tekst": tekst} for kop, tekst in paren]


def _feiten(*paren):
    return [{"kop": kop, "waarde": waarde} for kop, waarde in paren]


EIGEN_ONDERWERPEN = {
    "aarde": {
        "gesproken": "The Sun's gravity pulls the Earth in, but we race sideways so fast that we keep missing it. One lap is a year.",
        "titel": "Earth around the Sun",
        "onder": "Orbit simulation, not to scale",
        "stappen": _stappen(
            ("Gravity", "The Sun is so heavy that its gravity keeps pulling the Earth towards it."),
            ("Speed", "The Earth also races sideways, so instead of falling into the Sun it keeps going around it."),
            ("One year", "One full trip around the Sun takes about three hundred and sixty five days, which is one year."),
            ("Day and night", "While it travels, the Earth spins once a day, so your side turns into the light and out again."),
            ("Seasons", "The Earth is tilted, so each half gets more direct sunlight for part of the year, and that gives us seasons."),
        ),
        "feiten": _feiten(
            ("Distance to the Sun", "about 150 million km"),
            ("Orbit speed", "about 30 km per second"),
            ("One orbit", "365.25 days"),
            ("One spin", "23 hours 56 minutes"),
            ("Tilt", "23.4 degrees"),
            ("Sunlight takes", "about 8 minutes 20 seconds"),
        ),
    },
    "beurs": {
        "gesproken": "Think of it as a market for small pieces of companies. What a piece costs depends on how many people want it.",
        "titel": "The stock market",
        "onder": "How a share changes hands",
        "stappen": _stappen(
            ("Shares", "A company that wants money can cut itself into small pieces, called shares, and sell them."),
            ("The exchange", "Those shares are then traded on a stock exchange, a marketplace where buyers and sellers meet."),
            ("Your order", "You place your order with a broker, and the exchange matches it with someone who wants the opposite."),
            ("The price", "When more people want to buy than to sell, the price goes up, and in the opposite case it goes down."),
            ("Gain or loss", "You gain or lose money as the price changes, and some companies also pay out part of their profit, called a dividend."),
        ),
        "feiten": _feiten(
            ("A share", "a small piece of a company"),
            ("A broker", "places your order for you"),
            ("An index", "many shares summed up in one number"),
            ("A dividend", "profit paid out to shareholders"),
            ("Risk", "prices can fall, and you can lose money"),
        ),
    },
}


def eigen_beeld(scene: str) -> MetBeeld:
    eigen = dict(EIGEN_ONDERWERPEN[scene])
    return MetBeeld(eigen.pop("gesproken"), {"scene": scene, **eigen}, onderwerp={"aarde": "Earth's orbit", "beurs": "stock market"}[scene])


def verdeel(delen: list[str]) -> tuple[list[str], list[str]]:
    """Eén of twee zinnen om te zeggen; de rest komt op het scherm. Nooit dezelfde zin in allebei."""
    n = 2 if len(delen) > 3 and len(delen[0]) + len(delen[1]) < 220 else 1
    return delen[:n], delen[n:]


def zinnen(tekst: str) -> list[str]:
    tekst = re.sub(r"\s*\((?:[^()]|\([^()]*\))*\)", "", " ".join(tekst.split()))  # haakjes lezen slecht voor
    return [z for z in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", tekst) if len(z) > 1]


def _kop(zin: str) -> str:
    woorden = zin.split()
    return " ".join(woorden[:4]).rstrip(",.;:") + ("…" if len(woorden) > 4 else "")


VOORZETSEL = set("of in on at for from to by with without between and or through during inside is are was".split())


def titels(gezocht: str) -> list[str]:
    """Mogelijke titels, langste eerst: 'black holes form' -> black holes form, black holes, black.
    Nooit knippen vóór 'of', 'in' en dergelijke: 'history of rome' gaat niet over 'history'."""
    w = [x for x in re.sub(r"[|#<>\[\]{}]", " ", gezocht).split()]
    uit = []
    for n in range(len(w), 0, -1):
        rest = w[n].lower() if n < len(w) else ""
        if w[n - 1].lower() in VOORZETSEL or (rest in VOORZETSEL and rest not in ("is", "are", "was")):
            continue
        uit.append(" ".join(w[:n]))
    return uit


# Woorden die niets zeggen over waar een stuk tekst over gaat.
LEEG = set("the and how why what when does did are was were can could you tell know explain about its their they them "
           "that this with from into for get gets got find finds found make makes made show please really actually "
           "ultron cause causes caused happen happens happened work works".split())


def stammen(tekst: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z0-9]{3,}", tekst.lower()) if w not in LEEG}


def beste_stukken(vraag: str, stukken: list[tuple[str, str]], gewoon: set[str], tekens: int = 4500):
    """De alinea's die het best bij de vraag passen. Zeldzame woorden tellen zwaarder; woorden uit het
    onderwerp zelf (gewoon) staan overal en tellen nauwelijks. Leeg als het echte vraagwoord nergens staat."""
    gevraagd = stammen(vraag)
    per_stuk = [(titel, tekst, stammen(tekst), stammen(titel)) for titel, tekst in stukken]
    gewicht = {w: math.log(1 + len(stukken) / (1 + sum(w in s for _, _, s, _ in per_stuk))) * (0.3 if w in gewoon else 1)
               for w in gevraagd}
    punten = [(sum(gewicht[w] for w in gevraagd & s) + sum(0.7 * gewicht[w] for w in gevraagd & t), -i)
              for i, (_, _, s, t) in enumerate(per_stuk)]
    eigen = gevraagd - gewoon
    if eigen and not any(eigen & (s | t) for _, _, s, t in per_stuk):
        return []
    uit, lengte = [], 0
    for score, i in sorted(punten, reverse=True):
        titel, tekst, _, _ = per_stuk[-i]
        if score <= 0 or lengte > tekens - 300 or len(uit) == 6:
            break
        uit.append((titel, tekst[:1000]))
        lengte += len(uit[-1][1])
    return uit


OPDRACHT = (
    "Answer the user's question using only the given text from Wikipedia. Start directly with the answer and stay on "
    "exactly what is asked. Use 3 or 4 short, clear sentences without lists or headings. Use plain words, because it is read aloud. "
    "If the text does not answer the question, reply only: NO ANSWER"
)


MEER_OPDRACHT = (
    "Tell the user the most interesting points from the given Wikipedia text. Use 3 or 4 short, clear sentences in plain words, "
    "without lists or headings, because it is read aloud. Use only what is in the text and start directly with the first point."
)
SAMENVATTING = "Summary of Wikipedia by your local AI model"


def schoon_antwoord(tekst: str | None) -> list[str]:
    if not tekst or "NO ANSWER" in tekst.upper():
        return []
    regels = [re.sub(r"^\W*(?:\d+[.)]\s+)?", "", r) for r in tekst.replace("*", "").split("\n")]
    regels = [r for r in regels if r and not re.match(r"(?:here (?:are|is)|sure|based on)\b.*:$", r, re.I)]
    tekst = re.sub(r"^(?:according to|based on) the (?:given |provided )?(?:wikipedia )?text(?: from wikipedia)?,? ", "", " ".join(regels), flags=re.I)
    delen = zinnen(tekst[:1].upper() + tekst[1:])
    return [z for z in delen if z[-1] in ".!?"][:5]  # een afgebroken laatste zin valt weg


def _past(gezocht: str, titel: str) -> bool:
    """Wikipedia geeft altijd wel iets terug. Deelt de titel geen woord met de vraag, dan liever niets."""
    stam = lambda t: {w[:5] for w in re.findall(r"[a-z0-9]{3,}", t.lower())}
    return bool(stam(gezocht) & stam(titel))


class Uitleg:
    def __init__(self, wikipedia: bool = True, contact: str = "", transport=None, ai=lambda: None, scherm=None):
        self._scherm = scherm
        self._mislukt = ""   # deze vraag net al opgezocht zonder resultaat
        self._verteld: dict[str, int] = {}  # 'tell me more': hoeveel alinea's van dit artikel je al hoorde
        self.wikipedia = wikipedia
        # Wikipedia weigert zoekopdrachten van programma's die niet zeggen wie je kunt bereiken.
        # Wat er staat kiest de eigenaar zelf (WIKIPEDIA_CONTACT in .env); leeg = niets persoonlijks meesturen.
        naam = f"Ultron/1.0 ({contact}) httpx2" if contact else "Ultron/1.0 (private single-user assistant) httpx2"
        self.plaatjes: OrderedDict[int, tuple[bytes, str]] = OrderedDict()  # alleen in het geheugen
        self._ai = ai  # geeft het gratis model, of None
        self._nummer = 0
        self.wacht = 1.0
        self._http = lambda: httpx2.AsyncClient(
            transport=transport, timeout=httpx2.Timeout(8, connect=4), headers={"User-Agent": naam})

    async def direct(self, berichten):
        vraag = berichten[-1]["content"]
        if (over := self._scherm and self._scherm.gaat_over(berichten)) and self.wikipedia:
            if MEER.match(vraag):
                return await self._meer(over.onderwerp)
            if len(vraag.split()) <= 14 and VERVOLG.match(vraag) and not GEEN_VERVOLG.search(vraag):
                return await self._over_dit(vraag, over.onderwerp)
        gezocht = onderwerp(vraag)
        if not gezocht:
            return None
        if eigen := self._eigen(vraag, gezocht):
            return eigen
        if not self._zoekbaar(gezocht):
            return None
        return await self._zoek(vraag, gezocht)

    def _eigen(self, vraag, gezocht):
        for scene, herken in (("aarde", AARDE), ("beurs", BEURS)):
            gevonden = herken.search(gezocht) or herken.search(vraag)
            # 'how did the stock market crash in 1929' vraagt iets anders dan de animatie vertelt
            if gevonden and (scene != "beurs" or not stammen(BEURS.sub("", gezocht)) - {"stock", "share"}):
                return eigen_beeld(scene)
        return None

    def _zoekbaar(self, gezocht) -> bool:
        # 'they erupt' zonder dat duidelijk is wie 'they' zijn, kun je niet opzoeken
        return bool(self.wikipedia and not EIGEN.search(gezocht) and len(gezocht.split()) <= 10
                    and not re.match(rf"{_NAAR}\b", gezocht, re.I))

    async def _over_dit(self, vraag, wat):
        woorden = " ".join(w for w in re.findall(r"[\w']+", vraag) if stammen(w))
        antwoord = await self._zoek(f"{vraag.strip()} (This is about: {wat}.)", f"{wat} {woorden}".strip(), streng=True, over=wat)
        if not antwoord:
            self._mislukt = vraag
        return antwoord

    async def begrepen(self, verzoek):
        """Het AI-model denkt dat je iets uitgelegd wilt krijgen, al klinkt het niet als een vaste vraag."""
        vraag = verzoek.vraag
        if vraag == self._mislukt:
            return None
        kern = re.search(r"\b(?:how|why|what (?:causes?|caused|happens?|happened)|about)\b.+", vraag, re.I | re.S)
        kern = kern and re.sub(r"^about ", "", kern[0], flags=re.I)
        for gezocht in (kern and onderwerp(f"explain {kern}"), verzoek.over and onderwerp(f"explain {verzoek.over}")):
            if not gezocht:
                continue
            if eigen := self._eigen(vraag, gezocht):
                return eigen
            if self._zoekbaar(gezocht):
                return await self._zoek(vraag, gezocht, streng=True)
        return None

    async def _meer(self, wat):
        """'Tell me more': de volgende alinea's van hetzelfde artikel, samengevat."""
        ai = self._ai()
        if not hasattr(ai, "vat_samen"):
            return None
        meld_tussendoor("Let me see what else there is.")
        try:
            async with self._http() as http:
                pagina = await self._artikel(http, wat)
                if pagina is None:
                    return None
                titel = pagina["title"]
                alineas = await self._alineas(http, titel)
                begin = self._verteld.get(titel) or max(1, len([a for a in pagina["extract"].split("\n") if len(a) > 120]))
                stukken = alineas[begin:begin + 3]
                if not stukken:
                    return f"That is about all I have on {titel}."
                delen = schoon_antwoord(await ai.vat_samen(MEER_OPDRACHT, "\n\n".join(a[:1200] for a in stukken)))
                if not delen:
                    return None
                self._verteld[titel] = begin + 3
                plaatje = await self._plaatje(http, pagina.get("thumbnail", {}).get("source", ""))
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError) as fout:
            log.warning("Wikipedia niet bereikt (%s)", type(fout).__name__)
            return None
        return self._toon(pagina, delen, SAMENVATTING, plaatje, vervangt=True)

    async def _zoek(self, vraag, gezocht, streng=False, over=""):
        """None als het niet lukt: dan antwoordt het AI-model gewoon. Met streng ook als precies dit er niet staat."""
        try:
            async with self._http() as http:
                pagina = await self._artikel(http, gezocht)
                if pagina is None:
                    return None
                titel, delen, onder, vooraf = pagina["title"], zinnen(pagina["extract"]), "From Wikipedia", ""
                bekend = stammen(titel) | stammen(pagina.get("gevraagd", ""))
                if SPECIFIEK.search(vraag) or stammen(gezocht) - bekend:
                    meld_tussendoor("Let me look that up.")
                    if gevonden := await self._beantwoord(http, vraag, gezocht, pagina, bekend):
                        pagina, delen = gevonden
                        titel, onder = pagina["title"], SAMENVATTING
                    elif streng and stammen(gezocht) - bekend:
                        return None
                    else:
                        vooraf = "I could not find exactly that, so here is the general story. "
                plaatje = await self._plaatje(http, pagina.get("thumbnail", {}).get("source", ""))
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError) as fout:
            log.warning("Wikipedia niet bereikt (%s)", type(fout).__name__)
            return None

        return self._toon(pagina, delen, onder, plaatje, vooraf, over)

    def _toon(self, pagina, delen, onder, plaatje, vooraf="", over="", vervangt=False):
        titel = pagina["title"]
        zeg, rest = verdeel(delen)
        if not rest:   # alles is al gezegd: dan het begin van het artikel op het scherm
            rest = [z for z in zinnen(pagina.get("extract", "")) if z not in zeg][:4] or [pagina.get("description") or f"More about {titel} is in the article."]
        stappen = [{"kop": _kop(zin), "tekst": zin} for zin in rest[:6]]
        feiten = [("Article", titel), ("Source", "Wikipedia, in English")]
        if omschrijving := pagina.get("description"):
            feiten.insert(1, ("In short", omschrijving))
        beeld = {
            "scene": "wiki", "titel": titel, "onder": onder,
            "stappen": stappen, "feiten": _feiten(*feiten), "plaatje": plaatje,
            "bron": {"naam": "Read the article on Wikipedia", "url": pagina.get("fullurl", "")},
        }
        if onder == SAMENVATTING:
            beeld["feiten"] += _feiten(("Good to know", "A summary can contain mistakes. The article is the source."))
        return MetBeeld(vooraf + " ".join(zeg), beeld, onderwerp=over or titel, vervangt=vervangt)

    async def _beantwoord(self, http, vraag, gezocht, pagina, bekend):
        """(artikel, zinnen) met een antwoord op precies deze vraag, of None."""
        ai = self._ai()
        if not hasattr(ai, "vat_samen"):
            return None
        kern = " ".join(w for w in gezocht.split() if stammen(w)) or gezocht
        gevonden = {pagina["title"]: pagina}
        try:
            extra = (await self._vraag(http, generator="search", gsrsearch=kern, gsrlimit="3")).get("pages", [])
        except httpx2.HTTPError:
            extra = []    # het artikel zelf is er al; daar staat het antwoord meestal ook in
        for p in sorted(extra, key=lambda p: p.get("index", 0)):
            if _past(gezocht, p["title"]):
                gevonden.setdefault(p["title"], p)
        stukken = []
        for titel in list(gevonden)[:3]:  # één voor één, zoals Wikipedia vraagt
            stukken += [(titel, a) for a in await self._alineas(http, titel)]
        beste = beste_stukken(vraag, stukken, bekend)
        if not beste:
            return None
        delen = schoon_antwoord(await ai.vat_samen(
            OPDRACHT, "\n\n".join(f"[{t}] {a}" for t, a in beste) + f"\n\nQuestion: {vraag}"))
        if not delen:
            return None
        # Als bron: het artikel over precies dit deel ('Food in ancient Rome'), anders dat over het onderwerp zelf.
        eigen, bronnen = stammen(vraag) - bekend, [t for t, _ in beste]
        bron = next((t for t in bronnen if stammen(t) & eigen), pagina["title"] if pagina["title"] in bronnen else bronnen[0])
        artikel = gevonden[bron]
        artikel.setdefault("thumbnail", pagina.get("thumbnail", {}))
        return artikel, delen

    async def _alineas(self, http, titel) -> list[str]:
        r = await http.get(WIKI, params={"action": "query", "format": "json", "formatversion": "2",
                                         "titles": titel, "prop": "extracts", "explaintext": "1"})
        r.raise_for_status()
        tekst = r.json()["query"]["pages"][0].get("extract", "")
        tekst = re.split(r"\n==+ (?:See also|References|Notes|Further reading|External links|Bibliography)\b", tekst)[0]
        return [a.strip() for a in tekst.split("\n") if len(a) > 120]

    async def _vraag(self, http, **wat) -> dict:
        r = await http.get(WIKI, params={
            "action": "query", "format": "json", "formatversion": "2", **wat,
            "prop": "extracts|pageimages|description|info|pageprops", "inprop": "url", "ppprop": "disambiguation",
            "exintro": "1", "explaintext": "1", "exlimit": "max",
            "piprop": "thumbnail", "pithumbsize": "960",  # een standaardmaat van Wikimedia
        })
        r.raise_for_status()
        return r.json().get("query", {})

    async def _artikel(self, http, gezocht) -> dict | None:
        """Eerst het onderwerp zelf als titel; pas daarna zoeken, want dat geeft vaker een verkeerd artikel."""
        def goed(p):
            return "missing" not in p and "disambiguation" not in p.get("pageprops", {}) and zinnen(p.get("extract", ""))

        if namen := titels(gezocht):
            antwoord = await self._vraag(http, titles="|".join(namen), redirects="1")
            naar = {x["from"]: x["to"] for soort in ("normalized", "redirects") for x in antwoord.get(soort, [])}
            paginas = {p["title"]: p for p in antwoord.get("pages", [])}
            for naam in namen:
                gevraagd = naam
                for _ in range(3):  # hoofdletter goedzetten, dan hooguit een paar doorverwijzingen
                    naam = naar.get(naam, naam)
                if naam in paginas and goed(paginas[naam]):
                    return {**paginas[naam], "gevraagd": gevraagd}
        for poging in range(3):  # zoeken geeft soms zomaar een leeg antwoord
            if poging:
                await asyncio.sleep(self.wacht)
            paginas = (await self._vraag(http, generator="search", gsrsearch=gezocht, gsrlimit="8")).get("pages", [])
            for p in sorted(paginas, key=lambda p: (not p["title"].lower().startswith(gezocht.lower()), p.get("index", 0))):
                if goed(p) and _past(gezocht, p["title"]):
                    return p
            if paginas:
                break
        return None

    async def _plaatje(self, http, adres: str) -> str | None:
        """De server haalt het plaatje op; zo praat je browser alleen met Ultron zelf."""
        delen = urlsplit(adres)
        if delen.scheme != "https" or delen.hostname not in PLAATJES_VAN:
            return None
        try:
            r = await http.get(adres)
            r.raise_for_status()
        except httpx2.HTTPError:
            return None  # zonder plaatje kan de uitleg ook
        soort = r.headers.get("content-type", "").split(";")[0]
        if soort not in SOORTEN or len(r.content) > MAX_PLAATJE:
            return None
        self._nummer += 1
        self.plaatjes[self._nummer] = (r.content, soort)
        while len(self.plaatjes) > BEWAAR_PLAATJES:
            self.plaatjes.popitem(last=False)
        return f"/api/uitleg/plaatje/{self._nummer}"


def start(jarvis) -> None:
    uitleg = Uitleg(jarvis.instellingen.aan("uitleg", "wikipedia"), jarvis.instellingen.geheim("WIKIPEDIA_CONTACT"),
                    ai=lambda: jarvis.ai.get("ai_lokaal"), scherm=jarvis.scherm)  # nooit het betaalde model
    jarvis.agenten["uitleg"] = Agent(
        label="Explainer",
        kan="Explain a topic with a visual on screen, such as 'Explain how the stock market works'.",
        direct=uitleg.direct,
        functies=[Functie("explain", "the user is curious about, wonders about or wants to understand something in the world: science, history, nature, technology, places",
                          uitleg.begrepen, met_over=True)],
    )

    @jarvis.app.get("/api/uitleg/plaatje/{nummer}")
    def plaatje(nummer: int):
        if nummer not in uitleg.plaatjes:
            raise HTTPException(404, "This picture is no longer available.")
        inhoud, soort = uitleg.plaatjes[nummer]
        return Response(inhoud, media_type=soort)
