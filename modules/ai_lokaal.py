"""Gratis AI-model op je eigen Mac, via Ollama. Berichten verlaten de Mac niet."""

import json
import re

import httpx2

from kern.ai import AFGEKAPT, AIFout


# Een opdracht die hij niet kan uitvoeren. Alleen dan krijgt het model te horen dat het niets kan doen: bij gewone
# vragen ("is 60 euros too expensive?") ging het daardoor zomaar weigeren.
TAAK = re.compile(
    r"^\W*(?:(?:hey|ok|okay|so|and|now|please|ultron|can you|could you|would you|will you|i want you to|go ahead and)\W+)*"
    r"(?:set|add|send|e-?mail|mail|order|buy|book|call|phone|text|message|post|upload|turn|switch|play|open|close|quit|launch|mute|undo|delete|save|note|schedule|plan|pay|"
    r"transfer|print|cancel|refund|publish|reserve|put|remind|start|lock|unlock)\b", re.I)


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

    async def begrijp(self, vraag, keuzes, situatie="", met_over=()):
        """Wat wil de gebruiker? (functie, waar het over gaat), of None: dan is het gewoon een gesprek.
        Zodra de functie bekend is en het onderwerp niet nodig is (zie met_over), stopt het model: dat scheelt tijd."""
        keuzes = {**keuzes, "chat": "anything else: conversation, small talk, stories about the user's own life and plans, feelings, "
                                    "opinions, advice, jokes, writing, maths, thanks, or tasks not listed here"}
        opdracht = (
            "You decide what the user of a voice assistant wants. Actions:\n"
            + "\n".join(f"- {n}: {o}" for n, o in keuzes.items())
            + "\nChoose chat when no action clearly fits. Reply as JSON with the action, and in 'about' the subject or "
            "description in the user's own words (empty if there is none).")
        verzoek = {
            "model": self.model,
            "messages": [{"role": "system", "content": opdracht},
                         {"role": "user", "content": f"{situatie}\n\nThe user now says: {vraag}".strip()}],
            "format": {"type": "object", "required": ["action", "about"], "properties": {
                "action": {"type": "string", "enum": list(keuzes)}, "about": {"type": "string"}}},
            "stream": True,
            "keep_alive": "10m",
            "options": {"num_ctx": self.context_tokens, "temperature": 0, "num_predict": 60},
        }
        tekst = ""
        try:
            async with self._http() as http, http.stream("POST", "/api/chat", json=verzoek, timeout=60) as r:
                r.raise_for_status()
                async for regel in r.aiter_lines():
                    tekst += json.loads(regel)["message"]["content"] if regel.strip() else ""
                    klaar = re.match(r'\s*\{\s*"action"\s*:\s*"(\w+)"', tekst)
                    if klaar and klaar[1] not in met_over:
                        tekst = json.dumps({"action": klaar[1]})
                        break
            keuze = json.loads(tekst)
            naam, over = keuze["action"], str(keuze.get("about") or "")
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError):
            return None
        return (naam, over) if naam in keuzes and naam != "chat" else None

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
            "A short message such as 'why?' or 'the second one' is about the conversation above: work out what is meant and never ask the user to repeat it. "
            + ("You cannot carry out tasks in this reply: never say that you did or will do something, say that you cannot.)"
               if TAAK.match(laatste["content"]) else
               "This is a conversation: answer the question itself, with your own view and the reason if asked for one. "
               "Never claim that you did, set, sent or ordered something.)"))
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
