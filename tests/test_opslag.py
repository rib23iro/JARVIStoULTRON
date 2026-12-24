import sqlite3

import pytest

from modules.opslag import Opslag

V1 = ["CREATE TABLE dingen (naam TEXT)"]
V2 = ["ALTER TABLE dingen ADD COLUMN kleur TEXT"]


def test_gegevens_blijven_bewaard(tmp_path):
    o = Opslag(tmp_path)
    o.structuur("proef", [V1])
    with o.verbinding() as db:
        db.execute("INSERT INTO dingen VALUES ('hoed')")
    with Opslag(tmp_path).verbinding() as db:
        assert db.execute("SELECT naam FROM dingen").fetchone()["naam"] == "hoed"


def test_backup_voor_structuurwijziging(tmp_path):
    o = Opslag(tmp_path)
    o.structuur("proef", [V1])
    assert not list(o.backupmap.glob("*voor-wijziging*"))
    with o.verbinding() as db:
        db.execute("INSERT INTO dingen VALUES ('hoed')")
    o.structuur("proef", [V1, V2])
    (backup,) = o.backupmap.glob("*voor-wijziging-proef*")
    db = sqlite3.connect(backup)
    assert db.execute("SELECT * FROM dingen").fetchall() == [("hoed",)]  # oude vorm, met inhoud
    db.close()
    o.structuur("proef", [V1, V2])  # nog eens: niets te doen, dus geen extra back-up
    assert len(list(o.backupmap.glob("*voor-wijziging*"))) == 1


def test_mislukte_wijziging_wordt_teruggedraaid(tmp_path):
    o = Opslag(tmp_path)
    o.structuur("proef", [V1])
    with pytest.raises(sqlite3.Error):
        o.structuur("proef", [V1, V2 + ["ONZIN"]])
    with o.verbinding() as db:
        assert len(db.execute("PRAGMA table_info(dingen)").fetchall()) == 1
        assert db.execute("SELECT versie FROM structuur").fetchone()["versie"] == 1


def test_nieuwere_gegevens_worden_niet_aangeraakt(tmp_path):
    o = Opslag(tmp_path)
    o.structuur("proef", [V1, V2])
    with pytest.raises(RuntimeError, match="nieuwere versie"):
        o.structuur("proef", [V1])


def test_dagelijkse_backups_worden_opgeruimd(tmp_path):
    Opslag(tmp_path).structuur("proef", [V1])
    for dag in range(1, 6):
        (tmp_path / "backups" / f"2020-01-0{dag}_dagelijks.db").touch()
    andere = tmp_path / "backups" / "2020-01-01_voor-wijziging-x.db"
    andere.touch()
    Opslag(tmp_path, dagelijkse_backups=3)
    assert len(list((tmp_path / "backups").glob("*_dagelijks.db"))) == 3
    assert andere.exists()


def test_alleen_eigenaar_mag_lezen(tmp_path):
    o = Opslag(tmp_path / "data")
    assert oct(o.pad.stat().st_mode)[-3:] == "600"
    assert oct(o.map.stat().st_mode)[-3:] == "700"
