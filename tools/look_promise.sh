#!/usr/bin/env bash
# The check behind the promise `character-look-v2` (library/promises.json). It RENDERS, then measures:
#   1. the ronin, four views, flat and lit      -> shape, red, fold attribute, cavity light, eyes
#   2. frame 110 of sword-mocap, the film path  -> luma 1% < 10, median 30-70, 95% >= 195
# About two minutes on four cores. Exit 1 if any line is on the wrong side.
set -euo pipefail
cd "$(dirname "$0")/.."
B=${BLENDER:-/opt/blender-dl/blender-4.5.16-linux-x64/blender}
[ -x "$B" ] || B=$(command -v blender)
O=output/look
mkdir -p $O
nice -n 10 "$B" -b -t 2 -P blender/check_look.py -- --recipe library/character-recipes/ronin-reference.json --out $O/ronin > $O/ronin.log 2>&1
[ -f output/sword-mocap.timeline.json ] || node tools/timeline.mjs film/sword-mocap.json > /dev/null
rm -rf $O/frame
nice -n 10 "$B" -b -t 2 -P blender/film_modular.py -- --film sword-mocap --frames 110-110 --res 360x640 --out $O/frame > $O/frame.log 2>&1
python3 -W ignore tools/look_check.py $O/ronin --gate --sheet $O/ronin-sheet.png --frame $O/frame/f0111.png
test -f docs/CHARACTER-LOOK-V2.md
