"""Vaste tijden en stille uren: "Every weekday at four, remind me to pack orders", "Quiet hours from eleven to seven".

Ultron begint alleen zelf te praten als dat mag (Stilte). Antwoorden als jij iets vraagt mag altijd.
Een melding verschijnt altijd op het scherm, ook als hij niets zegt.
"""

import asyncio
import logging
import re
from datetime import datetime, time, timedelta

from kern import aanwezig as _aanwezig
from kern.agenten import Agent, Functie, Kaart, Verzoek
from kern.instellingen import InstellingFout
from kern.tijd import AVOND, DAGDEEL, DAGEN, DEEL, MIDDAG, OCHTEND, STANDAARD, kloktijd, vind_tijd
from modules.herinneringen import ELKE_SECONDEN, HERHAAL, MOET, TE_LAAT, WANNEER, WAT, eigen_tekst, jouw, netjes_vragen, wat

log = logging.getLogger("jarvis")

STRUCTUUR = [[
    "CREATE TABLE vaste_tijden (id INTEGER PRIMARY KEY AUTOINCREMENT, tekst TEXT NOT NULL, tijd TEXT NOT NULL, "
    "dagen TEXT NOT NULL, sinds TEXT NOT NULL)",
    "CREATE TABLE dagritme (naam TEXT PRIMARY KEY, waarde TEXT NOT NULL)",
]]
HOOGUIT = timedelta(hours=1)   # later dan dit zegt hij het niet meer, dan staat het alleen op het scherm
ALLE, WERK, WEEKEND = "0123456", "01234", "56"

_B = r"^\W*(?:(?:hey|so|ok|okay|and|also|please|can you|could you|would you|will you|i want you to|i'd like you to|ultron|just|now)\W+)*"
_DAG = "|".join(sorted((n for rij in DAGEN for n in rij), key=len, reverse=True))
_DEEL = r"(?:\s+(?P<deel>morning|afternoon|evening|night|ochtend|middag|avond)s?)?\b"
_ELKE = r"(?:every|each|elke|iedere)(?:\s+single)?"
KAN_NIET = re.compile(rf"\b{_ELKE}\s+(?:other|second|third|fourth|first|last|few|\d+|two|three|four|five|six|ten|fifteen|twenty|thirty|half)\b"
                      rf"|\b{_ELKE}\s+(?:minute|hour|month|year|quarter|maand|uur|jaar)\b|\b(?:hourly|monthly|yearly|maandelijks)\b", re.I)
DAGNAMEN = re.compile(rf"\b(?:(?:on|op)\s+)?(?:{_ELKE}\s+)?(?P<namen>(?:{_DAG})s?(?:(?:\s*,\s*(?:and\s+|en\s+)?|\s+(?:and|en|or)\s+)(?:on\s+|every\s+)?(?:{_DAG})s?)*){_DEEL}", re.I)
WERKDAG = re.compile(rf"\b(?:(?:on|op|during)\s+)?(?:{_ELKE}\s+)?(?:week\s?days?|work(?:ing)?\s?days?|werkdag(?:en)?|doordeweeks){_DEEL}", re.I)
IN_WEEKEND = re.compile(rf"\b(?:(?:on|in|at|op)\s+)?(?:(?:the|het)\s+)?(?:{_ELKE}\s+)?weekend(?:s|en)?{_DEEL}", re.I)
ELKE_DAG = re.compile(rf"\b(?:{_ELKE}\s+(?:day|dag)|daily|dagelijks){_DEEL}", re.I)
ELK_DEEL = re.compile(rf"\b{_ELKE}\s+(?P<deel>morning|afternoon|evening|night|ochtend|middag|avond)\b", re.I)
BEHALVE = re.compile(rf"\b(?:except|but not|apart from)\s+(?:for\s+)?(?:on\s+)?(?P<namen>(?:{_DAG}|weekend)s?(?:\s+and\s+(?:on\s+)?(?:{_DAG})s?)*)", re.I)

