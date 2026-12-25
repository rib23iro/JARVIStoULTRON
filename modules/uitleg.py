"""Uitleg met beeld: "Explain how the stock market works". Ultron vertelt het en toont het op een eigen scherm.

Een paar onderwerpen hebben een eigen animatie met een vaste, nagekeken tekst. Al het andere komt
letterlijk uit Wikipedia (gratis, geen account). Het AI-model verzint hier niets.
Uit te zetten: uitleg = uit onder [modules]; alleen Wikipedia: wikipedia = uit onder [uitleg].
"""

import asyncio
import logging
import re
from collections import OrderedDict
from urllib.parse import urlsplit

import httpx2
from fastapi import HTTPException, Response

from kern.agenten import Agent, MetBeeld

log = logging.getLogger("jarvis")

WIKI = "https://en.wikipedia.org/w/api.php"
PLAATJES_VAN = ("upload.wikimedia.org", "thumb.wikimedia.org")
SOORTEN = ("image/jpeg", "image/png", "image/webp", "image/gif")
MAX_PLAATJE = 4_000_000
BEWAAR_PLAATJES = 6

_BELEEFD = r"^\W*(?:(?:hey|so|ok|okay|and|please|can you|could you|would you|will you|ultron)\W+)*"
VRAAG = re.compile(
    _BELEEFD + r"(?:"
    r"(?:explain|show)(?: to)?(?: me| us)?(?: about)?"
    r"|(?:tell|teach) (?:me|us)(?: more| something| everything)? about"
    r"|(?:give me )?(?:some )?(?:more )?information (?:about|on)"
    r"|i (?:want|would like) to (?:know|learn)(?: more)? about"
    r"|leg (?:me |mij )?(?:eens )?uit"
    r"|(?=how (?:does|do|did|is|are) )"
    r")\s*(?P<rest>.+)$", re.I | re.S)
# Gaat het over jezelf of over iets van eerder, dan is het een gewoon gesprek.
EIGEN = re.compile(r"\b(?:i|me|my|mine|we|our|you|your|yourself|this|that|these|those|it|them|again)\b", re.I)
AARDE = re.compile(r"(?=.*\bearth\b)(?=.*\b(?:sun|orbit\w*|rotat\w*|spin\w*|revolv\w*)\b)", re.I)
BEURS = re.compile(r"\b(?:stock ?markets?|stock exchanges?|share market|(?:stocks|shares) work)\b", re.I)


def onderwerp(vraag: str) -> str | None:
    """'Explain to me how the earth rotates around the sun' -> 'earth rotates around sun'"""
    gevonden = VRAAG.match(" ".join(vraag.split()))
    if not gevonden:
        return None
    rest = gevonden["rest"].strip(" .?!")
    rest = re.sub(r"(?: to me| for me|,? please)+$", "", rest, flags=re.I)
    rest = re.sub(r"^(?:how|what|why) (?:(?:does|do|did|is|are) )?", "", rest, flags=re.I)
    rest = re.sub(r"^(?:causes?|makes?|happens?(?: (?:when|if|to|during|in|inside))?) ", "", rest, flags=re.I)
    rest = re.sub(r"\b(?:the|a|an)\b", "", rest, flags=re.I)
    rest = re.sub(r"\s+(?:works?|is|are)$", "", " ".join(rest.split()), flags=re.I)
    return rest or None


def _stappen(*paren):
    return [{"kop": kop, "tekst": tekst} for kop, tekst in paren]


def _feiten(*paren):
    return [{"kop": kop, "waarde": waarde} for kop, waarde in paren]


