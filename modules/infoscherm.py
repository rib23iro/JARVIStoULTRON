"""Infoscherm: verzamelt de panelen die andere modules aanmelden.

Alles wat hier getoond wordt is echt gemeten of geteld. Onderdelen die nog niet bestaan,
staan onder "nog_niet_gekoppeld" en verdwijnen daar zodra een module dat paneel aanmeldt.
"""

import asyncio
import inspect
import logging
from datetime import datetime

from kern.paneel import FOUT, GOED, UIT, paneel, regel

log = logging.getLogger("jarvis")


def start(jarvis) -> None:
    opslag, inst = jarvis.opslag, jarvis.instellingen
    toekomst = inst.lijst("infoscherm", "nog_niet_gekoppeld")

    async def ai_status():
        ais = list(jarvis.ai.values())
        redenen = await asyncio.gather(*(ai.status() for ai in ais))
        regels = []
        for ai, reden in zip(ais, redenen):
            # Betaalde AI is een extraatje: die niet gebruiken is geen storing.
            stand = GOED if reden is None else UIT if ai.betaald else FOUT
            regels.append(regel(ai.label, reden or "Ready to use", stand))
        return paneel("AI status", regels or [regel("No AI module is switched on", stand=FOUT)])

    def meldingen():
        regels = [regel(f"Module {n} is not working", f, FOUT) for n, f in jarvis.modulefouten.items()]
        if not regels:
            regels.append(regel("All modules are running", ", ".join(jarvis.geladen), GOED))
        laatste = opslag.laatste_backup()
        regels.append(
            regel("Last backup", f"{laatste:%d-%m-%Y at %H:%M}", GOED) if laatste
            else regel("Last backup", "No backup made yet", UIT)
        )
        return paneel("Alerts", regels)

    jarvis.panelen["ai"] = ai_status
    jarvis.panelen["meldingen"] = meldingen

    async def haal(naam, functie):
        try:
            resultaat = functie()
            if inspect.isawaitable(resultaat):
                resultaat = await resultaat
        except Exception:  # een kapot paneel mag de andere niet meenemen
            log.exception("Paneel %s werkt niet", naam)
            resultaat = paneel(naam.capitalize(), [regel("Data is not available right now", stand=FOUT)])
        return {"naam": naam, **resultaat}

    @jarvis.app.get("/api/info")
    async def info():
        panelen = await asyncio.gather(*(haal(n, f) for n, f in list(jarvis.panelen.items())))
        titels = {p["titel"].lower() for p in panelen}
        return {
            "panelen": panelen,
            "nog_niet_gekoppeld": [t for t in toekomst if t.lower() not in titels],
        }

    @jarvis.app.post("/api/backup")
    def maak_backup():
        opslag.backup("handmatig")
        return {"tijd": f"{datetime.now():%H:%M}"}
