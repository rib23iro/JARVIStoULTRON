"""Claude van Anthropic (betaald). De sleutel komt uit .env en verlaat de server alleen
richting Anthropic. Een maandlimiet voorkomt onverwachte kosten."""

from datetime import datetime

import anthropic

from kern.ai import AFGEKAPT, AIFout
from kern.instellingen import InstellingFout
from kern.paneel import FOUT, GOED, LET_OP, paneel, regel

STRUCTUUR = [
    [
        "CREATE TABLE claude_verbruik (tijd TEXT NOT NULL, model TEXT NOT NULL, "
        "invoer INTEGER NOT NULL, uitvoer INTEGER NOT NULL, dollar REAL NOT NULL)"
    ]
]


class ClaudeModel:
    label = "Claude (paid)"
    betaald = True

    def __init__(self, opslag, sleutel, model, denkkracht, max_tokens, geschiedenis_tekens,
                 maandlimiet, prijs, client=None):
        self.opslag = opslag
        self.model = model
        self.denkkracht = denkkracht
        self.max_tokens = max_tokens
        self.geschiedenis_tekens = geschiedenis_tekens
        self.maandlimiet = maandlimiet
        self.prijs_invoer, self.prijs_uitvoer = prijs
        opslag.structuur("ai_claude", STRUCTUUR)
        self._client = client
        if client is None and sleutel:
            self._client = anthropic.AsyncAnthropic(
                api_key=sleutel, base_url="https://api.anthropic.com", timeout=120
            )

    def verbruikt(self) -> float:
        """Dollars die deze kalendermaand zijn gebruikt."""
        with self.opslag.verbinding() as db:
            return db.execute(
                "SELECT COALESCE(SUM(dollar), 0) AS som FROM claude_verbruik WHERE tijd LIKE ?",
                (f"{datetime.now():%Y-%m}-%",),
            ).fetchone()["som"]

    def _noteer(self, invoer: int, uitvoer: int) -> None:
        dollar = (invoer * self.prijs_invoer + uitvoer * self.prijs_uitvoer) / 1_000_000
        with self.opslag.verbinding() as db:
            db.execute(
                "INSERT INTO claude_verbruik VALUES (?, ?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"), self.model, invoer, uitvoer, dollar),
            )

    def info_paneel(self):
        bedrag, limiet = self.verbruikt(), self.maandlimiet
        deel = min(100, bedrag / limiet * 100) if limiet else 100
        stand = FOUT if deel >= 100 else LET_OP if deel >= 80 else GOED
        return paneel("Claude costs", [
            regel("This month (estimate)", f"${bedrag:.2f} of ${limiet:.2f}", stand, deel=deel),
            regel("Model", self.model),
        ])

    async def status(self):
        if self._client is None:
            return "There is no API key in the .env file yet."
        if self.verbruikt() >= self.maandlimiet:
            return f"The monthly limit of ${self.maandlimiet:.2f} has been reached."
        return None

    async def antwoord(self, systeem, berichten):
        if reden := await self.status():
            raise AIFout(reden)
        tekens = 0
        try:
            async with self._client.messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                system=systeem,
                messages=berichten,
                output_config={"effort": self.denkkracht},
            ) as stroom:
                genoteerd = False
                try:
                    async for tekst in stroom.text_stream:
                        tekens += len(tekst)
                        yield tekst
                    bericht = await stroom.get_final_message()
                    self._noteer(bericht.usage.input_tokens, bericht.usage.output_tokens)
                    genoteerd = True
                finally:
                    # Afgebroken antwoorden kosten ook geld: schat dan ruim.
                    if not genoteerd:
                        invoer = len(systeem) + sum(len(b["content"]) for b in berichten)
                        self._noteer(invoer // 3, tekens // 2 + 500)
            if bericht.stop_reason == "refusal":
                raise AIFout("Claude will not answer this question. Try phrasing it differently.")
            if bericht.stop_reason == "max_tokens":
                yield AFGEKAPT
        except anthropic.AuthenticationError as fout:
            raise AIFout("The API key in .env is wrong or has been revoked.") from fout
        except anthropic.PermissionDeniedError as fout:
            raise AIFout("This API key may not use this model.") from fout
        except anthropic.NotFoundError as fout:
            raise AIFout(f"The model '{self.model}' does not exist. Check instellingen.ini.") from fout
        except anthropic.RateLimitError as fout:
            raise AIFout("Claude is receiving too many requests. Wait a moment and try again.") from fout
        except anthropic.APIStatusError as fout:
            if "credit balance" in str(fout).lower():
                raise AIFout("Your Anthropic credit has run out. Top it up in the Claude Console.") from fout
            raise AIFout(f"Claude returned an error (code {fout.status_code}). Try again later.") from fout
        except anthropic.APIConnectionError as fout:
            raise AIFout("No connection to Claude. Check your internet.") from fout


def start(jarvis) -> None:
    inst = jarvis.instellingen
    model = inst.tekst("ai_claude", "model")
    prijs = [d.strip() for d in inst.tekst("ai_claude_prijzen", model).split("/")]
    try:
        prijs = tuple(float(d) for d in prijs)
        if len(prijs) != 2 or not all(0 < p < 10_000 for p in prijs):
            raise ValueError
    except ValueError:
        raise InstellingFout(f"The price of '{model}' must look like: 0.10 / 0.50") from None
    jarvis.ai["ai_claude"] = ClaudeModel(
        jarvis.opslag,
        inst.geheim("ANTHROPIC_API_KEY"),
        model,
        inst.tekst("ai_claude", "denkkracht"),
        inst.getal("ai_claude", "max_antwoord_tokens"),
        inst.getal("ai_claude", "geschiedenis_tekens"),
        inst.getal("ai_claude", "maandlimiet_dollar", float),
        prijs,
    )
    jarvis.panelen["kosten"] = jarvis.ai["ai_claude"].info_paneel
