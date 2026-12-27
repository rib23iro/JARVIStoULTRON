"""Whoop: herstel, slaap en inspanning. Alleen lezen.

Koppelen gaat via /api/whoop/koppel: je logt in bij WHOOP zelf en geeft toestemming.
De voorwaarden van WHOOP verbieden blijvende kopieën van je gegevens en gebruik ervan voor AI. Daarom:
- De cijfers staan alleen een paar minuten in het geheugen, nooit op schijf.
- Een antwoord met cijfers wordt niet in het gesprek bewaard en gaat dus ook niet naar het AI-model.
- Op schijf staat alleen de toegangssleutel (data/whoop.json), alleen leesbaar voor jou.
"""

import asyncio
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode

import httpx2
from fastapi.responses import HTMLResponse, RedirectResponse

from kern.agenten import Agent, Functie, Kaart, NietBewaren
from kern.paneel import FOUT, GOED, LET_OP, paneel, regel

log = logging.getLogger("jarvis")

INLOGGEN = "https://api.prod.whoop.com/oauth/oauth2/auth"
SLEUTELS = "https://api.prod.whoop.com/oauth/oauth2/token"
API = "https://api.prod.whoop.com/developer"
RECHTEN = "offline read:recovery read:sleep read:cycles"
KOPPEL = "/api/whoop/koppel"

VERS = 300          # zo lang (seconden) worden cijfers onthouden, alleen in het geheugen
VERS_NA_FOUT = 60   # en zo lang wachten we na een storing voor een nieuwe poging
STATE_GELDIG = 600

NIET_BEWAARD = "(Whoop figures. They are shown once and not saved.)"

_ONDERWERP = r"(?:recovery|sleep|strain|hrv|heart rate variability|resting heart rate|whoop|herstel|slaap|inspanning|rusthartslag)"
_BELEEFD = r"^\W*(?:(?:hey|so|and|ok|okay|ultron|please|can you|could you|would you|kun je|kan je|wil je)\W+)*"
VRAAG = re.compile(
    _BELEEFD + r"(?:"
    r"(?:what|how|why|show|tell|give|check|read|is|was|did|wat|hoe|waarom|toon|geef|laat|vertel)\b.*"
    r"\b(?:my|mijn) (?:\w+ ){0,2}?" + _ONDERWERP + r"\b"
    r"|how (?:did|have) i (?:sleep|slept)\b|how (?:much|long|well) (?:did i sleep|have i slept)\b|how recovered am i\b"
    r"|hoe (?:goed |lang )?(?:heb ik geslapen|sliep ik)\b"
    r"|(?:(?:my|mijn) )?(?:recovery|sleep|strain|whoop(?: (?:data|stats|numbers|figures))?)\W*$"
    r")", re.I)
ADVIESVRAAG = re.compile(r"\b(?:improve|better|tips?|advice|schedule|verbeter\w*|beter|advies)\b", re.I)
WAAROM = re.compile(r"\b(?:why|should|waarom|moet)\b", re.I)
EERDER = re.compile(r"\b(?:yesterday|week|month|gisteren|maand|average|gemiddeld\w*)\b", re.I)
ONTKOPPEL = re.compile(_BELEEFD + r"(?:disconnect|unlink|ontkoppel)\b.{0,20}\bwhoop\b", re.I)


class WhoopFout(Exception):
    """Iets ging mis met WHOOP. De tekst is Engels: Ultron zegt hem."""


class NietGekoppeld(WhoopFout):
    pass


def _moment(tekst: str) -> datetime:
    """WHOOP geeft tijden in UTC; dit maakt er de tijd van je Mac van."""
    return datetime.fromisoformat(tekst.replace("Z", "+00:00")).astimezone()


