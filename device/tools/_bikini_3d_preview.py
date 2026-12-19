# -*- coding: utf-8 -*-
"""临时预览：立体鲸鲨翻滚 + 实心发光角色 + 3D 河豚。输出 docs/ref/bikini/3d_preview.png"""
import importlib.util
import os
import sys
import time
from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
VEC = os.path.join(ROOT, "device", "firmware", "themes", "bikini", "vec_bikini.py")
OUT = os.path.join(ROOT, "docs", "ref", "bikini", "3d_preview.png")

spec = importlib.util.spec_from_file_location("vec_bikini", VEC)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

BG = v._rgb(6, 12, 24)
stats = {"white": 0, "calls": 0, "tmax": 0.0, "tsum": 0.0}


def newbuf():
    return bytearray([BG >> 8, BG & 0xFF] * (240 * 240))


def check(buf, name):
    bad = sum(1 for i in range(0, len(buf), 2) if buf[i] == 0xFF and buf[i + 1] == 0xFF)
    stats["white"] += bad
    if bad:
        print("PURE WHITE", name, bad)


def draw(fn, phase, ox=120, oy=120, s=1.0, dirn=1, buf=None):
    buf = buf if buf is not None else newbuf()
    t = time.perf_counter()
    fn(buf, 240, ox, oy, s, phase, dirn)
    dt = time.perf_counter() - t
    stats["calls"] += 1
    stats["tmax"] = max(stats["tmax"], dt)
    stats["tsum"] += dt
    check(buf, fn.__name__)
    return buf


def toimg(buf):
    px = bytearray(240 * 240 * 3)
    for i in range(240 * 240):
        hi = buf[2 * i]; lo = buf[2 * i + 1]
        px[3 * i] = ((hi >> 3) & 31) * 255 // 31
        px[3 * i + 1] = (((hi & 7) << 3) | (lo >> 5)) * 255 // 63
        px[3 * i + 2] = (lo & 31) * 255 // 31
    return Image.frombytes("RGB", (240, 240), bytes(px))


def crop_center(im, w, h):
    return im.crop((120 - w // 2, 120 - h // 2, 120 + w // 2, 120 + h // 2))


# ---- 鲸鲨 8 个 phase（横排，含不同俯仰/滚转）----
whales = []
for k in range(8):
    ph = k * 3.141592653589793 / 4
    whales.append(crop_center(toimg(draw(v.draw_manta, ph)), 116, 84))

# ---- 三个角色各 4 帧 ----
chars = {}
for name, fn, cw, ch in (("sb", v.draw_spongebob, 62, 82),
                         ("pj", v.draw_patrick, 62, 82),
                         ("pf", v.draw_puffer, 50, 50)):
    chars[name] = [crop_center(toimg(draw(fn, k * 3.141592653589793 / 2)), cw, ch)
                   for k in range(4)]

# ---- 合成小样 ----
scene = newbuf()
ph = 1.1
v.draw_jelly(scene, 240, 55, 160, 1.0, ph + 1)
v.draw_fish(scene, 240, 62, 78, 1.0, ph, 1)
v.draw_fish(scene, 240, 45, 105, 0.8, ph + 1.4, -1)
v.draw_manta(scene, 240, 128, 70, 0.92, ph, -1)
v.draw_puffer(scene, 240, 196, 62, 0.95, ph + 0.7)
v.draw_spongebob(scene, 240, 103, 178, 1.0, ph)
v.draw_patrick(scene, 240, 152, 176, 1.0, ph + 0.5)
v.draw_weed(scene, 240, 212, 232, 1.0, ph)
v.draw_weed(scene, 240, 226, 236, 0.8, ph + 1.2)
check(scene, "scene")
comp = toimg(scene)

# ---- 拼版 ----
W = 8 * 116
H = 84 + 3 * 82 + 240 + 76
out = Image.new("RGB", (W, H), (10, 12, 18))
d = ImageDraw.Draw(out)
d.text((6, 4), "WHALE SHARK 3D ROLL  8 phases (roll 0..2pi + pitch)", fill=(120, 240, 255))
for k, im in enumerate(whales):
    out.paste(im, (k * 116, 20))
    d.text((k * 116 + 3, 104), "p%d" % k, fill=(150, 180, 200))
y = 120
for key, label in (("sb", "SPONGEBOB solid"), ("pj", "PATRICK solid"), ("pf", "PUFFER 3D spin")):
    d.text((6, y), label, fill=(255, 220, 120))
    for k, im in enumerate(chars[key]):
        out.paste(im, (k * 62 + 20, y + 14))
    y += 82
d.text((6, y), "COMPOSITE SAMPLE", fill=(120, 240, 255))
out.paste(comp, (W - 240, y + 14))
out.save(OUT)
print("saved", OUT)
print("frames=%d  avg=%.2fms  max=%.2fms  pure_white=%d" %
      (stats["calls"], stats["tsum"] / stats["calls"] * 1000,
       stats["tmax"] * 1000, stats["white"]))
