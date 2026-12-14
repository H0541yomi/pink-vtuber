"""Tile check renders into one labeled contact sheet, so a reviewer looks at one image instead of many.

Run: python3 tools/sheet.py OUT.png [LABEL=]IMAGE ... [--height=900] [--columns=N]
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

arguments = [argument for argument in sys.argv[1:] if not argument.startswith("--")]
options = dict(argument[2:].split("=", 1) for argument in sys.argv[1:] if argument.startswith("--") and "=" in argument)
output_path, entries = arguments[0], arguments[1:]
tile_height = int(options.get("height", 900))
columns = int(options.get("columns", len(entries)))
tiles = []
for entry in entries:
    label, path = entry.rsplit("=", 1) if "=" in entry and not os.path.exists(entry) else (os.path.basename(entry), entry)
    image = Image.open(path).convert("RGBA")
    background = Image.new("RGBA", image.size, (255, 255, 255, 255))
    image = Image.alpha_composite(background, image).convert("RGB")
    tiles.append((label, image.resize((max(1, round(image.width * tile_height / image.height)), tile_height))))
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 32)
except OSError:
    font = ImageFont.load_default()
gap, header = 16, 48
rows = [tiles[index:index + columns] for index in range(0, len(tiles), columns)]
width = max(sum(tile.width for _, tile in row) + gap * (len(row) + 1) for row in rows)
sheet = Image.new("RGB", (width, len(rows) * (tile_height + header + gap) + gap), "white")
draw = ImageDraw.Draw(sheet)
y = gap
for row in rows:
    x = gap
    for label, tile in row:
        draw.text((x, y + 6), label, fill=(25, 25, 25), font=font)
        sheet.paste(tile, (x, y + header))
        x += tile.width + gap
    y += tile_height + header + gap
sheet.save(output_path)
print("SHEET", output_path, sheet.size)
