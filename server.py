"""Start Ultron. Gewoon gebruik: dubbelklik op start.command."""

import ipaddress
import logging
import socket
import sys
from pathlib import Path

import uvicorn

from kern.instellingen import InstellingFout
from kern.jarvis import bouw

BASISMAP = Path(__file__).resolve().parent


def veilig_adres(adres: str) -> str:
    """Alleen deze computer zelf. Toegang van buiten loopt via Tailscale Serve."""
    try:
        if ipaddress.ip_address(adres).is_loopback:
            return adres
    except ValueError:
        pass
    raise InstellingFout(
        f"The server address '{adres}' was refused: Ultron only listens on 127.0.0.1. "
        "Use Tailscale Serve for access from your phone."
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    try:
        jarvis = bouw(BASISMAP)
        adres = veilig_adres(jarvis.instellingen.tekst("server", "adres"))
        poort = jarvis.instellingen.getal("server", "poort")
    except (InstellingFout, RuntimeError) as fout:
        sys.exit(f"\nUltron cannot start: {fout}\n")
    if not jarvis.login.heeft_wachtwoord():
        sys.exit("\nSet a password first: start Ultron with start.command.\n")
    with socket.socket() as proef:
        if proef.connect_ex((adres, poort)) == 0:
            sys.exit(f"\nPort {poort} is already in use. Is Ultron maybe already running in another window?\n")
    print(f"\n  Ultron is running at  http://localhost:{poort}")
    print("  Leave this window open. To stop: press Control + C.\n")
    uvicorn.run(jarvis.app, host=adres, port=poort, log_level="warning", timeout_graceful_shutdown=3)


if __name__ == "__main__":
    main()
