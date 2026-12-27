"""Stem: Ultron verstaat je (Whisper) en praat terug (de ingebouwde stem van macOS).

Alles gebeurt op deze Mac, gratis en zonder internet. Geluid wordt nooit bewaard. Wat hij
hoort terwijl hij op "Hey Ultron" wacht, wordt meteen vergeten als het niet voor hem is.
Zo kun je gewoon met anderen praten of bellen terwijl hij aan staat.
"""

import asyncio
import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field

from kern.instellingen import InstellingFout
from kern.paneel import FOUT, GOED, paneel, regel

MODEL = "ggml-base.bin"
RITME = 16000              # geluidsmetingen per seconde die Whisper verwacht
MAX_BYTES = 30 * RITME * 2  # 30 seconden


AFSCHEID = re.compile(
    r"^\W*(?:(?:ok|okay|okey|alright|all right|great|no|nee|thanks|thank you|thank you very much|bedankt|dank je|"
    r"dankjewel|well|so|and|now)\W+)*(?:good ?bye|bye(?: bye)?|good ?night|see you(?: later| tomorrow)?|"
    r"that(?:'s| is| will be|'ll be) (?:all|it|everything)|stop listening|(?:you can )?go to sleep|we(?:'re| are) done|"
    r"doei|dag|tot (?:straks|ziens|later|morgen)|welterusten|dat (?:is|was) (?:alles|het)|stop (?:maar )?met luisteren|"
    r"ga (?:maar )?slapen)(?:\W+(?:for now|for today|then|now|thanks|thank you|please|voor nu|voor vandaag|dan|bedankt))*\W*$",
    re.I)
# "Ultron, stop": hij is dan al stil en wacht op je volgende vraag.
_STOP = (r"(?:(?:please|ok|okay|no|just)\W+)*(?:stop(?: (?:it|that|talking|speaking|now))?|(?:be )?quiet|silence|shut up|hush|"
         r"(?:that's |that is )?enough|never ?mind|cancel|wait|hold on|stil|hou op|genoeg|wacht)(?:\W+(?:please|now|stop|thanks|thank you))*")
STOP = re.compile(rf"^\W*{_STOP}\W*$", re.I)
TOT_ZIENS = "Very well. I will be here."
# Dit maakt Whisper soms van geruis. In een open gesprek is dat geen vraag.
GERUIS = {"you", "thanks for watching", "thank you for watching", "bye-bye for watching", "subtitles by the amara org community"}


def is_geruis(tekst: str) -> bool:
    return not re.search(r"\w", tekst) or re.sub(r"[^\w\s]", "", tekst).strip().lower() in GERUIS


def is_echo(gehoord: str, gezegd: str) -> bool:
    """Hoorde hij zichzelf? Zijn eigen stem lekt soms in de microfoon, en Whisper maakt er dan soms zijn naam bij.
    Zijn de meeste woorden (of twee stukjes op rij) wat hij net zelf zei, dan was jij het niet."""
    woorden = lambda t: re.findall(r"[a-z0-9]+", t.lower())
    wat, zelf = woorden(gehoord), woorden(gezegd)
    if len(wat) < 3 or not zelf:
        return False
    paren = lambda w: set(zip(w, w[1:]))
    return len(paren(wat) & paren(zelf)) >= max(1, 0.4 * (len(wat) - 1)) or \
        sum(w in set(zelf) for w in wat) >= 0.75 * len(wat) and len(wat) >= 5


