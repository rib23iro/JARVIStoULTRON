"""Onthoudt hoe je de laatste veranderingen terugdraait, alleen in het geheugen: na afsluiten is dit leeg."""

import inspect
import re
from collections import deque

ONGEDAAN = re.compile(
    r"^\W*(?:(?:hey|no|wait|oops|sorry|please|can you|could you|ultron|actually|just)\W+)*"
    r"(?:(?:undo|reverse|revert)(?: (?:that|it|this|the last (?:one|thing|change|action)|what you (?:just )?did))?"
    r"|take (?:that|it) back|change (?:it|that) back|(?:put|set|turn) (?:it|that|everything) back(?: (?:to )?(?:how|the way|what|where) it was)?)"
    r"(?:\W+(?:please|again|ultron|thanks|thank you))*\W*$", re.I)


class Ongedaan:
    def __init__(self, hoeveel: int = 10):
        self._lijst = deque(maxlen=hoeveel)

    def __len__(self):
        return len(self._lijst)

    def onthoud(self, doe) -> None:
        """`doe` draait één verandering terug en geeft terug wat Ultron zegt. Mag async zijn."""
        self._lijst.append(doe)

    async def terug(self) -> str:
        if not self._lijst:
            return "There is nothing for me to undo."
        antwoord = self._lijst.pop()()
        return await antwoord if inspect.isawaitable(antwoord) else antwoord
