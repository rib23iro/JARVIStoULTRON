"""De Mac bedienen: volume, apps openen en sluiten, en de laatste verandering ongedaan maken.

De code doet het werk en controleert daarna of het echt gebeurd is. Een app wordt altijd netjes gevraagd om te
sluiten, nooit gedwongen. Sluiten op een gok van het AI-model, en apps waarin je kunt bellen: eerst vragen.
"""

import asyncio
import json
import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from kern.agenten import JA, NEE, Agent, Functie, Kaart, Verzoek
from kern.ongedaan import ONGEDAAN
from kern.tijd import GETALLEN

log = logging.getLogger("jarvis")


@dataclass(frozen=True)
class App:
    naam: str                 # zoals macOS hem toont, bijvoorbeeld 'Notities'
    pad: str
    bundel: str = ""
    pid: int = 0

    @property
    def namen(self) -> set[str]:
        """Ook de Engelse naam: het bestand van 'Notities' heet Notes.app."""
        uit = {kaal(self.naam), kaal(Path(self.pad).stem)}
        uit |= {re.sub(r"^(?:google|microsoft|adobe|apple) ", "", n) for n in uit}
        return uit - {""}


def kaal(tekst: str) -> str:
    return " ".join(re.sub(r"[^\w\s+]", " ", tekst.lower()).split())


def _js(script: str, *waarden) -> str:
    # Waarden gaan als argument mee, nooit in de tekst van het script.
    r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", script, *map(str, waarden)], capture_output=True, text=True, timeout=10)
    if r.returncode:
        raise OSError(r.stderr.strip()[:200])
    return r.stdout.strip()


class Mac:
    """Het enige stuk dat de echte Mac aanraakt. Tests gebruiken hiervoor altijd een nagebootste Mac."""

    def volume(self) -> tuple[int, bool] | None:
        """(0 tot 100, gedempt), of None als deze uitgang geen volume heeft (sommige beeldschermen)."""
        uit = subprocess.run(["/usr/bin/osascript", "-e", "get volume settings"], capture_output=True, text=True, timeout=10).stdout
        m = re.search(r"output volume:(\d+).*output muted:(true|false)", uit)
        return (int(m[1]), m[2] == "true") if m else None

    def zet_volume(self, stand: int, gedempt: bool) -> None:
        zin = f"set volume output volume {int(stand)} output muted {'true' if gedempt else 'false'}"
        subprocess.run(["/usr/bin/osascript", "-e", zin], capture_output=True, timeout=10, check=True)

    def geinstalleerd(self) -> list[App]:
        paden = subprocess.run(["/usr/bin/mdfind", "kMDItemContentType == 'com.apple.application-bundle'"], capture_output=True, text=True, timeout=10).stdout.splitlines()
        plekken = ("/Applications/", "/System/Applications/", "/System/Library/CoreServices/Finder.app", str(Path.home() / "Applications") + "/")
        paden = [p for p in paden if p.startswith(plekken) and p.count(".app") == 1]
        if "/System/Library/CoreServices/Finder.app" not in paden:
            paden.append("/System/Library/CoreServices/Finder.app")
        uit = _js("""function run(a) { ObjC.import('AppKit'); const f = $.NSFileManager.defaultManager;
            return JSON.stringify(a.map(p => { const b = $.NSBundle.bundleWithPath(p);
              return [ObjC.unwrap(f.displayNameAtPath(p)), p, b.isNil() ? '' : (ObjC.unwrap(b.bundleIdentifier) || '')]; })); }""", *paden)
        return [App(re.sub(r"\.app$", "", n), p, b) for n, p, b in json.loads(uit)]

    def lopend(self) -> list[App]:
        """Gewone apps die nu open zijn, met een eigen icoon in het Dock."""
        uit = _js("""function run() { ObjC.import('AppKit'); const l = $.NSWorkspace.sharedWorkspace.runningApplications, r = [];
            for (let i = 0; i < l.count; i++) { const a = l.objectAtIndex(i);
              if (a.activationPolicy == 0 && !a.bundleURL.isNil())
                r.push([ObjC.unwrap(a.localizedName), ObjC.unwrap(a.bundleURL.path), ObjC.unwrap(a.bundleIdentifier) || '', a.processIdentifier,
                        a.executableURL.isNil() ? '' : ObjC.unwrap(a.executableURL.path)]); }
            return JSON.stringify(r); }""")
        rijen = json.loads(uit)
        if any(r[3] <= 0 for r in rijen):   # na een eigen update (Discord) kent macOS het nummer soms niet meer
            ps = subprocess.run(["/bin/ps", "-axo", "pid=,comm="], capture_output=True, text=True, timeout=10).stdout
            nummers = {pad: int(nr) for nr, _, pad in (r.strip().partition(" ") for r in ps.splitlines())}
            for r in rijen:
                if r[3] <= 0:
                    r[3] = nummers.get(r[4], 0)
        return [App(*r[:4]) for r in rijen if r[3] > 0]

    def open(self, app: App) -> None:
        subprocess.run(["/usr/bin/open", app.pad], capture_output=True, timeout=15, check=True)

    def vraag_te_sluiten(self, app: App) -> None:
        """Hetzelfde als Command + Q. Controleert eerst of dit nummer nog steeds bij deze app hoort."""
        # Let op: in JavaScript voor macOS wordt `x.terminate` al uitgevoerd als je het alleen leest.
        _js("""function run(a) { ObjC.import('AppKit'); const l = $.NSWorkspace.sharedWorkspace.runningApplications;
            for (let i = 0; i < l.count; i++) { const x = l.objectAtIndex(i);
              if (!x.bundleURL.isNil() && ObjC.unwrap(x.bundleURL.path) === a[1] && (x.processIdentifier == Number(a[0]) || x.processIdentifier <= 0)) { x.terminate; return; } } }""", app.pid, app.pad)

    def eigen_processen(self) -> set[int]:
        """Ultron zelf en alles waarin hij draait, zoals Terminal."""
        uit = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True, text=True, timeout=10).stdout
        ouder = dict(tuple(map(int, r.split())) for r in uit.splitlines())
        pid, eigen = os.getpid(), set()
        while pid > 1 and pid not in eigen:
            eigen.add(pid)
            pid = ouder.get(pid, 0)
        return eigen


