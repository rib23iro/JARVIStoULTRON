"""Gratis AI-model op je eigen Mac, via Ollama. Berichten verlaten de Mac niet."""

import json

import httpx2

from kern.ai import AFGEKAPT, AIFout


class LokaalModel:
    label = "Lokaal (gratis)"
    betaald = False

    def __init__(self, model, adres, context_tokens, geschiedenis_tekens,
                 antwoordtaal="English", transport=None):
        self.model = model
        self.antwoordtaal = antwoordtaal
        self.context_tokens = context_tokens
        self.geschiedenis_tekens = geschiedenis_tekens
        # Het eerste antwoord kan even duren: het model moet dan nog geladen worden.
        self._http = lambda: httpx2.AsyncClient(
            base_url=adres,
            timeout=httpx2.Timeout(300, connect=3),
            transport=transport,
            trust_env=False,
        )
        self._niet_gestart = "Ollama draait niet. Open het programma Ollama op je Mac."
        self._geen_model = (
            f"Het model {model} is nog niet gedownload. Voer in Terminal uit: ollama pull {model}"
        )

    async def status(self):
        try:
            async with self._http() as http:
                lijst = (await http.get("/api/tags", timeout=3)).json()
            namen = {m.get("name") for m in lijst.get("models", [])}
        except (httpx2.HTTPError, ValueError, AttributeError):
            return self._niet_gestart
        return None if namen & {self.model, f"{self.model}:latest"} else self._geen_model

    async def antwoord(self, systeem, berichten):
        # Een klein model vergeet de taal snel. Een herinnering bij de laatste vraag helpt;
        # die wordt alleen meegestuurd en niet bewaard.
        *eerder, laatste = berichten
        herinnering = (
            f"(Reply in {self.antwoordtaal}, unless this message explicitly asks for another language.)"
        )
        berichten = [*eerder, {**laatste, "content": f"{laatste['content']}\n\n{herinnering}"}]
        verzoek = {
            "model": self.model,
            "messages": [{"role": "system", "content": systeem}, *berichten],
            "stream": True,
            "keep_alive": "10m",
            "options": {"num_ctx": self.context_tokens},
        }
        compleet = False
        try:
            async with self._http() as http, http.stream("POST", "/api/chat", json=verzoek) as r:
                if r.status_code == 404:
                    raise AIFout(self._geen_model)
                if r.status_code != 200:
                    raise AIFout(f"Het lokale model gaf een fout (code {r.status_code}).")
                async for regel in r.aiter_lines():
                    if not regel.strip():
                        continue
                    deel = json.loads(regel)
                    if deel.get("error"):
                        raise AIFout(f"Het lokale model gaf een fout: {deel['error']}")
                    if tekst := deel.get("message", {}).get("content"):
                        yield tekst
                    if deel.get("done"):
                        compleet = True
                        if deel.get("done_reason") == "length":
                            yield AFGEKAPT
        except httpx2.ConnectError as fout:
            raise AIFout(self._niet_gestart) from fout
        except httpx2.TimeoutException as fout:
            raise AIFout("Het lokale model deed er te lang over.") from fout
        except (httpx2.HTTPError, ValueError) as fout:
            raise AIFout("De verbinding met het lokale model viel weg.") from fout
        if not compleet:
            raise AIFout("Het lokale model stopte halverwege.")


def start(jarvis) -> None:
    inst = jarvis.instellingen
    jarvis.ai["ai_lokaal"] = LokaalModel(
        inst.tekst("ai_lokaal", "model"),
        inst.tekst("ai_lokaal", "adres"),
        inst.getal("ai_lokaal", "context_tokens"),
        inst.getal("ai_lokaal", "geschiedenis_tekens"),
        inst.tekst("algemeen", "antwoordtaal"),
    )
