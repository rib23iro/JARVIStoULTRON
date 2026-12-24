"""De webpagina: geeft alleen de bestanden uit web/ door. Er staan geen geheimen in."""

from pathlib import Path

from fastapi.staticfiles import StaticFiles


def start(jarvis) -> None:
    webmap = Path(__file__).resolve().parent.parent / "web"
    # Als laatste zoeken: adressen van andere modules (/api/...) gaan altijd voor.
    jarvis.app.router.default = StaticFiles(directory=webmap, html=True)