VERZOEK = re.compile(r"\b(?:remind\w*|alarm|wake me|alert me|notify me|tell me to|don't let me forget|herinner\w*|wek me)\b", re.I)
VRAAGWOORD = re.compile(r"^\W*(?:(?:hey|ultron|so)\W+)*(?:what|which|when|why|how|do|does|did|is|are|should|who)\b", re.I)
LIJST = re.compile(r"\b(?:what|which|show|list|read|tell me|do i have|any)\b.*\b(?:set times?|fixed times?|routines?|recurring|repeating|repeats?)\b", re.I)
STOP = re.compile(_B + r"(?:(?:stop|cancel|delete|remove|drop|end|turn off|no more|scrap|get rid of|quit)\b"
                  r"|i (?:don't|do not|no longer) (?:want|need) (?=(?:the|my|that|those|any|to be)\b))(?P<rest>.*)$", re.I | re.S)
OVER_VAST = re.compile(r"\b(?:ones?|remind\w*|about|every|daily|repeat\w*|recurring|set times?|routines?|alarms?)\b", re.I)
HERHALEND = re.compile(r"\b(?:every|daily|repeat\w*|recurring|set times?|routines?)\b", re.I)

UREN = re.compile(r"\bquiet (?:hours?|times?)\b", re.I)
BEREIK = re.compile(r"\bquiet(?: hours?| times?)?\b.*?\b(?:from|between|to|at|are|van)\s+(?P<rest>.+)$", re.I | re.S)
TIJDELIJK = re.compile(
    _B + r"(?:(?:be|stay|keep|remain|go) (?:quiet|silent)|(?:do not|don't) (?:disturb|bother|interrupt)(?: me)?|leave me alone|no interruptions|silence|mute yourself)"
    r"\W+(?P<duur>(?:for|until|till|the next)\b.+)$", re.I | re.S)
WEER = re.compile(_B + r"(?:(?:you (?:can|may) )?(?:talk|speak|make noise|speak up)(?: to me)? again|stop being (?:quiet|silent)|(?:end|stop|turn off) (?:quiet|silent) mode"
                  r"|you (?:don't|do not) (?:have|need) to be (?:quiet|silent)(?: any ?more)?|i'm (?:back|done with my (?:call|meeting)))\W*$", re.I)
STOREN = re.compile(r"\b(?:disturb\w*|interrupt\w*|quiet|silent|bother\w*|leave me alone|meeting|on a call|in a call|phone call|focus|concentrate)\b", re.I)


def _lees(t: str) -> time:
    return time.fromisoformat(t)


class Stilte:
    """Mag Ultron nu uit zichzelf praten?"""

    def __init__(self, bewaar):
        self._b = bewaar

    @property
    def grenzen(self) -> tuple[time, time] | None:
        if self._b.waarde("stil_aan", "ja") != "ja":
            return None
        van, tot = _lees(self._b.waarde("stil_van")), _lees(self._b.waarde("stil_tot"))
        return (van, tot) if van != tot else None

    def uren(self, moment: datetime) -> bool:
        if not (g := self.grenzen):
            return False
        van, tot = g
        t = moment.time()
        return van <= t < tot if van < tot else t >= van or t < tot

    def tijdelijk(self, nu: datetime) -> datetime | None:
        """Tot wanneer je om stilte vroeg ("Be quiet for two hours"), of None."""
        waarde = self._b.waarde("stil_tijdelijk", "")
        return tot if waarde and (tot := datetime.fromisoformat(waarde)) > nu else None

    def nu(self, nu: datetime) -> bool:
        return bool(self.tijdelijk(nu)) or self.uren(nu)

    def mag_herinneren(self, moment: datetime, nu: datetime) -> bool:
        """Een eenmalige herinnering om 23:00 klinkt ook in stille uren: dat vroeg je zelf. Een late van overdag niet."""
        if self.tijdelijk(nu):
            return False
        return not self.uren(nu) or self.uren(moment) and nu - moment < HOOGUIT

    def zin(self) -> str:
        g = self.grenzen
        return f"{g[0]:%H:%M} to {g[1]:%H:%M}" if g else "Off"


def dagzin(dagen: str) -> str:
    if dagen == ALLE:
        return "every day"
    if dagen == WERK:
        return "on weekdays"
    if dagen == WEEKEND:
        return "at weekends"
    namen = [DAGEN[int(d)][0].capitalize() for d in dagen]
    return "every " + (namen[0] if len(namen) == 1 else f"{', '.join(namen[:-1])} and {namen[-1]}")


