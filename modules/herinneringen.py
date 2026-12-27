"""Herinneringen: "Remind me at five to call Sam". Op tijd zegt Ultron het hardop en toont hij een melding.

Werkt zolang je Mac wakker is en Ultron draait. Sliep je Mac, dan hoor je het zodra hij weer wakker is.
"""

import asyncio
import logging
import re
from datetime import datetime, timedelta

from kern.agenten import JA, NEE, Agent, Functie, Kaart, Verzoek
from kern.paneel import GOED, LET_OP, UIT, paneel, regel
from kern.ongedaan import Ongedaan
from kern.tijd import GETAL, vind_tijd

log = logging.getLogger("jarvis")

STRUCTUUR = [[
    "CREATE TABLE herinneringen (id INTEGER PRIMARY KEY AUTOINCREMENT, tekst TEXT NOT NULL, "
    "moment TEXT NOT NULL, gemeld TEXT, gezien TEXT, gemaakt TEXT NOT NULL)",
    "CREATE INDEX herinneringen_open ON herinneringen (gemeld, moment)",
]]

ELKE_SECONDEN = 3
TE_LAAT = timedelta(minutes=2)

WANNEER = "When should I remind you?"
WAT = "What should I remind you about?"
WELKE = "Which one should I cancel?"

_BELEEFD = r"^\W*(?:(?:please|can you|could you|would you|will you|kun je|kan je|wil je|ultron)\W+)*"
ZET = re.compile(
    _BELEEFD + r"(?:remind me\b(?!\s+(?:what|how|why|who|where|which|when|of (?:what|the name))\b)"
    r"|(?:set|add|create|make)(?: me)?(?: up)? (?:a|an|another|one)?\s*(?:\w+ )?(?:reminder|alarm|timer)s?\b"
    r"|(?:do not|don't) let me forget\b|wake me(?: up)?\b"
    r"|herinner (?:me|mij)\b|zet (?:een )?(?:herinnering|wekker|timer|alarm)\b|(?:maak me|wek me|wek mij)\b)", re.I)
TOON = re.compile(
    r"\b(?:what|which|show|list|read|tell me|do i have|any|remaining|welke|toon|wat zijn|heb ik)\b.*"
    r"\b(?:reminders?|alarms?|timers?|herinnering(?:en)?)\b", re.I)
WEG = re.compile(
    _BELEEFD + r"(?:cancel|delete|remove|clear|verwijder|annuleer|schrap)\b.*"
    r"\b(?:reminders?|alarms?|timers?|herinnering(?:en)?|wekkers?)\b", re.I)
MISSCHIEN = re.compile(
    r"\b(?:remind\w*|forget|alarms?|timers?|wake me|alert me|notify me|be (?:alerted|notified|woken)|let me know (?:at|in|when|tomorrow|tonight|on)|"
    r"tell me (?:at|in|tomorrow|tonight) |herinner\w*|vergeet|wekker|waarschuw me)", re.I)
# "I have to pick up my sister tomorrow at six": geen opdracht, wel iets om aan te bieden.
MOET = re.compile(r"^\W*(?:(?:so|oh|and|well|hey|ultron|by the way)\W+)*(?:i|we)(?: have to| need to| must|(?:'ve| have)? got to| gotta| should)\s+(?P<wat>.+)$", re.I | re.S)
KLOK = re.compile(r"\b(?:at|by|before|around)\s+(?:about\s+)?(?:\d|" + GETAL + r"\b|noon|midnight|half|quarter)", re.I)
AANBOD = re.compile(r"\b(?:remind(?:er)?|alert you|notify you)\b[^.!]*\?\W*$", re.I)
VRAAGT_EROM = re.compile(MISSCHIEN.pattern + r"|\b(?:remember|make sure|nudge|ping)\b", re.I)
HERHAAL = re.compile(
    r"\b(?:every|each|elke|iedere) (?:\w+ )?(?:day|morning|afternoon|evening|night|week|weekday|month|hour|year|minutes?|"
    r"\w+day|dag|ochtend|middag|avond|maand|uur|\w+dag)\b|\b(?:daily|weekly|monthly|dagelijks|wekelijks)\b"
    r"|\b(?:week|work(?:ing )?|mon|tues|wednes|thurs|fri|satur|sun)days\b|\bweekends\b", re.I)
