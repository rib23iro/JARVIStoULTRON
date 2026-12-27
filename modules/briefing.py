"""De briefing: "Brief me". 's Ochtends biedt Ultron hem zelf aan, de eerste keer dat je je Mac gebruikt.

De code schrijft de briefing, niet het AI-model. Elk onderdeel meldt zich aan in `jarvis.brief_delen`:
naam -> (volgorde, async functie(nu)). Die geeft een Deel terug, of None als er niets te melden is.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from kern.agenten import JA, NEE, Agent, Functie, Kaart, NietBewaren
from kern.instellingen import InstellingFout
from kern.tijd import kloktijd
from modules.herinneringen import jouw

log = logging.getLogger("jarvis")

VENSTER = timedelta(hours=4)     # zo lang na de ingestelde tijd biedt hij hem nog aan
RUST = timedelta(minutes=2)      # niet midden in een gesprek
KIJK_ELKE = 15                   # seconden
OPDRACHT = "Give me my brief"
PRIVE = "(Whoop figures were here. They are shown once and not saved.)"

_B = r"^\W*(?:(?:hey|so|ok|okay|and|yes|please|can you|could you|would you|will you|ultron|just|now|good morning|morning)\W+)*"
_E = r"(?:\W+(?:please|now|again|ultron|today|for today|then|thanks|quickly))*\W*$"
_BRIEF = r"(?:my |the |a |your )?(?:(?:morning|daily|day|quick) )?(?:brief(?:ing)?|update)"
GEEF = re.compile(_B + rf"(?:brief me|(?:give|read|show|tell|start|let me (?:have|hear)|i(?:'d like|'ll have| want))(?: me)? {_BRIEF}|(?:morning |daily )?brief(?:ing)?"
                  r"|catch me up|bring me up to speed|(?:what(?:'s| is| does) )(?:my day(?: look(?:ing)?)?(?: like)?|on(?: for me)?(?= today)|planned(?: for me)?(?= today))"
                  r"|how(?:'s| is| does) my day look(?:ing)?(?: like)?|what do i have(?: on| planned| to do)?(?= today)|run me through my day|go over my day)" + _E, re.I)
GOEDEMORGEN = re.compile(r"^\W*(?:(?:hey|hi|hello|well)\W+)*(?:good )?morning(?:\W+(?:ultron|to you|sir))*\W*$", re.I)
OP_TIJD = re.compile(_B + rf"(?:brief me|(?:give|read|move|change|set|offer|have|start|make|put)(?: me)? {_BRIEF}|{_BRIEF})\b(?: time)?(?P<rest>.*\b(?:at|to|from|around|after)\s+.+)$", re.I)
UIT = re.compile(_B + rf"(?:(?:stop|cancel|turn off|switch off|disable|no more|skip|drop)(?: giving me| offering(?: me)?| with)? {_BRIEF}s?|turn {_BRIEF} off|(?:don't|do not) (?:offer|give)(?: me)? {_BRIEF}|i (?:don't|do not|no longer) (?:want|need) {_BRIEF})(?: any ?more| off)?" + _E, re.I)
AAN = re.compile(_B + rf"(?:(?:turn|switch) (?:on {_BRIEF}|{_BRIEF} (?:back )?on)|(?:start|offer|bring back)(?: me)? {_BRIEF} again)" + _E, re.I)
HOE_LAAT = re.compile(rf"^\W*(?:(?:ultron|and)\W+)*(?:when|what time)\b.*\b{_BRIEF}\b", re.I)
OVERZICHT = re.compile(r"\b(?:brief(?:ing|ed)?|my day|on today|for today|catch me up|up to speed|today look|planned today|day ahead|today's plan|update me|start my day)\b", re.I)
AANTAL = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


@dataclass
class Deel:
    zin: str = ""                                            # om te zeggen
    regels: list[tuple[str, str]] = field(default_factory=list)  # voor de kaart; nooit hetzelfde als de zin
    prive: bool = False                                      # komt niet in het gesprek (Whoop)


def aantal(n: int) -> str:
    return AANTAL[n] if n < len(AANTAL) else str(n)


class Briefing:
    def __init__(self, delen: dict, vast, klok=None):
        self.delen, self.vast = delen, vast
        self._vraag = ""

    @property
    def klok(self):
        return self.vast.klok

    async def geef(self) -> str:
        nu = self.klok()
        self.vast.zet_waarden(brief_datum=nu.date().isoformat())
        uitkomst = []
        for naam, (_, functie) in sorted(self.delen.items(), key=lambda x: x[1][0]):
            try:
                if deel := await asyncio.wait_for(functie(nu), 15):
                    uitkomst.append(deel)
            except Exception:   # één kapot onderdeel mag de briefing niet tegenhouden
                log.exception("Het onderdeel %s van de briefing werkt niet", naam)
                uitkomst.append(Deel(regels=[(naam.capitalize(), "Could not be read just now")]))
        zin = " ".join(d.zin for d in uitkomst if d.zin) or "There is nothing to report today."
        prive = any(d.prive for d in uitkomst)
        bewaar = " ".join([PRIVE, *(d.zin for d in uitkomst if d.zin and not d.prive)]) if prive else None
        regels = [r for d in uitkomst for r in d.regels]
        if not regels:
            return NietBewaren(zin, bewaar) if prive else zin
        tijd = self.vast.waarde("brief_tijd")
        feiten = [("Quiet hours", self.vast.stilte.zin()), ("Your brief", "Only when you ask" if tijd == "uit" else f"Offered from {tijd}")]
        return Kaart(zin, "Your day", f"{nu:%A} {nu.day} {nu:%B}", regels[:14], feiten, bewaar=bewaar)

    # ---------- Zelf aanbieden ----------
    def mag_nu(self) -> bool:
        """Is dit het moment? Eén keer per dag, na de ingestelde tijd, en nooit in stille uren."""
        nu, tijd = self.klok(), self.vast.waarde("brief_tijd")
        if tijd == "uit" or self.vast.waarde("brief_datum", "") == nu.date().isoformat() or self.vast.stilte.nu(nu):
            return False
        begin = datetime.combine(nu.date(), time.fromisoformat(tijd))
        return begin <= nu < begin + VENSTER

    def aanbod(self) -> str:
        """De vraag waarmee hij begint. Daarna vandaag niet meer, ook niet als je geen antwoord geeft."""
        nu = self.klok()
        self.vast.zet_waarden(brief_datum=nu.date().isoformat())
        groet = "Good morning." if nu.hour < 12 else "Good afternoon." if nu.hour < 18 else "Good evening."
        return f"{groet} Shall I give you your brief?"

    # ---------- Instellen ----------
    def _zeg_tijd(self) -> str:
        tijd = self.vast.waarde("brief_tijd")
        return "I will not offer your brief by myself." if tijd == "uit" else f"I will offer your brief from {tijd}, once you are at your Mac."

    def zet_tijd(self, tekst: str) -> str | None:
        m = re.search(r"\b(?:at|to|from|around|after)\s+(.+)$", tekst, re.I)
        klok = m and kloktijd(m[1])
        if not klok:
            return None
        uur, minuut, ap, zeker = klok
        uur = uur % 12 + 12 * (ap == "p") if ap else uur if zeker or 5 <= uur <= 12 else uur + 12   # 'at nine' is de ochtend
        tijd = time(*divmod((uur * 60 + minuut) % 1440, 60))
        self.vast.verander(self._zeg_tijd, brief_tijd=f"{tijd:%H:%M}")
        nu = self.klok()
        if self.vast.stilte.uren(datetime.combine(nu.date(), tijd)):
            tot = self.vast.stilte.grenzen[1]
            return f"Very well. {self._zeg_tijd()} That is inside your quiet hours, so it will be {tot:%H:%M} at the earliest."
        return f"Very well. {self._zeg_tijd()}"

    async def direct(self, berichten: list[dict]) -> str | None:
        vraag = berichten[-1]["content"].replace("\u2019", "'").strip()
        vorige = berichten[-2]["content"] if len(berichten) > 1 else ""
        if self._vraag and self._vraag == vorige:
            self._vraag = ""
            if JA.match(vraag):
                return await self.geef()
            if NEE.match(vraag):
                return "Very well. Say \"brief me\" whenever you like."
        if GEEF.match(vraag):
            return await self.geef()
        if UIT.match(vraag):
            if self.vast.waarde("brief_tijd") == "uit":
                return "I already do not offer it. Say \"brief me\" whenever you like."
            self.vast.verander(self._zeg_tijd, brief_tijd="uit")
            return "Very well. I will not offer your brief any more. You can still say \"brief me\"."
        if AAN.match(vraag):
            self.vast.verander(self._zeg_tijd, brief_tijd=self.vast._standaard["brief_begin"])
            return f"Very good. {self._zeg_tijd()}"
        if HOE_LAAT.match(vraag):
            return self._zeg_tijd()
        if (m := OP_TIJD.match(vraag)) and (gezet := self.zet_tijd(m["rest"])):
            return gezet
        if GOEDEMORGEN.match(vraag) and self.mag_nu():
            self._vraag = self.aanbod()
            return self._vraag
        return None

    async def begrepen(self, v) -> str | None:
        return await self.geef() if OVERZICHT.search(v.vraag) else None


def herinneringen_deel(h, vast):
    """Wat er vandaag nog komt, en wat er nog openstaat."""
    async def deel(nu: datetime) -> Deel:
        vandaag = [(m, r["tekst"]) for r in h.komend() if (m := datetime.fromisoformat(r["moment"])).date() == nu.date()]
        vandaag += [(m, r["tekst"]) for r in vast.rijen() if (m := vast.volgende(r, nu)).date() == nu.date()]
        vandaag.sort()
        open_ = [(m, r["tekst"]) for r in h.ongezien() if nu - (m := datetime.fromisoformat(r["moment"])) < timedelta(days=7)]
        zinnen, regels = [], []
        if not vandaag:
            zinnen.append("You have no reminders for the rest of today." if nu.hour >= 12 else "You have no reminders today.")
        elif len(vandaag) == 1:
            zinnen.append(f"You have one reminder today, at {vandaag[0][0]:%H:%M}: {jouw(vandaag[0][1])}.")
        else:
            zinnen.append(f"You have {aantal(len(vandaag))} reminders today, the first at {vandaag[0][0]:%H:%M}.")
            regels += [(f"{m:%H:%M}", jouw(t)) for m, t in vandaag[:8]]
        if len(open_) == 1:
            m, t = open_[0]
            dag = "from earlier today" if m.date() == nu.date() else "from yesterday" if (nu.date() - m.date()).days == 1 else f"from {m:%A}"
            zinnen.append(f"Still open {dag}: {jouw(t)}.")
        elif open_:
            zinnen.append(f"{aantal(len(open_)).capitalize()} earlier ones are still open.")
            regels += [(f"Still open, {m:%A %H:%M}", jouw(t)) for m, t in open_[-5:]]
        return Deel(" ".join(zinnen), regels)
    return deel


def start(jarvis) -> None:
    inst = jarvis.instellingen
    if not (vast := getattr(jarvis, "vaste_tijden", None)):
        raise RuntimeError("The brief needs the set times. Switch on 'vaste_tijden' too, on a line above 'briefing'.")
    try:
        tijd = f"{time.fromisoformat(inst.tekst('briefing', 'tijd').zfill(5)):%H:%M}"
    except ValueError:
        raise InstellingFout("'tijd' under [briefing] must be a time such as 08:00.") from None
    zelf = inst.aan("briefing", "zelf_beginnen")
    vast._standaard.update(brief_begin=tijd, brief_tijd=tijd if zelf else "uit")
    b = jarvis.briefing = Briefing(jarvis.brief_delen, vast)
    jarvis.brief_delen["reminders"] = (50, herinneringen_deel(jarvis.herinneringen, vast))

    jarvis.agenten["briefing"] = Agent(
        label="Brief",
        kan='Your brief: "Brief me", "Give me my brief at nine", "Stop the morning brief".',
        direct=b.direct,
        functies=[Functie("brief_me", "the user wants a short overview of their own day, or to be brought up to date", b.begrepen,
                          lambda m: bool(OVERZICHT.search(m[-1]["content"])))],
    )

    def pas_gepraat() -> bool:
        with jarvis.opslag.verbinding() as db:
            laatste = db.execute("SELECT MAX(tijd) FROM berichten").fetchone()[0]
        return bool(laatste) and abs(b.klok() - datetime.fromisoformat(laatste).replace(tzinfo=None)) < RUST

    async def bied_aan() -> bool:
        """Zegt de vraag door de Mac. Je "yes" komt binnen bij /api/stem/luister, zie kern/aanbod.py."""
        stem = getattr(jarvis, "stem", None)
        if not b.mag_nu() or not stem or stem[1].reden() or pas_gepraat() or not await asyncio.to_thread(vast.aanwezig):
            return False
        zin = b.aanbod()
        if not inst.aan("stem", "antwoord_zonder_naam"):
            zin += " If so, say: Ultron, brief me."
        jarvis.aanbod.begin(OPDRACHT)
        try:
            await asyncio.to_thread(stem[1].hardop, zin)
        except Exception:
            jarvis.aanbod.sluit()   # niets gevraagd, dus ook niet op een "yes" wachten
            raise
        jarvis.aanbod.gevraagd()
        return True

    b.bied_aan = bied_aan

    async def bewaak():
        while True:
            try:
                await bied_aan()
            except Exception:
                log.exception("De briefing kon niet worden aangeboden")
            await asyncio.sleep(KIJK_ELKE)

    jarvis.achtergrond.append(bewaak)
