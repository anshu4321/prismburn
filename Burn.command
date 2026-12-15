#!/bin/zsh
set -eu
cd "${0:A:h}"
exec /usr/bin/caffeinate -im .venv/bin/python -m holodisx.record burn