AANHEF = re.compile(
    r"^(?:to|that|about|for|and|at|on|i (?:have|need) to|eraan|er aan|aan|om|dat ik|dat|voor|\W)+(?=\W|$)", re.I)
KLAAR = re.compile(_BELEEFD + r"(?:(?:mark|tick|check|cross) (?:it|them|that|those|these|everything|all)(?: of (?:them|those))? ?(?:off|(?:as )?done)"
                   r"|(?:clear|dismiss) (?:the |my |those |these |all )*(?:notices?|notifications?|open (?:ones|reminders?)))\W*$", re.I)
GEDAAN = re.compile(_BELEEFD + r"(?:i(?:'ve| have)? (?:already )?(?:did|done|finished) (?:it|that|them|those|both|all of (?:it|them))(?: already)?|(?:that's|it's|those are) done(?: already)?)\W*$", re.I)
# Voor vragen die het AI-model herkende: alles tot en met het verzoek zelf hoort niet bij de tekst.
OMWEG = re.compile(
    r"^.*?\b(?:reminder|remind me|let me know|(?:alert|notify|wake|tell) me|be (?:reminded|alerted|notified|woken)|"
    r"forget|alarm|timer)\b", re.I | re.S)
VULWOORDEN = set("the and for about reminder reminders alarm alarms timer timers cancel delete remove clear my "
                 "please that one all call to a an me at of can you could mijn alle herinnering herinneringen "
                 "verwijder annuleer schrap de het een om aan ultron".split())


def wat(rest: str) -> str:
    """'Remind me <tijd> to call Sam' -> 'call Sam'"""
    tekst = (ZET if ZET.search(rest) else OMWEG).sub("", rest, count=1).replace("\x00", " ")
    tekst = " ".join(tekst.split()).strip(" ,.;:!?")
    tekst = AANHEF.sub("", tekst).strip(" ,.;:!?")
    return re.sub(r"\W+(?:please|thanks|thank you|alsjeblieft|graag)$", "", tekst, flags=re.I)


def netjes_vragen(vraag: str) -> str:
    """"a reminder for 5" en "a timer for 10 minutes" worden 'at 5' en 'in 10 minutes'"""
    vraag = re.sub(rf"\b(reminder|alarm|timer|wekker|herinnering) (?:for|voor|of|van) (?={GETAL}\s*(?:sec|min|hour|uur|day|dag))",
                   r"\1 in ", vraag, flags=re.I)
    return re.sub(rf"\b(reminder|alarm|timer) for (?={GETAL}\b)", r"\1 at ", vraag, flags=re.I)


def eigen_tekst(vraag: str) -> str:
    """Bij een wekker of timer hoef je er niet bij te zeggen waarvoor."""
    soort = re.search(r"\b(alarm|timer|wake me|wekker|wek me)\b", vraag, re.I)
    return "" if not soort else "time to wake up" if soort[1].lower() in ("wake me", "wek me") else \
        "time is up" if soort[1].lower() == "timer" else "this is your alarm"


def jouw(tekst: str) -> str:
    """Van de gebruiker uit gezien naar Ultron: 'call my mum' -> 'call your mum'"""
    ruil = {"my": "your", "mine": "yours", "me": "you", "myself": "yourself", "i": "you", "i'm": "you're",
            "i am": "you are", "i've": "you've", "i'll": "you'll", "am": "are"}
    return re.sub(r"\b(?:i am|i'm|i've|i'll|myself|mine|my|me|i)\b",
                  lambda m: ruil[m[0].lower()], tekst.replace("’", "'"), flags=re.I)