EIGEN_ONDERWERPEN = {
    "aarde": {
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


def _past(gezocht: str, titel: str) -> bool:
    """Wikipedia geeft altijd wel iets terug. Deelt de titel geen woord met de vraag, dan liever niets."""
    stam = lambda t: {w[:5] for w in re.findall(r"[a-z0-9]{3,}", t.lower())}
    return bool(stam(gezocht) & stam(titel))


class Uitleg:
    def __init__(self, wikipedia: bool = True, contact: str = "", transport=None):
        self.wikipedia = wikipedia
        # Wikipedia weigert zoekopdrachten van programma's die niet zeggen wie je kunt bereiken.
        # Wat er staat kiest de eigenaar zelf (WIKIPEDIA_CONTACT in .env); leeg = niets persoonlijks meesturen.
        naam = f"Ultron/1.0 ({contact}) httpx2" if contact else "Ultron/1.0 (private single-user assistant) httpx2"
        self.plaatjes: OrderedDict[int, tuple[bytes, str]] = OrderedDict()  # alleen in het geheugen
        self._nummer = 0
        self.wacht = 1.0
        self._http = lambda: httpx2.AsyncClient(
            transport=transport, timeout=httpx2.Timeout(8, connect=4), headers={"User-Agent": naam})

    async def direct(self, berichten):
        vraag = berichten[-1]["content"]
        gezocht = onderwerp(vraag)
        if not gezocht:
            return None
        for scene, herken in (("aarde", AARDE), ("beurs", BEURS)):
            if herken.search(gezocht) or herken.search(vraag):
                eigen = EIGEN_ONDERWERPEN[scene]
                return MetBeeld(" ".join(s["tekst"] for s in eigen["stappen"]), {"scene": scene, **eigen})
        if not self.wikipedia or EIGEN.search(gezocht) or len(gezocht.split()) > 10:
            return None
        return await self._zoek(gezocht)

    async def _zoek(self, gezocht):
        """None als het niet lukt: dan antwoordt het AI-model gewoon."""
        try:
            async with self._http() as http:
                pagina = await self._artikel(http, gezocht)
                if pagina is None:
                    return None
                titel, delen = pagina["title"], zinnen(pagina["extract"])
                plaatje = await self._plaatje(http, pagina.get("thumbnail", {}).get("source", ""))
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError) as fout:
            log.warning("Wikipedia niet bereikt (%s)", type(fout).__name__)
            return None

        stappen, gesproken = [], 0
        for zin in delen[:6]:
            stappen.append({"kop": _kop(zin), "tekst": zin})
        for stap in stappen:  # voorlezen: een paar zinnen, de rest staat op het scherm
            if gesproken and gesproken + len(stap["tekst"]) > 600:
                break
            gesproken += len(stap["tekst"])
            stap["voorlezen"] = True
        feiten = [("Article", titel), ("Source", "Wikipedia, in English")]
        if omschrijving := pagina.get("description"):
            feiten.insert(1, ("In short", omschrijving))
        beeld = {
            "scene": "wiki", "titel": titel, "onder": "From Wikipedia",
            "stappen": stappen, "feiten": _feiten(*feiten), "plaatje": plaatje,
            "bron": {"naam": "Read the article on Wikipedia", "url": pagina.get("fullurl", "")},
        }
        return MetBeeld(" ".join(s["tekst"] for s in stappen if s.get("voorlezen")), beeld)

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
                for _ in range(3):  # hoofdletter goedzetten, dan hooguit een paar doorverwijzingen
                    naam = naar.get(naam, naam)
                if naam in paginas and goed(paginas[naam]):
                    return paginas[naam]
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
    uitleg = Uitleg(jarvis.instellingen.aan("uitleg", "wikipedia"), jarvis.instellingen.geheim("WIKIPEDIA_CONTACT"))
    jarvis.agenten["uitleg"] = Agent(
        label="Explainer",
        kan="Explain a topic with a visual on screen, such as 'Explain how the stock market works'.",
        direct=uitleg.direct,
        misschien=re.compile(r"(?!)"),  # nooit op een gok van het model
    )

    @jarvis.app.get("/api/uitleg/plaatje/{nummer}")
    def plaatje(nummer: int):
        if nummer not in uitleg.plaatjes:
            raise HTTPException(404, "This picture is no longer available.")
        inhoud, soort = uitleg.plaatjes[nummer]
        return Response(inhoud, media_type=soort)