GELUID = re.compile(r"\b(?:volume|sound|loud|louder|quiet|quieter|hear you|hear this|hear it|softer|deafening|noisy)\b", re.I)
# In deze apps kun je aan het bellen zijn: altijd eerst vragen.
BELLEN = re.compile(r"discord|facetime|whatsapp|zoom|teams|skype|telegram|slack|signal|webex|messenger|safari|chrome|brave|firefox|edge|\barc\b|opera|vivaldi|browser|telefoon|\bphone\b", re.I)
NOOIT = {"com.apple.finder", "com.apple.loginwindow", "com.apple.dock"}
ANDERE_NAAM = {"vs code": "visual studio code", "vscode": "visual studio code", "settings": "system settings", "system preferences": "system settings",
               "edge": "microsoft edge", "calender": "calendar", "text edit": "textedit", "face time": "facetime"}

_B = (r"^\W*(?:(?:hey|so|ok|okay|and|also|then|please|can you|could you|would you|will you|i want you to|ultron|just|now|quickly)\W+)*")
_E = r"(?:\W+(?:please|for me|now|again|thanks|thank you|ultron|a bit|a little|up for me))*\W*$"
OPEN = re.compile(_B + r"(?P<w>open|launch|start|start up|open up|fire up|bring up|switch to|boot up)(?: up)? (?P<wat>.+?)" + _E, re.I)
SLUIT = re.compile(_B + r"(?:close|quit|exit|shut|kill)(?: down)? (?P<wat>.+?)(?: down)?" + _E, re.I)
ALLES = re.compile(r"^(?:all|everything|every (?:app|program|application)|all (?:of )?(?:my |the |open )*(?:apps?|programs?|applications?))"
                   r"(?:\W+(?:except|but|apart from|besides|other than|not)(?: for)?\W+(?P<behalve>.+))?$", re.I)
KNIP = re.compile(r"\s*,?\s+and (?:then )?(?=(?:open|launch|start|close|quit|mute|unmute|set|turn|volume|undo)\b)", re.I)

