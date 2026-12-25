#!/bin/zsh
# Double-click this file to run all automatic tests.
cd "${0:A:h}" && .venv/bin/python -m pytest -q
