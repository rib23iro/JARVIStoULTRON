"""Een nagebootste Mac voor de tests. Raakt nooit het echte volume of echte apps aan."""

from modules.mac import App

NAMEN = [("Spotify", "Spotify", "com.spotify.client"), ("Notities", "Notes", "com.apple.Notes"), ("Safari", "Safari", "com.apple.Safari"),
         ("Discord", "Discord", "com.hnc.Discord"), ("Google Chrome", "Google Chrome", "com.google.Chrome"), ("Finder", "Finder", "com.apple.finder"),
         ("Photo Booth", "Photo Booth", "com.apple.PhotoBooth"), ("Terminal", "Terminal", "com.apple.Terminal"), ("Agenda", "Calendar", "com.apple.iCal"),
         ("Microsoft Word", "Microsoft Word", "com.microsoft.Word"), ("Microsoft Excel", "Microsoft Excel", "com.microsoft.Excel"), ("Herinneringen", "Reminders", "com.apple.reminders"),
         ("Football Manager 26", "Football Manager 26", "fm26"), ("Football Manager 27", "Football Manager 27", "fm27"), ("Rekenmachine", "Calculator", "com.apple.calculator"),
         ("Ultron", "Ultron", "ultron")]


class NepMac:
    def __init__(self):
        self.stand, self.koppig, self.kapot, self.gezet = (38, False), set(), set(), []
        self.alle = [App(n, f"/Applications/{b}.app", i) for n, b, i in NAMEN]
        self.draait = {}
        for n in ("Finder", "Safari", "Notes", "Terminal", "Ultron"):
            self.open(next(a for a in self.alle if a.pad.endswith(f"/{n}.app")))

    def volume(self):
        return self.stand

    def zet_volume(self, stand, gedempt):
        self.gezet.append((stand, gedempt))
        if "volume" not in self.kapot:
            self.stand = (stand, gedempt)

    def geinstalleerd(self):
        return self.alle

    def lopend(self):
        return list(self.draait.values())

    def open(self, app):
        if app.bundel not in self.kapot and app.bundel not in self.draait:
            self.draait[app.bundel] = App(app.naam, app.pad, app.bundel, 1000 + len(self.draait) + sum(map(ord, app.naam)))

    def vraag_te_sluiten(self, app):
        if app.bundel not in self.koppig:
            self.draait.pop(app.bundel)

    def eigen_processen(self):
        return {a.pid for a in self.draait.values() if a.naam == "Terminal"}

    @property
    def open_namen(self):
        return {a.naam for a in self.draait.values()}
