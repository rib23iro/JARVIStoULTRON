"""Gedeelde hulpmiddelen. Tests werken in een tijdelijke map, nooit met echte gegevens."""

import shutil
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))


@pytest.fixture
def basismap(tmp_path):
    shutil.copytree(PROJECT / "config", tmp_path / "config")
    return tmp_path


@pytest.fixture
def wijzig(basismap):
    """Past een regel in de tijdelijke instellingen aan."""
    def _wijzig(oud, nieuw):
        pad = basismap / "config" / "instellingen.ini"
        tekst = pad.read_text()
        assert oud in tekst, f"'{oud}' staat niet in instellingen.ini"
        pad.write_text(tekst.replace(oud, nieuw, 1))
    return _wijzig
