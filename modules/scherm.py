"""Het scherm bedienen door te praten: terug, dicht, iets opnieuw tonen, een stap verder, nog een keer zeggen.

De vaste zinnen hieronder gaan meteen. Al het andere ("could you put that away") herkent het AI-model.
"""

import random
import re

from kern.agenten import JA, NEE, Agent, Bedien, Functie, HoudBeeld, MetBeeld

_BELEEFD = r"^\W*(?:(?:hey|so|ok|okay|and|now|please|can you|could you|would you|can we|could we|let's|ultron|just)\W+)*"
_EINDE = r"(?:\W+(?:please|again|now|for me|thanks|thank you))*\W*$"
_DING = r"(?:visual|animation|simulation|picture|image|drawing|scene|explanation|screen|one|thing|page|window)"
ZINNEN = [(doe, re.compile(_BELEEFD + rf"(?:{zin})" + _EINDE, re.I)) for doe, zin in (
    ("vorige_stap", r"(?:go )?(?:back )?(?:to )?(?:a|one|the)? ?(?:previous|last) step|(?:go )?back (?:a|one) step"),
    ("volgende_stap", r"(?:go to |show me )?(?:the )?next(?: step)?|(?:go )?(?:one|a) step further|skip (?:this|that)(?: step)?"),
    ("terug", r"(?:go|take me|bring me|move|switch) back(?: to (?:the )?(?:previous|last|other) " + _DING + r")?"
              r"|(?:(?:go|take me|return|switch) to |show me |open )?(?:the )?previous " + _DING + "|back"),
    ("toon", r"(?:show|open|play|give|bring back|reopen)(?: me| us)?(?: back)? (?:the |that |your )?last " + _DING),
    ("opnieuw", r"(?:play|start|show|run)(?: me)? (?:it|that|this) (?:(?:all )?(?:over )?again|over|(?:once|one) more(?: time)?)(?: from the (?:start|beginning|top))?|(?:start over|replay(?: it| that)?|(?:from|back to) the (?:beginning|start))"),
    ("dicht", r"(?:close|hide|dismiss) (?:it|this|that|(?:the|this|that) " + _DING + r")"),
    ("info", r"(?:(?:go|take me|back|return|switch) (?:back )?to |show me |open )(?:the |your |my )?(?:main|home|info(?:rmation)?) ?(?:screen|page)|open the dashboard"),
    ("pauze", r"(?:pause|freeze)(?: (?:it|that|this|the " + _DING + "))?"),
    ("verder", r"(?:continue|resume|unpause|play)(?: (?:it|that|this|the " + _DING + "))?"),
    ("herhaal", r"(?:(?:i'm |i am )?sorry\W+)?(?:(?:repeat|say) (?:that|it|this|your (?:last )?answer)(?: (?:again|once more|one more time))?|come again|say again|what did you (?:just )?say|what was that)|(?:i'm )?sorry\W+what"),
)]
# Woorden die niet zeggen wélk beeld je bedoelt.
GEWOON = set("""the that this those these show shows shown showed see saw look looking looked bring back open play again last previous
 before earlier first other once more time one thing visual animation simulation picture image drawing scene explanation screen
 can could would you your please let was were had have what which want wanted like about with from for and just now get got put
 give pull ultron there here ago when talked talking video clip did went where take return into our mine""".split())


# Kiest het AI-model een van deze, dan moet je zin daar ook een woord voor hebben. Anders is het een misverstand.
TERUG = re.compile(r"\b(?:back|previous|before|return|earlier|last|other|undo)\b", re.I)
WEG = re.compile(r"\b(?:clos\w*|hid\w*|away|off|rid|enough|clear\w*|wipe|disappear|vanish|shut|dismiss|remove|gone|look\w*|see\w*|done|stop)\b", re.I)
VERDER = re.compile(r"\b(?:next|step|part|further|forward|on|skip|continue|after)\b", re.I)
BUITEN = re.compile(r"^\W*(?:(?:hey|ultron|please|can you|could you)\W+)*(?:call|phone|text|e-?mail|message|order|buy|pay)\b", re.I)
NOG_EENS = re.compile(r"\b(?:again|repeat|sa(?:y|id)|hear|heard|catch|caught|miss(?:ed)?|pardon|sorry|once more|one more time|listening|huh|what was that|louder)\b", re.I)
STAP_TERUG = re.compile(r"\b(?:back|previous|before|last|earlier)\b", re.I)


