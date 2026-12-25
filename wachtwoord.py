"""Stelt het Ultron-wachtwoord in of wijzigt het. Alle apparaten worden dan uitgelogd."""

import getpass
import sys
from pathlib import Path

from kern.jarvis import bouw


def main() -> None:
    login = bouw(Path(__file__).resolve().parent).login
    if "--alleen-eerste-keer" in sys.argv and login.heeft_wachtwoord():
        return
    print("\nChoose a password for Ultron (at least 10 characters).")
    print("Nothing appears while you type. That is normal.\n")
    while True:
        een = getpass.getpass("New password: ")
        if een != getpass.getpass("Once more:    "):
            print("Those two did not match. Try again.\n")
            continue
        try:
            login.stel_wachtwoord_in(een)
        except ValueError as fout:
            print(f"{fout}\n")
            continue
        print("\nThe password has been set.")
        return


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped. Nothing was changed.")
