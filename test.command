#!/bin/zsh
# Dubbelklik op dit bestand om alle automatische tests te draaien.
cd "${0:A:h}" && .venv/bin/python -m pytest -q