_N = r"(?P<n>\d{1,3}|[a-z]+(?:[ -][a-z]+)?)(?: ?(?:%|percent))?"
_GELUID = r"(?:the |my |your )?(?:volume|sound|audio)"
VOLUME_OP = re.compile(_B + rf"(?:(?:set|turn|put|change|make|bring|lower|raise|increase|decrease|reduce)\s+)?(?:(?:up |down )?{_GELUID}(?: level)?(?: up| down)?|(?<=turn )(?:it|that) (?:up|down)(?= to)) (?:to|at|on|is )?\s*{_N}" + _E, re.I)
VOLUME_MET = re.compile(_B + rf"(?:(?:turn|put|bring)\s+)?(?P<r1>raise|increase|lower|decrease|reduce)?\s*{_GELUID}\s*(?P<r2>up|down)? (?:by|with) {_N}" + _E, re.I)
HARDER = re.compile(_B + rf"(?:(?:make (?:it|that)|a (?:bit|little)|much|even|slightly)\s+)*(?:louder|i can(?:'t| not|not| barely| hardly) hear you(?: well| properly)?|(?:turn|crank|bring|put) (?:it|that|{_GELUID}) (?:back )?up|(?:turn|crank) up {_GELUID}|(?:raise|increase) {_GELUID}|{_GELUID} up)" + _E, re.I)
ZACHTER = re.compile(_B + rf"(?:(?:make (?:it|that)|a (?:bit|little)|much|even|slightly)\s+)*(?:quieter|softer|less loud|(?:turn|bring|put) (?:it|that|{_GELUID}) (?:back )?down|turn down {_GELUID}|(?:lower|decrease|reduce) {_GELUID}|{_GELUID} down)" + _E, re.I)
DEMP = re.compile(_B + rf"(?:mute(?: (?:it|that|everything|the mac|my mac|the computer|{_GELUID}))?|(?:turn|switch) (?:off {_GELUID}|{_GELUID} off)|{_GELUID} off)" + _E, re.I)
ONTDEMP = re.compile(_B + rf"(?:un-?mute(?: (?:it|that|everything|the mac|my mac|the computer|{_GELUID}))?|(?:turn|switch) (?:(?:back )?on {_GELUID}|{_GELUID} (?:back )?on)|{_GELUID} (?:back )?on)" + _E, re.I)
HOE_HARD = re.compile(_B + rf"(?:what(?:'s| is)|how (?:loud|high) is|check) {_GELUID}(?: at| level| now| set to)*" + _E, re.I)

_TIENTAL = {**GETALLEN, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "a hundred": 100, "one hundred": 100, "zero": 0,
            "max": 100, "maximum": 100, "full": 100, "the max": 100, "half": 50, "halfway": 50, "minimum": 5}


def getal(tekst: str) -> int | None:
    t = tekst.lower().replace("-", " ").strip()
    if t.isdigit():
        return int(t)
    if t in _TIENTAL:
        return _TIENTAL[t]
    delen = [_TIENTAL.get(d) for d in t.split()]
    return sum(delen) if len(delen) == 2 and None not in delen and delen[0] in range(20, 100, 10) and delen[1] < 10 else None


