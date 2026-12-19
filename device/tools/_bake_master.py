# -*- coding: utf-8 -*-
"""_bake_master.py —— 通用母版 1:1 无损烘焙（支持动态区掩码）。
母版 PNG(240x240) → 整帧 RGB565（黑=0，其余原色直转，无缩放/色相/边缘/封顶）
→ <name>.bin（115200B，像素坐标=屏幕坐标）。
可选 dynamic_boxes：[(x0,y0,x1,y1), ...] 动态区（允许光效覆盖，不参与像素验收）；
其余母版非黑像素 = 锁死区（必须逐字节一致）。临时脚本。"""
import os, sys
from PIL import Image

BASE = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha"
OUT = r"D:/projeck_work/cyber-suite/device/firmware/themes"
W = H = 240

# 主题 → (母版文件名, 输出主题目录, 动态区 boxes)
JOBS = {
    "dunhuang_buddha": ("buddha_dunhuang_240.png", "dunhuang_buddha",
                        []),                    # 佛陀：光效只写纯黑区，非黑像素全锁死
    "incense": ("incense_dunhuang_240.png", "incense",
                [(88, 43, 152, 105)]),          # 烧香：炉口+火焰背光区为动态区（插香/青烟）
    "shrine": ("dunhuang_shrine_240.png", "dunhuang_shrine",
               [(95, 112, 145, 172)]),          # 同屏佛龛：香炉上方通道（插香/青烟）
}


def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def bake(src, dst, boxes):
    im = Image.open(src).convert("RGB")
    assert im.size == (W, H), im.size
    px = im.load()
    blob = bytearray()
    locked_n = dyn_n = 0
    for y in range(H):
        for x in range(W):
            r, g, b = px[x, y]
            v = 0 if (r or g or b) == 0 else rgb565(r, g, b)
            blob.append(v >> 8)
            blob.append(v & 0xFF)
            if v:
                if any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes):
                    dyn_n += 1
                else:
                    locked_n += 1
    with open(dst, "wb") as f:
        f.write(blob)
    print(os.path.basename(dst), len(blob), "bytes; locked px", locked_n, "dynamic px", dyn_n)


if __name__ == "__main__":
    names = sys.argv[1:] or list(JOBS)
    for n in names:
        src, theme, boxes = JOBS[n]
        d = os.path.join(OUT, theme)
        os.makedirs(d, exist_ok=True)
        bake(os.path.join(BASE, src), os.path.join(d, "master.bin"), boxes)
