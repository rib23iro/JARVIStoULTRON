"""Stelt het Ultron-wachtwoord in of wijzigt het. Alle apparaten worden dan uitgelogd."""

import getpass
import sys
from pathlib import Path

from kern.jarvis import bouw


def main() -> None:
    login = bouw(Path(__file__).resolve().parent).login
    if "--alleen-eerste-keer" in sys.argv and login.heeft_wachtwoord():
        return
    print("\nKies een wachtwoord voor Ultron (minstens 10 tekens).")
    print("Tijdens het typen zie je niets verschijnen. Dat hoort zo.\n")
    while True:
        een = getpass.getpass("Nieuw wachtwoord: ")
        if een != getpass.getpass("Nog een keer:     "):
            print("Dat was niet twee keer hetzelfde. Probeer het opnieuw.\n")
            continue
        try:
            login.stel_wachtwoord_in(een)
        except ValueError as fout:
            print(f"{fout}\n")
            continue
        print("\nHet wachtwoord is ingesteld.")
        return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nGestopt. Er is niets gewijzigd.")
