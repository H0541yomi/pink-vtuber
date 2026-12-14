#!/bin/bash
# Step 5.4 range-of-motion sheet: render every test pose of render.py with the springs settled, from the front three
# quarter and the back three quarter, and tile them into OUTDIR/rom_sheet_*.png for review.
# Run: bash v3/tools/rom_sheet.sh BLEND OUTDIR
set -e
cd "$(dirname "$0")/../.."
blender=/Applications/Blender.app/Contents/MacOS/Blender
blend=$1; outdir=$2; mkdir -p "$outdir"
poses="idle armsup forward armsback crossed elbows wave wrists wristtwist fist spread bendforward bendback bendside
twist lookleft lookright lookup lookdown sit stride highknee squat kneel crosslegs"
jobs=0
for pose in $poses; do
  for view in three backthree; do
    "$blender" -b "$blend" -P v3/tools/render.py -- "$outdir/${pose}_$view.png" $view --pose=$pose --springs=90 \
      --eevee > "$outdir/${pose}_$view.log" 2>&1 &
    jobs=$((jobs + 1)); if (( jobs % 4 == 0 )); then wait; fi
  done
done
wait
entries=(); for pose in $poses; do entries+=("$pose=$outdir/${pose}_three.png" "$pose back=$outdir/${pose}_backthree.png"); done
python3 v3/tools/sheet.py "$outdir/rom_sheet_1.png" "${entries[@]:0:16}" --height=700 --columns=8
python3 v3/tools/sheet.py "$outdir/rom_sheet_2.png" "${entries[@]:16:16}" --height=700 --columns=8
python3 v3/tools/sheet.py "$outdir/rom_sheet_3.png" "${entries[@]:32:18}" --height=700 --columns=9
grep -L RENDERED "$outdir"/*.log || true