class Wekwoord:
    """"Hey" plus de naam, of een woord dat er voor de spraakherkenning op lijkt.
    Staat het infoscherm open (kort), dan is de naam aan het begin van je zin al genoeg."""

    def __init__(self, namen: list[str]):
        naam = "(?:" + "|".join(re.escape(n) for n in namen) + r")\b\W*"
        self._begin = re.compile(rf"^\W*(?:hey|hi|hé|hè|he|hee|hej|hai|hoi|okay|ok)\W+{naam}", re.I)
        # Midden in een zin, als je doorpraat zonder pauze: dan telt alleen een duidelijk "hey".
        self._midden = re.compile(rf"^.*\b(?:hey|hé)\W+{naam}", re.I | re.S)
        self._los = re.compile(rf"\b{naam}", re.I)
        self._naam = re.compile(rf"^\W*{naam}", re.I)
        # Terwijl hij praat kan er van alles vóór staan, ook zijn eigen stem. Dan telt de naam midden in een zin
        # alleen als er meteen een opdracht als "stop" of "shorter" achteraan komt, en verder niets.
        self._opdracht = re.compile(rf"^.*\b{naam}(?={_STOP}\W*$|(?:make (?:it|that) )?(?:shorter|korter)\W*$)", re.I | re.S)
        self._ergens = re.compile(rf"^.*\b{naam}", re.I | re.S)
        self._nieuwe_zin = re.compile(rf"^.*[.!?…]\s+{naam}", re.I | re.S)

    def zoek(self, tekst: str, kort: bool = False, tijdens: bool = False) -> tuple[bool, str]:
        """'Hey Ultron, hoe laat is het?' -> (True, 'hoe laat is het?')"""
        gevonden = self._midden.match(tekst) or self._begin.match(tekst) or (kort and self._naam.match(tekst))
        if tijdens:
            gevonden = self._opdracht.match(tekst) or gevonden or self._nieuwe_zin.match(tekst)
        return (True, self.zonder_naam(tekst[gevonden.end():])) if gevonden else (False, "")

    def na_naam(self, tekst: str) -> str:
        """Alles na de laatste keer zijn naam; alleen als al vaststaat dat je het tegen hem hebt."""
        gevonden = self._ergens.match(tekst)
        return self.zonder_naam(tekst[gevonden.end():]) if gevonden else ""

    def is_stop(self, tekst: str) -> bool:
        """Ook "Stop. Ultron, stop. Stop it!" is gewoon stop."""
        delen = [d for d in re.split(r"[.,!?…]+", self._los.sub(" ", tekst)) if re.search(r"\w", d)
                 and not re.fullmatch(r"\W*(?:ok|okay|please|no|hey|now|thanks|thank you)\W*", d, re.I)]
        return bool(STOP.match(tekst)) or bool(delen) and all(STOP.match(d) for d in delen)

    def noemt(self, tekst: str) -> bool:
        return bool(self._los.search(tekst))

    def zonder_naam(self, tekst: str) -> str:
        while gevonden := self._naam.match(tekst):
            tekst = tekst[gevonden.end():]
        return tekst.strip()


VASTGELOPEN = 6  # zo vaak achter elkaar hetzelfde zegt geen mens


