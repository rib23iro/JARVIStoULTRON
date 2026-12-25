"""Login: één wachtwoord voor Ultron. Dit onderdeel is met opzet niet uit te zetten.

- Het wachtwoord zelf wordt nergens bewaard, alleen een onomkeerbare afdruk (scrypt).
- Alles onder /api/ is dicht zonder login, behalve de adressen in OPENBAAR.
- Verzoeken vanaf andere websites of onbekende namen worden geweigerd.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

COOKIE = "jarvis_sessie"
# /api/whoop/callback controleert zelf een eenmalige code, zie modules/whoop.py.
OPENBAAR = {"/api/login", "/api/ingelogd", "/api/whoop/callback"}
MIN_LENGTE = 10

STRUCTUUR = [
    [
        "CREATE TABLE login_wachtwoord (id INTEGER PRIMARY KEY CHECK (id = 1), zout BLOB NOT NULL, afdruk BLOB NOT NULL)",
        "CREATE TABLE login_sessies (sleutel TEXT PRIMARY KEY, verloopt REAL NOT NULL)",
        "CREATE TABLE login_pogingen (tijd REAL NOT NULL)",
    ]
]


def _afdruk(wachtwoord: str, zout: bytes) -> bytes:
    return hashlib.scrypt(
        wachtwoord.encode(), salt=zout, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024
    )


def _sleutel(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Login:
    def __init__(self, opslag, dagen: int, max_pogingen: int, blokkade_minuten: int):
        self.opslag = opslag
        self.duur = dagen * 86400
        self.max_pogingen = max(1, max_pogingen)
        self.blokkade = blokkade_minuten * 60
        self._slot = threading.Lock()  # pogingen één voor één, zodat de rem niet te omzeilen is
        opslag.structuur("login", STRUCTUUR)

    def heeft_wachtwoord(self) -> bool:
        with self.opslag.verbinding() as db:
            return db.execute("SELECT 1 FROM login_wachtwoord").fetchone() is not None

    def stel_wachtwoord_in(self, wachtwoord: str) -> None:
        """Nieuw wachtwoord. Alle apparaten worden meteen uitgelogd."""
        if len(wachtwoord) < MIN_LENGTE:
            raise ValueError(f"Choose a password of at least {MIN_LENGTE} characters.")
        zout = os.urandom(16)
        with self.opslag.verbinding() as db:
            db.execute("DELETE FROM login_sessies")
            db.execute("DELETE FROM login_pogingen")
            db.execute(
                "INSERT OR REPLACE INTO login_wachtwoord VALUES (1, ?, ?)",
                (zout, _afdruk(wachtwoord, zout)),
            )

    def wachttijd(self) -> int:
        """Aantal seconden dat inloggen nog geblokkeerd is (0 = niet geblokkeerd)."""
        nu = time.time()
        with self.opslag.verbinding() as db:
            db.execute("DELETE FROM login_pogingen WHERE tijd < ?", (nu - self.blokkade,))
            tijden = [r["tijd"] for r in db.execute("SELECT tijd FROM login_pogingen ORDER BY tijd DESC")]
        if len(tijden) < self.max_pogingen:
            return 0
        return max(1, int(tijden[0] + self.blokkade - nu))

    def log_in(self, wachtwoord: str) -> tuple[str | None, int]:
        """Geeft (token, 0) als het klopt, anders (None, wachttijd in seconden)."""
        with self._slot:
            if wacht := self.wachttijd():
                return None, wacht
            with self.opslag.verbinding() as db:
                rij = db.execute("SELECT zout, afdruk FROM login_wachtwoord").fetchone()
            if rij is None or not hmac.compare_digest(_afdruk(wachtwoord, rij["zout"]), rij["afdruk"]):
                with self.opslag.verbinding() as db:
                    db.execute("INSERT INTO login_pogingen VALUES (?)", (time.time(),))
                return None, self.wachttijd()
            token = secrets.token_urlsafe(32)
            with self.opslag.verbinding() as db:
                db.execute("DELETE FROM login_pogingen")
                db.execute("DELETE FROM login_sessies WHERE verloopt < ?", (time.time(),))
                db.execute(
                    "INSERT INTO login_sessies VALUES (?, ?)", (_sleutel(token), time.time() + self.duur)
                )
            return token, 0

    def is_geldig(self, token: str | None) -> bool:
        if not token:
            return False
        with self.opslag.verbinding() as db:
            return db.execute(
                "SELECT 1 FROM login_sessies WHERE sleutel = ? AND verloopt > ?",
                (_sleutel(token), time.time()),
            ).fetchone() is not None

    def log_uit(self, token: str | None) -> None:
        if token:
            with self.opslag.verbinding() as db:
                db.execute("DELETE FROM login_sessies WHERE sleutel = ?", (_sleutel(token),))


class LoginVerzoek(BaseModel):
    wachtwoord: str = Field(max_length=500)


def start(jarvis) -> None:
    inst = jarvis.instellingen
    login = jarvis.login = Login(
        jarvis.opslag,
        inst.getal("login", "dagen_ingelogd"),
        inst.getal("login", "max_pogingen"),
        inst.getal("login", "blokkade_minuten"),
    )
    namen = {n.lower() for n in inst.lijst("server", "toegestane_namen")}

    @jarvis.app.middleware("http")
    async def bewaker(request: Request, verder):
        host = request.headers.get("host", "").lower()
        if (urlsplit(f"//{host}").hostname or "") not in namen:
            return JSONResponse({"fout": "This name is not listed in toegestane_namen."}, 403)
        if request.method not in ("GET", "HEAD"):
            herkomst = request.headers.get("origin")
            if herkomst and urlsplit(herkomst).netloc.lower() != host:
                return JSONResponse({"fout": "Request from another website refused."}, 403)
        pad = request.url.path
        if pad.startswith("/api/") and pad not in OPENBAAR:
            if not login.is_geldig(request.cookies.get(COOKIE)):
                return JSONResponse({"fout": "Log in first."}, 401)
        antwoord = await verder(request)
        # Gesprekken nooit bewaren; de pagina zelf altijd op een nieuwe versie controleren.
        antwoord.headers["Cache-Control"] = "no-store" if pad.startswith("/api/") else "no-cache"
        antwoord.headers["X-Content-Type-Options"] = "nosniff"
        antwoord.headers["Referrer-Policy"] = "no-referrer"
        antwoord.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return antwoord

    @jarvis.app.get("/api/ingelogd")
    def ingelogd(request: Request):
        return {"ingelogd": login.is_geldig(request.cookies.get(COOKIE))}

    @jarvis.app.post("/api/login")
    def inloggen(verzoek: LoginVerzoek, request: Request, response: Response):
        token, wacht = login.log_in(verzoek.wachtwoord)
        if token is None:
            if wacht:
                minuten = -(-wacht // 60)
                return JSONResponse(
                    {"fout": f"Too many wrong attempts. Try again in {minuten} min."}, 429
                )
            return JSONResponse({"fout": "That password is not correct."}, 401)
        # Via Tailscale (HTTPS) mag de cookie alleen versleuteld verstuurd worden.
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(
            COOKIE, token, max_age=login.duur, httponly=True, secure=https, samesite="strict"
        )
        return {"ingelogd": True}

    @jarvis.app.post("/api/uitloggen")
    def uitloggen(request: Request, response: Response):
        login.log_uit(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE)
        return {"ingelogd": False}