def wanneer(moment: datetime, nu: datetime) -> str:
    dagen = (moment.date() - nu.date()).days
    dag = "today" if dagen == 0 else "tomorrow" if dagen == 1 else f"on {moment:%A}" if 1 < dagen < 7 \
        else f"on {moment:%A} {moment.day} {moment:%B}" + (f" {moment.year}" if moment.year != nu.year else "")
    return f"{dag} at {moment:%H:%M}"


class Herinneringen:
    def __init__(self, opslag, klok=datetime.now):
        self.ongedaan = Ongedaan()
        self.vaste = self.stilte = None   # ingevuld als de module vaste_tijden aan staat
        self.wacht: list[dict] = []       # wat hij nog zegt zodra "be quiet for two hours" voorbij is
        self.opslag, self.klok = opslag, klok
        self._voorstel = ("", None)  # zijn laatste "Shall I ...?" en wat er bij "yes" gebeurt
        self._kern: dict[str, str] = {}  # een omslachtige zin -> dezelfde vraag als gewone opdracht

    # ---------- Bewaren ----------
    def _rijen(self, waar: str) -> list[dict]:
        with self.opslag.verbinding() as db:
            return [dict(r) for r in db.execute(f"SELECT * FROM herinneringen WHERE {waar} ORDER BY moment, id")]

    def komend(self) -> list[dict]:
        return self._rijen("gemeld IS NULL")

    def ongezien(self) -> list[dict]:
        return self._rijen("gemeld IS NOT NULL AND gezien IS NULL")

    def gezien(self, nr: int) -> None:
        with self.opslag.verbinding() as db:
            db.execute("UPDATE herinneringen SET gezien = ? WHERE id = ? AND gemeld IS NOT NULL",
                       (self.klok().isoformat(), nr))

    def _verwijder(self, rijen: list[dict]) -> None:
        self._wis(rijen)

        def terug():
            nog = [r for r in rijen if datetime.fromisoformat(r["moment"]) > self.klok()]
            if not nog:
                return "That time has already passed, so I cannot bring it back."
            with self.opslag.verbinding() as db:
                db.executemany("INSERT INTO herinneringen (tekst, moment, gemaakt) VALUES (?, ?, ?)",
                               [(r["tekst"], r["moment"], self.klok().isoformat()) for r in nog])
            return "Undone. " + ("Your reminder is back." if len(nog) == 1 else f"Your {len(nog)} reminders are back.")
        self.ongedaan.onthoud(terug)

    def _wis(self, rijen: list[dict]) -> None:
        with self.opslag.verbinding() as db:
            db.executemany("DELETE FROM herinneringen WHERE id = ?", [(r["id"],) for r in rijen])

    def neem_verlopen(self) -> list[dict]:
        """Wat nu aan de beurt is. Eerst afvinken, dan pas zeggen: zo hoor je nooit iets dubbel."""
        nu = self.klok()
        with self.opslag.verbinding() as db:
            rijen = [dict(r) for r in db.execute(
                "SELECT * FROM herinneringen WHERE gemeld IS NULL AND moment <= ? ORDER BY moment, id",
                (nu.isoformat(),))]
            db.executemany("UPDATE herinneringen SET gemeld = ? WHERE id = ?",
                           [(nu.isoformat(), r["id"]) for r in rijen])
        return rijen

    def meld(self, tekst: str, moment: datetime) -> None:
        """Iets van een vaste tijd op het scherm. Een oudere, nog open melding met dezelfde tekst vervalt."""
        nu = self.klok().isoformat()
        with self.opslag.verbinding() as db:
            db.execute("UPDATE herinneringen SET gezien = ? WHERE tekst = ? AND gemeld IS NOT NULL AND gezien IS NULL", (nu, tekst))
            db.execute("INSERT INTO herinneringen (tekst, moment, gemeld, gemaakt) VALUES (?, ?, ?, ?)", (tekst, moment.isoformat(), nu, nu))

    def te_zeggen(self) -> list[dict]:
        """Wat hij nu hardop mag zeggen. De rest staat al op het scherm."""
        rijen = self.neem_verlopen()
        if self.stilte is None:
            return rijen
        nu = self.klok()
        mag = [r for r in rijen if self.stilte.mag_herinneren(datetime.fromisoformat(r["moment"]), nu)]
        if self.stilte.tijdelijk(nu):
            self.wacht += [r for r in rijen if r not in mag]
        elif self.wacht:
            if not self.stilte.uren(nu):
                nog = {(r["tekst"], r["moment"]) for r in self.ongezien()}   # klikte je 'Got it', dan hoeft het niet meer
                mag = [r for r in self.wacht if (r["tekst"], r["moment"]) in nog] + mag
            self.wacht = []
        return mag

    def aankondiging(self, rijen: list[dict]) -> str:
        nu, delen = self.klok(), []
        for r in rijen:
            moment, laat = datetime.fromisoformat(r["moment"]), ""
            if nu - moment > TE_LAAT:
                dag = "" if moment.date() == nu.date() else f"{moment:%A} at "
                laat = f" I am late with this one; it was meant for {dag}{moment:%H:%M}."
            delen.append(f"Your reminder: {jouw(r['tekst'])}.{laat}")
        return " ".join(delen)

    # ---------- Opdrachten ----------
    def zet(self, vraag: str, doorvragen: bool = True) -> str | None:
        if HERHAAL.search(vraag):
            if self.vaste:
                return self.vaste.zet(vraag, doorvragen)
            return "I can only set one-time reminders for now, so I have not set anything. Give me a single day and time."
        nu = self.klok()
        vraag = netjes_vragen(vraag)
        moment, rest = vind_tijd(vraag, nu)
        tekst = wat(rest) or eigen_tekst(vraag)
        if moment is None:
            return (WANNEER if tekst else WAT) if doorvragen else None
        if not tekst:
            return WAT if doorvragen else None
        return self._bewaar(tekst, moment)

    def toon(self, vraag: str = "") -> str:
        rijen = self.komend()
        vast = self.vaste.regels() if self.vaste else []
        if not rijen:
            return self.vaste.toon() if vast else "You have no upcoming reminders."
        nu = self.klok()
        eerste = wanneer(datetime.fromisoformat(rijen[0]["moment"]), nu)
        if vast:
            aantal = f"{len(rijen)} reminder{'s' * (len(rijen) != 1)}, and {len(vast)} that repeat{'s' * (len(vast) == 1)}"
            return self._kaart(f"You have {aantal}. The first one is {eerste}.", rijen, vast)
        if len(rijen) == 1:
            return f"You have 1 reminder: {eerste}, {jouw(rijen[0]['tekst'])}."
        return self._kaart(f"You have {len(rijen)} reminders. The first one is {eerste}.", rijen)

    def _welke(self, rijen: list[dict]) -> str:
        return self._kaart(f"You have {len(rijen)} reminders. {WELKE}", rijen) if len(rijen) > 1 else f"{self.toon()} {WELKE}"

    def _kaart(self, zin: str, rijen: list[dict], vast=()) -> Kaart:
        nu = self.klok()
        regels = [((w := wanneer(datetime.fromisoformat(r["moment"]), nu))[0].upper() + w[1:], jouw(r["tekst"])) for r in rijen[:12]]
        meer = [("Also", f"{len(rijen) - 12} more, later on")] if len(rijen) > 12 else []
        return Kaart(zin, "Your reminders", "What I will remind you of", [*regels, *vast[:8]], meer)

    def begrepen(self, v: Verzoek) -> str | None:
        """Het AI-model denkt dat je een herinnering wilt. Vroeg je er duidelijk om, dan zet hij hem;
        noemde je alleen iets met een tijd, dan vraagt hij het eerst."""
        if MISSCHIEN.search(v.vraag) and (gezet := self.zet(v.vraag, doorvragen=False)):
            return gezet
        moment, rest = vind_tijd(v.vraag, self.klok())
        taak = AANHEF.sub("", v.over).strip(" .,!?")
        if taak:   # de tijd hoort niet bij wat je moet doen
            taak = wat(vind_tijd(taak, self.klok())[1])
            woorden = lambda t: set(re.findall(r"\w+", t.lower())) - {"to", "the", "a", "an", "my", "your", "me", "you", "i"}
            if not woorden(taak) or not woorden(taak) <= woorden(v.vraag):
                taak = ""    # alleen je eigen woorden, niets dat het model erbij bedacht
        if not taak and moment and (m := re.search(r"\bto (.+)$", rest.replace("\x00", " "))):
            taak = " ".join(m[1].split()).strip(" .,!?")   # 'poke me in half an hour to check the oven'
        if (moment is None or not taak) and not VRAAGT_EROM.search(v.vraag):
            return None      # 'email my supplier' en 'I forgot my keys this morning' zijn geen herinnering
        if self.vaste and HERHAAL.search(v.vraag):
            return self.vaste.voorstel(v.vraag, taak)
        if not taak or HERHAAL.search(v.vraag):
            return self.zet(v.vraag)
        if moment is None:
            self._kern[v.vraag] = f"remind me to {taak}"
            return f"Of course. {WANNEER}"
        if moment <= self.klok():
            return None
        return self._vraag_eerst(f"Shall I remind you {wanneer(moment, self.klok())}: {jouw(taak)}?",
                                 lambda: self._bewaar(taak, moment))

    def _uit_zin(self, zin: str) -> tuple[str, datetime | None] | None:
        """'I have to call the bank tomorrow at ten' -> ('call the bank', morgen 10:00)"""
        zin = zin.replace("\u2019", "'")
        if "?" in zin or HERHAAL.search(zin) or not (m := MOET.match(zin)):
            return None
        moment, rest = vind_tijd(m["wat"], self.klok())
        taak = " ".join(rest.replace("\x00", " ").split()).strip(" ,.;:!?")
        return (taak, moment if moment and moment > self.klok() else None) if taak and len(taak) < 100 else None

    def _neem_aan(self, zin: str, ja: str) -> str:
        """Het AI-model bood uit zichzelf een herinnering aan en je zei ja. Dan moet dat ook gebeuren."""
        kan = self._uit_zin(zin)
        if not kan:
            self._kern[ja] = "remind me"
            return WAT
        taak, moment = kan
        if moment and KLOK.search(zin):
            return self._bewaar(taak, moment)
        self._kern[ja] = f"remind me to {taak}"
        return f"Of course. {WANNEER}"

    def annuleer_voorstel(self, vraag: str) -> str | None:
        """Verwijderen gebeurt nooit op een gok van het model: hij vraagt het eerst."""
        rijen = self.komend()
        if self.vaste and (vast := self.vaste.annuleer(vraag, rijen)):
            return vast
        if not rijen:
            return "You have no upcoming reminders to cancel."
        zoek = set(re.findall(r"\w+", vraag.lower())) - VULWOORDEN
        moment = vind_tijd(vraag, self.klok())[0]
        passend = [r for r in rijen if zoek & (set(re.findall(r"\w+", r["tekst"].lower())) - VULWOORDEN)
                   or moment and datetime.fromisoformat(r["moment"]).time() == moment.time()] or rijen
        if len(passend) > 1:
            return self._welke(rijen)
        r = passend[0]
        omschrijving = f"{wanneer(datetime.fromisoformat(r['moment']), self.klok())}: {jouw(r['tekst'])}"

        def weg():
            self._verwijder([r])
            return f"Done. I cancelled the reminder {omschrijving}."
        return self._vraag_eerst(f"Shall I cancel the reminder {omschrijving}?", weg)

    def _vraag_eerst(self, zin: str, doe) -> str:
        self._voorstel = (zin, doe)
        return zin

    def _bewaar(self, tekst: str, moment: datetime) -> str:
        nu = self.klok()
        if moment <= nu:
            return f"That time has already passed, so I have not set anything. {WANNEER}"
        with self.opslag.verbinding() as db:
            nr = db.execute("INSERT INTO herinneringen (tekst, moment, gemaakt) VALUES (?, ?, ?)",
                            (tekst, moment.isoformat(), nu.isoformat())).lastrowid

        def terug():
            if all(r["id"] != nr for r in self.komend()):
                return "That reminder is no longer there."
            self._wis([{"id": nr}])
            return f"Undone. I will not remind you: {jouw(tekst)}."
        self.ongedaan.onthoud(terug)
        return f"Very good. I will remind you {wanneer(moment, nu)}: {jouw(tekst)}."

    def annuleer(self, vraag: str) -> str:
        rijen = self.komend()
        if self.vaste and (vast := self.vaste.annuleer(vraag, rijen)):
            return vast
        if not rijen:
            return "You have no upcoming reminders to cancel."
        if re.search(r"\b(?:all|every|alle|allemaal)\b", vraag, re.I):
            self._verwijder(rijen)
            nog = " The ones that repeat are still on." if self.vaste and self.vaste.rijen() else ""
            return (f"Done. I cancelled all {len(rijen)} reminders." if len(rijen) > 1 else "Done. I cancelled your reminder.") + nog
        moment, rest = vind_tijd(vraag, self.klok())
        zoek = set(re.findall(r"\w+", rest.lower())) - VULWOORDEN
        if moment:
            passend = [r for r in rijen if datetime.fromisoformat(r["moment"]).time() == moment.time()]
        else:
            punten = [len(zoek & set(re.findall(r"\w+", r["tekst"].lower()))) for r in rijen]
            passend = [r for r, p in zip(rijen, punten) if p and p == max(punten)]
            if not passend and not zoek and len(rijen) == 1:
                passend = rijen
        if len(passend) != 1:
            return self._welke(rijen)
        self._verwijder(passend)
        r = passend[0]
        return f"Done. I cancelled the reminder {wanneer(datetime.fromisoformat(r['moment']), self.klok())}: {jouw(r['tekst'])}."

    def direct(self, berichten: list[dict]) -> str | None:
        vraag = berichten[-1]["content"]
        vorige = berichten[-2]["content"] if len(berichten) > 1 else ""
        zin, doe = self._voorstel
        if zin and zin == vorige and (JA.match(vraag) or NEE.match(vraag)):
            self._voorstel = ("", None)
            return doe() if JA.match(vraag) else "Very well. I have not changed anything."
        if JA.match(vraag) and AANBOD.search(vorige) and len(berichten) > 2:
            return self._neem_aan(berichten[-3]["content"], berichten[-1]["content"])
        if ZET.search(vraag):
            return self.zet(vraag)
        if KLOK.search(vraag) and not VRAAGT_EROM.search(vraag) and not vorige.endswith((WANNEER, WAT, WELKE)) and (kan := self._uit_zin(vraag)) and kan[1]:
            taak, moment = kan
            return self._vraag_eerst(f"Shall I remind you {wanneer(moment, self.klok())}: {jouw(taak)}?", lambda: self._bewaar(taak, moment))
        if WEG.search(vraag):
            return self.annuleer(vraag)
        if self.ongezien() and (KLAAR.match(vraag) or "till open" in vorige and GEDAAN.match(vraag)):
            for r in self.ongezien():
                self.gezien(r["id"])
            return "Very good. I have cleared them from your screen."
        if TOON.search(vraag):
            return self.toon()
        return self._vervolg(berichten)

    def _vervolg(self, berichten: list[dict]) -> str | None:
        """Antwoord op zijn eigen tegenvraag: "When should I remind you?" - "At five." """
        vorige = berichten[-2]["content"] if len(berichten) > 1 and berichten[-2]["role"] == "assistant" else ""
        antwoord = berichten[-1]["content"].strip()
        if not vorige.endswith((WANNEER, WAT, WELKE)):
            return None
        if re.match(r"\W*(?:never ?mind|forget it|cancel|no\b|nothing|stop|laat maar|nee\b|niets)", antwoord, re.I):
            return "Very well. I have not changed anything."
        if vorige.endswith(WELKE):
            return self.annuleer(antwoord)
        # Zoek de opdracht terug, samen met eerdere tegenvragen en antwoorden.
        delen, i = [antwoord], len(berichten) - 1
        while i >= 2 and berichten[i - 1]["content"].endswith((WANNEER, WAT)):
            i -= 2
            eerder = berichten[i]["content"]
            delen.insert(0, self._kern.get(eerder, eerder).strip(" .?!"))
        if vorige.endswith(WAT):
            return self.zet(" to ".join([" ".join(delen[:-1]), delen[-1]]))
        nu = self.klok()
        if vind_tijd(antwoord, nu)[0] is None:
            antwoord = f"at {antwoord}"
            if vind_tijd(antwoord, nu)[0] is None:
                return None  # over iets anders begonnen
        eerder = " ".join(delen[:-1])
        if "already passed" in vorige:  # de oude tijd telt niet meer
            eerder = vind_tijd(eerder, nu)[1].replace("\x00", " ")
        return self.zet(f"{eerder} {antwoord}")


