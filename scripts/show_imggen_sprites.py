# -*- coding: utf-8 -*-
"""展示 ImageGen 生成的 6 种鱼精灵（放大 8x 并排），用于评审"""
import os
import sys
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "device", "firmware", "themes", "aquarium", "generated"))
from sprites import SPRITES

FISH = ("neon", "cardinal", "rummy", "zebra", "wcm", "pea")
SCALE = 8
PAD = 16

imgs = []
for name in FISH:
    sp = SPRITES[name]
    w, h = sp["w"], sp["h"]
    im = Image.new("RGB", (w, h), (0, 0, 0))
    px = im.load()
    for i, c in enumerate(sp["px"]):
        if sp["a"][i]:
            x, y = i % w, i // w
            px[x, y] = ((c >> 8) & 0xF8, (c >> 3) & 0xFC, (c & 0x1F) << 3)
    imgs.append((name, im.resize((w * SCALE, h * SCALE), Image.NEAREST)))

cw = max(im.width for _, im in imgs) + PAD * 2
ch = max(im.height for _, im in imgs) + PAD * 2 + 24
sheet = Image.new("RGB", (cw * 3, ch * 2), (12, 12, 16))
d = ImageDraw.Draw(sheet)
for k, (name, im) in enumerate(imgs):
    x = (k % 3) * cw + PAD
    y = (k // 3) * ch + 24
    d.text((x, y - 16), name, fill=(140, 180, 210))
    sheet.paste(im, (x, y))

out = os.path.join(ROOT, "out", "imggen_sprites.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
sheet.save(out)
print("saved", out, sheet.size)
