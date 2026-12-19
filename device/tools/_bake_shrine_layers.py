# -*- coding: utf-8 -*-
"""_bake_shrine_layers.py —— 敦煌佛龛 B 方案分层烘焙。
层1 佛陀：buddha_close_240.png → bg.bin 整帧 240×240（1:1，黑=0）
层2 香炉：burner_small_240.png → bbox 裁剪 → 烘焙期缩到 90px 宽 → burner.bin + 尺寸
层3 香/烟/涟漪：程序化，只画在香炉炉口上方的动态区。
关键：缩放只在烘焙期做一次，运行时 1:1 blit，屏幕像素逐字节等于 bin（保真契约成立）。
临时脚本。"""
import os
from PIL import Image

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha"
OUT = r"D:/projeck_work/cyber-suite/device/firmware/themes/dunhuang_shrine"
W = H = 240
BURNER_W = 60          # 香炉在最终画面的宽度（前景再缩小，拉开与佛陀层次）


def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def main():
    # ---- 层1：佛陀整帧 ----
    im = Image.open(os.path.join(BASE, "buddha_close_240.png")).convert("RGB")
    px = im.load()
    bg = bytearray()
    for y in range(H):
        for x in range(W):
            r, g, b = px[x, y]
            v = 0 if (r or g or b) == 0 else rgb565(r, g, b)
            bg.append(v >> 8); bg.append(v & 0xFF)
    with open(os.path.join(OUT, "bg.bin"), "wb") as f:
        f.write(bg)
    print("bg.bin:", len(bg), "bytes")

    # ---- 层2：香炉 bbox 裁剪 + 烘焙期缩放 ----
    im2 = Image.open(os.path.join(BASE, "burner_small_240.png")).convert("RGB")
    a = im2.load()
    xs = []; ys = []
    for y in range(H):
        for x in range(W):
            r, g, b = a[x, y]
            if r or g or b:
                xs.append(x); ys.append(y)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    crop = im2.crop((x0, y0, x1 + 1, y1 + 1))
    cw, ch = crop.size
    scale = BURNER_W / cw
    nw, nh = BURNER_W, max(1, int(ch * scale + 0.5))
    crop = crop.resize((nw, nh), Image.LANCZOS)
    p = crop.load()
    burn = bytearray()
    for y in range(nh):
        for x in range(nw):
            r, g, b = p[x, y]
            v = 0 if (r or g or b) == 0 else rgb565(r, g, b)
            burn.append(v >> 8); burn.append(v & 0xFF)
    with open(os.path.join(OUT, "burner.bin"), "wb") as f:
        f.write(burn)
    # 炉口在香炉精灵内的 y：原图炉口 y≈99(240画布)，裁剪后 y=99-y0，缩放后 ×scale
    mouth_y = int((99 - y0) * scale)
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        f.write('{"burner": [%d, %d], "mouth_y": %d}' % (nw, nh, mouth_y))
    print("burner.bin:", len(burn), "bytes, size", nw, "x", nh, "mouth_y", mouth_y)


if __name__ == "__main__":
    main()
