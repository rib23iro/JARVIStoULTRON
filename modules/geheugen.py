"""Geheugen: "Remember that my hoodie supplier needs three weeks". Eén feit, één tekstbestand met een datum.

De bestanden staan in data/memory en kun je zelf openen en aanpassen. De code schrijft jouw eigen woorden op,
niet het AI-model. Alleen op verzoek; bij twijfel vraagt hij het eerst. Een verwijderde notitie gaat naar de prullenmand.
"""

import os
import re
import subprocess
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from kern.agenten import JA, NEE, Agent, Functie, Kaart, Verzoek
from kern.ongedaan import Ongedaan
from kern.tijd import GETAL, vind_tijd
from modules.herinneringen import KLOK, MOET, jouw

MAP = "memory"
WAT_DAN = "What should it say? Give me the whole sentence."
WELKE = "Which one should I remove?"
GEHEIM_ANTWOORD = ("That looks like a password or a card or account number, so I have not written it down. "
                   "It is still in this chat; delete the chat if you want it gone.")

_BELEEFD = (r"^\W*(?:(?:hey|so|ok|okay|and|also|oh|please|can you|could you|would you|will you|i (?:want|need|would like) you to|ultron|just|well|now)\W+)*")
_SCHRIJF = (r"(?:remember|don't forget|do not forget|keep in mind|note(?: down)?|write (?:it |this )?down|jot down|make a note(?: of it)?|save(?: a note)?|store|"
             r"(?:put|save|store|add) (?:this|that|it) (?:in|to) (?:your |my |the )?(?:memory|notes)|for future reference|for the record|onthoud)")
ONTHOUD = re.compile(_BELEEFD + _SCHRIJF + r"(?P<dat>\s*[:,]|\s+(?:the fact )?(?:that|dat)\b)?\s*(?P<feit>.*)$", re.I | re.S)
# "My warehouse is closed on Mondays, don't forget that"
ACHTERAF = re.compile(r"^(?P<feit>.+?)[\s,.;:]+(?:(?:and|so|please|can you|could you|will you)\W+)*(?:remember|don't forget|do not forget|note|save|write|keep)"
                      r" (?:that|this|it)(?: down| in mind)?(?:\W+(?:please|for me|for later|ultron))*\W*$", re.I | re.S)
TAAK = re.compile(_BELEEFD + r"(?:remember|don't forget|do not forget|note|onthoud) to (?P<wat>.+)$", re.I | re.S)
DIT = re.compile(r"^(?:that|this|it|dat|dit)?(?:\W+(?:for me|please|one|down|for later))*\W*$", re.I)
WERKWOORD = re.compile(r"\b(?:is|are|was|were|am|has|have|had|need|needs|cost|costs|like|likes|love|loves|hate|hates|want|wants|take|takes|live|lives|"
                       r"work|works|prefer|prefers|charge|charges|start|starts|open|opens|close|closes|deliver|delivers|sell|sells|pay|pays|will|can|cannot|can't|"
                       r"don't|doesn't|called|costed|uses|use|said|wears|owes|\w+'s|i'm)\b", re.I)
GEHEIM = re.compile(r"\b(?:pass ?words?|pass ?codes?|wachtwoord\w*|cvv|cvc|security code|(?:api|secret|private|recovery|seed) (?:key|phrase|code)s?|pin ?codes?|"
                    r"social security|bsn|passport number|(?:credit|debit) ?card|card number|account number)\b|\bpin\b.*\d|\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]){10,30}\b", re.I)

VERGEET = re.compile(
    _BELEEFD + r"(?:forget|delete|remove|erase|throw (?:away|out)|scrap|trash|get rid of)\b(?P<rest>.*)$", re.I | re.S)
OVER_NOTITIE = re.compile(r"\b(?:notes?|memory|memories|what i (?:said|told|just said)|what you (?:wrote|know|remember|saved)|(?:everything|anything|all) (?:about|you know)|"
                          r"the fact|that my|that i|about)\b", re.I)
