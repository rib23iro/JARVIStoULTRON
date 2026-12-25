"""Zet Ultron in elkaar: laadt de vaste onderdelen en de modules die aan staan."""

import importlib
import logging
from pathlib import Path

from fastapi import FastAPI

from kern.instellingen import Instellingen

log = logging.getLogger("jarvis")

# Zonder deze onderdelen kan Ultron niet (veilig) werken. Daarom niet uit te zetten.
VASTE_ONDERDELEN = ["opslag", "login", "gesprekken", "webpagina"]


class Jarvis:
    """Het prikbord waarop modules zich aanmelden en elkaar vinden."""

    def __init__(self, basismap: Path):
        self.instellingen = Instellingen(basismap)
        # Geen automatische documentatiepagina's: die hoeven niet zichtbaar te zijn.
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        self.app.state.jarvis = self
        self.opslag = None       # ingevuld door modules/opslag.py
        self.login = None        # ingevuld door modules/login.py
        self.ai = {}             # AI-modules melden zich hier aan: naam -> object
        self.panelen = {}        # panelen voor het infoscherm: naam -> functie (zie kern/paneel.py)
        self.geladen = []        # optionele modules die draaien
        self.modulefouten = {}   # modules die niet konden starten: naam -> reden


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
