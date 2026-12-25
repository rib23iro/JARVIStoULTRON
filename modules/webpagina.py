"""De webpagina: geeft de bestanden uit web/ door en het gekozen uiterlijk.
Er staan geen geheimen in; daarom mag dit zonder login (het inlogscherm heeft het nodig)."""

from pathlib import Path

from fastapi import Response
from fastapi.staticfiles import StaticFiles

from kern.instellingen import InstellingFout

KLEUREN = {
    "blauw": "56 169 255", "cyaan": "45 220 245", "groen": "70 224 160",
    "goud": "242 190 90", "rood": "255 110 100",
}
GROOTTES = {"klein": "15px", "normaal": "16px", "groot": "19px"}


def _kies(inst, naam: str, keuzes: dict) -> str:
    waarde = inst.tekst("uiterlijk", naam).lower()
    if waarde not in keuzes:
        raise InstellingFout(
            f"'{naam}' onder [uiterlijk] moet een van deze zijn: {', '.join(keuzes)}. "
            f"Er staat '{waarde}'."
        )
    return keuzes[waarde]


def start(jarvis) -> None:
    inst = jarvis.instellingen
    css = (
        f":root{{--licht:{_kies(inst, 'kleur', KLEUREN)};"
        f"--tekst:{_kies(inst, 'tekstgrootte', GROOTTES)};"
        f"--beweging:{int(inst.aan('uiterlijk', 'animaties'))}}}"
    )
    if not inst.aan("uiterlijk", "animaties"):
        css += "*{animation:none!important;transition:none!important}"

    @jarvis.app.get("/uiterlijk.css")
    def uiterlijk():
        return Response(css, media_type="text/css")

    webmap = Path(__file__).resolve().parent.parent / "web"
    # Als laatste zoeken: adressen van andere modules (/api/...) gaan altijd voor.
    jarvis.app.router.default = StaticFiles(directory=webmap, html=True)