VRAAG_TERUG = re.compile(
    _BELEEFD + r"(?:what(?:'s| is| do| did| have| else do)? .*\b(?:remember|know about|(?:told|tell|said to) you|i (?:say|said|tell|told)|you (?:wrote|write)|(?:my|your|the) (?:notes?|memory))\b"
    r"|do you (?:still )?(?:remember|know|have (?:a |any )?notes?)\b|did i (?:ever )?(?:tell|mention|say)\b"
    r"|(?:show|read|list|open)(?: me)? (?:me )?(?:all |everything in )?(?:my |your |the )?(?:notes?|memory)\b|(?:check|look in|search) (?:my |your |the )?(?:notes|memory)\b)", re.I | re.S)
ALLES = re.compile(r"\b(?:everything|all)\b", re.I)
# Een feitelijke vraag. Advies ("should I change my supplier?") is een gesprek; dan leest het model de notitie mee.
FEIT_VRAAG = re.compile(_BELEEFD + r"(?:how (?:long|much|many|old|often|tall|big|far)|when|who|what|where|which|does|do|is|are|has|have|was)\b", re.I)
ADVIES = re.compile(r"\b(?:should|would|could|think|better|best|why|idea|ideas|opinion|recommend|advice|if|tell me about)\b", re.I)

CORRECTIE = re.compile(
    r"^\W*(?P<nee>(?:(?:no|nope|sorry|wait|actually|wrong|not quite|oops|that's wrong|that is wrong|that's not right|ultron)(?:\W+|$))*)"
    r"(?P<zin>(?:i (?:said|meant|mean)|it(?:'s| is| should be)|that(?:'s| should be| is)|(?:change|correct|make|fix|update) (?:it|that|this)(?: to| into)?|should be)\s+)?(?P<nieuw>.*)$", re.I | re.S)
WIJZIG = re.compile(
    _BELEEFD + r"(?:change|correct|update|fix) (?:my |the |your |that )?(?:notes? (?:about|on|of)|what (?:you wrote|i (?:said|told you)) about) (?P<over>.+?) (?:to|into) (?P<nieuw>.+)$", re.I | re.S)

LEEG = set("""the and for that this these those with from into about what when where which who whom how why does did has have had was were are is am be been
 you your my mine our we me it its they them their his her him she he not but can could will would should there here any anything something everything all
 remember remembered know knew tell told say said note notes memory wrote write forget delete remove please ultron still ever just long much many need
 think again now then than some one get got i a an of to in on at do or so if as""".split())


def stam(tekst: str) -> set[str]:
    uit = set()
    for w in re.findall(r"[^\W_]+", tekst.lower().replace("'s", " ")):
        if w in LEEG or len(w) < 2:
            continue
        w = re.sub(r"(?<=[a-z]{3})(?:ies)$", "y", w)
        uit.add(re.sub(r"(?<=[a-z]{2}[^s])s$", "", w)[:7])
    return uit


def is_geheim(tekst: str) -> bool:
    cijfers = max((len(re.sub(r"\D", "", m)) for m in re.findall(r"\d[\d -]{10,}\d", tekst)), default=0)
    return bool(GEHEIM.search(tekst)) or cijfers >= 12


def netjes(feit: str) -> str:
    """Jouw woorden, met alleen een hoofdletter en een punt."""
    feit = " ".join(feit.split()).strip(" ,;:")
    feit = re.sub(r"\W+(?:please|thanks|thank you|okay|ok)\W*$", "", feit, flags=re.I)
    return feit and feit[0].upper() + feit[1:] + ("" if feit[-1] in ".!?" else ".")


def dagnaam(d: date) -> str:
    return f"{d.day} {d:%B}" + ("" if d.year == date.today().year else f" {d.year}")


