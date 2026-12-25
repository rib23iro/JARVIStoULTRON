#!/bin/zsh
# Dubbelklik op dit bestand om Ultron te starten.
cd "${0:A:h}" || exit 1

if [[ ! -x .venv/bin/python ]]; then
  echo "Eerste keer: Ultron wordt klaargezet..."
  python3 -m venv .venv || { echo "Python 3 ontbreekt. Installeer het via python.org."; exit 1; }
fi
if ! cmp -s requirements.txt .venv/geinstalleerd.txt; then
  echo "Onderdelen installeren..."
  .venv/bin/python -m pip install -q -r requirements.txt || { echo "Installeren mislukt. Heb je internet?"; exit 1; }
  cp requirements.txt .venv/geinstalleerd.txt
fi
if [[ ! -f .env ]]; then
  cp .env.voorbeeld .env
fi
chmod 600 .env

.venv/bin/python wachtwoord.py --alleen-eerste-keer || exit 1

.venv/bin/python stem_model.py

poort=$(sed -n 's/^poort *= *//p' config/instellingen.ini)
( sleep 3; open "http://localhost:${poort:-8000}" ) &

# caffeinate houdt je Mac wakker zolang Ultron draait en de lader erin zit.
caffeinate -s .venv/bin/python server.py
