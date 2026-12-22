#!/bin/sh
# font.sh: build the 64-column probe font (readback/mkfont2.py) into out/probe64.woff2
set -e; cd "$(dirname "$0")"; mkdir -p out; cd out
[ -f probe64.woff2 ] || python3 ../../../readback/mkfont2.py 64 probe64.woff2
