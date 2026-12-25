"""Stem: Ultron verstaat je (Whisper) en praat terug (de ingebouwde stem van macOS).

Alles gebeurt op deze Mac, gratis en zonder internet. Geluid wordt nooit bewaard. Wat hij
hoort terwijl hij op "Hey Ultron" wacht, wordt meteen vergeten als het niet voor hem is.
Na "Hey Ultron" is het gesprek open: dan is alles wat hij verstaat een vraag aan hem.
"""

import asyncio
import logging
import re
import shutil
import subprocess
import tempfile
import threading
import time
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
TOT_ZIENS = "Very well. I will be here."
# Dit maakt Whisper soms van geruis. In een open gesprek is dat geen vraag.
GERUIS = {"you", "thanks for watching", "thank you for watching", "bye-bye for watching", "subtitles by the amara org community"}


def is_geruis(tekst: str) -> bool:
    return not re.search(r"\w", tekst) or re.sub(r"[^\w\s]", "", tekst).strip().lower() in GERUIS


def maak_wekwoord(namen: list[str]) -> re.Pattern:
    """De naam en woorden die er voor de spraakherkenning op lijken, met of zonder 'Hey' ervoor."""
    return re.compile(
        r"^\W*(?:(?:hey|hi|hé|hè|he|hee|hej|hai|hoi|okay|ok)\W+)?(?:"
        + "|".join(re.escape(n) for n in namen) + r")\b\W*(.*)$",
        re.I | re.S,
    )


def zoek_wekwoord(tekst: str, wekwoord: re.Pattern) -> tuple[bool, str]:
    """'Hey Ultron, hoe laat is het?' -> (True, 'hoe laat is het?')"""
    gewekt = False
    while gevonden := wekwoord.match(tekst):  # "Ultron, Ultron!" is ook één keer roepen
        gewekt, tekst = True, gevonden.group(1).strip()
    return gewekt, tekst if gewekt else ""


def schoon_gehoord(tekst: str) -> str:
    """Whisper schrijft geluiden als [BLANK_AUDIO] of (music). Dat is geen spraak."""
    return " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪", " ", tekst).split())


def schoon_om_te_spreken(tekst: str) -> str:
    tekst = re.sub(r"```.*?(```|$)", " (code on your screen) ", tekst, flags=re.S)
    tekst = re.sub(r"https?://\S+", "link", tekst)
    tekst = re.sub(r"[*_`#>|\[\]]", "", tekst)  # opmaak, en ook opdrachten aan 'say' zoals [[...]]
    return " ".join(tekst.split())


class Luisteraar:
    def __init__(self, pad: Path, taal: str, naam: str):
        self.pad, self.taal = pad, taal
        self.hint = f"{naam}, {naam}, {naam}."  # zo herkent Whisper de naam veel beter
        self._model = None
        self._slot = threading.Lock()  # één opname tegelijk

    def reden(self) -> str | None:
        return None if self.pad.exists() else "Het spraakmodel ontbreekt. Start Ultron opnieuw met start.command."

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
        return None if shutil.which("say") else "Praten werkt alleen op een Mac."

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
                raise RuntimeError("De stem van je Mac reageert niet.") from fout
            if klaar.returncode or not pad.exists():
                raise RuntimeError(f"De stem '{self.stem}' werkt niet. Controleer [stem] in instellingen.ini.")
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
        raise InstellingFout(f"'taal' onder [stem] moet auto, en of nl zijn, maar er staat '{taal}'.")
    minuten = inst.getal("stem", "gesprek_minuten")
    naam = inst.tekst("algemeen", "naam")
    wekwoord_patroon = maak_wekwoord([naam, *inst.lijst("stem", "klinkt_als")])
    luisteraar = Luisteraar(inst.datamap / "modellen" / MODEL, taal, naam)
    spreker = Spreker(inst.tekst("stem", "stem"), inst.getal("stem", "tempo"))
    jarvis.stem = (luisteraar, spreker)
    tegelijk = asyncio.Semaphore(2)

    def info_paneel():
        delen = [("Luisteren", luisteraar, "Klaar, op je eigen Mac"), ("Praten", spreker, spreker.stem)]
        return paneel("Stem", [
            regel(naam, deel.reden() or goed, FOUT if deel.reden() else GOED) for naam, deel, goed in delen
        ])

    jarvis.panelen["stem"] = info_paneel

    @app.get("/api/stem")
    def status():
        return {"reden": luisteraar.reden() or spreker.reden(), "gesprek_minuten": minuten}

    @app.post("/api/stem/klaarzetten")
    async def klaarzetten():
        if reden := luisteraar.reden():
            raise HTTPException(503, reden)
        await asyncio.to_thread(luisteraar.laad)
        return {"klaar": True}

    @app.post("/api/stem/luister")
    async def luister(request: Request, wekwoord: bool = False):
        if reden := luisteraar.reden():
            raise HTTPException(503, reden)
        geluid = bytearray()
        async for stuk in request.stream():
            geluid += stuk
            if len(geluid) > MAX_BYTES:
                raise HTTPException(413, "Dat was te lang. Praat maximaal 30 seconden achter elkaar.")
        if len(geluid) % 2:
            raise HTTPException(400, "Dit is geen geldige opname.")
        if spreker.hoorde_zichzelf(len(geluid) / 2 / RITME):  # een herinnering is geen vraag
            return {"tekst": "", "gewekt": False, "afscheid": ""}
        tekst = await asyncio.to_thread(luisteraar.versta, bytes(geluid)) if geluid else ""
        gewekt, opdracht = zoek_wekwoord(tekst, wekwoord_patroon)
        if not gewekt and not wekwoord:  # het gesprek is al open: de naam hoeft er niet meer bij
            opdracht = "" if is_geruis(tekst) else tekst
        # Niet voor Ultron? Dan is opdracht leeg en gaat de tekst nergens heen.
        return {"tekst": opdracht, "gewekt": gewekt, "afscheid": TOT_ZIENS if AFSCHEID.match(opdracht) else ""}

    @app.post("/api/stem/spreek")
    async def spreek(verzoek: SpreekVerzoek):
        tekst = schoon_om_te_spreken(verzoek.tekst)
        if not re.search(r"\w", tekst):
            return Response(status_code=204)
        async with tegelijk:
            try:
                geluid = await asyncio.to_thread(spreker.spreek, tekst)
            except RuntimeError as fout:
                raise HTTPException(503, str(fout)) from fout
        return Response(geluid, media_type="audio/wav")
