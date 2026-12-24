"""Leest de instellingen, de teksten uit config/ en de geheimen uit .env."""

import configparser
import re
from pathlib import Path

JA_NEE = {"aan": True, "ja": True, "uit": False, "nee": False}


class InstellingFout(Exception):
    """Er staat iets verkeerd in de instellingen. De tekst is voor de gebruiker."""


class Instellingen:
    def __init__(self, basismap: Path):
        self.basismap = Path(basismap)
        self.configmap = self.basismap / "config"
        self._ini = configparser.ConfigParser(interpolation=None)
        self._ini.BOOLEAN_STATES = JA_NEE
        pad = self.configmap / "instellingen.ini"
        if not pad.exists():
            raise InstellingFout(f"Het bestand {pad} ontbreekt.")
        try:
            self._ini.read(pad, encoding="utf-8")
        except configparser.Error as fout:
            raise InstellingFout(f"instellingen.ini is niet leesbaar: {fout}") from fout
        self._geheimen = self._lees_env(self.basismap / ".env")

    def tekst(self, groep: str, naam: str) -> str:
        try:
            return self._ini.get(groep, naam).strip()
        except configparser.Error:
            raise InstellingFout(
                f"In instellingen.ini ontbreekt '{naam}' onder [{groep}]."
            ) from None

    def getal(self, groep: str, naam: str, soort=int):
        waarde = self.tekst(groep, naam)
        try:
            getal = soort(waarde)
            if not 0 <= getal < float("inf"):
                raise ValueError
            return getal
        except ValueError:
            raise InstellingFout(
                f"'{naam}' onder [{groep}] moet een getal zijn, maar er staat '{waarde}'."
            ) from None

    def aan(self, groep: str, naam: str) -> bool:
        waarde = self.tekst(groep, naam).lower()
        if waarde not in JA_NEE:
            raise InstellingFout(
                f"'{naam}' onder [{groep}] moet 'aan' of 'uit' zijn, maar er staat '{waarde}'."
            )
        return JA_NEE[waarde]

    def lijst(self, groep: str, naam: str) -> list[str]:
        return [d.strip() for d in self.tekst(groep, naam).split(",") if d.strip()]

    def namen(self, groep: str) -> list[str]:
        return list(self._ini[groep]) if self._ini.has_section(groep) else []

    def geheim(self, naam: str) -> str:
        """Een waarde uit .env, of een lege tekst. Nooit naar de browser sturen."""
        return self._geheimen.get(naam, "")

    def document(self, bestand: str) -> str:
        """Een tekstbestand uit config/, zonder de uitleg tussen <!-- en -->."""
        pad = self.configmap / bestand
        if not pad.exists():
            return ""
        return re.sub(r"<!--.*?-->", "", pad.read_text(encoding="utf-8"), flags=re.S).strip()

    @property
    def datamap(self) -> Path:
        return self.basismap / self.tekst("opslag", "map")

    @staticmethod
    def _lees_env(pad: Path) -> dict[str, str]:
        if not pad.exists():
            return {}
        waarden = {}
        for regel in pad.read_text(encoding="utf-8").splitlines():
            regel = regel.strip()
            if regel and not regel.startswith("#") and "=" in regel:
                naam, waarde = regel.split("=", 1)
                waarden[naam.strip()] = waarde.strip().strip("\"'")
        return waarden