def _namen(tekst: str) -> set[str]:
    uit = {str(i) for i, rij in enumerate(DAGEN) if any(re.search(rf"\b{n}s?\b", tekst, re.I) for n in rij)}
    return uit | (set(WEEKEND) if re.search(r"\bweekend", tekst, re.I) else set())


def vind_dagen(vraag: str) -> tuple[str, str]:
    """(dagen, zin zonder de dagen). '' als er geen herhaling in staat die hij kan."""
    niet = set()
    if m := BEHALVE.search(vraag):
        niet = _namen(m["namen"])
        vraag = f"{vraag[:m.start()]} {vraag[m.end():]}"
    for patroon, dagen in ((WERKDAG, WERK), (IN_WEEKEND, WEEKEND), (DAGNAMEN, None), (ELKE_DAG, ALLE), (ELK_DEEL, ALLE)):
        if m := patroon.search(vraag):
            deel = m["deel"]
            rest = f"{vraag[:m.start()]} {f'in the {deel}' if deel else ''} {vraag[m.end():]}"
            gekozen = set(dagen) if dagen else _namen(m["namen"])
            return "".join(sorted(gekozen - niet)), " ".join(rest.split())
    return "", vraag


class VasteTijden:
    def __init__(self, opslag, herinneringen, standaard: dict, klok=datetime.now, aanwezig=None):
        self.opslag, self.h, self.klok, self._standaard = opslag, herinneringen, klok, standaard
        self.aanwezig = aanwezig or (lambda: _aanwezig.aanwezig())
        self.ongedaan = herinneringen.ongedaan
        self.stilte = Stilte(self)

    # ---------- Bewaren ----------
    def waarde(self, naam: str, anders: str | None = None) -> str:
        with self.opslag.verbinding() as db:
            rij = db.execute("SELECT waarde FROM dagritme WHERE naam = ?", (naam,)).fetchone()
        return rij[0] if rij else self._standaard.get(naam, anders if anders is not None else "")

    def zet_waarden(self, **nieuw) -> None:
        with self.opslag.verbinding() as db:
            db.executemany("INSERT INTO dagritme VALUES (?, ?) ON CONFLICT(naam) DO UPDATE SET waarde = excluded.waarde", list(nieuw.items()))

    def verander(self, bericht, **nieuw) -> None:
        """Zet waarden, en onthoudt hoe het was. `bericht()` is wat hij zegt na "undo that"."""
        oud = {naam: self.waarde(naam, "ja" if naam == "stil_aan" else "") for naam in nieuw}
        self.zet_waarden(**nieuw)

        def terug():
            self.zet_waarden(**oud)
            return f"Undone. {bericht()}"
        self.ongedaan.onthoud(terug)

    def rijen(self) -> list[dict]:
        with self.opslag.verbinding() as db:
            return [dict(r) for r in db.execute("SELECT * FROM vaste_tijden ORDER BY tijd, id")]

    def _voeg_toe(self, rij: dict) -> int:
        with self.opslag.verbinding() as db:
            return db.execute("INSERT INTO vaste_tijden (tekst, tijd, dagen, sinds) VALUES (?, ?, ?, ?)",
                              (rij["tekst"], rij["tijd"], rij["dagen"], self.klok().isoformat())).lastrowid

    def _wis(self, nummers) -> None:
        with self.opslag.verbinding() as db:
            db.executemany("DELETE FROM vaste_tijden WHERE id = ?", [(n,) for n in nummers])

    # ---------- Wanneer ----------
    @staticmethod
    def _beurten(rij: dict, vanaf: datetime, stap: int):
        for d in range(8):
            dag = vanaf.date() + timedelta(days=d * stap)
            if str(dag.weekday()) in rij["dagen"]:
                yield datetime.combine(dag, _lees(rij["tijd"]))

    def volgende(self, rij: dict, na: datetime) -> datetime:
        return next(m for m in self._beurten(rij, na, 1) if m > na)

    def verlopen(self) -> list[dict]:
        """Wat hij nu moet zeggen. Alles wat aan de beurt was, komt ook op het scherm; van elke tijd alleen de laatste keer."""
        nu, zeggen, hier = self.klok(), [], None
        for rij in self.rijen():
            moment = next((m for m in self._beurten(rij, nu, -1) if m <= nu), None)
            if moment is None or moment <= datetime.fromisoformat(rij["sinds"]):
                continue
            laat, melding = nu - moment, {"tekst": rij["tekst"], "moment": moment.isoformat()}
            stil = laat > HOOGUIT or self.stilte.nu(nu)
            if not stil and laat > TE_LAAT:       # je Mac sliep: wacht tot je er weer bent
                hier = self.aanwezig() if hier is None else hier
                if not hier:
                    continue
            with self.opslag.verbinding() as db:  # eerst afvinken, dan pas zeggen
                db.execute("UPDATE vaste_tijden SET sinds = ? WHERE id = ?", (moment.isoformat(), rij["id"]))
            self.h.meld(rij["tekst"], moment)
            if not stil:
                zeggen.append(melding)
            elif laat <= HOOGUIT and self.stilte.tijdelijk(nu):
                self.h.wacht.append(melding)      # zegt hij zodra hij weer mag praten
        return zeggen

    # ---------- Vaste tijden: opdrachten ----------
    def ontleed(self, vraag: str) -> tuple[str, time | None, str] | str:
        """(dagen, tijd, tekst), of een zin waarom het niet kan."""
        if KAN_NIET.search(vraag):
            return "I can repeat things every day or on fixed days of the week, not in another rhythm. I have not set anything."
        dagen, rest = vind_dagen(netjes_vragen(vraag))
        if not dagen:
            return "On which day of the week? I have not set anything yet. Say it in one sentence, such as: every Monday at nine."
        # Vanaf middernacht gerekend is 'at nine' de ochtend en 'at four' de middag, hoe laat je het ook zegt.
        rest = re.sub(r"\b(?:starting|beginning|from)\s+(?=today|tomorrow|now|next)", "", rest, flags=re.I)
        middernacht = datetime.combine(self.klok().date(), time(0)) - timedelta(seconds=1)
        moment, over = vind_tijd(rest, middernacht)
        tijd = moment.time() if moment else None
        if tijd is None and (m := DEEL.search(rest)):
            tijd = STANDAARD[DAGDEEL[(m["a"] or m["b"]).lower()]]
            over = f"{rest[:m.start()]} \x00 {rest[m.end():]}"
        return dagen, tijd, over

    def zet(self, vraag: str, doorvragen: bool = True) -> str | None:
        uit = self.ontleed(vraag)
        if isinstance(uit, str):
            return uit if doorvragen else None
        dagen, tijd, over = uit
        tekst = wat(over) or eigen_tekst(vraag)
        if tijd is None or not tekst:
            return (WANNEER if tekst else WAT) if doorvragen else None
        return self._bewaar(dagen, tijd, tekst)

    def voorstel(self, vraag: str, taak: str = "") -> str | None:
        """'I have to pack orders every weekday at four': geen opdracht, dus eerst vragen."""
        uit = self.ontleed(vraag)
        if isinstance(uit, str) or uit[1] is None:
            return None
        dagen, tijd, over = uit
        m = MOET.match(over.replace("\x00", " "))
        taak = " ".join((m["wat"] if m else taak).split()).strip(" ,.;:!?")
        if not taak or len(taak) > 100:
            return None
        return self.h._vraag_eerst(f"Shall I remind you {dagzin(dagen)} at {tijd:%H:%M}: {jouw(taak)}?", lambda: self._bewaar(dagen, tijd, taak))

    def _bewaar(self, dagen: str, tijd: time, tekst: str) -> str:
        zin = f"{dagzin(dagen)} at {tijd:%H:%M}"
        if any(r["dagen"] == dagen and r["tijd"] == f"{tijd:%H:%M}" and r["tekst"].lower() == tekst.lower() for r in self.rijen()):
            return f"I already do that {zin}."
        nr = self._voeg_toe({"tekst": tekst, "tijd": f"{tijd:%H:%M}", "dagen": dagen})

        def terug():
            self._wis([nr])
            return f"Undone. I will not remind you {zin}."
        self.ongedaan.onthoud(terug)
        stil = " That is inside your quiet hours, so I will only show it on your screen, without a sound." if self.stilte.uren(datetime.combine(self.klok().date(), tijd)) else ""
        return f"Very good. I will remind you {zin}: {jouw(tekst)}.{stil}"

    def regels(self) -> list[tuple[str, str]]:
        return [((z := f"{dagzin(r['dagen'])} at {r['tijd']}")[0].upper() + z[1:], jouw(r["tekst"])) for r in self.rijen()]

    def toon(self) -> str:
        regels = self.regels()
        if not regels:
            return "You have no set times yet. You can say, for example: every weekday at four, remind me to pack orders."
        if len(regels) == 1:
            return f"You have one set time: {regels[0][0][0].lower() + regels[0][0][1:]}, {regels[0][1]}."
        nu = self.klok()
        eerst = min((self.volgende(r, nu) for r in self.rijen()))
        dag = "today" if eerst.date() == nu.date() else "tomorrow" if (eerst.date() - nu.date()).days == 1 else f"on {eerst:%A}"
        return Kaart(f"You have {len(regels)} set times. The next one is {dag} at {eerst:%H:%M}.", "Your set times", "These repeat until you stop them",
                     regels[:12], self.feiten())

    def feiten(self) -> list[tuple[str, str]]:
        brief = self.waarde("brief_tijd", "uit")
        return [("Quiet hours", self.stilte.zin()), ("Morning brief", "Off" if brief == "uit" else f"From {brief}")]

    # ---------- Stoppen ----------
    @staticmethod
    def _woorden(tekst: str) -> set[str]:
        weg = {"stop", "canc", "dele", "remo", "remi", "abou", "every", "ever", "that", "this", "the", "one", "ones", "and", "for", "with", "me", "my", "your", "from", "time", "at", "to",
               "on", "week", "day", "days", "any", "anym", "be", "all", "set", "repe", "recu", "rout", "alar", "drop", "end", "more", "no", "of", "please", "plea", "ultr"}
        return {w[:4] for w in re.findall(r"[^\W_]{2,}", tekst.lower())} - weg

    def annuleer(self, vraag: str, eenmalig: list[dict] = ()) -> str | None:
        """Vraagt altijd eerst. None als je een eenmalige herinnering lijkt te bedoelen."""
        rijen = self.rijen()
        if not rijen:
            return None
        zoek = self._woorden(vraag)
        punten = [len(zoek & self._woorden(r["tekst"])) for r in rijen]
        rivaal = max((len(zoek & self._woorden(r["tekst"])) for r in eenmalig), default=0)
        if max(punten) > rivaal:
            return self._weg_vragen([r for r, p in zip(rijen, punten) if p == max(punten)])
        if max(punten) and HERHALEND.search(vraag):
            return self._weg_vragen([r for r, p in zip(rijen, punten) if p == max(punten)])
        if HERHALEND.search(vraag) and not zoek:
            return self._weg_vragen(rijen, alles=bool(re.search(r"\ball\b", vraag, re.I)))
        if not eenmalig and not zoek:
            return self._weg_vragen(rijen, alles=bool(re.search(r"\ball\b", vraag, re.I)))
        return None

    def _weg_vragen(self, rijen: list[dict], alles: bool = False) -> str:
        if len(rijen) > 1 and not alles:
            return Kaart("You have a few of those. Tell me which one to stop, for example: stop the one about "
                         f"{jouw(rijen[0]['tekst'])}.", "Your set times", "Nothing has changed yet",
                         [((z := f"{dagzin(r['dagen'])} at {r['tijd']}")[0].upper() + z[1:], jouw(r["tekst"])) for r in rijen[:12]])

        def doe():
            self._wis([r["id"] for r in rijen])

            def terug():
                for r in rijen:
                    self._voeg_toe(r)
                return "Undone. " + ("I will keep reminding you." if len(rijen) == 1 else f"Your {len(rijen)} set times are back.")
            self.ongedaan.onthoud(terug)
            return "Done. I will not remind you of that any more." if len(rijen) == 1 else f"Done. I stopped all {len(rijen)} set times."
        r = rijen[0]
        zin = f"Shall I stop reminding you {dagzin(r['dagen'])} at {r['tijd']}: {jouw(r['tekst'])}?" if len(rijen) == 1 else f"Shall I stop all {len(rijen)} set times?"
        return self.h._vraag_eerst(zin, doe)

    # ---------- Stille uren ----------
    def stille_uren(self, vraag: str) -> str | None:
        """'Quiet hours from eleven to seven'"""
        bereik = BEREIK.search(vraag)
        if not UREN.search(vraag) and not (bereik and re.search(r"\bquiet (?:from|between)\b", vraag, re.I)):
            return None
        zeg = lambda: f"Your quiet hours are from {g[0]:%H:%M} to {g[1]:%H:%M}." if (g := self.stilte.grenzen) else "You have no quiet hours."
        if bereik:
            rest = bereik["rest"]
            for m in re.finditer(r"\s*(?:\b(?:to|until|till|and|tot)\b|-|–)\s*", rest, re.I):
                van, tot = kloktijd(rest[:m.start()]), kloktijd(rest[m.end():])
                if van and tot:
                    return self._zet_uren(self._avond(van), self._ochtend(tot), zeg)
        van, tot = self.stilte.grenzen or (_lees(self.waarde("stil_van")), _lees(self.waarde("stil_tot")))
        if (m := re.search(r"\b(?:start|begin)\w*\s+(?:at|from)\s+(.+)$", vraag, re.I)) and (t := kloktijd(m[1])):
            return self._zet_uren(self._avond(t), tot, zeg)
        if (m := re.search(r"\b(?:(?:end|stop|finish)\w*\s+(?:at|by)|until|till)\s+(.+)$", vraag, re.I)) and (t := kloktijd(m[1])):
            return self._zet_uren(van, self._ochtend(t), zeg)
        if re.search(r"\b(?:off|no|no more|without|remove|stop|delete|disable|cancel)\b", vraag, re.I):
            if not self.stilte.grenzen:
                return "Your quiet hours are already off."
            self.verander(zeg, stil_aan="nee")
            return "Your quiet hours are off. I may speak up at any time now."
        if re.search(r"\b(?:on|enable|activate|back)\b", vraag, re.I) and not VRAAGWOORD.match(vraag):
            self.verander(zeg, stil_aan="ja")
            return zeg()
        if VRAAGWOORD.match(vraag) or "?" in vraag:
            return zeg() + (" I still answer when you talk to me." if self.stilte.grenzen else "")
        return "From when to when? You can say: quiet hours from eleven to seven."

    @staticmethod
    def _avond(t) -> time:
        uur, minuut, ap, zeker = t
        uur = uur % 12 + 12 * (ap == "p") if ap else uur if zeker else uur + 12 if 5 <= uur < 12 else uur % 12
        return time(*divmod((uur * 60 + minuut) % 1440, 60))

    @staticmethod
    def _ochtend(t) -> time:
        uur, minuut, ap, _ = t
        uur = uur % 12 + 12 * (ap == "p") if ap else uur
        return time(*divmod((uur * 60 + minuut) % 1440, 60))

    def _zet_uren(self, van: time, tot: time, zeg) -> str:
        if van == tot:
            return "Those two times are the same, so I have not changed anything."
        self.verander(zeg, stil_aan="ja", stil_van=f"{van:%H:%M}", stil_tot=f"{tot:%H:%M}")
        return f"Very well. {zeg()} A one-time reminder you set yourself still sounds."

    def wees_stil(self, duur: str) -> str | None:
        """'for two hours', 'until five', 'for a while'"""
        nu, duur = self.klok(), duur.strip(" .!")
        if re.search(r"\b(?:a while|a bit|a moment|now|a minute)\b", duur, re.I):
            tot = nu + timedelta(hours=1)
        elif re.search(r"\b(?:say so|tell you|further notice|say otherwise)\b", duur, re.I):
            tot = nu + timedelta(hours=12)
        elif re.search(r"\brest of the (?:day|evening|night)\b|\btonight\b", duur, re.I):
            tot = datetime.combine(nu.date() + timedelta(days=1), time(0))
        else:
            zin = re.sub(r"^(?:for|the next)\s+(?:the next\s+|about\s+)?", "in ", re.sub(r"^(?:until|till)\s+", "at ", duur, flags=re.I), flags=re.I)
            tot = vind_tijd(re.sub(r"^at (?=tomorrow|tonight|noon|midnight)", "", zin, flags=re.I), nu)[0]
        if tot is None or not nu < tot <= nu + timedelta(days=1):
            return None
        return self._stil_tot(tot)

    def _stil_tot(self, tot: datetime) -> str:
        self.verander(lambda: "I may speak up again.", stil_tijdelijk=tot.isoformat())
        dag = "" if tot.date() == self.klok().date() else "tomorrow at "
        return f"Very well. I will not speak up until {dag}{tot:%H:%M}. Anything that comes up waits on your screen."

    def begrepen_stil(self, v: Verzoek) -> str | None:
        if not STOREN.search(v.vraag) or "?" in v.vraag and not re.search(r"\b(?:can|could|will|would) you\b", v.vraag, re.I):
            return None
        m = re.search(r"\b(?:for|until|till)\b.+$", v.vraag, re.I)
        nu = self.klok()
        tot = m and vind_tijd(re.sub(r"^for\s+(?:the next\s+|about\s+)?", "in ", re.sub(r"^(?:until|till)\s+", "at ", m[0], flags=re.I), flags=re.I), nu)[0]
        if not tot or not nu < tot <= nu + timedelta(days=1):
            tot = nu + timedelta(hours=1)
        return self.h._vraag_eerst(f"Shall I stay quiet until {tot:%H:%M}?", lambda: self._stil_tot(tot))

    # ---------- Gesprek ----------
    def direct(self, berichten: list[dict]) -> str | None:
        vraag = berichten[-1]["content"].replace("\u2019", "'").strip()
        if m := TIJDELIJK.match(vraag):
            if antwoord := self.wees_stil(m["duur"]):
                return antwoord
        if WEER.match(vraag) and self.stilte.tijdelijk(self.klok()):
            self.verander(lambda: "I will stay quiet again.", stil_tijdelijk="")
            return "Very good. I may speak up again."
        if antwoord := self.stille_uren(vraag):
            return antwoord
        if LIJST.search(vraag):
            return self.toon()
        if (m := STOP.match(vraag)) and OVER_VAST.search(m["rest"]):
            if antwoord := self.annuleer(m["rest"], self.h.komend()):
                return antwoord
        if HERHAAL.search(vraag) and VERZOEK.search(vraag) and not VRAAGWOORD.match(vraag):
            return self.zet(vraag)
        return None


