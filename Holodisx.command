#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/python || ! -x vendor/rayink/core/target/release/rayink-core || ! -f bin/libholodisx.dylib ]]; then
    ./Setup.command
fi
exec .venv/bin/python -m holodisx.server --port 0 --open
