#!/bin/bash
# Look renders and the eight-light face-shading test for one .blend (HANDOFF section 7), as one contact sheet.
# Usage: bash v3/tools/light_test.sh MODEL.blend OUT_DIR [extra render.py flags, e.g. --pose=apose]
set -e
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
SOURCE=$1; OUT=$2; shift 2
mkdir -p "$OUT/tiles"
render() {  # render NAME VIEW [flags...]
    "$BLENDER" -b "$SOURCE" -P v3/tools/render.py -- "$OUT/tiles/$1.png" "$2" --eevee "${@:3}" | grep -q RENDERED \
        || { echo "render failed: $1" >&2; exit 1; }
}
looks=()
for view in front three side face facethree faceside; do
    render "look_$view" "$view" "$@" &
    looks+=("$view=$OUT/tiles/look_$view.png")
done
wait
lights=()
# sun directions (from the model toward the light): azimuth every 45 degrees at 35 degrees elevation, front first
for entry in "front:0,-1,0.7" "front_left:0.71,-0.71,0.7" "left:1,0,0.7" "back_left:0.71,0.71,0.7" \
             "back:0,1,0.7" "back_right:-0.71,0.71,0.7" "right:-1,0,0.7" "front_right:-0.71,-0.71,0.7"; do
    name=${entry%%:*}; direction=${entry##*:}
    render "light_$name" facethree "--sun=$direction" "$@" &
    lights+=("$name=$OUT/tiles/light_$name.png")
done
wait
python3 v3/tools/sheet.py "$OUT/look.png" "${looks[@]:0:3}" --height=900 >/dev/null
python3 v3/tools/sheet.py "$OUT/look_face.png" "${looks[@]:3:3}" --height=700 >/dev/null
python3 v3/tools/sheet.py "$OUT/eight_light.png" "${lights[@]}" --height=500 --columns=4 >/dev/null
echo "LIGHT TEST done: $OUT/look.png $OUT/look_face.png $OUT/eight_light.png"