def start(jarvis) -> None:
    inst, app = jarvis.instellingen, jarvis.app
    hardop = inst.aan("herinneringen", "hardop")
    jarvis.opslag.structuur("herinneringen", STRUCTUUR)
    h = jarvis.herinneringen = Herinneringen(jarvis.opslag)
    h.ongedaan = jarvis.ongedaan

    jarvis.agenten["herinneringen"] = Agent(
        label="Reminders",
        kan='Reminders at one moment: "Remind me at five to call Sam", "What are my reminders?", '
            '"Cancel the reminder to call Sam". Repeating reminders are not possible.',
        direct=h.direct,
        functies=[
            Functie("set_reminder", "the user asks you to remind, alert or wake them, or not to let them forget something", h.begrepen, met_over=True),
            Functie("list_reminders", "the user asks which reminders they have set", lambda v: h.toon()),
            Functie("cancel_reminder", "the user no longer needs a reminder they set earlier, or wants to drop it", lambda v: h.annuleer_voorstel(v.vraag),
                    kan_nu=lambda b: bool(h.komend())),
        ],
    )

    def info_paneel():
        nu = h.klok()
        regels = [regel(r["tekst"], "Now", LET_OP) for r in h.ongezien()[-3:]]
        for r in h.komend()[:5]:
            m = datetime.fromisoformat(r["moment"])
            dag = "Today" if m.date() == nu.date() else f"{m:%d-%m}"
            regels.append(regel(r["tekst"], f"{dag} at {m:%H:%M}", GOED))
        if h.vaste:
            regels += [regel(tekst, wanneer_, GOED) for wanneer_, tekst in h.vaste.regels()[:5]]
        if h.stilte and (tot := h.stilte.tijdelijk(nu)):
            regels.insert(0, regel("Quiet", f"Until {tot:%H:%M}", LET_OP))
        return paneel("Reminders", regels or [regel("No reminders", 'Say: "Remind me at five to..."', UIT)],
                      agent=True)

    jarvis.panelen["herinneringen"] = info_paneel

    async def bewaak():
        while True:
            try:
                if rijen := h.te_zeggen():
                    if hardop and (stem := getattr(jarvis, "stem", None)) and not stem[1].reden():
                        await asyncio.to_thread(stem[1].hardop, h.aankondiging(rijen))
            except Exception:  # één storing mag de volgende herinnering niet tegenhouden
                log.exception("Een herinnering kon niet worden uitgesproken")
            await asyncio.sleep(ELKE_SECONDEN)

    jarvis.achtergrond.append(bewaak)

    @app.get("/api/herinneringen/meldingen")
    def meldingen():
        return [{"id": r["id"], "tekst": r["tekst"], "tijd": r["moment"][11:16]} for r in h.ongezien()]

    @app.post("/api/herinneringen/{nr}/gezien")
    def gezien(nr: int):
        h.gezien(nr)
        return {"gezien": True}
