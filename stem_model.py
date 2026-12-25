"""Haalt het gratis spraakmodel (Whisper, ongeveer 150 MB) één keer op. Gebruikt door start.command."""

import hashlib
import sys
from pathlib import Path

import httpx2

from kern.instellingen import InstellingFout, Instellingen

ADRES = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin"
CONTROLE = "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe"


def main() -> None:
    inst = Instellingen(Path(__file__).resolve().parent)
    doel = inst.datamap / "modellen" / "ggml-base.bin"
    if doel.exists() or not inst.aan("modules", "stem"):
        return
    print("Downloading the speech model, once only (150 MB)...")
    doel.parent.mkdir(parents=True, exist_ok=True)
    tijdelijk = doel.with_suffix(".bezig")
    controle = hashlib.sha256()
    with httpx2.stream("GET", ADRES, follow_redirects=True, timeout=60) as r, tijdelijk.open("wb") as f:
        r.raise_for_status()
        for stuk in r.iter_bytes():
            controle.update(stuk)
            f.write(stuk)
    if controle.hexdigest() != CONTROLE:
        tijdelijk.unlink()
        sys.exit("The speech model arrived damaged and was not used.")
    tijdelijk.replace(doel)


if __name__ == "__main__":
    try:
        main()
    except (httpx2.HTTPError, OSError, InstellingFout) as fout:
        sys.exit(f"Downloading the speech model failed ({fout}). Typing works; talking does not yet.")