class Bediening:
    def __init__(self, mac, ongedaan, wacht: float = 8.0):
        self.mac, self.ongedaan, self.wacht = mac, ongedaan, wacht
        self._vraag: tuple[str, object] = ("", None)
        self._apps: list[App] = []
        self._apps_van = 0.0

    # ---------- Volume ----------
    def volume(self, doel) -> str:
        """`doel` maakt van (stand, gedempt) de nieuwe (stand, gedempt)."""
        if not (oud := self.mac.volume()):
            return "I cannot change the volume of the speaker you are using now. Some screens only have their own buttons."
        stand, demp = doel(*oud)
        nieuw = (max(0, min(100, stand)), demp)
        if nieuw == oud:
            return "It is already muted." if demp else f"The volume is already at {oud[0]}."
        self.mac.zet_volume(*nieuw)
        echt = self.mac.volume()
        if not echt or echt[1] != nieuw[1] or abs(echt[0] - nieuw[0]) > 4:   # sommige luidsprekers werken in stapjes
            return "I tried, but the volume did not change."

        def terug():
            self.mac.zet_volume(*oud)
            nu = self.mac.volume()
            if not nu or nu[1] != oud[1] or abs(nu[0] - oud[0]) > 4:
                return "I tried, but the volume did not change back."
            return "Undone. It is muted again." if oud[1] else f"Undone. The volume is back at {oud[0]}."
        self.ongedaan.onthoud(terug)
        return "Muted." if demp else f"The volume is now {echt[0]}."

    def _volume_zin(self, zin: str) -> str | None:
        if DEMP.match(zin):
            return self.volume(lambda s, d: (s, True))
        if ONTDEMP.match(zin):
            return self.volume(lambda s, d: (s, False))
        if (m := VOLUME_MET.match(zin)) and (n := getal(m["n"])) is not None and (r := (m["r1"] or m["r2"] or "").lower()):
            n = n if r in ("up", "raise", "increase") else -n
            return self.volume(lambda s, d: (s + n, False))
        if (m := VOLUME_OP.match(zin)) and (n := getal(m["n"])) is not None:
            return self.volume(lambda s, d: (n, False))
        stap = 6 if re.search(r"\b(?:a bit|a little|slightly)\b", zin, re.I) else 25 if re.search(r"\bmuch\b", zin, re.I) else 12
        if HARDER.match(zin):
            return self.volume(lambda s, d: (s + stap, False))
        if ZACHTER.match(zin):
            return self.volume(lambda s, d: (max(s - stap, min(s, 5)), d))   # 'zachter' wordt nooit stil
        if HOE_HARD.match(zin):
            nu = self.mac.volume()
            return "This speaker does not tell me its volume." if not nu else f"The volume is at {nu[0]}{', but it is muted' * nu[1]}."
        return None

    # ---------- Apps vinden ----------
    def apps(self) -> list[App]:
        if not self._apps or time.monotonic() - self._apps_van > 300:
            self._apps, self._apps_van = self.mac.geinstalleerd(), time.monotonic()
        return self._apps

    @staticmethod
    def zoek(naam: str, apps: list[App], ruim: bool = True) -> list[App]:
        """Precies deze naam, anders een app waarvan de naam zo begint ('brave' -> 'Brave Browser')."""
        n = kaal(re.sub(r"\W+(?:app|application|program)$", "", re.sub(r"^(?:the|my|your|an?)\s+", "", naam.strip(), flags=re.I), flags=re.I))
        n = re.sub(r"^(?:app|application|program) (?:called |named )?", "", n)
        n = ANDERE_NAAM.get(n, n)
        if not n:
            return []
        if raak := [a for a in apps if n in a.namen]:
            return raak[:1]
        return [a for a in apps if any(x.startswith(n + " ") for x in a.namen)] if ruim and len(n) > 3 else []

    def _bedoel(self, naam: str) -> App | None:
        """Een naam die er erg op lijkt, zoals 'spotifi'."""
        op = {n: a for a in self.apps() for n in a.namen}
        lijkt = get_close_matches(kaal(naam), op, 1, 0.8)
        return op[lijkt[0]] if lijkt else None

    def _vraag_eerst(self, zin: str, doe, kaart=None) -> str:
        self._vraag = (zin, doe)
        return Kaart(zin, *kaart) if kaart else zin

    def _op_ja(self, zin: str, doe, kaart=None) -> str:
        async def antwoord(z):
            return await doe() if JA.match(z) else None
        return self._vraag_eerst(zin, antwoord, kaart)

    def _welke(self, wat: str, keuze: list[App], doe) -> str:
        async def antwoord(z):
            raak = self.zoek(re.sub(r"^\W*(?:(?:the|i mean|open|close|ultron)\W+)*", "", z, flags=re.I), keuze)
            return await doe(raak[0]) if len(raak) == 1 else None
        namen = [a.naam for a in keuze[:4]]
        return self._vraag_eerst(f"Which one should I {wat}: {', '.join(namen[:-1])} or {namen[-1]}?", antwoord)

    def _draait(self, app: App, lopend: list[App]) -> App | None:
        return next((a for a in lopend if (a.bundel and a.bundel == app.bundel) or a.pad == app.pad), None)

    async def _tot(self, klaar) -> bool:
        einde = time.monotonic() + self.wacht
        while True:
            if await asyncio.to_thread(klaar):
                return True
            if time.monotonic() >= einde:
                return False
            await asyncio.sleep(0.25)

    # ---------- Openen ----------
    async def open(self, app: App) -> str:
        al = self._draait(app, await asyncio.to_thread(self.mac.lopend))
        try:
            await asyncio.to_thread(self.mac.open, app)
        except (OSError, subprocess.SubprocessError):
            return f"I tried, but {app.naam} did not open."
        if al:
            return f"{app.naam} was already open. It is in front now."
        if not await self._tot(lambda: self._draait(app, self.mac.lopend())):
            return f"I asked your Mac to open {app.naam}, but I do not see it yet."

        async def terug():
            nu = self._draait(app, await asyncio.to_thread(self.mac.lopend))
            if not nu:
                return f"{app.naam} is already closed."
            return await self.sluit(nu, zeker=not kan_bellen(app))
        self.ongedaan.onthoud(terug)
        return f"{app.naam} is open."

    # ---------- Sluiten ----------
    def _verboden(self, app: App) -> str:
        if kaal(app.naam) == "ultron" or Path(app.pad).name == "Ultron.app":
            return "I do not close myself. Press Command and Q if you want me to stop."
        if app.pid in self.mac.eigen_processen():
            return f"I am running inside {app.naam}, so I leave it open."
        return f"{app.naam} is part of your Mac, so I leave it open." if app.bundel in NOOIT else ""

    async def sluit(self, app: App, zeker: bool = True) -> str:
        return await self.sluit_apps([app], zeker)

    async def sluit_apps(self, apps: list[App], zeker: bool = True) -> str:
        """`zeker=False`: eerst vragen. Samen gesloten is ook samen ongedaan te maken."""
        nee = [n for a in apps if (n := await asyncio.to_thread(self._verboden, a))]
        apps = [a for a in apps if not await asyncio.to_thread(self._verboden, a)]
        if not apps:
            return nee[0]
        if not zeker:
            bel = "You might be in a call. " if any(map(kan_bellen, apps)) else ""
            return self._op_ja(f"{bel}Shall I close {opsomming([a.naam for a in apps])}?", lambda: self.sluit_apps(apps))
        gelukt = await asyncio.gather(*map(self._sluit_een, apps))
        dicht, open_ = [a for a, ok in zip(apps, gelukt) if ok], [a.naam for a, ok in zip(apps, gelukt) if not ok]
        if dicht:
            async def terug():
                mis = [a.naam for a in dicht if not await self._open_stil(a)]
                goed = [a.naam for a in dicht if a.naam not in mis]
                return " ".join(([f"Undone. {opsomming(goed)} {'is' if len(goed) == 1 else 'are'} open again."] if goed else [])
                                + ([f"I tried, but {opsomming(mis)} did not open again."] if mis else []))
            self.ongedaan.onthoud(terug)
        namen = f"{len(dicht)} apps are" if len(dicht) > 3 else opsomming([a.naam for a in dicht]) + (" is" if len(dicht) == 1 else " are") if dicht else ""
        uit = [f"{namen} closed."] if dicht else []
        if open_:
            uit.append(f"{opsomming(open_)} {'is' if len(open_) == 1 else 'are'} still open, perhaps with a question about unsaved work.")
        return " ".join(uit + nee[:1])

    async def _sluit_een(self, app: App) -> bool:
        try:
            await asyncio.to_thread(self.mac.vraag_te_sluiten, app)
        except (OSError, subprocess.SubprocessError):
            return False
        return await self._tot(lambda: all(a.pid != app.pid for a in self.mac.lopend()))

    async def _open_stil(self, app: App) -> bool:
        try:
            await asyncio.to_thread(self.mac.open, app)
        except (OSError, subprocess.SubprocessError):
            return False
        return await self._tot(lambda: self._draait(app, self.mac.lopend()))

    async def sluit_alles(self, behalve: str) -> str:
        lopend = await asyncio.to_thread(self.mac.lopend)
        houd = []
        for naam in splits(behalve):
            if not (raak := self.zoek(naam, lopend)):
                return f"I do not see an app called {naam} open, so I have not closed anything."
            houd += raak
        weg = [a for a in lopend if a not in houd and not await asyncio.to_thread(self._verboden, a)]
        if not weg:
            return "There is nothing else open to close."

        bel = "You might be in a call. " if any(map(kan_bellen, weg)) else ""
        return self._op_ja(f"{bel}Shall I close {f'these {len(weg)} apps' if len(weg) > 1 else weg[0].naam}?", lambda: self.sluit_apps(weg),
                           ("Close these apps", "Nothing is closed until you say yes",
                            [(a.naam, "You can be in a call here" if kan_bellen(a) else "Can still ask you about unsaved work") for a in weg],
                            [("Stays open", ", ".join(a.naam for a in houd) or "Finder and Ultron")]))

    # ---------- Zinnen ----------
    async def _app_zin(self, zin: str, gok: bool = False) -> str | None:
        if (m := SLUIT.match(zin)) and not re.match(r"(?:it|this|that|the (?:screen|card|picture|visual))\W*$", m["wat"], re.I):
            wat = m["wat"].strip()
            if (a := ALLES.match(wat)) and (a["behalve"] or re.search(r"app|program", wat, re.I)):
                return await self.sluit_alles(a["behalve"] or "")
            lopend = await asyncio.to_thread(self.mac.lopend)
            if kaal(wat) in ("ultron", "yourself"):
                return self._verboden(App("Ultron", "Ultron.app"))
            return await self._elk(splits(wat), lopend, "close", gok)
        if m := OPEN.match(zin):
            wat = m["wat"].strip()
            # 'open my notes' en 'open the reminders' gaan over Ultron zelf; 'start the clock' is geen app.
            if re.match(r"(?:my|your)\b", wat, re.I) and not re.search(r"\bapp\b", wat, re.I):
                return None
            if m["w"].lower().startswith("start") and re.match(r"(?:the|an?)\b", wat, re.I) and not re.search(r"\bapp\b", wat, re.I):
                return None
            return await self._elk(splits(wat), await asyncio.to_thread(self.apps), "open", gok)
        return None

    async def _elk(self, namen: list[str], apps: list[App], wat: str, gok: bool) -> str | None:
        gevonden = [self.zoek(n, apps) for n in namen]
        if len(namen) == 1:
            naam = namen[0]
            if len(gevonden[0]) > 1:
                return self._welke(wat, gevonden[0], self.open if wat == "open" else lambda a: self.sluit(a, zeker=not kan_bellen(a)))
            if not gevonden[0]:
                return await self._niet_gevonden(naam, wat)
        elif not all(len(g) == 1 for g in gevonden):
            return None
        gekozen = [g[0] for g in gevonden]
        if wat == "close":
            return await self.sluit_apps(gekozen, zeker=not gok and not any(map(kan_bellen, gekozen)))
        return " ".join([await self.open(a) for a in gekozen])

    async def _niet_gevonden(self, naam: str, wat: str) -> str | None:
        kort = kaal(naam)
        geheel = await asyncio.to_thread(self.apps)
        if wat == "close" and (raak := self.zoek(naam, geheel, ruim=False)):
            return f"{raak[0].naam} is not open."
        if len(kort) > 3 and not re.match(r"(?:the|an?|my|your|this|that)\b", naam, re.I) and (app := self._bedoel(naam)):
            return self._op_ja(f"Do you mean {app.naam}?", lambda: self._app_op_naam(app, wat))
        # 'open Photoshop': een naam met een hoofdletter, of je zegt er 'app' bij. Anders is het gewoon een gesprek.
        if re.search(r"\bapp\b", naam, re.I) or re.match(r"[A-Z]\w+(?: [A-Z0-9]\w*){0,2}$", naam):
            return f"I cannot find an app called {re.sub(r'^(?:the|an?) | app$', '', naam, flags=re.I)} on this Mac."
        return None

    async def _app_op_naam(self, app: App, wat: str) -> str:
        if wat == "open":
            return await self.open(app)
        nu = self._draait(app, await asyncio.to_thread(self.mac.lopend))
        return await self.sluit(nu, zeker=not kan_bellen(app)) if nu else f"{app.naam} is not open."

    async def _zin(self, zin: str) -> str | None:
        if ONGEDAAN.match(zin):
            return await self.ongedaan.terug()
        return await asyncio.to_thread(self._volume_zin, zin) or await self._app_zin(zin)

    async def direct(self, berichten: list[dict]) -> str | None:
        vraag = berichten[-1]["content"].replace("\u2019", "'").strip()
        vorige = berichten[-2]["content"] if len(berichten) > 1 else ""
        zin, doe = self._vraag
        if zin and zin == vorige:
            self._vraag = ("", None)
            if NEE.match(vraag):
                return "Very well. I have not changed anything."
            if antwoord := await doe(vraag):
                return antwoord
        if vraag.endswith("?") and not re.match(r"\W*(?:(?:hey|ultron)\W+)*(?:can|could|would|will|what|how)\b", vraag, re.I):
            return None
        delen = [d for d in KNIP.split(vraag) if d]
        if 1 < len(delen) <= 3 and all(self._lijkt(d) for d in delen):
            uit = []
            for d in delen:
                uit.append(await self._zin(d) or f"I did not understand: {d}.")
                if self._vraag[1] and self._vraag[0] == uit[-1]:   # een vraag: de rest wacht op je antwoord
                    self._vraag = (" ".join(uit), self._vraag[1])
                    break
            return " ".join(uit)
        return await self._zin(vraag)

    @staticmethod
    def _lijkt(zin: str) -> bool:
        return any(r.match(zin) for r in (ONGEDAAN, OPEN, SLUIT, DEMP, ONTDEMP, VOLUME_OP, VOLUME_MET, HARDER, ZACHTER))

    # ---------- Als het AI-model het herkende ----------
    def _genoemd(self, zin: str, apps: list[App]) -> list[App]:
        woorden = f" {kaal(zin)} "
        return [a for a in apps if any(f" {n} " in woorden for n in a.namen)]

    async def begrepen_open(self, v: Verzoek) -> str | None:
        if not re.search(r"\b(?:open|launch|start|bring up|fire up|switch|need|put on|get|pull up|run|go to)\b", v.vraag, re.I) or re.search(r"\b(?:my|your) (?:notes?|reminders?)\b", v.vraag, re.I):
            return None
        raak = self._genoemd(v.vraag, await asyncio.to_thread(self.apps))
        if len(raak) != 1:
            return None
        return self._op_ja(f"Shall I open {raak[0].naam}?", lambda: self.open(raak[0]))

    async def begrepen_sluit(self, v: Verzoek) -> str | None:
        if not re.search(r"\b(?:close|closed|quit|shut|exit|kill|get rid of|done with|finished with|don't need|do not need|turn off|stop)\b", v.vraag, re.I):
            return None
        raak = self._genoemd(v.vraag, await asyncio.to_thread(self.mac.lopend))
        return await self.sluit(raak[0], zeker=False) if len(raak) == 1 else None

    def begrepen_volume(self, v: Verzoek) -> str | None:
        if not GELUID.search(v.vraag):
            return None
        harder = re.search(r"\b(?:louder|up|raise|can't hear|cannot hear|barely hear|hardly hear|too (?:quiet|soft|low)|so quiet|increase)\b", v.vraag, re.I)
        zachter = re.search(r"\b(?:quieter|down|lower|too (?:loud|high)|so loud|softer|decrease|less|deafening)\b", v.vraag, re.I)
        if bool(harder) == bool(zachter):
            return None
        return self.volume(lambda s, d: (s + 12, False)) if harder else self.volume(lambda s, d: (max(s - 12, min(s, 5)), d))


