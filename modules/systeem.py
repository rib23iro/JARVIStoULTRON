"""Systeem: hoe druk heeft de computer het? Alleen meten, niets aanpassen."""

import psutil

from kern.paneel import LET_OP, paneel, regel


def start(jarvis) -> None:
    datamap = str(jarvis.instellingen.datamap)
    psutil.cpu_percent()  # de eerste meting is altijd 0; daarna telt hij sinds de vorige

    def systeem():
        geheugen = psutil.virtual_memory()
        schijf = psutil.disk_usage(datamap)
        processor = psutil.cpu_percent()
        return paneel("Systeem", [
            regel("Processor", f"{processor:.0f}%", deel=processor),
            regel("Geheugen", f"{geheugen.percent:.0f}%", deel=geheugen.percent),
            regel("Schijf", f"{schijf.percent:.0f}%", stand=LET_OP if schijf.percent >= 90 else "", deel=schijf.percent),
        ], vorm="meters")

    jarvis.panelen["systeem"] = systeem
