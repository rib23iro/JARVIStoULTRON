"""Korter: "Ultron, shorter" geeft het laatste antwoord opnieuw, in één of twee zinnen.

Werkt ook terwijl hij praat: zijn naam horen is genoeg om hem stil te krijgen (zie web/stem.js).
"""

import re

from kern.agenten import Agent, Functie, HoudBeeld
from kern.ai import AIFout

KORTER = re.compile(
    r"^\W*(?:(?:hey|ultron|ok|okay|no|please|and|but|can you|could you|just)\W+)*"
    r"(?:(?:make|keep|say|tell|give|explain)(?: me)? (?:it|that|this|your answer|the answer)?\s*(?:a (?:bit|little|lot) |much )?"
    r"(?:shorter|short|brief(?:ly)?|in short|in (?:one|two|a few) (?:sentences?|words))"
    r"|(?:a (?:bit|little|lot) |much )?(?:shorter|briefer)(?: (?:version|answer))?"
    r"|(?:give me )?(?:a |the )?(?:short|shorter) version"
    r"|(?:shorten|summari[sz]e) (?:it|that|this|(?:your|the) answer)"
    r"|(?:that's|that is|it's|this is) (?:way |much )?too long|too long|be brief|in short"
    r"|(?:maak het |het kan |een stuk )?korter)(?:\W+(?:please|for me|alsjeblieft))*\W*$", re.I)
# Kiest het AI-model "korter", dan moet je zin daar ook iets van hebben. Anders is het een misverstand.
TE_LANG = re.compile(r"\b(?:long\w*|short\w*|brief\w*|gist|boil\w*|point|summar\w*|detail\w*|nutshell|words?|simpl\w*|essence|"
                     r"bottom line|too much|a lot|condense\w*|compact|sentences?|quick(?:er)? version|tl;?dr|korte?)\b", re.I)
OPDRACHT = ("Rewrite the given answer in one short, plain sentence, or two at most. Keep only the main point and add nothing new. "
            "Reply with the sentence only.")


def start(jarvis) -> None:
    async def direct(berichten):
        return await maak_korter(berichten) if KORTER.match(berichten[-1]["content"]) else None

    async def maak_korter(berichten):
        vorige = next((b["content"] for b in reversed(berichten[:-1]) if b["role"] == "assistant"), "")
        if not vorige:
            return "There is nothing to shorten yet."
        if re.fullmatch(r"\(.*\)", vorige, re.S):  # cijfers van Whoop worden met opzet niet bewaard
            return "I do not keep those figures, so please ask me the question again."
        ai = jarvis.ai.get("ai_lokaal")  # nooit het betaalde model
        kort = await ai.vat_samen(OPDRACHT, vorige[:3000], 80) if ai else None
        if not kort:
            raise AIFout("I could not shorten that. Is the Ollama app running?")
        return HoudBeeld(kort)

    jarvis.agenten["korter"] = Agent(
        label="Shorter",
        kan="Shorten the last answer: say 'Ultron, shorter'. Say 'Ultron, stop' to interrupt me while I am speaking.",
        direct=direct,
        functies=[Functie("shorter", "the user finds the last answer too long and wants a shorter version or the main point",
                          lambda v: maak_korter(v.berichten) if TE_LANG.search(v.vraag) else None,
                          kan_nu=lambda berichten: any(b["role"] == "assistant" for b in berichten[:-1]))],
    )
