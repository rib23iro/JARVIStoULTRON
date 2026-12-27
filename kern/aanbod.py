"""Als Ultron zelf begint te praten en iets vraagt, mag je kort antwoorden zonder zijn naam.

Alleen een duidelijk ja of nee telt, en alleen vlak na zijn vraag. Al het andere is niet voor hem: misschien ben je aan het bellen."""

import re
import time

WACHT = 10  # seconden na zijn vraag

_AF = r"(?:\W+(?:yes|please|ultron|sure|go ahead|go on|thanks|thank you|do it|give it to me|brief me|let's hear it))*\W*$"
JA = re.compile(r"^\W*(?:yes|yeah|yep|sure|go ahead|please|please do|of course|ja|graag)" + _AF, re.I)   # met opzet geen 'okay' of 'right'
NEE = re.compile(r"^\W*(?:no|nope|not now|later|maybe later|not today|nee)(?:\W+(?:thanks|thank you|please|ultron|not now|later|not today))*\W*$", re.I)


class Aanbod:
    def __init__(self, klok=time.monotonic):
        self._klok, self._opdracht, self._tot = klok, "", 0.0

    def begin(self, opdracht: str) -> None:
        """Vlak voor hij de vraag stelt. `opdracht` is wat jouw "ja" betekent."""
        self._opdracht, self._tot = opdracht, float("inf")

    def gevraagd(self) -> None:
        self._tot = self._klok() + WACHT

    def sluit(self) -> None:
        self._opdracht = ""

    def actief(self, seconden: float = 0) -> bool:
        """`seconden`: zo lang duurde de opname; je begon dus eerder te praten."""
        return bool(self._opdracht) and self._klok() - seconden <= self._tot

    def antwoord(self, tekst: str) -> str | None:
        """De opdracht bij ja, "" bij nee, None als het niet voor hem was."""
        if not JA.match(tekst) and not NEE.match(tekst):
            return None
        opdracht = self._opdracht if JA.match(tekst) else ""
        self.sluit()
        return opdracht