@dataclass
class Notitie:
    pad: Path
    tekst: str
    dag: date
    tijd: str

    @property
    def naam(self) -> str:
        return self.pad.name


def naar_prullenbak(pad: Path) -> None:
    subprocess.run(["/usr/bin/trash", str(pad)], check=True, capture_output=True, timeout=15)


class Geheugen:
    def __init__(self, map_: Path, klok=datetime.now, weg=naar_prullenbak):
        self.map, self.klok, self._weg = Path(map_), klok, weg
        self._vraag: tuple[str, object] = ("", None)   # zijn laatste vraag, en wat er met je antwoord gebeurt
        self.ongedaan = Ongedaan()
        self._net: tuple[str, Path | None] = ("", None)  # de notitie die hij net schreef, om te verbeteren
        self._gewist: list[set[str]] = []                # woorden van wat hij net vergat: niet alsnog uit de chat opdiepen
        self.herinnering = lambda zin: None             # ingevuld als de agent voor herinneringen aan staat

    # ---------- Bestanden ----------
    def notities(self) -> list[Notitie]:
        """Nieuwste eerst. Ook bestanden die je er zelf in zet of aanpast."""
        uit = []
        for pad in self.map.glob("*.txt") if self.map.is_dir() else ():
            if pad.name.startswith(".") or pad.is_symlink() or not pad.is_file():
                continue
            try:
                inhoud = pad.read_text(encoding="utf-8", errors="replace")[:2000]
                gewijzigd = datetime.fromtimestamp(pad.stat().st_mtime)
            except OSError:
                continue
            regels = [r.strip() for r in inhoud.splitlines() if r.strip()]
            gemaakt = next((r for r in regels if r.startswith("Saved on ")), "")
            tekst = " ".join(r for r in regels if r != gemaakt)
            try:
                dag = date.fromisoformat(pad.name[:10])
            except ValueError:
                dag = gewijzigd.date()
            if tekst:
                uit.append(Notitie(pad, tekst, dag, (re.findall(r"\d\d:\d\d:\d\d", gemaakt) or [f"{gewijzigd:%H:%M:%S}"])[-1]))
        return sorted(uit, key=lambda n: (n.dag, n.tijd, n.naam), reverse=True)

    def _schrijf(self, feit: str, dag: date, tijd: str, behalve: Path | None = None) -> Path:
        self.map.mkdir(parents=True, exist_ok=True)
        os.chmod(self.map, 0o700)
        naam = " ".join(re.sub(r"[^\w\s-]", "", feit.replace("'", "")).split()).lower()
        naam = re.sub(r"^(?:my|the|our|a|an) ", "", naam)
        if len(naam) > 60:
            naam = naam[:60].rsplit(" ", 1)[0]
        n, pad = 1, self.map / f"{dag.isoformat()} {naam or 'note'}.txt"
        while pad.exists() and pad != behalve:
            n += 1
            pad = self.map / f"{dag.isoformat()} {naam or 'note'} ({n}).txt"
        tijdelijk = self.map / ".bezig"
        tijdelijk.unlink(missing_ok=True)
        with os.fdopen(os.open(tijdelijk, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(f"{feit}\n\nSaved on {dag:%A} {dag.day} {dag:%B} {dag.year} at {tijd}\n")
        tijdelijk.replace(pad)
        return pad

    # ---------- Opdrachten ----------
    def bewaar(self, feit: str) -> str:
        feit = netjes(feit)
        if is_geheim(feit):
            return GEHEIM_ANTWOORD
        if zelfde := next((n for n in self.notities() if n.tekst.lower() == feit.lower()), None):
            return f"I already have that, from {dagnaam(zelfde.dag)}."
        nu = self.klok()
        pad = self._schrijf(feit, nu.date(), f"{nu:%H:%M:%S}")

        def terug():
            if not pad.exists():
                return "That note is no longer there."
            self._weg(pad)
            self._gewist.append(stam(feit))
            return "Undone. The note is in the Trash of your Mac."
        self.ongedaan.onthoud(terug)
        return self._klaar("I wrote", feit, pad, nu.date())

    def _klaar(self, begin: str, feit: str, pad: Path, dag: date) -> Kaart:
        zin = f"{begin}: {feit}"
        self._net = (zin, pad)
        return Kaart(zin, "Saved in my memory", "One fact, one file",
                     [("File", pad.name), ("Folder", f"{pad.parent.parent.name} > {pad.parent.name}, inside the Ultron folder")],
                     [("Date", dagnaam(dag)), ("Not right?", "Say what it should be, or ask me to remove it")])

    def _vraag_eerst(self, zin: str, doe) -> str:
        self._vraag = (zin, doe)
        return zin

    def _stel_voor(self, feit: str) -> str:
        feit = netjes(feit)
        if is_geheim(feit):
            return GEHEIM_ANTWOORD
        return self._vraag_eerst(f"Shall I write down: {feit}", lambda z: self.bewaar(feit) if JA.match(z) else None)

    def onthoud(self, vraag: str, berichten: list[dict]) -> str | None:
        if m := TAAK.match(vraag):          # 'remember to call Sam' is een herinnering
            return self.herinnering(f"remind me to {m['wat']}")
        if (m := ACHTERAF.match(vraag)) and is_zin(m["feit"]):
            return self.bewaar(re.sub(r"^\W*(?:(?:hey|ultron|so|ok|okay)\W+)*(?=\w)", "", m["feit"], flags=re.I))
        m = ONTHOUD.match(vraag)
        if not m or "?" in m["feit"]:        # 'remember that rocket? put it up again'
            return None
        feit = m["feit"].strip()
        if DIT.match(feit):                  # 'remember that': wat je net zei
            eerder = next((b["content"] for b in reversed(berichten[:-1]) if b["role"] == "user"), "")
            if m["dat"] is None and not feit or not eerder or "?" in eerder or len(eerder) > 300:
                return None
            return self._stel_voor(eerder)
        if m["dat"] is None and re.match(r"\W*(?:when|how|what|where|who|why|me|us|the time|money|energy)\b", feit, re.I):
            return None                      # 'remember when we ...', 'save money'
        if MOET.match(feit) and KLOK.search(feit) and vind_tijd(feit, self.klok())[0]:
            taak = MOET.match(feit)["wat"]

            def kies(z):
                if re.search(r"\b(?:remind\w*|reminder|first|yes|yeah)\b", z, re.I):
                    return self.herinnering(f"remind me to {taak}")
                return self.bewaar(feit) if re.search(r"\b(?:write|note|down|second|fact|remember)\b", z, re.I) else None
            return self._vraag_eerst("Shall I remind you at that time, or only write it down?", kies)
        if len(feit.split()) < 3 or m["dat"] is None and not WERKWOORD.search(feit):
            return self._stel_voor(feit)
        return self.bewaar(feit)

    def verbeter(self, zin: str, pad: Path, nieuw_deel: str) -> str:
        n = next((n for n in self.notities() if n.pad == pad), None)
        if n is None:
            return "That note is no longer there."
        feit = vervang(n.tekst, nieuw_deel)
        if feit is None:
            return self._vraag_eerst(WAT_DAN, lambda z: self._herschrijf(n, z) if is_zin(z) else None)
        return self._herschrijf(n, feit)

    def _herschrijf(self, n: Notitie, feit: str) -> str:
        feit = netjes(re.sub(r"^\W*(?:(?:no|it should (?:say|be)|that)\W+)*(?=\w)", "", feit, flags=re.I))
        if is_geheim(feit):
            return GEHEIM_ANTWOORD
        pad = self._schrijf(feit, n.dag, n.tijd, behalve=n.pad)
        if pad != n.pad:
            n.pad.unlink()     # dezelfde notitie onder een nieuwe naam

        def terug():
            if not pad.exists():
                return "That note is no longer there."
            oud = self._schrijf(n.tekst, n.dag, n.tijd, behalve=pad)
            if oud != pad:
                pad.unlink()
            return f"Undone. The note says this again: {n.tekst}"
        self.ongedaan.onthoud(terug)
        return self._klaar("Corrected. It now says", feit, pad, n.dag)

    # ---------- Zoeken ----------
    def zoek(self, tekst: str) -> list[Notitie]:
        """De notities met de meeste woorden gemeen, nieuwste eerst."""
        gezocht = stam(tekst)
        punten = [(len(gezocht & (stam(n.tekst) | stam(n.pad.stem[10:]))), n) for n in self.notities()]
        top = max((p for p, _ in punten), default=0)
        return [n for p, n in punten if top and p == top]

    def lees(self, gevonden: list[Notitie], over: str = "") -> Kaart:
        eerste, *rest = gevonden
        zin = f"You told me on {dagnaam(eerste.dag)}: {van_jou(eerste.tekst)}"
        if rest:
            zin = f"I have {len(gevonden)} notes about that. The newest is from {dagnaam(eerste.dag)}: {van_jou(eerste.tekst)}"
        return Kaart(zin, "From my memory", f"{len(gevonden)} note{'s' * (len(gevonden) != 1)}",
                     [("Source", eerste.naam)] + [(f"Earlier, {dagnaam(n.dag)}", f"{van_jou(n.tekst)} ({n.naam})") for n in rest[:8]],
                     [("Open them yourself", f"{self.map.parent.name} > {self.map.name}, inside the Ultron folder")])

    def lijst(self, zin: str, notities: list[Notitie]) -> Kaart:
        meer = [("Also", f"{len(notities) - 12} more in the folder")] if len(notities) > 12 else []
        return Kaart(zin, "My memory", "Newest first", [(dagnaam(n.dag), van_jou(n.tekst)) for n in notities[:12]],
                     meer + [("Folder", f"{self.map.parent.name} > {self.map.name}, inside the Ultron folder")])

    def vertel(self, vraag: str) -> str | None:
        """Een vraag naar iets dat je hem vertelde. None als hij er geen notitie over heeft: dan is het een gesprek."""
        alle = self.notities()
        if stam(vraag):
            if not (gevonden := self.zoek(vraag)) and any(stam(vraag) & w for w in self._gewist):
                return "I removed my note about that, so I no longer keep it."
            return self.lees(gevonden) if gevonden else (
                "I have no note about that." if re.search(r"\bnotes?\b|\bmemory\b", vraag, re.I) else None)
        if not alle:
            return "You have not asked me to remember anything yet."
        if len(alle) == 1:
            return self.lees(alle)
        return self.lijst(f"I have {len(alle)} notes. The newest is from {dagnaam(alle[0].dag)}.", alle)

    def feitvraag(self, vraag: str) -> str | None:
        """'How long does my supplier need?' Alleen als de notitie echt over de vraag gaat."""
        gezocht = stam(vraag)
        # Tijden vergelijken ("twee weken, haalt mijn leverancier dat?") gaat bij het kleine model te vaak mis: lees dan de notitie voor.
        if "?" in vraag and DUUR.search(vraag) and re.search(r"\b(?:my|our)\b", vraag, re.I):
            zonder = DUUR.sub(" ", vraag)   # het woord "weeks" alleen telt niet als overeenkomst
            passend = [n for n in self.zoek(zonder) if DUUR.search(n.tekst) and stam(zonder) & stam(DUUR.sub(" ", n.tekst))]
            if passend:
                return self.lees(passend)
        if not gezocht or not FEIT_VRAAG.match(vraag) or ADVIES.search(vraag) or not (gevonden := self.zoek(vraag)):
            return None
        deel = len(gezocht & stam(gevonden[0].tekst)) / len(gezocht)
        eigen = re.search(r"\b(?:my|our|i|we|mijn)\b", vraag, re.I)
        return self.lees(gevonden) if deel == 1 and (eigen or len(gezocht) > 1 or re.search(r"\bagain\b", vraag, re.I)) or eigen and deel >= .6 else None

    def voor_model(self, vraag: str) -> str:
        """Bij een gewoon gesprek leest het gratis model de passende notities mee."""
        gezocht = stam(vraag)
        passend = [n for n in self.notities() if gezocht & stam(n.tekst)][:5]
        if passend:
            return ("Facts the user asked you to remember, newest first. Use them only if they matter for the answer, and then "
                    "mention the note and its date. If a time, price or number in a note does not fit what the user wants, say clearly that it does not fit:\n" + "\n".join(f"- {dagnaam(n.dag)}: {van_jou(n.tekst)}" for n in passend))
        if VRAAG_TERUG.match(vraag):
            return "You have no saved note about this. Unless it was said in this conversation, say that you do not know it."
        return ""

    # ---------- Verwijderen ----------
    def vergeet(self, vraag: str) -> str | None:
        """Nooit zonder te vragen; daarna gaat het bestand naar de prullenmand."""
        alle = self.notities()
        if not alle:
            return None
        if not stam(vraag):
            return self._weg_vragen(alle) if ALLES.search(vraag) else None
        gevonden = self.zoek(vraag)
        return self._weg_vragen(gevonden) if gevonden else None

    def _weg_vragen(self, notities: list[Notitie]) -> str:
        def doe(weg):
            def antwoord(z):
                if not JA.match(z):
                    return None
                for n in weg:
                    if n.pad.exists():
                        self._weg(n.pad)
                        self._gewist.append(stam(n.tekst))
                self._net = ("", None)

                def terug():
                    for n in weg:
                        self._schrijf(n.tekst, n.dag, n.tijd)
                        if stam(n.tekst) in self._gewist:
                            self._gewist.remove(stam(n.tekst))
                    return "Undone. " + ("The note is back." if len(weg) == 1 else f"All {len(weg)} notes are back.")
                self.ongedaan.onthoud(terug)
                return "Done. It is in the Trash of your Mac." if len(weg) == 1 else f"Done. All {len(weg)} notes are in the Trash of your Mac."
            return antwoord

        if len(notities) == 1:
            return self._vraag_eerst(f"Shall I remove this note from {dagnaam(notities[0].dag)}: {notities[0].tekst}", doe(notities))
        if len(notities) == len(self.notities()) and self._alles:
            zin = f"Shall I remove all {len(notities)} notes?"
            return self._kaart_vraag(zin, notities, doe(notities))

        def welke(z):
            if re.search(r"\b(?:all|both|every\w*)\b", z, re.I):
                return self._vraag_eerst(f"Shall I remove all {len(notities)} of them?", doe(notities))
            for woord, i in (("first", 0), ("newest", 0), ("second", 1), ("third", 2), ("last", -1), ("oldest", -1)):
                if re.search(rf"\b{woord}\b", z, re.I) and i < len(notities):
                    return self._weg_vragen([notities[i]])
            punten = [len(stam(z) & stam(n.tekst)) for n in notities]
            raak = [n for n, p in zip(notities, punten) if p and p == max(punten)]
            return self._weg_vragen(raak) if len(raak) == 1 else None
        return self._kaart_vraag(f"I have {len(notities)} notes about that. {WELKE}", notities, welke)

    _alles = False

    def _kaart_vraag(self, zin, notities, doe) -> Kaart:
        self._vraag_eerst(zin, doe)
        return self.lijst(zin, notities)

    # ---------- Het gesprek ----------
    def direct(self, berichten: list[dict]) -> str | None:
        vraag = berichten[-1]["content"].replace("\u2019", "'")
        vorige = berichten[-2]["content"] if len(berichten) > 1 else ""
        zin, doe = self._vraag
        if zin and zin == vorige:
            self._vraag = ("", None)
            if NEE.match(vraag):
                return "Very well. I have not changed anything."
            if antwoord := doe(vraag):
                return antwoord
        if m := WIJZIG.match(vraag):
            gevonden = self.zoek(m["over"])
            if gevonden:
                # Een oudere notitie blijft staan; de verbetering wordt een nieuwe. Zo weet hij ook nog hoe het was.
                oud = gevonden[0].tekst
                nieuw = vervang(oud, m["nieuw"]) or (m["nieuw"] if is_zin(m["nieuw"]) else None)
                return self.bewaar(nieuw) if nieuw else self._vraag_eerst(WAT_DAN, lambda z: self.bewaar(z) if is_zin(z) else None)
        net, pad = self._net
        if pad and net == vorige and not ONTHOUD.match(vraag):
            if re.match(_BELEEFD + r"(?:(?:no|sorry)\W+)*(?:forget|delete|remove|erase|scrap) (?:it|that|this)(?: note| again)?\W*$", vraag, re.I):
                n = [n for n in self.notities() if n.pad == pad]
                return self._weg_vragen(n) if n else None
            m = CORRECTIE.match(vraag)
            nee = bool(m["nee"].strip()) or NEE.match(vraag)
            if "?" not in vraag and (nee or m["zin"]) and not re.match(r"\W*(?:correct|right|good|great|perfect|fine|it|all)\W*$", m["nieuw"], re.I):
                return self.verbeter(vraag, pad, "" if NEE.match(vraag) else m["nieuw"])
        if (m := VERGEET.match(vraag)) and OVER_NOTITIE.search(m["rest"]) and not re.search(r"\b(?:reminders?|alarms?|timers?)\b", vraag, re.I):
            self._alles = bool(ALLES.search(vraag)) and not stam(vraag)
            if antwoord := self.vergeet(vraag):
                return antwoord
        if antwoord := self.onthoud(vraag, berichten):
            return antwoord
        if VRAAG_TERUG.match(vraag):
            return self.vertel(vraag)
        return self.feitvraag(vraag)

    # ---------- Als het AI-model het herkende ----------
    def begrepen(self, v: Verzoek) -> str | None:
        """Opschrijven gebeurt nooit op een gok van het model: hij leest het eerst voor en vraagt het."""
        if re.search(r"\bwrite (?:one|me|a|an|some)\b|\bnotes? (?:for|to) ", v.vraag, re.I):
            return None    # iets schrijven is een gesprek
        if "?" in v.vraag or not re.search(r"\b(?:remember|note|write|written|keep|forget|save|memor\w+|know|record)\b", v.vraag, re.I):
            return None
        feit = re.sub(r"\W+(?:(?:and |so |please |can you |could you |will you )*(?:remember|keep|write|note|save|don't forget|do not forget|jot)\b.{0,40})$", "", v.vraag, flags=re.I)
        feit = re.sub(r"^.*?\b(?:remember|note|write down|keep in mind|know|forget|save)\b(?: that)?[\s:,]+(?=\w+ \w+)", "", feit, flags=re.I) if feit == v.vraag else feit
        return self._stel_voor(feit) if len(feit.split()) > 3 and WERKWOORD.search(feit) else None


def van_jou(tekst: str) -> str:
    """'My supplier needs ...' -> 'your supplier needs ...'"""
    uit = jouw(tekst)
    return uit if uit[:1].islower() or not re.match(r"(?:The|A|An|It|We|Our|There|This|That)\b", uit) else uit[0].lower() + uit[1:]


GETAL_WOORD = re.compile(rf"(?:\d+|{GETAL})$", re.I)


DUUR = re.compile(rf"\b(?:{GETAL}|an?|few|couple of) (?:minute|hour|day|week|month|year)s?\b", re.I)


def is_zin(tekst: str) -> bool:
    """Een hele zin om op te schrijven; geen vraag, opdracht of "nee"."""
    return ("?" not in tekst and not NEE.match(tekst) and not VRAAG_TERUG.match(tekst) and not VERGEET.match(tekst) and not ONTHOUD.match(tekst)
            and not re.match(r"\W*(?:(?:hey|ultron)\W+)*(?:what|who|how|why|when|where|which|show|explain|tell|remind|stop|close|go)\b", tekst, re.I)
            and len(tekst.split()) >= 3 and bool(WERKWOORD.search(tekst)))


def vervang(feit: str, nieuw: str) -> str | None:
    """'My supplier needs three weeks.' + 'four weeks' -> '... needs four weeks.' None als niet duidelijk is wat er moet veranderen."""
    nieuw = " ".join(nieuw.split()).strip(" .,!?")
    if not nieuw:
        return None
    oud = feit.rstrip(".!?").split()
    kaal = lambda w: re.sub(r"\W", "", w).lower()
    if m := re.match(r"^(?P<goed>.+?),? (?:and )?not (?P<fout>.+)$", nieuw, re.I):   # 'four, not three'
        gezocht = [kaal(w) for w in m["fout"].split()]
        for i in range(len(oud) - len(gezocht) + 1):
            if [kaal(w) for w in oud[i:i + len(gezocht)]] == gezocht:
                goed = m["goed"].split()
                # 'four weeks, not three': het woord dat er al achter stond niet dubbel
                na = oud[i + len(gezocht):]
                if len(goed) > len(gezocht) and na and kaal(goed[-1]) == kaal(na[0]):
                    na = na[1:]
                return " ".join(oud[:i] + goed + na)
        nieuw = m["goed"]
    delen = nieuw.split()
    if len(delen) >= 4 and WERKWOORD.search(nieuw) and len({kaal(w) for w in delen} & {kaal(w) for w in oud}) >= 2:
        return nieuw
    if len(delen) == 1 and GETAL_WOORD.match(kaal(nieuw)):   # 'no, ten': het enige getal in de zin
        plek = [i for i, w in enumerate(oud) if GETAL_WOORD.match(kaal(w))]
        if len(plek) == 1:
            return " ".join(oud[:plek[0]] + delen + oud[plek[0] + 1:])
    beste, waar = 0, None
    for i in range(len(oud) - len(delen) + 1):
        gelijk = sum(kaal(a) == kaal(b) for a, b in zip(oud[i:], delen))
        if beste < gelijk < len(delen):
            beste, waar = gelijk, i
    return None if waar is None else " ".join(oud[:waar] + delen + oud[waar + len(delen):])


def start(jarvis) -> None:
    g = jarvis.geheugen = Geheugen(jarvis.instellingen.datamap / MAP)
    g.ongedaan = jarvis.ongedaan
    if h := getattr(jarvis, "herinneringen", None):
        g.herinnering = h.zet
    jarvis.leest_mee.append(g.voor_model)
    jarvis.agenten["geheugen"] = Agent(
        label="Memory",
        kan='Remember facts: "Remember that my supplier needs three weeks", "What do you know about my supplier?", "Forget what I said about the supplier".',
        direct=g.direct,
        functies=[
            Functie("write_down_fact", "the user asks you to remember, save or write down a fact for later, without a time to be reminded", g.begrepen),
            Functie("recall_fact", "the user asks what they told you or asked you to write down earlier",
                    lambda v: g.vertel(v.vraag) if stam(v.vraag) and g.zoek(v.vraag) else None, kan_nu=lambda b: bool(g.notities())),
            Functie("forget_fact", "the user wants you to throw away something you wrote down for them",
                    lambda v: g.vergeet(v.vraag), kan_nu=lambda b: bool(g.notities())),
        ],
    )
