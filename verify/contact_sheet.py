"""Contact sheets of batch_shots.py screenshots: one row per try, without | with, labelled.

usage: python -I contact_sheet.py <results.json> <out prefix> [diff|same|all] [rows per sheet]
"""
import json
import os
import sys

from PIL import Image, ImageDraw

results = json.load(open(sys.argv[1], encoding="utf-8"))
prefix, which = sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "all"
per = int(sys.argv[4]) if len(sys.argv) > 4 else 8
W, H, LABEL = 320, 200, 18
rows = []
for port_id, result in results.items():
    tries = [t for t in result["tries"] if t.get("shots")]
    if which == "diff":
        tries = [t for t in tries if t.get("differs")]
    elif which == "same":
        tries = [] if any(t.get("differs") for t in result["tries"]) else tries[-1:]
    rows += [(port_id, t) for t in tries]
for n in range(0, len(rows), per):
    chunk = rows[n:n + per]
    sheet = Image.new("RGB", (2 * W + 10, len(chunk) * (H + LABEL)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (port_id, t) in enumerate(chunk):
        y = i * (H + LABEL)
        draw.text((4, y + 3), f"{port_id}  [{t['recipe']}]  without | with", fill="black")
        for col, kind in enumerate(("without", "with")):
            shot = next((s for s in t["shots"] if s.endswith(f"-{kind}.png")), None)
            if shot and os.path.exists(shot):
                im = Image.open(shot).convert("RGB")
                im.thumbnail((W, H))
                sheet.paste(im, (col * (W + 10), y + LABEL))
            else:
                draw.text((col * (W + 10) + 10, y + LABEL + 90), "(no window)", fill="red")
    sheet.save(f"{prefix}-{n // per + 1}.png")
    print(f"{prefix}-{n // per + 1}.png", len(chunk))
