"""Zit je achter je Mac? Kijkt alleen hoe lang geleden de laatste toets of muisbeweging was, niet wát je deed."""

import re
import subprocess


def _ioreg(*wat: str) -> str:
    try:
        return subprocess.run(["/usr/sbin/ioreg", *wat, "-d", "1"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def aanwezig(binnen: float = 60) -> bool:
    """Net nog iets aangeraakt, en het scherm is niet vergrendeld. Weet hij het niet, dan is het nee."""
    m = re.search(r'"HIDIdleTime" = (\d+)', _ioreg("-rn", "IOHIDSystem"))
    if not m or int(m[1]) / 1e9 >= binnen:
        return False
    return not re.search(r'"(?:IOConsoleLocked|CGSSessionScreenIsLocked)"\s*=\s*Yes', _ioreg("-n", "Root"))