def _stam(tekst: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z0-9]{3,}", tekst.lower()) if w not in GEWOON}


def start(jarvis) -> None:
    s = jarvis.scherm
    vraagt = {"tekst": "", "uit": []}   # zijn laatste tegenvraag, en de beelden waar je uit kunt kiezen

    def toon(plek, zin=""):
        b = s.beelden[plek]
        if b.herstel:
            b.herstel()
        return MetBeeld(zin or random.choice(("Here it is again.", "Of course, here you are.", f"Back to {_naam(b)}.")),
                        {**b.beeld, "opnieuw": True}, plek=plek)

    def _naam(b):
        return b.titel[:1].lower() + b.titel[1:] if re.match(r"(?:How|The|A|An)\b", b.titel) else b.titel

    def vraag_welke(zin, plekken):
        vraagt["tekst"], vraagt["uit"] = zin, plekken
        return HoudBeeld(zin)

    def opnoemen(plekken):
        namen = [_naam(s.beelden[i]) for i in plekken]
        return ", ".join(namen[:-1]) + (" or " if len(namen) > 1 else "") + namen[-1]

    def passend(tekst, plekken):
        """De beelden die het best bij de woorden passen: eerst op naam, dan pas op wat hij erbij vertelde."""
        gezocht = _stam(tekst)
        for waar in (lambda b: f"{b.titel} {b.onderwerp}", lambda b: b.antwoord):
            punten = {i: len(gezocht & _stam(waar(s.beelden[i]))) for i in plekken}
            if gezocht and (top := max(punten.values(), default=0)):
                return [i for i in plekken if punten[i] == top]
        return []

    def zoek_terug(vraag):
        if not s.beelden:
            return "I have not shown you anything yet since I started."
        alle = list(range(len(s.beelden)))
        eerder = re.search(r"\b(?:last|previous|before|earlier|other)\b", vraag, re.I)
        if _stam(vraag) and not ((raak := passend(vraag, alle)) == [] and eerder):
            if len(raak) == 1:
                return toon(raak[0])
            if raak:
                return vraag_welke(f"Do you mean {opnoemen(raak[-3:])}?", raak[-3:])
            if len(alle) == 1:
                return vraag_welke(f"The only thing I have shown you is {opnoemen(alle)}. Would you like that one?", alle)
            return vraag_welke(f"I am not sure which one you mean. Is it {opnoemen(alle[-3:])}?", alle[-3:])
        if re.search(r"\bfirst\b", vraag, re.I):
            return toon(0)
        # 'the last one' terwijl er iets open staat: dan bedoel je wat je dáárvoor zag.
        if s.open and s.plek > 0 and eerder:
            return toon(s.plek - 1)
        return toon(s.plek)

    s.zoek_terug = zoek_terug

    def terug():
        if s.staat == "kaart":
            return Bedien("Back to the main screen.", doe="info")
        if not s.open:
            return toon(s.plek) if s.beelden else "There is nothing to go back to yet."
        if s.plek > 0:
            return toon(s.plek - 1)
        return Bedien(random.choice(("Back to the main screen.", "Going back.")), doe="info")

    def dicht():
        if s.open or s.staat == "kaart":
            return Bedien(random.choice(("Closed.", "Done.", "Very well, it is gone.")), doe="dicht")
        return afscheid() if s.staat == "info" else "There is nothing open to close."

    def afscheid():
        return Bedien(random.choice(("Very well. I will be here.", "Until later.", "Call me when you need me.")), doe="afscheid")

    def info():
        return Bedien("Here is the main screen.", doe="info")

    def stap(verschil):
        stappen = s.huidig.beeld["stappen"]
        n = s.stap + verschil
        if not 0 <= n < len(stappen):
            return HoudBeeld("That was the last step." if n > 0 else "This is the first step.")
        return Bedien(stappen[n]["tekst"], doe="stap", stap=n)

    def herhaal(berichten):
        vorige = next((b["content"] for b in reversed(berichten[:-1]) if b["role"] == "assistant"), "")
        if not vorige:
            return "I have not said anything yet."
        if re.fullmatch(r"\(.*\)", vorige, re.S):  # cijfers van Whoop worden met opzet niet bewaard
            return "I do not keep those figures, so please ask me the question again."
        return HoudBeeld(vorige)

    def beeld_open(berichten=None):
        return s.open

    def antwoord_op_vraag(berichten):
        """'Do you mean the rocket or the volcano?' - 'The rocket.'"""
        vorige = berichten[-2]["content"] if len(berichten) > 1 else ""
        if not vraagt["tekst"] or vorige != vraagt["tekst"]:
            return None
        zin, plekken = berichten[-1]["content"], vraagt["uit"]
        vraagt["tekst"] = ""
        if NEE.match(zin):
            return HoudBeeld("Never mind, then.")
        if len(raak := passend(zin, plekken)) == 1:
            return toon(raak[0])
        for n, patroon in ((0, r"\b(?:first|former)\b"), (1, r"\bsecond\b"), (2, r"\bthird\b"), (-1, r"\b(?:last|latter)\b")):
            if len(zin.split()) < 7 and re.search(patroon, zin, re.I) and n < len(plekken):
                return toon(plekken[n])
        return toon(plekken[-1]) if JA.match(zin) else None

    def direct(berichten):
        if gekozen := antwoord_op_vraag(berichten):
            return gekozen
        vraag = berichten[-1]["content"]
        doe = next((d for d, zin in ZINNEN if zin.match(vraag)), None)
        if doe in ("volgende_stap", "vorige_stap", "pauze", "verder") and not s.open:
            return None                    # 'continue' gaat dan over het gesprek
        if doe == "opnieuw":
            return toon(s.plek) if s.beelden else None
        return {
            "terug": terug, "dicht": dicht, "info": info,
            "toon": lambda: zoek_terug(vraag),
            "volgende_stap": lambda: stap(1), "vorige_stap": lambda: stap(-1),
            "pauze": lambda: Bedien("Paused.", doe="pauze"), "verder": lambda: Bedien("Continuing.", doe="verder"),
            "herhaal": lambda: herhaal(berichten),
        }.get(doe, lambda: None)()

    jarvis.agenten["scherm"] = Agent(
        label="Screen",
        kan='Control the screen: "Go back", "Show me that rocket again", "Next step", "Put that away", "What did you say?"',
        direct=direct,
        functies=[
            Functie("go_back", "return to the screen or visual that was open before this one", lambda v: terug() if TERUG.search(v.vraag) else None),
            Functie("show_earlier_visual", "show a visual, picture or animation from earlier in the conversation once more",
                    lambda v: None if BUITEN.match(v.vraag) else zoek_terug(v.vraag), lambda b: bool(s.beelden)),
            Functie("close_screen", "close, hide or put away what is on the screen now", lambda v: dicht() if WEG.search(v.vraag) else None, lambda b: s.open or s.staat == "kaart"),
            Functie("main_screen", "go to the main info screen or dashboard", lambda v: info() if re.search(r"\b(?:screen|dashboard|home|overview|page|panels?|main)\b", v.vraag, re.I) else None),
            Functie("next_step", "go to the next step of the visual on the screen", lambda v: stap(1) if VERDER.search(v.vraag) else None, beeld_open),
            Functie("previous_step", "go one step back within the visual on the screen", lambda v: stap(-1) if STAP_TERUG.search(v.vraag) else None, beeld_open),
            Functie("pause_visual", "freeze the moving visual on the screen", lambda v: Bedien("Paused.", doe="pauze"), beeld_open),
            Functie("repeat_answer", "the user did not hear or catch the last answer and wants to hear it once more",
                    lambda v: herhaal(v.berichten) if NOG_EENS.search(v.vraag) else None, lambda b: len(b) > 1),
            Functie("goodbye", "the user says goodbye, is leaving right now, or needs nothing more from you", 
                    lambda v: None if re.search(r"\b(?:shop|store|business|deal|clos(?:e|ed|ing))\b", v.vraag, re.I) else afscheid()),
        ],
    )
