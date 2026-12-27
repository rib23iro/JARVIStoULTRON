"""Gesprekken: bewaart berichten en vraagt de gekozen AI om antwoord.

Een antwoord wordt op de achtergrond gemaakt en bewaard. Valt je telefoon halverwege
in slaap, dan staat het antwoord er gewoon als je terugkomt.
"""

import asyncio
import json
import logging
import re
from datetime import datetime
from typing import Literal

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from kern.agenten import TUSSENDOOR, rechtzetting, voer_uit, wat_kan_hij
from kern.ai import AIFout
from kern.paneel import paneel, regel

log = logging.getLogger("jarvis")

ONTHOUD = 20  # berichten: ongeveer 10 keer over en weer, ook uit het vorige gesprek

HOORT_BIJ_BEELD = re.compile(
    r"^\W*(?:(?:oh|ah|ok|okay)\W+)*(?:wow|cool|nice|great|beautiful|amazing|interesting|thanks?|thank you|lovely|awesome)\b.{0,30}$"
    r"|\b(?:it|its|they|them|their|this|that|these|those)\b", re.I)

STRUCTUUR = [
    [
        "CREATE TABLE gesprekken (id INTEGER PRIMARY KEY AUTOINCREMENT, titel TEXT NOT NULL, "
        "ai TEXT NOT NULL, gewijzigd TEXT NOT NULL)",
        "CREATE TABLE berichten (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "gesprek_id INTEGER NOT NULL REFERENCES gesprekken(id) ON DELETE CASCADE, "
        "rol TEXT NOT NULL, tekst TEXT NOT NULL, ai TEXT NOT NULL, tijd TEXT NOT NULL)",
        "CREATE INDEX berichten_per_gesprek ON berichten (gesprek_id, id)",
    ]
]


def nu() -> str:
    return datetime.now().isoformat(timespec="seconds")


def systeemtekst(inst, gesproken: bool = False, agenten: dict | None = None) -> str:
    """Persoonlijkheid + merkinfo + taal + tijd, telkens vers uit config/."""
    delen = [inst.document("persoonlijkheid.md")]
    if merk := inst.document("merk.md"):
        delen.append(f"Background on the user's clothing brand:\n{merk}")
    delen.append(wat_kan_hij(agenten or {}))
    delen.append(
        f"Always answer in {inst.tekst('algemeen', 'antwoordtaal')}, even when the user writes in "
        "another language, unless the user explicitly asks for a different language."
    )
    if gesproken:
        delen.append(
            "This is a spoken conversation and your answer is read aloud: use one or two short "
            "sentences, without lists, symbols or code."
        )
    delen.append(
        f"You have a clock. It is now {datetime.now():%H:%M on %A %d %B %Y}. "
        "Use it for questions about time or date, and do not mention it otherwise."
    )
    return "\n\n".join(d for d in delen if d)


def kies_geschiedenis(berichten: list[dict], max_tekens: int) -> list[dict]:
    """De nieuwste berichten die passen. Begint altijd met een bericht van de gebruiker."""
    if len(berichten[-1]["content"]) > max_tekens:
        raise AIFout(f"Your message is too long for this model (at most {max_tekens} characters).")
    gekozen, totaal = [], 0
    for bericht in reversed(berichten):
        totaal += len(bericht["content"])
        if totaal > max_tekens:
            break
        gekozen.insert(0, dict(bericht))
    while gekozen[0]["role"] != "user":
        gekozen.pop(0)
    samen = []
    for bericht in gekozen:  # onbeantwoorde vragen achter elkaar worden één bericht
        if samen and samen[-1]["role"] == bericht["role"]:
            samen[-1]["content"] += "\n\n" + bericht["content"]
        else:
            samen.append(bericht)
    return samen


class NieuwBericht(BaseModel):
    ai: str
    tekst: str = Field(default="", max_length=40000)
    gesprek_id: int | None = None
    gesproken: bool = False  # de vraag is ingesproken en het antwoord wordt voorgelezen
    scherm: Literal["", "start", "info", "beeld", "kaart"] = ""  # wat er nu op het scherm staat
    stap: int = 0  # en bij welke stap van de uitleg
    opnieuw: bool = False  # beantwoord de laatste, onbeantwoorde vraag alsnog


class Lopend:
    def __init__(self):
        self.tekst = ""
        self.bewaar = None  # gezet als het antwoord zelf niet bewaard mag worden
        self.wachtrij = asyncio.Queue()
        self.taak = None


