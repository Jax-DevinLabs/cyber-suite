# -*- coding: utf-8 -*-
"""6 种近档精灵的展示图（每种单独一条，2x3 排布，含亮边）"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "device", "firmware", "core"))
sys.path.insert(0, os.path.join(ROOT, "device", "firmware", "themes", "aquarium"))

from canvas import Canvas
import near_sprites as NS

W, H = 240, 240
cv = Canvas(W, H)
POS = [(52, 52), (160, 52), (52, 122), (160, 122), (52, 192), (160, 192)]
KIDS = ("neon", "rummy", "cardinal", "zebra", "wcm", "pea")

for (cx, cy), kid in zip(POS, KIDS):
    rows = NS.NEAR[kid]
    pal = NS.palette(cv, kid)
    x0 = cx - len(rows[0]) // 2
    y0 = cy - len(rows) // 2
    for ry, row in enumerate(rows):
        for rx, ch in enumerate(row):
            if ch == " ":
                continue
            cv.glow(x0 + rx, y0 + ry, pal[ch], pal["h"])
    for ry, row in enumerate(rows):
        for rx, ch in enumerate(row):
            if ch not in ("d", "f", "l"):
                continue
            edge = (ry == 0 or rows[ry - 1][rx] == " " or
                    rx == 0 or row[rx - 1] == " ")
            if edge:
                cv.px(x0 + rx, y0 + ry, pal["edge"])

from PIL import Image, ImageDraw
sw = bytearray(len(cv.buf))
sw[0::2] = cv.buf[1::2]
sw[1::2] = cv.buf[0::2]
im = Image.frombuffer("RGB", (W, H), bytes(sw), "raw", "BGR;16", 0, 1)
big = im.resize((1440, 1440), Image.NEAREST)
d = ImageDraw.Draw(big)
for (cx, cy), kid in zip(POS, KIDS):
    d.text((cx * 6 - 30, cy * 6 - 44), kid, fill=(120, 160, 190))
out = os.path.join(ROOT, "out", "near_sprites_showcase.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
big.save(out)
print("saved", out)
