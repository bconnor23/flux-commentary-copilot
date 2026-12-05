"""Render an actual CLI execution transcript for README screenshots.

Requires Pillow (python -m pip install pillow). Run from the repository root.
The workbook screenshots are local XLSX renders made with the build environment's
spreadsheet renderer; this script refreshes the portable terminal capture.
"""
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
command = [sys.executable, "-m", "flux.cli", "analyze", "samples/Synthetic industrial P&L.csv",
           "--current", "2026-10", "--prior", "2026-09", "--output", "outputs"]
run = subprocess.run(command, cwd=root, text=True, capture_output=True, check=True)
font_paths = ["/System/Library/Fonts/Menlo.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
font_path = next((p for p in font_paths if Path(p).exists()), None)
font = ImageFont.truetype(font_path, 23) if font_path else ImageFont.load_default()
small = ImageFont.truetype(font_path, 19) if font_path else ImageFont.load_default()
image = Image.new("RGB", (1400, 460), "#F5F7FA")
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((24, 24, 1376, 436), radius=18, fill="#12283E")
for x, color in [(58, "#F3837A"), (84, "#EFC36D"), (110, "#55C99E")]:
    draw.ellipse((x, 50, x + 13, 63), fill=color)
draw.text((150, 43), "FLUX / RULES-ONLY ANALYSIS", fill="#ABC2D6", font=small)
lines = ["$ flux analyze 'samples/Synthetic industrial P&L.csv' \\",
         "    --current 2026-10 --prior 2026-09 --output outputs", ""] + run.stdout.strip().splitlines()
for i, line in enumerate(lines):
    draw.text((57, 108 + i * 42), line, fill="#65D9C8" if i < 2 else "#F1F5FA", font=font)
draw.text((57, 390), "SYNTHETIC DATA  /  NO API KEY  /  NO NETWORK REQUEST", fill="#ABC2D6", font=small)
destination = root / "docs" / "CLI run.png"
image.save(destination)
print(destination)
