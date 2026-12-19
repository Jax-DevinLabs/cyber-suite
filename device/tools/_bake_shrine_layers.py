# -*- coding: utf-8 -*-
"""_bake_shrine_layers.py —— 敦煌佛龛分层烘焙 v5。
层1 佛陀：buddha_full_240.png → bbox 裁剪 → 烘焙期缩 0.75 → buddha.bin（上移摆放）
层2 香炉：burner_small_240.png → bbox 裁剪 → 烘焙期缩到 48px → burner.bin（居中贴底）
层3 香/烟/涟漪：程序化，只在香炉炉口上方动态区。
关键：缩放只在烘焙期做一次，运行时 1:1 blit，屏幕字节 == bin 字节（保真）。
构图：佛全身像上部居中（bbox 120×171，x60 y2），香炉 48×42 正中央贴底（x96 y185），
两者不重叠。临时脚本。"""
import os, json
from PIL import Image

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha"
OUT = r"D:/projeck_work/cyber-suite/device/firmware/themes/dunhuang_shrine"
W = H = 240
BUDDHA_SCALE = 0.75
BURNER_W = 48


def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def bake_sprite(src, out_name, scale=None, target_w=None):
    im = Image.open(src).convert("RGB")
    p = im.load()
    xs = []; ys = []
    for y in range(H):
        for x in range(W):
            r, g, b = p[x, y]
            if r or g or b:
                xs.append(x); ys.append(y)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    crop = im.crop((x0, y0, x1 + 1, y1 + 1))
    cw, ch = crop.size
    if target_w:
        nw = target_w
        nh = max(1, int(ch * target_w / cw + 0.5))
    else:
        nw = max(1, int(cw * scale + 0.5))
        nh = max(1, int(ch * scale + 0.5))
    crop = crop.resize((nw, nh), Image.LANCZOS)
    q = crop.load()
    blob = bytearray()
    for y in range(nh):
        for x in range(nw):
            r, g, b = q[x, y]
            v = 0 if (r or g or b) == 0 else rgb565(r, g, b)
            blob.append(v >> 8); blob.append(v & 0xFF)
    with open(os.path.join(OUT, out_name), "wb") as f:
        f.write(blob)
    print(out_name, len(blob), "bytes,", nw, "x", nh, "bbox", (x0, y0, x1, y1))
    return nw, nh


def main():
    bw, bh = bake_sprite(os.path.join(BASE, "buddha_full_240.png"), "buddha.bin", scale=BUDDHA_SCALE)
    rw, rh = bake_sprite(os.path.join(BASE, "burner_small_240.png"), "burner.bin", target_w=BURNER_W)
    # 炉口在香炉精灵内的 y：原 240 画布炉口 y≈99，按裁剪+缩放比例换算
    orig = Image.open(os.path.join(BASE, "burner_small_240.png")).convert("RGB")
    p = orig.load()
    xs = []; ys = []
    for y in range(H):
        for x in range(W):
            if any(p[x, y]):
                xs.append(x); ys.append(y)
    oy0, oy1 = min(ys), max(ys)
    ox0, ox1 = min(xs), max(xs)
    mouth = int((99 - oy0) * rh / (oy1 - oy0 + 1))
    meta = {"buddha": [bw, bh], "burner": [rw, rh], "mouth_y": mouth}
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(meta, f)
    print("meta:", meta)


if __name__ == "__main__":
    main()
