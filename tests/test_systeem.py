def test_meters_liggen_tussen_0_en_100(maak_client):
    client = maak_client()
    meters = client.jarvis.panelen["systeem"]()
    assert meters["vorm"] == "meters"
    assert [r["naam"] for r in meters["regels"]] == ["Processor", "Geheugen", "Schijf"]
    assert all(0 <= r["deel"] <= 100 for r in meters["regels"])


def test_uitzetten(maak_client, wijzig):
    wijzig("systeem = aan", "systeem = uit")
    assert "systeem" not in maak_client().jarvis.panelen
