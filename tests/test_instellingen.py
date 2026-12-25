import pytest

from kern.instellingen import InstellingFout, Instellingen


def test_leest_waarden(basismap):
    i = Instellingen(basismap)
    assert i.tekst("algemeen", "antwoordtaal") == "English"
    assert i.getal("server", "poort") == 8000
    assert i.aan("modules", "ai_claude") is True
    assert "localhost" in i.lijst("server", "toegestane_namen")


def test_gratis_model_is_de_standaard(basismap):
    assert Instellingen(basismap).tekst("ai", "standaard") == "ai_lokaal"


def test_duidelijke_fout_bij_verkeerde_waarde(basismap, wijzig):
    wijzig("ai_claude = aan", "ai_claude = misschien")
    wijzig("poort = 8000", "poort = acht")
    i = Instellingen(basismap)
    with pytest.raises(InstellingFout, match=r"'aan' \(on\) or 'uit'"):
        i.aan("modules", "ai_claude")
    with pytest.raises(InstellingFout, match="number"):
        i.getal("server", "poort")
    with pytest.raises(InstellingFout, match="is missing"):
        i.tekst("server", "bestaat_niet")


@pytest.mark.parametrize("waarde", ["nan", "inf", "-1"])
def test_geldlimiet_kan_niet_ongemerkt_onbeperkt_worden(basismap, wijzig, waarde):
    wijzig("maandlimiet_dollar = 5.00", f"maandlimiet_dollar = {waarde}")
    with pytest.raises(InstellingFout):
        Instellingen(basismap).getal("ai_claude", "maandlimiet_dollar", float)


def test_env_en_documenten(basismap):
    assert Instellingen(basismap).geheim("ANTHROPIC_API_KEY") == ""
    (basismap / ".env").write_text('# uitleg\nANTHROPIC_API_KEY="abc=123"\n')
    i = Instellingen(basismap)
    assert i.geheim("ANTHROPIC_API_KEY") == "abc=123"
    assert i.document("persoonlijkheid.md").startswith("You are Ultron")
    assert i.document("merk.md") == ""
