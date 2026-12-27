"""Wat er op het scherm staat, en wat Ultron eerder liet zien. Alleen in het geheugen: na afsluiten is het weg.

De pagina stuurt bij elke vraag mee welk scherm open is (staat) en bij welke stap ze is.
Zo kan Ultron terug, iets opnieuw tonen, en begrijpen waar "it" of "they" over gaat.
"""

import re
from dataclasses import dataclass
from typing import Callable

BEWAAR = 8  # zoveel beelden kun je terughalen


@dataclass
class Beeld:
    titel: str
    onderwerp: str                 # waar "it" over gaat: 'rocket', 'Volcano'
    antwoord: str
    beeld: dict
    herstel: Callable[[], None] | None = None  # maakt een simulatie weer aanpasbaar


class Scherm:
    def __init__(self):
        self.beelden: list[Beeld] = []
        self.plek = -1             # welk beeld het laatst op het scherm stond
        self.staat = ""            # "start", "info", "beeld", "kaart" (cijfers of een lijst), of "" als de pagina het niet zei
        self.stap = 0
        self.zoek_terug = lambda vraag: None  # ingevuld door modules/scherm.py

    @property
    def open(self) -> bool:
        return self.staat == "beeld" and bool(self.beelden)

    @property
    def huidig(self) -> Beeld | None:
        return self.beelden[self.plek] if self.beelden else None

    def onthoud(self, antwoord) -> None:
        """Na elk antwoord met beeld (MetBeeld). Een Kaart wordt met opzet niet onthouden."""
        if antwoord.beeld["scene"] == "kaart":
            self.staat = "kaart"
            return
        if antwoord.plek is not None:   # iets van eerder, opnieuw getoond
            self.plek = antwoord.plek
        else:
            nieuw = Beeld(antwoord.beeld["titel"], antwoord.onderwerp or antwoord.beeld["titel"], str(antwoord),
                          antwoord.beeld, antwoord.herstel)
            # Een vervolgvraag over hetzelfde artikel, of 'make it blue', is hetzelfde scherm en geen nieuw.
            zelfde = self.beelden and nieuw.beeld["scene"] == "wiki" == self.huidig.beeld["scene"] and nieuw.onderwerp == self.huidig.onderwerp
            if self.beelden and (antwoord.vervangt or zelfde):
                self.beelden[self.plek] = nieuw
            else:
                self.beelden = [*self.beelden, nieuw][-BEWAAR:]
                self.plek = len(self.beelden) - 1
        self.staat, self.stap = "beeld", 0

    def gaat_over(self, berichten: list[dict]) -> Beeld | None:
        """Het beeld waar het gesprek nu over gaat: het staat open, of kwam net langs."""
        vorigen = [b["content"] for b in berichten[:-1] if b["role"] == "assistant"][-2:]
        return self.huidig if self.beelden and (self.open or self.huidig.antwoord in vorigen) else None

    def situatie(self, berichten: list[dict]) -> str:
        """Voor het AI-model: wat ziet de gebruiker, en waar ging het net over?"""
        kort = lambda t: re.sub(r"\s+", " ", t)[:200]
        delen = [f"On the screen now: {'the visual ' + repr(self.huidig.titel) if self.open else 'a card with details' if self.staat == 'kaart' else 'no visual'}."]
        eerder = [b.titel for i, b in enumerate(self.beelden) if not (self.open and i == self.plek % len(self.beelden))]
        if eerder:
            delen.append(f"Shown earlier: {', '.join(repr(t) for t in eerder[-4:])}.")
        for b in berichten[:-1][-2:]:
            delen.append(f"{'User' if b['role'] == 'user' else 'Assistant'} said before: {kort(b['content'])}")
        return "\n".join(delen)
