"""De Mac-app leunt op een paar afspraken met de rest. Bouwen en openen wordt hier niet getest."""

import re
import subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
SWIFT = (PROJECT / "app" / "Ultron.swift").read_text()


def test_app_herkent_de_pagina():
    titel = re.search(r'contains\("(<title>.*?</title>)"\)', SWIFT)[1]
    assert titel in (PROJECT / "web" / "index.html").read_text()


def test_poort_staat_maar_een_keer_in_de_instellingen():
    tekst = (PROJECT / "config" / "instellingen.ini").read_text()
    assert len(re.findall(r"^poort *= *\d+$", tekst, re.M)) == 1


def test_bouwbestand_is_geldig():
    bouw = PROJECT / "app" / "build-app.command"
    assert bouw.stat().st_mode & 0o100
    subprocess.run(["zsh", "-n", bouw], check=True)
    assert "NSMicrophoneUsageDescription" in bouw.read_text()