def start(jarvis) -> None:
    inst = jarvis.instellingen
    if not (h := getattr(jarvis, "herinneringen", None)):
        raise RuntimeError("Set times need the reminders. Switch on 'herinneringen' too, on a line above 'vaste_tijden'.")
    standaard = {}
    for naam in ("stil_van", "stil_tot"):
        try:
            standaard[naam] = f"{_lees(inst.tekst('vaste_tijden', naam).zfill(5)):%H:%M}"
        except ValueError:
            raise InstellingFout(f"'{naam}' under [vaste_tijden] must be a time such as 22:00.") from None
    jarvis.opslag.structuur("vaste_tijden", STRUCTUUR)
    v = jarvis.vaste_tijden = VasteTijden(jarvis.opslag, h, standaard)
    h.vaste, h.stilte = v, v.stilte
    hardop = inst.aan("herinneringen", "hardop")

    jarvis.agenten["vaste_tijden"] = Agent(
        label="Set times",
        kan='Repeating reminders and quiet hours: "Every weekday at four, remind me to pack orders", "What are my set times?", '
            '"Quiet hours from eleven to seven", "Be quiet for two hours".',
        direct=v.direct,
        functies=[Functie("stay_quiet", "the user does not want to be disturbed or interrupted by you for a while", v.begrepen_stil,
                          lambda b: bool(STOREN.search(b[-1]["content"])))],
    )

    async def bewaak():
        while True:
            try:
                if rijen := await asyncio.to_thread(v.verlopen):
                    if hardop and (stem := getattr(jarvis, "stem", None)) and not stem[1].reden():
                        await asyncio.to_thread(stem[1].hardop, h.aankondiging(rijen))
            except Exception:  # één storing mag de volgende keer niet tegenhouden
                log.exception("Een vaste tijd kon niet worden uitgesproken")
            await asyncio.sleep(ELKE_SECONDEN)

    jarvis.achtergrond.append(bewaak)
