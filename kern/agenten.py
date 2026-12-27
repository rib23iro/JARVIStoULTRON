"""Agenten: onderdelen die iets dóén, zoals een herinnering zetten.

Een module meldt een agent aan met:  jarvis.agenten["naam"] = Agent(...)
Bij elke vraag gebeurt dit:
  1. direct() van elke agent: herkent hij de vraag zeker, dan voert hij die meteen uit.
  2. Anders leest het AI-model de zin, samen met wat er op het scherm staat, en kiest een functie of "chat".
  3. Is het "chat", dan wordt het een gewoon gesprek. Beweert het AI-model daarin toch dat het
     iets gedaan heeft, dan zet rechtzetting() dat recht.
Het antwoord van een agent komt uit de code en niet uit het AI-model. Zo klopt altijd wat hij zegt.
Een functie moet dus tegen een verkeerde keuze kunnen: bij twijfel vraagt ze iets of geeft ze None.
"""

import inspect
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Callable

from kern.ai import AIFout

log = logging.getLogger("jarvis")

WAT_KUN_JE = re.compile(
    r"^\W*(?:(?:hey|so|and|ultron)\W+)*(?:what (?:can|could) you (?:do|help)|what are you (?:able|capable)|"
    r"what are your (?:abilities|skills|functions)|how can you help|wat kun je|wat kan je)\b"
    r"(?: (?:to do|of|me|for me|with|all|allemaal|doen|voor me|voor mij))*\W*$", re.I)
_DOEN = (r"(?:set|add(?:ed)?|schedul(?:e|ed)|cancel(?:l?ed)?|sen[dt]|book(?:ed)?|order(?:ed)?|sav(?:e|ed)|updated?|"
         r"delet(?:e|ed)|remov(?:e|ed)|creat(?:e|ed) (?:a|an|your)|not(?:e|ed) (?:that|it|this) down|"
         r"(?:remind|alert|notify|wake|call|text|email) (?:you|him|her|them)(?! of| that| how| why)|"
         r"(?:open|clos|launch|mut)(?:e|ed)?\b(?! to\b)|(?:turn|rais|lower)(?:e|ed)? (?:it|that|the volume|up|down)|undone|"
         r"remember(?:ed)? (?:that|it|this|your)|ma(?:ke|de) a note)\b")
BEWERING = re.compile(
    r"\bI(?:['’]ve| have|['’]ll| will| shall|['’]m| am going to| just)(?: (?:now|just|already|also|gladly|certainly|"
    r"be sure to|make sure to|successfully|duly|then|happily))* " + _DOEN
    + r"|\b(?:your |the |a )?(?:reminder|alarm|timer|appointment|message|email) (?:is|has been|was) (?:now )?"
    r"(?:set|added|scheduled|sent|created|cancell?ed|booked)\b"
    r"|\b(?:is|are|has been|have been) (?:now |already )?(?:added to|removed from|saved (?:in|to)|put on) your\b", re.I)

MAX_TEKENS = 500  # een langere tekst is geen opdracht maar een verhaal


class NietBewaren(str):
    """Een antwoord dat je wel te zien krijgt, maar dat niet bewaard wordt. In het gesprek
    (en dus bij het AI-model) komt alleen de tekst `bewaar` terecht."""

    def __new__(cls, antwoord: str, bewaar: str):
        nieuw = super().__new__(cls, antwoord)
        nieuw.bewaar = bewaar
        return nieuw


class HoudBeeld(str):
    """Een antwoord dat hoort bij de uitleg die al op het scherm staat: die blijft open."""
    houd_beeld = True


class MetBeeld(str):
    """Een antwoord met een uitleg op het scherm. `beeld` gaat naar de pagina en wordt niet bewaard.
    De rest is voor kern/scherm.py: waar het over gaat, of het het huidige beeld vervangt, en hoe je het terughaalt."""

    def __new__(cls, antwoord: str, beeld: dict, onderwerp: str = "", vervangt: bool = False, herstel=None, plek=None):
        nieuw = super().__new__(cls, antwoord)
        nieuw.beeld, nieuw.onderwerp, nieuw.vervangt, nieuw.herstel, nieuw.plek = beeld, onderwerp, vervangt, herstel, plek
        return nieuw


class Kaart(str):
    """Elke agent geeft twee dingen: een korte zin om te zeggen, en een kaart met de details op het scherm.
    Zet nooit dezelfde tekst in allebei. Anders dan een MetBeeld wordt een kaart niet onthouden: de cijfers erop
    verouderen, en die van Whoop mogen niet bewaard blijven. Met `bewaar` komt ook de zin zelf niet in het gesprek."""

    def __new__(cls, antwoord: str, titel: str, onder: str, regels, feiten=(), bewaar: str | None = None):
        nieuw = super().__new__(cls, antwoord)
        nieuw.bewaar = bewaar
        nieuw.beeld = {"scene": "kaart", "titel": titel, "onder": onder,
                       "stappen": [{"kop": k, "tekst": t} for k, t in regels],
                       "feiten": [{"kop": k, "waarde": w} for k, w in feiten]}
        return nieuw


class Bedien(str):
    """Een antwoord dat ook het scherm bedient, bijvoorbeeld {"doe": "dicht"}. Zie bedien() in web/app.js."""

    def __new__(cls, antwoord: str, **scherm):
        nieuw = super().__new__(cls, antwoord)
        nieuw.scherm = scherm
        return nieuw


