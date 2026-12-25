"""Agenten: onderdelen die iets dóén, zoals een herinnering zetten.

Een module meldt een agent aan met:  jarvis.agenten["naam"] = Agent(...)
Bij elke vraag gebeurt dit:
  1. direct() van elke agent: herkent hij de vraag zeker, dan voert hij die meteen uit.
  2. Anders: lijkt de vraag erop (misschien), dan kiest het AI-model een functie of niets.
  3. Kiest niemand iets, dan wordt het een gewoon gesprek. Beweert het AI-model daarin toch dat het
     iets gedaan heeft, dan zet rechtzetting() dat recht.
Het antwoord van een agent komt uit de code en niet uit het AI-model. Zo klopt altijd wat hij zegt.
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
         r"(?:remind|alert|notify|wake|call|text|email) (?:you|him|her|them)(?! of| that| how| why))\b")
BEWERING = re.compile(
    r"\bI(?:['’]ve| have|['’]ll| will| shall|['’]m| am going to| just)(?: (?:now|just|already|also|gladly|certainly|"
    r"be sure to|make sure to|successfully|duly|then|happily))* " + _DOEN
    + r"|\b(?:your |the |a )?(?:reminder|alarm|timer|appointment|message|email) (?:is|has been|was) (?:now )?"
    r"(?:set|added|scheduled|sent|created|cancell?ed|booked)\b", re.I)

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
    """Een antwoord met een uitleg op het scherm. `beeld` gaat naar de pagina en wordt niet bewaard."""

    def __new__(cls, antwoord: str, beeld: dict):
        nieuw = super().__new__(cls, antwoord)
        nieuw.beeld = beeld
        return nieuw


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
class Functie:
    naam: str
    omschrijving: str            # Engels, voor het AI-model
    doe: Callable[[str], str | None]  # krijgt de vraag; None = toch niet voor mij


@dataclass
class Agent:
    label: str                   # naam op het scherm
    kan: str                     # Engels: wat de gebruiker kan vragen
    direct: Callable[[list[dict]], str | None]  # krijgt het gesprek, de laatste vraag achteraan
    misschien: re.Pattern
    functies: list[Functie] = field(default_factory=list)


async def voer_uit(agenten: dict[str, Agent], berichten: list[dict], ai) -> tuple[str, str] | None:
    """(label, antwoord) als een agent de vraag heeft afgehandeld, anders None."""
    vraag = berichten[-1]["content"]
    if len(vraag) > MAX_TEKENS:
        return None
    if agenten and WAT_KUN_JE.match(vraag):
        return "Ultron", (
            "I can answer questions, think along and write text. I can also do this for you.\n"
            + "\n".join(a.kan for a in agenten.values()))
    bezig = ""
    try:
        for agent in agenten.values():
            bezig = agent.label
            if antwoord := await _wacht(agent.direct(berichten)):
                return agent.label, antwoord
        keuzes = {f.naam: (a, f) for a in agenten.values() if a.misschien.search(vraag) for f in a.functies}
        if not keuzes or not hasattr(ai, "kies"):
            return None
        gekozen = keuzes.get(await ai.kies(vraag, {n: f.omschrijving for n, (_, f) in keuzes.items()}))
        if gekozen:
            agent, functie = gekozen
            bezig = agent.label
            if antwoord := await _wacht(functie.doe(vraag)):
                return agent.label, antwoord
    except AIFout:
        raise
    except Exception as fout:  # een kapotte agent mag nooit doen alsof het gelukt is
        log.exception("Agent %s werkt niet", bezig)
        raise AIFout(f"The {bezig} agent could not do this. Look at the Terminal window, or at Ultron > Show Log in the app.") from fout
    return None


def rechtzetting(antwoord: str) -> str:
    """Een klein AI-model zegt soms dat het iets gedaan heeft terwijl dat niet kan. Dan zeggen we dat erbij."""
    if BEWERING.search(antwoord):
        return "\n\nCorrection: I have not actually done that. Ask me what I can do to hear which tasks I can carry out."
    return ""


def wat_kan_hij(agenten: dict[str, Agent]) -> str:
    """Voor de instructies van het AI-model, zodat het eerlijk blijft over wat er wel en niet kan."""
    if not agenten:
        return ""
    return (
        "Abilities that work through separate commands:\n"
        + "\n".join(f"- {a.kan}" for a in agenten.values())
        + "\nNo command was carried out for the current message. Never claim that you did, set or changed "
        "something now. If the user wants one of these, tell them how to phrase it."
    )
