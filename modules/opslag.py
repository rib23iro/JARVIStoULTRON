"""Opslag: bewaart alle gegevens in één databasebestand (data/jarvis.db).

Elke module beheert zijn eigen tabellen met opslag.structuur(module, [stappen]).
Een structuurwijziging is ALTIJD een nieuwe stap achteraan; wijzig nooit een oude stap.
Voor elke wijziging aan een bestaande database wordt eerst een back-up gemaakt.
"""

import os
import sqlite3
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


class Opslag:
    def __init__(self, map_: Path, dagelijkse_backups: int = 14):
        self.map = Path(map_)
        self.backupmap = self.map / "backups"
        self.pad = self.map / "jarvis.db"
        self.dagelijkse_backups = dagelijkse_backups
        for m in (self.map, self.backupmap):
            m.mkdir(parents=True, exist_ok=True)
            os.chmod(m, 0o700)  # alleen jouw Mac-gebruiker mag erbij
        if self.pad.exists() and self.pad.stat().st_size:
            self._dagelijkse_backup()
        with self.verbinding() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS structuur (module TEXT PRIMARY KEY, versie INTEGER NOT NULL)"
            )
        os.chmod(self.pad, 0o600)

    @contextmanager
    def verbinding(self):
        """Alles binnen één 'with' lukt samen, of wordt samen teruggedraaid."""
        db = sqlite3.connect(self.pad, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def structuur(self, module: str, stappen: list[list[str]]) -> None:
        with self.verbinding() as db:
            rij = db.execute("SELECT versie FROM structuur WHERE module = ?", (module,)).fetchone()
            heeft_gegevens = db.execute("SELECT 1 FROM structuur LIMIT 1").fetchone()
        versie = rij["versie"] if rij else 0
        if versie > len(stappen):
            raise RuntimeError(
                f"The data of '{module}' was made by a newer version of Ultron. "
                "Nothing was changed."
            )
        if versie == len(stappen):
            return
        if heeft_gegevens:
            self.backup(f"voor-wijziging-{module}-v{versie + 1}")
        with self.verbinding() as db:
            for stap in stappen[versie:]:
                for opdracht in stap:
                    db.execute(opdracht)
            db.execute(
                "INSERT INTO structuur VALUES (?, ?) "
                "ON CONFLICT(module) DO UPDATE SET versie = excluded.versie",
                (module, len(stappen)),
            )

    def backup(self, reden: str) -> Path:
        stempel = datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
        doel = self.backupmap / f"{stempel}_{reden}.db"
        self._kopieer(doel)
        return doel

    def laatste_backup(self) -> datetime | None:
        tijden = [p.stat().st_mtime for p in self.backupmap.glob("*.db")]
        return datetime.fromtimestamp(max(tijden)) if tijden else None

    def _dagelijkse_backup(self) -> None:
        doel = self.backupmap / f"{datetime.now():%Y-%m-%d}_dagelijks.db"
        if not doel.exists():
            self._kopieer(doel)
            self._kopieer_notities(doel)
        oud = sorted(self.backupmap.glob("*_dagelijks.db"))[: -max(1, self.dagelijkse_backups)]
        for pad in oud:
            pad.unlink()
            pad.with_suffix(".zip").unlink(missing_ok=True)

    def _kopieer_notities(self, doel: Path) -> None:
        # Alleen dagelijks: die back-ups ruimen zichzelf op, dus een verwijderde notitie verdwijnt daar ook uit.
        if (notities := self.map / "memory").is_dir():   # de notities van Ultron (modules/geheugen.py)
            zip_ = doel.with_suffix(".zip")
            half = doel.with_suffix(".zipbezig")
            with zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED) as z:
                for pad in notities.glob("*.txt"):
                    z.write(pad, pad.name)
            os.chmod(half, 0o600)
            half.replace(zip_)

    def _kopieer(self, doel: Path) -> None:
        # Eerst een tijdelijk bestand: een half gelukte kopie lijkt zo nooit een goede back-up.
        tijdelijk = doel.with_suffix(".bezig")
        bron, kopie = sqlite3.connect(self.pad), sqlite3.connect(tijdelijk)
        try:
            bron.backup(kopie)
        finally:
            kopie.close()
            bron.close()
        os.chmod(tijdelijk, 0o600)
        tijdelijk.replace(doel)


def start(jarvis) -> None:
    jarvis.opslag = Opslag(
        jarvis.instellingen.datamap,
        jarvis.instellingen.getal("opslag", "dagelijkse_backups"),
    )