_AF = r"(?:\W+(?:please|thanks|thank you|ultron|do it|do that|go ahead|that one|graag))*\W*$"
JA = re.compile(r"^\W*(?:yes|yeah|yep|yup|sure|ok|okay|please|please do|do it|go ahead|of course|correct|right|exactly|ja|graag)" + _AF, re.I)
NEE = re.compile(r"^\W*(?:no|nope|nah|never ?mind|forget it|leave it|don't|do not|nothing|neither|nee|laat maar)"
                 r"(?:\W+(?:please|thanks|thank you|ultron|don't|leave it|keep it|it's fine))*\W*$", re.I)


# Duurt iets lang, dan kan een agent alvast iets zeggen: meld_tussendoor("Let me look that up.").
# Het hoort niet bij het antwoord en wordt niet bewaard.
TUSSENDOOR: ContextVar[Callable[[str], None] | None] = ContextVar("tussendoor", default=None)


def meld_tussendoor(tekst: str) -> None:
    if doe := TUSSENDOOR.get():
        doe(tekst)


async def _wacht(antwoord):
    """direct() en doe() mogen ook async zijn, bijvoorbeeld om iets van internet te halen."""
    return await antwoord if inspect.isawaitable(antwoord) else antwoord


@dataclass
class Verzoek:
    """Wat een functie krijgt als het AI-model haar koos."""
    vraag: str
    over: str                    # waar het volgens het model over gaat; kan leeg of fout zijn
    berichten: list[dict]


@dataclass
class Functie:
    naam: str
    omschrijving: str            # Engels, voor het AI-model
    doe: Callable[[Verzoek], str | None]  # None = toch niet voor mij
    kan_nu: Callable[[list[dict]], bool] = lambda berichten: True  # bijv. 'next step' alleen als er een beeld open is
    met_over: bool = False       # heeft hij Verzoek.over nodig? Zonder is het model sneller klaar
    anders: str = ""             # deze functie mag het proberen als doe() None geeft


@dataclass
class Agent:
    label: str                   # naam op het scherm
    kan: str                     # Engels: wat de gebruiker kan vragen
    direct: Callable[[list[dict]], str | None]  # krijgt het gesprek, de laatste vraag achteraan
    functies: list[Functie] = field(default_factory=list)


def _klopt(over: str, bekend: str) -> str:
    """Het model verzint soms een onderwerp. Het telt alleen als het uit de vraag of het gesprek komt."""
    stam = lambda t: {w[:4] for w in re.findall(r"\w{3,}", t.lower())} - {"the", "and"}
    woorden = stam(over)
    return " ".join(over.split()) if woorden and len(woorden & stam(bekend)) >= len(woorden) / 2 else ""


async def voer_uit(agenten: dict[str, Agent], berichten: list[dict], ai, scherm=None) -> tuple[str, str] | None:
    """(label, antwoord) als een agent de vraag heeft afgehandeld, anders None."""
    vraag = berichten[-1]["content"]
    if len(vraag) > MAX_TEKENS:
        return None
    if agenten and WAT_KUN_JE.match(vraag):
        return "Ultron", Kaart(
            "We can simply talk, and I can do a few things for you as well. They are on your screen; say them any way you like.",
            "What I can do", "Examples, not fixed commands", [(a.label, a.kan) for a in agenten.values()])
    bezig = ""
    try:
        for agent in agenten.values():
            bezig = agent.label
            if antwoord := await _wacht(agent.direct(berichten)):
                return agent.label, antwoord
        bezig = "Ultron"
        keuzes = {f.naam: (a, f) for a in agenten.values() for f in a.functies if f.kan_nu(berichten)}
        if not keuzes or not hasattr(ai, "begrijp"):
            return None
        situatie = scherm.situatie(berichten) if scherm else ""
        naam, over = await ai.begrijp(vraag, {n: f.omschrijving for n, (_, f) in keuzes.items()}, situatie,
                                       {n for n, (_, f) in keuzes.items() if f.met_over}) or ("", "")
        verzoek = Verzoek(vraag, _klopt(over, f"{vraag} {situatie}"), berichten)
        while gekozen := keuzes.pop(naam, None):
            agent, functie = gekozen
            bezig = agent.label
            if antwoord := await _wacht(functie.doe(verzoek)):
                return agent.label, antwoord
            naam = functie.anders
    except AIFout:
        raise
    except Exception as fout:  # een kapotte agent mag nooit doen alsof het gelukt is
        log.exception("Agent %s werkt niet", bezig)
        raise AIFout(f"The {bezig} agent could not do this. Look at the Terminal window, or at Ultron > Show Log in the app.") from fout
    return None


def rechtzetting(antwoord: str) -> str:
    """Een klein AI-model zegt soms dat het iets gedaan heeft terwijl dat niet kan. Dan zeggen we dat erbij."""
    if BEWERING.search(antwoord):
        return "\n\nSorry, I should correct myself: I have not actually done that."
    return ""


def wat_kan_hij(agenten: dict[str, Agent]) -> str:
    """Voor de instructies van het AI-model, zodat het eerlijk blijft over wat er wel en niet kan."""
    if not agenten:
        return ""
    return (
        "Things you can do, which happen outside this reply:\n"
        + "\n".join(f"- {a.kan}" for a in agenten.values())
        + "\nNone of these happened for the current message. Never claim that you did, set or changed something now. "
        "If the user seems to want one of these, ask one short question about what exactly they want. "
        "Never tell the user how to phrase things."
    )