def zonder_herhaling(tekst: str) -> str:
    """Whisper blijft soms hangen: "Ultron, stop. Ultron, stop. Ultron, stop. ..." Drie keer of vaker hetzelfde wordt één keer.
    Stond er al een echte zin voor en herhaalt hij daarna eindeloos, dan is dat laatste verzonnen en valt het weg."""
    woorden = tekst.split()
    kaal = [re.sub(r"\W", "", w).lower() or w for w in woorden]
    i = 0
    while i < len(woorden):
        for lengte in range(1, min(12, (len(woorden) - i) // 3) + 1):
            einde = i
            while einde + lengte < len(kaal) and kaal[einde] == kaal[einde + lengte]:
                einde += 1
            keer = (einde - i) // lengte + 1
            if keer < 3 or all(w.isdigit() for w in kaal[i:i + lengte]):  # 'zero six, 11 11 11' is een nummer
                continue
            na = einde + lengte
            if na == len(kaal) - 1 and kaal[na - lengte].startswith(kaal[na]):
                na += 1      # het laatste woord is halverwege afgekapt
            elif na < len(kaal):
                na = i + keer * lengte
            houd = [] if i and keer >= VASTGELOPEN else woorden[i:i + lengte]
            woorden[i:na], kaal[i:na] = houd, kaal[i:i + len(houd)]
            break
        i += 1
    return " ".join(woorden)


def schoon_gehoord(tekst: str) -> str:
    """Whisper schrijft geluiden als [BLANK_AUDIO] of (music). Dat is geen spraak."""
    return zonder_herhaling(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪", " ", tekst))


def schoon_om_te_spreken(tekst: str) -> str:
    tekst = re.sub(r"```.*?(```|$)", " (code on your screen) ", tekst, flags=re.S)
    tekst = re.sub(r"https?://\S+", "link", tekst)
    tekst = re.sub(r"[*_`#>|\[\]]", "", tekst)  # opmaak, en ook opdrachten aan 'say' zoals [[...]]
    return " ".join(tekst.split())


class Luisteraar:
    def __init__(self, pad: Path, taal: str, naam: str):
        self.pad, self.taal = pad, taal
        # Zo herkent Whisper de naam veel beter. Vergeleken met andere zinnen; alleen de naam herhalen
        # maakt dat hij "Ultron" aan het begin van een zin juist weglaat.
        self.hint = f"The assistant is called {naam}. {naam}, open the door. {naam}, stop."
        self._model = None
        self._slot = threading.Lock()  # één opname tegelijk

    def reden(self) -> str | None:
        return None if self.pad.exists() else "The speech model is missing. Start Ultron again with start.command."

    def laad(self) -> None:
        with self._slot:
            self._laad()

    def _laad(self) -> None:
        if self._model is None:
            from pywhispercpp.model import Model

            self._model = Model(
                str(self.pad), n_threads=4, print_realtime=False, print_progress=False,
                redirect_whispercpp_logs_to=None,
            )

    def versta(self, geluid: bytes) -> str:
        import numpy as np

        golf = np.frombuffer(geluid, np.int16).astype(np.float32) / 32768
        golf = np.concatenate([golf, np.zeros(RITME // 2, np.float32)])
        with self._slot:
            self._laad()
            # temperature_inc=0: bij geruis niet eindeloos opnieuw proberen
            delen = self._model.transcribe(
                golf, language=self.taal, initial_prompt=self.hint, no_context=True, temperature_inc=0.0,
            )
        return schoon_gehoord(" ".join(d.text for d in delen))


class Spreker:
    def __init__(self, stem: str, tempo: int):
        self.stem, self.tempo = stem, tempo
        self._hardop_bezig = 0
        self._hardop_klaar = float("-inf")
        self._slot = threading.Lock()

    def reden(self) -> str | None:
        return None if shutil.which("say") else "Speaking only works on a Mac."

    def spreek(self, tekst: str) -> bytes:
        with tempfile.TemporaryDirectory() as map_:
            pad = Path(map_) / "stem.wav"
            try:
                klaar = subprocess.run(
                    ["say", "-v", self.stem, "-r", str(self.tempo), "-o", str(pad),
                     "--file-format=WAVE", "--data-format=LEI16@22050", "-f", "-"],
                    input=tekst.encode(), capture_output=True, timeout=30,
                )
            except (OSError, subprocess.TimeoutExpired) as fout:
                raise RuntimeError("The voice of your Mac is not responding.") from fout
            if klaar.returncode or not pad.exists():
                raise RuntimeError(f"The voice '{self.stem}' is not working. Check [stem] in instellingen.ini.")
            return pad.read_bytes()


    def hardop(self, tekst: str) -> None:
        """Zegt iets door de luidsprekers van de Mac, ook als de pagina dicht is."""
        with self._slot:
            self._hardop_bezig += 1
            try:
                subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], capture_output=True, timeout=10)
                subprocess.run(
                    ["say", "-v", self.stem, "-r", str(self.tempo), "-f", "-"],
                    input=schoon_om_te_spreken(tekst).encode(), capture_output=True, timeout=120, check=True,
                )
            finally:
                self._hardop_bezig -= 1
                self._hardop_klaar = time.monotonic()

    def hoorde_zichzelf(self, seconden: float) -> bool:
        """Klonk zijn eigen stem door de Mac tijdens een opname van zoveel seconden?"""
        return bool(self._hardop_bezig) or time.monotonic() - self._hardop_klaar < seconden


class SpreekVerzoek(BaseModel):
    tekst: str = Field(max_length=2000)


def start(jarvis) -> None:
    inst, app = jarvis.instellingen, jarvis.app
    logging.getLogger("pywhispercpp").setLevel(logging.WARNING)
    taal = inst.tekst("stem", "taal").lower()
    if taal not in ("auto", "en", "nl"):
        raise InstellingFout(f"'taal' under [stem] must be auto, en or nl, but it says '{taal}'.")
    altijd_naam = inst.aan("stem", "altijd_naam")
    minuten = inst.getal("stem", "gesprek_minuten")
    naam = inst.tekst("algemeen", "naam")
    naam_oproep = Wekwoord([naam, *inst.lijst("stem", "klinkt_als")])
    luisteraar = Luisteraar(inst.datamap / "modellen" / MODEL, taal, naam)
    spreker = Spreker(inst.tekst("stem", "stem"), inst.getal("stem", "tempo"))
    jarvis.stem = (luisteraar, spreker)
    tegelijk = asyncio.Semaphore(2)
    net_gezegd = deque(maxlen=6)  # zijn laatste zinnen, alleen in het geheugen

    def info_paneel():
        delen = [("Listening", luisteraar, "Ready, on your own Mac"), ("Speaking", spreker, spreker.stem)]
        return paneel("Voice", [
            regel(naam, deel.reden() or goed, FOUT if deel.reden() else GOED) for naam, deel, goed in delen
        ])

    jarvis.panelen["stem"] = info_paneel

    @app.get("/api/stem")
    def status():
        return {"reden": luisteraar.reden() or spreker.reden(), "gesprek_minuten": minuten,
                "altijd_naam": altijd_naam, "antwoord_zonder_naam": inst.aan("stem", "antwoord_zonder_naam")}

    @app.post("/api/stem/klaarzetten")
    async def klaarzetten():
        if reden := luisteraar.reden():
            raise HTTPException(503, reden)
        await asyncio.to_thread(luisteraar.laad)
        return {"klaar": True}

    @app.post("/api/stem/luister")
    async def luister(request: Request, wekwoord: bool = False, kort: bool = False,
                      tijdens: bool = False, gestopt: bool = False):
        if reden := luisteraar.reden():
            raise HTTPException(503, reden)
        geluid = bytearray()
        async for stuk in request.stream():
            geluid += stuk
            if len(geluid) > MAX_BYTES:
                raise HTTPException(413, "That was too long. Speak for at most 30 seconds at a time.")
        if len(geluid) % 2:
            raise HTTPException(400, "This is not a valid recording.")
        niets, duur = {"tekst": "", "gewekt": False, "afscheid": ""}, len(geluid) / 2 / RITME
        zichzelf, gevraagd = spreker.hoorde_zichzelf(duur), jarvis.aanbod.actief(duur)
        if zichzelf and not gevraagd:  # een herinnering is geen vraag
            return niets
        tekst = await asyncio.to_thread(luisteraar.versta, bytes(geluid)) if geluid else ""
        # Hij begon zelf ("Shall I give you your brief?"): alleen een duidelijk ja of nee telt.
        if gevraagd and (inst.aan("stem", "antwoord_zonder_naam") or naam_oproep.noemt(tekst)):
            # Zijn eigen vraag kan nog vooraan in de opname staan, soms zonder vraagteken.
            laatste = re.sub(r"^.*(?:\?|\byour brief\b)", "", tekst, flags=re.I | re.S)
            keus = jarvis.aanbod.antwoord(naam_oproep.na_naam(laatste) or laatste)
            if keus is not None:
                return {"tekst": keus, "gewekt": bool(keus), "afscheid": ""}
        if zichzelf:
            return niets
        gewekt, opdracht = naam_oproep.zoek(tekst, kort, tijdens)
        if gestopt:  # hij hoorde zijn naam al en is stil; vóór je vraag staat misschien nog zijn eigen stem
            gewekt, opdracht = True, opdracht or naam_oproep.na_naam(tekst)
        elif tijdens and gewekt and is_echo(opdracht, " ".join(net_gezegd)):
            return {"tekst": "", "gewekt": False, "afscheid": ""}
        if not gewekt and not wekwoord:  # hij verwacht al iets van je: de naam hoeft er niet bij
            opdracht = "" if is_geruis(tekst) else naam_oproep.zonder_naam(tekst)
        if naam_oproep.is_stop(opdracht) or (kort and naam_oproep.noemt(tekst) and naam_oproep.is_stop(tekst)):  # ook "Stop, Ultron"
            gewekt, opdracht = True, ""  # hetzelfde als alleen zijn naam: hij wacht op je volgende vraag
        # Niet voor Ultron? Dan is opdracht leeg en gaat de tekst nergens heen.
        return {"tekst": opdracht, "gewekt": gewekt, "afscheid": TOT_ZIENS if AFSCHEID.match(opdracht) else ""}

    @app.post("/api/stem/spreek")
    async def spreek(verzoek: SpreekVerzoek):
        tekst = schoon_om_te_spreken(verzoek.tekst)
        if not re.search(r"\w", tekst):
            return Response(status_code=204)
        net_gezegd.append(tekst)
        async with tegelijk:
            try:
                geluid = await asyncio.to_thread(spreker.spreek, tekst)
            except RuntimeError as fout:
                raise HTTPException(503, str(fout)) from fout
        return Response(geluid, media_type="audio/wav")
