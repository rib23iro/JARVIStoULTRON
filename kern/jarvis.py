"""Zet Ultron in elkaar: laadt de vaste onderdelen en de modules die aan staan."""

import asyncio
import importlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from kern.aanbod import Aanbod
from kern.instellingen import Instellingen
from kern.ongedaan import Ongedaan
from kern.scherm import Scherm

log = logging.getLogger("jarvis")

# Zonder deze onderdelen kan Ultron niet (veilig) werken. Daarom niet uit te zetten.
VASTE_ONDERDELEN = ["opslag", "login", "gesprekken", "webpagina"]


class Jarvis:
    """Het prikbord waarop modules zich aanmelden en elkaar vinden."""

    def __init__(self, basismap: Path):
        self.instellingen = Instellingen(basismap)
        # Geen automatische documentatiepagina's: die hoeven niet zichtbaar te zijn.
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=self._draaien)
        self.app.state.jarvis = self
        self.opslag = None       # ingevuld door modules/opslag.py
        self.login = None        # ingevuld door modules/login.py
        self.ai = {}             # AI-modules melden zich hier aan: naam -> object
        self.agenten = {}        # onderdelen die iets doen: naam -> Agent (zie kern/agenten.py)
        self.scherm = Scherm()   # wat er te zien is en was (zie kern/scherm.py)
        self.ongedaan = Ongedaan()   # hoe je de laatste veranderingen terugdraait (zie kern/ongedaan.py)
        self.aanbod = Aanbod()       # begon Ultron zelf te praten? Dan mag je kort "yes" zeggen (zie kern/aanbod.py)
        self.brief_delen = {}        # onderdelen van de briefing: naam -> (volgorde, functie), zie modules/briefing.py
        self.leest_mee = []      # functies: vraag -> tekst die het gratis model erbij krijgt in een gewoon gesprek
        self.achtergrond = []    # async functies die blijven lopen zolang de server draait
        self.panelen = {}        # panelen voor het infoscherm: naam -> functie (zie kern/paneel.py)
        self.geladen = []        # optionele modules die draaien
        self.modulefouten = {}   # modules die niet konden starten: naam -> reden

    @asynccontextmanager
    async def _draaien(self, app):
        taken = [asyncio.create_task(functie()) for functie in self.achtergrond]
        yield
        for taak in taken:
            taak.cancel()
        await asyncio.gather(*taken, return_exceptions=True)


def bouw(basismap: Path) -> Jarvis:
    jarvis = Jarvis(basismap)
    for naam in VASTE_ONDERDELEN:
        importlib.import_module(f"modules.{naam}").start(jarvis)
    for naam in jarvis.instellingen.namen("modules"):
        if naam in VASTE_ONDERDELEN or not jarvis.instellingen.aan("modules", naam):
            continue
        try:
            importlib.import_module(f"modules.{naam}").start(jarvis)
            jarvis.geladen.append(naam)
        except Exception as fout:  # een kapotte module mag de rest niet meenemen
            log.exception("Module %s kon niet starten", naam)
            jarvis.modulefouten[naam] = str(fout)
    return jarvis
