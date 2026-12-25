#!/bin/zsh
# Double-click this file to start Ultron.
cd "${0:A:h}" || exit 1

if [[ ! -x .venv/bin/python ]]; then
  echo "First time: setting up Ultron..."
  python3 -m venv .venv || { echo "Python 3 is missing. Install it from python.org."; exit 1; }
fi
if ! cmp -s requirements.txt .venv/geinstalleerd.txt; then
  echo "Installing parts..."
  .venv/bin/python -m pip install -q -r requirements.txt || { echo "Installing failed. Are you online?"; exit 1; }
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

# caffeinate keeps your Mac awake while Ultron runs and the charger is plugged in.
caffeinate -s .venv/bin/python server.py
