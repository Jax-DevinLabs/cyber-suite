# -*- coding: utf-8 -*-
"""preview_ray.py —— 把烘好的 12 个鳐鱼 bin 解码拼图，肉眼验证尾鞭波浪效果。
临时调试脚本，验证完可删。"""
import json
import os
import struct

from PIL import Image

OUT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
                                   "firmware", "themes", "neon"))
sz = json.load(open(os.path.join(OUT, "sizes.json")))
w, h = sz["w"], sz["h"]

names = ["ray_a_t0", "ray_a_t1", "ray_b_t0", "ray_b_t1", "ray_c_t0", "ray_c_t1"]
cell = 4      # 放大倍数
gap = 8
grid = Image.new("RGB", ((w * cell + gap) * 3 + gap, (h * cell + gap) * 2 + gap),
                 (10, 10, 24))
for i, name in enumerate(names):
    raw = open(os.path.join(OUT, name + ".bin"), "rb").read()
    im = Image.new("RGB", (w, h), (0, 0, 0))
    px = im.load()
    for y in range(h):
        for x in range(w):
            hi, lo = raw[(y * w + x) * 2], raw[(y * w + x) * 2 + 1]
            v = (hi << 8) | lo
            r = ((v >> 11) & 0x1F) << 3
            g = ((v >> 5) & 0x3F) << 2
            b = (v & 0x1F) << 3
            px[x, y] = (r, g, b)
    big = im.resize((w * cell, h * cell), Image.NEAREST)
    gx = gap + (i % 3) * (w * cell + gap)
    gy = gap + (i // 3) * (h * cell + gap)
    grid.paste(big, (gx, gy))
p = os.path.join(os.path.dirname(__file__), "_ray_preview.png")
grid.save(p)
print("saved:", p)