def kan_bellen(app: App) -> bool:
    return bool(BELLEN.search(f"{app.naam} {app.bundel}"))


def splits(tekst: str) -> list[str]:
    return [d.strip() for d in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", tekst) if d.strip()]


def opsomming(delen: list[str]) -> str:
    return delen[0] if len(delen) == 1 else f"{', '.join(delen[:-1])} and {delen[-1]}"


def start(jarvis) -> None:
    b = jarvis.bediening = Bediening(Mac(), jarvis.ongedaan)

    def noemt_app(berichten) -> bool:   # alleen dan een keuze voor het AI-model: anders zit hij gewone zinnen in de weg
        return bool(b._genoemd(berichten[-1]["content"], b._apps))

    async def ken_de_apps():
        try:
            await asyncio.to_thread(b.apps)
        except (OSError, ValueError, subprocess.SubprocessError):
            log.warning("De lijst met apps kon niet gelezen worden")

    jarvis.achtergrond.append(ken_de_apps)
    jarvis.agenten["mac"] = Agent(
        label="Mac",
        kan='Control the Mac: "Open Spotify", "Volume to 30", "Close Safari", "Close everything except Spotify", "Undo that".',
        direct=b.direct,
        functies=[
            Functie("open_app", "the user wants an application on the computer opened, such as Spotify or Safari", b.begrepen_open, noemt_app),
            Functie("close_app", "the user wants an application on the computer closed or is done with it", b.begrepen_sluit, noemt_app),
            Functie("change_volume", "the user wants the sound of the computer louder or quieter", b.begrepen_volume, lambda m: bool(GELUID.search(m[-1]["content"]))),
        ],
    )