def start(jarvis) -> None:
    app, opslag, inst = jarvis.app, jarvis.opslag, jarvis.instellingen
    opslag.structuur("gesprekken", STRUCTUUR)
    lopend: dict[int, Lopend] = {}
    with opslag.verbinding() as db:   # alles hierna is gezegd sinds Ultron draait
        sinds = db.execute("SELECT COALESCE(MAX(id), 0) FROM berichten").fetchone()[0]

    def eerder(db, gesprek_id, aantal):
        """Elke "Hey Ultron" begint een nieuw gesprek. Zo weet hij toch nog waar jullie het net over hadden.
        Komt uit de opslag: wis je een gesprek, dan is hij het ook hier kwijt."""
        rijen = db.execute(
            "SELECT rol AS role, tekst AS content FROM berichten WHERE id > ? AND gesprek_id != ? ORDER BY id DESC LIMIT ?",
            (sinds, gesprek_id, max(0, aantal))).fetchall()
        return [dict(r) for r in reversed(rijen)]

    def zoek(db, gesprek_id):
        rij = db.execute("SELECT * FROM gesprekken WHERE id = ?", (gesprek_id,)).fetchone()
        if rij is None:
            raise HTTPException(404, "This conversation does not exist (any more).")
        return rij

    def voeg_toe(db, gesprek_id, rol, tekst, ai, bron=None):
        db.execute(
            "INSERT INTO berichten (gesprek_id, rol, tekst, ai, tijd) VALUES (?, ?, ?, ?, ?)",
            (gesprek_id, rol, tekst, bron or ai, nu()),
        )
        db.execute("UPDATE gesprekken SET gewijzigd = ?, ai = ? WHERE id = ?", (nu(), ai, gesprek_id))

    async def beantwoord(gesprek_id, ai_naam, bezig, gesproken):
        ai, bron = jarvis.ai[ai_naam], ai_naam
        try:
            with opslag.verbinding() as db:
                rijen = db.execute(
                    "SELECT rol AS role, tekst AS content FROM berichten WHERE gesprek_id = ? ORDER BY id",
                    (gesprek_id,),
                ).fetchall()
                rijen = [dict(r) for r in rijen]
                if gesproken:
                    rijen = eerder(db, gesprek_id, ONTHOUD - len(rijen)) + rijen
            TUSSENDOOR.set(lambda tekst: bezig.wachtrij.put_nowait({"tussendoor": tekst}))
            if gedaan := await voer_uit(jarvis.agenten, rijen, ai, jarvis.scherm):
                bron, bezig.tekst = gedaan
                bezig.bewaar = getattr(bezig.tekst, "bewaar", None)
                if beeld := getattr(bezig.tekst, "beeld", None):
                    jarvis.scherm.onthoud(bezig.tekst)
                    bezig.wachtrij.put_nowait({"beeld": beeld})  # vóór de tekst: eerst het scherm, dan praten
                if scherm := getattr(bezig.tekst, "scherm", None):
                    bezig.wachtrij.put_nowait({"scherm": scherm})
                bezig.wachtrij.put_nowait({"bron": bron, "stuk": bezig.tekst,
                                              **({"houd_beeld": True} if hasattr(bezig.tekst, "houd_beeld") else {})})
                return
            berichten = kies_geschiedenis(rijen, ai.geschiedenis_tekens)
            # Praat je over wat er te zien is ("wow, how old is it?"), dan blijft het staan.
            houd = {"houd_beeld": True} if jarvis.scherm.open and HOORT_BIJ_BEELD.search(rijen[-1]["content"]) else {}
            systeem = systeemtekst(inst, gesproken, jarvis.agenten)
            if ai_naam == "ai_lokaal":   # eigen notities gaan nooit naar een model op internet
                systeem = "\n\n".join([systeem, *filter(None, (lees(rijen[-1]["content"]) for lees in jarvis.leest_mee))])
            async for stuk in ai.antwoord(systeem, berichten):
                bezig.tekst += stuk
                bezig.wachtrij.put_nowait({"stuk": stuk, **houd})
            if eerlijk := rechtzetting(bezig.tekst):
                bezig.tekst += eerlijk
                bezig.wachtrij.put_nowait({"stuk": eerlijk})
            if not bezig.tekst.strip():
                raise AIFout("An empty answer came back.")
        except AIFout as fout:
            bezig.wachtrij.put_nowait({"fout": str(fout)})
        except Exception:
            log.exception("Onverwachte fout bij het antwoorden")
            bezig.wachtrij.put_nowait({"fout": "Something unexpected went wrong. Look at the Terminal window, or at Ultron > Show Log in the app."})
        finally:
            if bezig.tekst.strip():  # ook een half of gestopt antwoord bewaren
                with opslag.verbinding() as db:
                    voeg_toe(db, gesprek_id, "assistant", bezig.bewaar or bezig.tekst, ai_naam, bron)

    async def stop(gesprek_id):
        if bezig := lopend.get(gesprek_id):
            bezig.taak.cancel()
            await asyncio.wait([bezig.taak])

    def info_paneel():
        with opslag.verbinding() as db:
            aantal = db.execute("SELECT COUNT(*) FROM gesprekken").fetchone()[0]
            vandaag = db.execute(
                "SELECT COUNT(*) FROM berichten WHERE rol = 'user' AND tijd LIKE ?", (f"{nu()[:10]}%",)
            ).fetchone()[0]
            recent = db.execute(
                "SELECT id, titel, gewijzigd FROM gesprekken ORDER BY gewijzigd DESC, id DESC LIMIT 3"
            ).fetchall()
        return paneel("Conversations", [
            regel("Total saved", str(aantal)),
            regel("Your questions today", str(vandaag)),
            *(regel(g["titel"], f"{datetime.fromisoformat(g['gewijzigd']):%d-%m %H:%M}", gesprek_id=g["id"])
              for g in recent),
        ])

    jarvis.panelen["gesprekken"] = info_paneel

    @app.get("/api/status")
    async def status():
        redenen = await asyncio.gather(*(ai.status() for ai in jarvis.ai.values()))
        return {
            "naam": inst.tekst("algemeen", "naam"),
            "standaard": inst.tekst("ai", "standaard"),
            "ai": [
                {"naam": naam, "label": ai.label, "betaald": ai.betaald, "reden": reden}
                for (naam, ai), reden in zip(jarvis.ai.items(), redenen)
            ],
            "modules": jarvis.geladen,
            "modulefouten": jarvis.modulefouten,
        }

    @app.get("/api/gesprekken")
    def lijst():
        with opslag.verbinding() as db:
            rijen = db.execute("SELECT * FROM gesprekken ORDER BY gewijzigd DESC, id DESC").fetchall()
        return [dict(r) for r in rijen]

    @app.get("/api/gesprekken/{gesprek_id}")
    async def lees(gesprek_id: int):
        with opslag.verbinding() as db:
            gesprek = dict(zoek(db, gesprek_id))
            rijen = db.execute(
                "SELECT rol, tekst, ai, tijd FROM berichten WHERE gesprek_id = ? ORDER BY id", (gesprek_id,)
            ).fetchall()
        bezig = lopend.get(gesprek_id)
        return {
            **gesprek,
            "berichten": [dict(r) for r in rijen],
            "bezig": bezig is not None,
            "concept": bezig.tekst if bezig else "",
        }

    @app.delete("/api/gesprekken/{gesprek_id}")
    async def verwijder(gesprek_id: int):
        await stop(gesprek_id)
        with opslag.verbinding() as db:
            zoek(db, gesprek_id)
            db.execute("DELETE FROM gesprekken WHERE id = ?", (gesprek_id,))
        return {"verwijderd": True}

    @app.post("/api/gesprekken/{gesprek_id}/stop")
    async def stoppen(gesprek_id: int):
        await stop(gesprek_id)
        return {"gestopt": True}

    @app.post("/api/berichten")
    async def verstuur(nieuw: NieuwBericht):
        if nieuw.ai not in jarvis.ai:
            raise HTTPException(400, "This AI module is switched off or could not start.")
        if nieuw.gesprek_id in lopend:
            raise HTTPException(409, "Ultron is still working on the previous answer.")
        tekst = nieuw.tekst.strip()
        with opslag.verbinding() as db:
            if nieuw.opnieuw:
                gesprek = dict(zoek(db, nieuw.gesprek_id))
                laatste = db.execute(
                    "SELECT rol FROM berichten WHERE gesprek_id = ? ORDER BY id DESC", (gesprek["id"],)
                ).fetchone()
                if laatste is None or laatste["rol"] != "user":
                    raise HTTPException(409, "This question has already been answered.")
            else:
                if not tekst:
                    raise HTTPException(400, "Type a message first.")
                if nieuw.gesprek_id is None:
                    kop = " ".join(tekst.split())
                    titel = kop if len(kop) <= 48 else kop[:47].rstrip() + "…"
                    rij = db.execute(
                        "INSERT INTO gesprekken (titel, ai, gewijzigd) VALUES (?, ?, ?)",
                        (titel, nieuw.ai, nu()),
                    )
                    gesprek = {"id": rij.lastrowid, "titel": titel}
                else:
                    gesprek = dict(zoek(db, nieuw.gesprek_id))
                voeg_toe(db, gesprek["id"], "user", tekst, nieuw.ai)

        gesprek_id = gesprek["id"]
        jarvis.scherm.staat, jarvis.scherm.stap = nieuw.scherm, nieuw.stap
        bezig = lopend[gesprek_id] = Lopend()
        bezig.taak = asyncio.create_task(beantwoord(gesprek_id, nieuw.ai, bezig, nieuw.gesproken))

        def klaar(_):
            lopend.pop(gesprek_id, None)
            bezig.wachtrij.put_nowait({"klaar": True})

        bezig.taak.add_done_callback(klaar)

        async def stroom():
            yield json.dumps({"gesprek": {"id": gesprek_id, "titel": gesprek["titel"]}}) + "\n"
            while True:
                deel = await bezig.wachtrij.get()
                yield json.dumps(deel) + "\n"
                if "klaar" in deel:
                    return

        return StreamingResponse(stroom(), media_type="application/x-ndjson")
