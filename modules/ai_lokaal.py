"""Gratis AI-model op je eigen Mac, via Ollama. Berichten verlaten de Mac niet."""

import json

import httpx2

from kern.ai import AFGEKAPT, AIFout


class LokaalModel:
    label = "Local (free)"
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
        self._niet_gestart = "Ollama is not running. Open the Ollama app on your Mac."
        self._geen_model = (
            f"The model {model} is not downloaded yet. Run this in Terminal: ollama pull {model}"
        )

    async def status(self):
        try:
            async with self._http() as http:
                lijst = (await http.get("/api/tags", timeout=3)).json()
            namen = {m.get("name") for m in lijst.get("models", [])}
        except (httpx2.HTTPError, ValueError, AttributeError):
            return self._niet_gestart
        return None if namen & {self.model, f"{self.model}:latest"} else self._geen_model

    async def kies(self, vraag, keuzes):
        """Laat het model een functie kiezen. Lukt dat niet, dan is het gewoon een gesprek."""
        leeg = {"type": "object", "properties": {}}
        keuzes = {**keuzes, "no_tool": "Anything else: conversation, questions, advice, stories"}
        verzoek = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a personal assistant. Call the one function that fits the request."},
                {"role": "user", "content": vraag},
            ],
            "tools": [{"type": "function", "function": {"name": n, "description": o, "parameters": leeg}}
                      for n, o in keuzes.items()],
            "stream": False,
            "keep_alive": "10m",
            "options": {"num_ctx": self.context_tokens, "temperature": 0, "num_predict": 60},
        }
        try:
            async with self._http() as http:
                aanroepen = (await http.post("/api/chat", json=verzoek)).json()["message"].get("tool_calls") or []
            naam = aanroepen[0]["function"]["name"] if len(aanroepen) == 1 else None
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError):
            return None
        return naam if naam in keuzes and naam != "no_tool" else None

    async def vat_samen(self, opdracht, tekst, max_tokens=220, vorm=None):
        """Een korte tekst op basis van een andere tekst, zo nauwkeurig mogelijk. None als het niet lukt."""
        verzoek = {
            "model": self.model,
            "messages": [{"role": "system", "content": opdracht}, {"role": "user", "content": tekst}],
            "stream": False,
            "keep_alive": "10m",
            "options": {"num_ctx": self.context_tokens, "temperature": 0, "num_predict": max_tokens},
            **({"format": vorm} if vorm else {}),  # een vaste vorm, zodat de code het antwoord kan lezen
        }
        try:
            async with self._http() as http:
                r = await http.post("/api/chat", json=verzoek, timeout=60)
                r.raise_for_status()
                return r.json()["message"]["content"].strip() or None
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError):
            return None

    async def antwoord(self, systeem, berichten):
        # Een klein model vergeet de taal snel. Een herinnering bij de laatste vraag helpt;
        # die wordt alleen meegestuurd en niet bewaard.
        *eerder, laatste = berichten
        herinnering = (
            f"(Reply in {self.antwoordtaal}, unless this message explicitly asks for another language. "
            "You cannot carry out tasks in this reply: never say that you did or will do something, say that you cannot.)"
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
                    raise AIFout(f"The local model returned an error (code {r.status_code}).")
                async for regel in r.aiter_lines():
                    if not regel.strip():
                        continue
                    deel = json.loads(regel)
                    if deel.get("error"):
                        raise AIFout(f"The local model returned an error: {deel['error']}")
                    if tekst := deel.get("message", {}).get("content"):
                        yield tekst
                    if deel.get("done"):
                        compleet = True
                        if deel.get("done_reason") == "length":
                            yield AFGEKAPT
        except httpx2.ConnectError as fout:
            raise AIFout(self._niet_gestart) from fout
        except httpx2.TimeoutException as fout:
            raise AIFout("The local model took too long.") from fout
        except (httpx2.HTTPError, ValueError) as fout:
            raise AIFout("The connection to the local model was lost.") from fout
        if not compleet:
            raise AIFout("The local model stopped halfway.")


def start(jarvis) -> None:
    inst = jarvis.instellingen
    jarvis.ai["ai_lokaal"] = LokaalModel(
        inst.tekst("ai_lokaal", "model"),
        inst.tekst("ai_lokaal", "adres"),
        inst.getal("ai_lokaal", "context_tokens"),
        inst.getal("ai_lokaal", "geschiedenis_tekens"),
        inst.tekst("algemeen", "antwoordtaal"),
    )
