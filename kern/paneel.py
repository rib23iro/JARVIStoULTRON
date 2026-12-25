"""De afspraak voor panelen op het infoscherm.

Een module meldt een paneel aan met:  jarvis.panelen["naam"] = functie
De functie (gewoon of async) geeft paneel(...) terug. De pagina kan elk paneel tonen
zonder dat er iets aan de webpagina hoeft te veranderen.
"""

GOED, LET_OP, FOUT, UIT = "goed", "let_op", "fout", "uit"


def paneel(titel: str, regels: list[dict], vorm: str = "lijst", agent: bool = False) -> dict:
    """vorm: 'lijst', of 'meters' voor ronde meters.
    agent: alleen panelen van agenten staan op het scherm; van de rest verschijnen alleen problemen."""
    return {"titel": titel, "vorm": vorm, "regels": regels, "agent": agent}


def regel(naam: str, waarde: str = "", stand: str = "", deel: float | None = None,
          gesprek_id: int | None = None, link: str | None = None) -> dict:
    """stand: kleur van het bolletje. deel: 0-100 voor een meter of balk.
    gesprek_id of link (een adres op Ultron zelf): maakt de regel aanklikbaar."""
    return {"naam": naam, "waarde": waarde, "stand": stand, "deel": deel, "gesprek_id": gesprek_id, "link": link}
