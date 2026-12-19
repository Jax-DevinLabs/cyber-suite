# -*- coding: utf-8 -*-
"""_bake_buddha.py —— 赛博佛陀母版 1:1 无损烘焙（样板管线）。
母版 PNG(240x240) → 整帧 RGB565（黑=0，其余原色直转，无缩放/无色相/无封顶）
→ buddha_master.bin（115200 字节，像素坐标 = 屏幕坐标）。
同时生成期望像素 JSON 供逐像素验收。临时脚本。"""
import os
from PIL import Image

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha"
OUT = r"D:/projeck_work/cyber-suite/device/firmware/themes/cyber_buddha"
W = H = 240


def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def main():
    os.makedirs(OUT, exist_ok=True)
    im = Image.open(os.path.join(BASE, "buddha_240.png")).convert("RGB")
    assert im.size == (W, H), im.size
    px = im.load()
    blob = bytearray()
    nonzero = 0
    for y in range(H):
        for x in range(W):
            r, g, b = px[x, y]
            v = 0 if (r or g or b) == 0 else rgb565(r, g, b)
            if v:
                nonzero += 1
            blob.append(v >> 8)
            blob.append(v & 0xFF)
    with open(os.path.join(OUT, "buddha_master.bin"), "wb") as f:
        f.write(blob)
    # 期望像素图（解码回 RGB888，供肉眼/程序复核）
    dec = bytearray(W * H * 3)
    for i in range(W * H):
        v = (blob[i * 2] << 8) | blob[i * 2 + 1]
        dec[i * 3] = ((v >> 11) & 31) * 255 // 31
        dec[i * 3 + 1] = ((v >> 5) & 63) * 255 // 63
        dec[i * 3 + 2] = (v & 31) * 255 // 31
    Image.frombytes("RGB", (W, H), bytes(dec)).save(os.path.join(BASE, "buddha_expected.png"))
    print("bin:", OUT + "/buddha_master.bin", len(blob), "bytes, nonzero px:", nonzero)


if __name__ == "__main__":
    main()
