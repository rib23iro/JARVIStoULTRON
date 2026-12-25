from kern.paneel import paneel, regel


def panelen(client):
    info = client.get("/api/info").json()
    return {p["naam"]: p for p in info["panelen"]}, info["nog_niet_gekoppeld"]


def test_panelen_tonen_echte_gegevens(maak_client):
    client = maak_client()
    p, later = panelen(client)
    assert {"ai", "meldingen", "systeem", "gesprekken", "kosten"} <= set(p)
    assert p["gesprekken"]["regels"][0]["waarde"] == "0"
    with client.jarvis.opslag.verbinding() as db:
        db.execute("INSERT INTO gesprekken (titel, ai, gewijzigd) VALUES ('Thee', 'x', '2026-01-02T03:04:05')")
    regels = panelen(client)[0]["gesprekken"]["regels"]
    assert regels[0]["waarde"] == "1"
    assert regels[-1]["naam"] == "Thee" and regels[-1]["waarde"] == "02-01 03:04"
    assert "Shopify" in later and "Whoop" not in later


def test_kapot_paneel_breekt_de_rest_niet(maak_client):
    client = maak_client()

    def kapot():
        raise RuntimeError("geheime details")

    client.jarvis.panelen["proef"] = kapot
    p, _ = panelen(client)
    assert p["proef"]["regels"][0]["stand"] == "fout"
    assert "geheime details" not in str(p) and "gesprekken" in p


def test_nieuwe_module_vervangt_gedimd_paneel(maak_client):
    client = maak_client()
    client.jarvis.panelen["whoop"] = lambda: paneel("Whoop", [regel("Herstel", "80%", deel=80)])
    p, later = panelen(client)
    assert "whoop" in p and "Whoop" not in later


def test_modulefout_wordt_gemeld(maak_client, wijzig):
    wijzig("model = claude-haiku-5-5", "model = onbekend")
    p, _ = panelen(maak_client())
    assert p["meldingen"]["regels"][0]["stand"] == "fout"
    assert "kosten" not in p


def test_backup_maken(maak_client):
    client = maak_client()
    assert client.post("/api/backup").status_code == 200
    assert len(list(client.jarvis.opslag.backupmap.glob("*handmatig.db"))) == 1


def test_infoscherm_uitzetten(maak_client, wijzig):
    wijzig("infoscherm = aan", "infoscherm = uit")
    client = maak_client()
    assert "infoscherm" not in client.get("/api/status").json()["modules"]
    assert client.get("/api/info").status_code == 404
