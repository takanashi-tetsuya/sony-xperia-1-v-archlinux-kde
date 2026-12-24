#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$#" -eq 0 ]; then
    set -- --install
fi
exec python3 -IB ./install.py --download "$@"
