#!/bin/bash
# Step 6 presentation renders of the finished avatar: turnaround, expression, pose, range-of-motion and hand-gesture
# sheets, a hero shot and the square thumbnail that export.py embeds in both VRM files.
# Every render goes through v3/tools/render.py with studio lighting and settled spring bones (hair, skirt).
# v3 copy of tools/final_renders.sh.
# Run from anywhere: bash v3/tools/final_renders.sh [v3/work/s6_vrm0.blend] [v3/out/renders]
set -e
cd "$(dirname "$0")/../.."
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
SOURCE=${1:-v3/work/s6_vrm0.blend}
OUT=${2:-v3/out/renders}
mkdir -p "$OUT/tiles"

render() {  # render NAME VIEW [render.py flags...]
    "$BLENDER" -b "$SOURCE" -P v3/tools/render.py -- "$OUT/tiles/$1.png" "$2" --eevee --studio "${@:3}" \
        | grep -q RENDERED || { echo "render failed: $1" >&2; exit 1; }
}

turnaround=()
for view in front three side backthree back; do
    render "turn_$view" "$view" --pose=apose --springs=150 --expression=neutral
    turnaround+=("$view=$OUT/tiles/turn_$view.png")
done
python3 v3/tools/sheet.py "$OUT/turnaround.png" "${turnaround[@]}" --height=1300

expressions=()
for expression in neutral happy angry sad relaxed surprised aa ih ou ee oh blink blink_left mouthLeft mouthRight \
                  Blush Pout Smug Panic Fangs EyesX Tears Sweat CatMouth WavyMouth Flustered Crying Embarrassed; do
    render "expression_$expression" face --pose=idle --springs=120 "--expression=$expression"
    expressions+=("$expression=$OUT/tiles/expression_$expression.png")
done
python3 v3/tools/sheet.py "$OUT/expressions.png" "${expressions[@]}" --height=700 --columns=7

poses=()
for pose in idle wave armsup forward lookleft sit; do
    render "pose_$pose" three "--pose=$pose" --springs=150 --expression=neutral
    poses+=("$pose=$OUT/tiles/pose_$pose.png")
done
python3 v3/tools/sheet.py "$OUT/poses.png" "${poses[@]}" --height=1300

bash v3/tools/rom_sheet.sh "$SOURCE" "$OUT/range_of_motion"
rm -f "$OUT/range_of_motion"/*.log
cp v3/review/s5_hands/sheet_one_hand.png "$OUT/hand_gestures_one_hand.png"
cp v3/review/s5_hands/sheet_two_hands.png "$OUT/hand_gestures_two_hands.png"

render hero three --pose=idle --springs=150 --expression=relaxed
cp "$OUT/tiles/hero.png" "$OUT/hero.png"
# square portrait for VRM apps' model pickers (v3/tools/export.py embeds it as the VRM thumbnail)
render thumbnail face --pose=idle --springs=120 --expression=happy
python3 -c "from PIL import Image; Image.open('$OUT/tiles/thumbnail.png').convert('RGB').resize((1024, 1024), Image.LANCZOS).save('$OUT/thumbnail.png')"
echo "FINAL renders in $OUT"