class Whoop:
    def __init__(self, sleutelbestand, client_id: str, client_secret: str, terugadres: str, transport=None):
        self.bestand, self.terugadres = sleutelbestand, terugadres
        self.client_id, self.client_secret = client_id, client_secret
        self._http = lambda: httpx2.AsyncClient(
            transport=transport, timeout=httpx2.Timeout(8, connect=4), headers={"User-Agent": "Ultron/1.0"})
        self._slot = asyncio.Lock()  # WHOOP weigert twee keer tegelijk vernieuwen
        self._states: dict[str, float] = {}
        self._cache: tuple[float, dict | WhoopFout] | None = None

    # ---------- Koppelen ----------
    def ingesteld(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def gekoppeld(self) -> bool:
        return self.ingesteld() and self.bestand.exists()

    def inlogadres(self) -> str:
        nu = time.time()
        self._states = {s: t for s, t in self._states.items() if t > nu}
        state = secrets.token_urlsafe(6)  # WHOOP eist precies 8 tekens
        self._states[state] = nu + STATE_GELDIG
        return INLOGGEN + "?" + urlencode({
            "response_type": "code", "client_id": self.client_id, "redirect_uri": self.terugadres,
            "scope": RECHTEN, "state": state})

    def state_klopt(self, state: str) -> bool:
        """Eén keer geldig, en alleen als jij zelf het koppelen bent begonnen."""
        return self._states.pop(state, 0) > time.time()

    async def koppel(self, code: str) -> None:
        async with self._slot:
            self._bewaar(await self._vraag_sleutels({
                "grant_type": "authorization_code", "code": code, "redirect_uri": self.terugadres}))
            self._cache = None

    async def ontkoppel(self) -> None:
        async with self._slot:
            try:
                async with self._http() as http:
                    token = await self._toegang(http)
                    await http.delete(f"{API}/v2/user/access", headers={"Authorization": f"Bearer {token}"})
            except (WhoopFout, httpx2.HTTPError):
                log.warning("WHOOP kon niet worden gevraagd de toegang in te trekken")
            self.bestand.unlink(missing_ok=True)
            self._cache = None

    # ---------- Sleutels ----------
    async def _vraag_sleutels(self, gegevens: dict) -> dict:
        try:
            async with self._http() as http:
                antwoord = await http.post(SLEUTELS, data={
                    **gegevens, "client_id": self.client_id, "client_secret": self.client_secret})
            if antwoord.status_code in (400, 401, 403):
                log.warning("WHOOP weigert de sleutels (%s): %s", antwoord.status_code,
                            antwoord.json().get("error", ""))
                raise NietGekoppeld("WHOOP refused the connection. Connect Whoop again on the info screen.")
            antwoord.raise_for_status()
            nieuw = antwoord.json()
            return {"toegang": nieuw["access_token"], "vernieuw": nieuw["refresh_token"],
                    "tot": time.time() + float(nieuw.get("expires_in", 3600))}
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError) as fout:
            raise WhoopFout("I could not reach WHOOP. Check your internet connection and try again.") from fout

    def _bewaar(self, sleutels: dict) -> None:
        tijdelijk = self.bestand.with_suffix(".tmp")
        tijdelijk.unlink(missing_ok=True)
        with os.fdopen(os.open(tijdelijk, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            json.dump(sleutels, f)
        tijdelijk.replace(self.bestand)

    async def _toegang(self, http) -> str:
        try:
            sleutels = json.loads(self.bestand.read_text())
            if sleutels["tot"] - 60 > time.time():
                return sleutels["toegang"]
            vernieuw = sleutels["vernieuw"]
        except (OSError, ValueError, LookupError, TypeError):
            raise NietGekoppeld("Whoop is not connected. Connect it on the info screen.") from None
        nieuw = await self._vraag_sleutels(
            {"grant_type": "refresh_token", "refresh_token": vernieuw, "scope": "offline"})
        self._bewaar(nieuw)
        return nieuw["toegang"]

    # ---------- Cijfers ----------
    async def cijfers(self) -> dict:
        """{'herstel': ..., 'slaap': ..., 'inspanning': ...}; None als WHOOP nog niets heeft."""
        if not self.gekoppeld():
            raise NietGekoppeld("Whoop is not connected. Connect it on the info screen.")
        async with self._slot:
            if not self._cache or self._cache[0] <= time.monotonic():
                try:
                    self._cache = (time.monotonic() + VERS, await self._haal_alles())
                except WhoopFout as fout:
                    self._cache = (time.monotonic() + VERS_NA_FOUT, fout)
            resultaat = self._cache[1]
        if isinstance(resultaat, WhoopFout):
            raise resultaat
        return resultaat

    async def _haal_alles(self) -> dict:
        try:
            async with self._http() as http:
                kop = {"Authorization": f"Bearer {await self._toegang(http)}"}

                async def lijst(pad: str, aantal: int) -> list[dict]:
                    antwoord = await http.get(f"{API}{pad}", params={"limit": aantal}, headers=kop)
                    if antwoord.status_code == 401:
                        raise NietGekoppeld("WHOOP no longer accepts the connection. Connect Whoop again.")
                    if antwoord.status_code == 429:
                        raise WhoopFout("WHOOP is receiving too many requests. Try again in a minute.")
                    antwoord.raise_for_status()
                    return antwoord.json()["records"]

                herstel = await lijst("/v2/recovery", 1)
                slaap = await lijst("/v2/activity/sleep", 5)  # dutjes overslaan
                cyclus = await lijst("/v2/cycle", 1)
            return {
                "herstel": _herstel(herstel[0]) if herstel else None,
                "slaap": next((_slaap(s) for s in slaap if not s.get("nap")), None),
                "inspanning": _inspanning(cyclus[0]) if cyclus else None,
            }
        except (httpx2.HTTPError, ValueError, LookupError, TypeError, AttributeError) as fout:
            log.warning("WHOOP-gegevens ophalen mislukt: %s", type(fout).__name__)
            raise WhoopFout("I could not get your figures from WHOOP. Try again in a minute.") from fout


# ---------- Uit het antwoord van WHOOP ----------
def _score(record: dict) -> dict | None:
    return record.get("score") if record.get("score_state") == "SCORED" else None


def _herstel(r: dict) -> dict | None:
    if not (s := _score(r)):
        return None
    return {"procent": round(s["recovery_score"]), "hartslag": round(s["resting_heart_rate"]),
            "hrv": round(s["hrv_rmssd_milli"]), "dag": _moment(r["created_at"]).date()}


def _slaap(r: dict) -> dict | None:
    if not (s := _score(r)):
        return None
    fasen = s["stage_summary"]
    minuten = round((fasen["total_in_bed_time_milli"] - fasen["total_awake_time_milli"]) / 60000)
    procent = s.get("sleep_performance_percentage")
    return {"minuten": minuten, "procent": None if procent is None else round(procent),
            "dag": _moment(r["end"]).date()}


def _inspanning(r: dict) -> dict | None:
    if not (s := _score(r)):
        return None
    # Een cyclus zonder einde is de dag die nu loopt.
    dag = _moment(r["end"]).date() if r.get("end") else datetime.now().date()
    return {"waarde": round(float(s["strain"]), 1), "dag": dag}


# ---------- Wat Ultron zegt ----------
def _van(dag) -> str:
    return "" if dag == datetime.now().date() else f" (from {dag:%A} {dag.day} {dag:%B})"


NAAM = {"herstel": "recovery", "slaap": "sleep", "inspanning": "strain"}


def zin(soort: str, c: dict | None) -> str:
    """Kort, om te zeggen. De details staan op de kaart, zie details()."""
    if c is None:
        return f"WHOOP has no {NAAM[soort]} score for you yet."
    if soort == "herstel":
        return f"Your recovery is {c['procent']} percent{_van(c['dag'])}."
    if soort == "slaap":
        uren, minuten = divmod(c["minuten"], 60)
        return f"You slept {uren} hours and {minuten} minutes{_van(c['dag'])}."
    return f"Your strain is {c['waarde']} out of 21{_van(c['dag'])}."


def details(soort: str, c: dict) -> list[tuple[str, str]]:
    if soort == "herstel":
        return [("Resting heart rate", f"{c['hartslag']} beats per minute"), ("Heart rate variability", f"{c['hrv']} milliseconds")]
    if soort == "slaap":
        return [("Sleep performance", "No score yet" if c["procent"] is None else f"{c['procent']}%")]
    return [("Strain scale", "0 is a day of rest, 21 is all out")]


def onderwerpen(vraag: str) -> list[str]:
    patronen = {"herstel": r"recover|herstel|hrv|heart rate|hartslag", "slaap": r"sle(?:ep|pt)|slaap|slapen|sliep",
                "inspanning": r"strain|inspanning"}
    return [s for s, p in patronen.items() if re.search(p, vraag, re.I)] or list(patronen)


def meters(cijfers: dict) -> list[dict]:
    nu = datetime.now().date()

    def naam(tekst, c):
        return tekst if not c or c["dag"] == nu else f"{tekst} {c['dag']:%d-%m}"

    h, s, i = cijfers["herstel"], cijfers["slaap"], cijfers["inspanning"]
    regels = []
    if h:
        stand = GOED if h["procent"] >= 67 else LET_OP if h["procent"] >= 34 else FOUT
        regels.append(regel(naam("Recovery", h), f"{h['procent']}%", stand, deel=h["procent"]))
    else:
        regels.append(regel("Recovery", "No score yet"))
    if s and s["procent"] is not None:
        regels.append(regel(naam("Sleep", s), f"{s['procent']}%", deel=s["procent"]))
    else:
        regels.append(regel("Sleep", "No score yet"))
    if i:
        regels.append(regel(naam("Strain", i), str(i["waarde"]), deel=round(i["waarde"] / 21 * 100)))
    else:
        regels.append(regel("Strain", "No score yet"))
    return regels


def pagina(tekst: str, status: int = 200) -> HTMLResponse:
    # Alleen vaste teksten: niets uit het adres komt op de pagina.
    return HTMLResponse(f'<!doctype html><meta charset="utf-8"><title>Whoop</title><p>{tekst}</p>'
                        '<p><a href="/">Back to Ultron</a></p>', status)


def start(jarvis, transport=None) -> None:
    inst, app = jarvis.instellingen, jarvis.app
    w = jarvis.whoop = Whoop(
        inst.datamap / "whoop.json", inst.geheim("WHOOP_CLIENT_ID"), inst.geheim("WHOOP_CLIENT_SECRET"),
        inst.tekst("whoop", "terugadres"), transport)

    async def lees(vraag: str) -> str:
        try:
            cijfers = await w.cijfers()
        except WhoopFout as fout:
            return str(fout)
        gevraagd = onderwerpen(vraag)
        delen = [zin(s, cijfers[s]) for s in gevraagd]
        if len(gevraagd) > 2 and all(cijfers[s] for s in gevraagd):   # alles tegelijk: in één zin
            uren, minuten = divmod(cijfers["slaap"]["minuten"], 60)
            delen = [f"Recovery {cijfers['herstel']['procent']} percent, strain {cijfers['inspanning']['waarde']}, "
                     f"and you slept {uren} hours and {minuten} minutes."]
        if EERDER.search(vraag):
            delen.insert(0, "I can only read your latest figures for now.")
        if WAAROM.search(vraag):
            delen.append("I only report the figures; I do not give health advice.")
        regels = [r for s in gevraagd if cijfers[s] for r in details(s, cijfers[s])]
        if not regels:
            return NietBewaren(" ".join(delen), NIET_BEWAARD)
        dagen = [(NAAM[s].capitalize(), f"{cijfers[s]['dag']:%A} {cijfers[s]['dag'].day} {cijfers[s]['dag']:%B}") for s in gevraagd if cijfers[s]]
        return Kaart(" ".join(delen), "Whoop", "Your latest figures", regels, dagen, bewaar=NIET_BEWAARD)

    async def brief(nu: datetime):
        """Alleen cijfers van vandaag. `prive`: ze komen niet in het gesprek en niet bij het AI-model."""
        from modules.briefing import Deel
        if not w.gekoppeld():
            return None
        try:
            cijfers = await w.cijfers()
        except WhoopFout:
            return Deel(regels=[("Whoop", "Could not be reached just now")])
        vandaag = {s: c for s in ("slaap", "herstel") if (c := cijfers[s]) and c["dag"] == nu.date()}
        if not vandaag:
            return Deel("WHOOP has no sleep for last night yet.")
        zinnen = []
        if s := vandaag.get("slaap"):
            uren, minuten = divmod(s["minuten"], 60)
            zinnen.append(f"you slept {uren} hours and {minuten} minutes")
        if h := vandaag.get("herstel"):
            zinnen.append(f"your recovery is {h['procent']} percent")
        zin_ = ", and ".join(zinnen)
        return Deel(zin_[0].upper() + zin_[1:] + ".", [r for s, c in vandaag.items() for r in details(s, c)], prive=True)

    jarvis.brief_delen["whoop"] = (10, brief)

    async def ontkoppel() -> str:
        if not w.gekoppeld():
            return "Whoop is not connected."
        await w.ontkoppel()
        return "Done. I disconnected Whoop."

    def direct(berichten: list[dict]):
        vraag = berichten[-1]["content"]
        if ONTKOPPEL.search(vraag):
            return ontkoppel()
        if VRAAG.search(vraag) and not ADVIESVRAAG.search(vraag):
            return lees(vraag)
        return None

    jarvis.agenten["whoop"] = Agent(
        label="Whoop",
        kan='Whoop figures, read only: "What is my recovery?", "How did I sleep?", "What is my strain?"',
        direct=direct,
        functies=[Functie("read_whoop", "the user asks how well they themselves slept or recovered, or for their strain or heart figures",
                          lambda v: None if ADVIESVRAAG.search(v.vraag) else lees(v.vraag))],
    )

    async def info_paneel():
        def scherm(regels):
            return paneel("Whoop", regels, vorm="meters", agent=True)

        if not w.ingesteld():
            return scherm([regel("Keys missing", "Put WHOOP_CLIENT_ID and WHOOP_CLIENT_SECRET in .env "
                                 "and start Ultron again")])
        if w.gekoppeld():
            try:
                return scherm(meters(await w.cijfers()))
            except NietGekoppeld:
                pass  # hieronder opnieuw koppelen
            except WhoopFout:
                return scherm([regel("Whoop cannot be reached right now", "Try again shortly", LET_OP)])
        return scherm([regel("Connect Whoop", "Click here and allow access", LET_OP, link=KOPPEL)])

    jarvis.panelen["whoop"] = info_paneel

    @app.get(KOPPEL)
    def begin():
        if not w.ingesteld():
            return pagina("First put WHOOP_CLIENT_ID and WHOOP_CLIENT_SECRET in .env and start Ultron again.", 400)
        return RedirectResponse(w.inlogadres(), 302)

    # Zonder login: de browser stuurt de cookie niet mee als je van WHOOP terugkomt.
    # De eenmalige state bewijst dat jij het koppelen zelf bent begonnen.
    @app.get("/api/whoop/callback")
    async def terug(code: str = "", state: str = ""):
        if not w.state_klopt(state):
            return pagina("This connection request has expired. Click Connect Whoop in Ultron again.", 400)
        if not code:
            return pagina("Whoop is not connected: WHOOP did not give permission. Check that your app has the permissions "
                          "read:recovery, read:sleep and read:cycles.", 400)
        try:
            await w.koppel(code)
        except WhoopFout:
            return pagina("Connecting failed. Check the keys in .env and the redirect URL "
                          "in your WHOOP app, and try again.", 502)
        return pagina("Whoop is connected.")
