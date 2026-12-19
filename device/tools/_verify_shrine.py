# -*- coding: utf-8 -*-
"""_verify_shrine.py —— 敦煌佛龛主题逐像素验收。
判据：母版非黑像素、且不在拱门动态区 (100,125)-(140,155) 内的像素 = 锁死区，
渲染后必须逐字节 == 母版；动态区允许香/烟覆盖。"""
import os, sys
from PIL import Image

ROOT = r"D:/projeck_work/cyber-suite/device"
sys.path.insert(0, ROOT)
sys.path.insert(0, ROOT + "/firmware")
sys.path.insert(0, ROOT + "/firmware/themes/dunhuang_shrine")
MASTER = ROOT + "/firmware/themes/dunhuang_shrine/master.bin"
W = H = 240
DX0, DY0, DX1, DY1 = 100, 125, 140, 155
master = open(MASTER, "rb").read()


def check(fb, tag):
    diff = 0
    total = 0
    for i in range(0, len(master), 2):
        p = i // 2
        x, y = p % W, p // W
        if (master[i] or master[i + 1]) and not (DX0 <= x <= DX1 and DY0 <= y <= DY1):
            total += 1
            if fb[i] != master[i] or fb[i + 1] != master[i + 1]:
                diff += 1
    print("%s: locked px %d, diff %d (%.4f%%)" % (tag, total, diff, 100.0 * diff / max(1, total)))
    return diff == 0


def main():
    import importlib.util
    spec = importlib.util.spec_from_file_location("shrine", ROOT + "/firmware/themes/dunhuang_shrine/theme.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class Canvas:
        def __init__(self):
            self.buf = bytearray(W * H * 2)
        def clear(self, c):
            self.buf[:] = bytes([c >> 8, c & 0xFF]) * (W * H)
        def rgb(self, r, g, b):
            return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        def line(self, *a):
            pass

    class Api:
        def __init__(self):
            self.cv = Canvas()

    api = Api()
    th = mod.Theme(api)
    th.setup({})
    # 跑几帧让香/烟进入动态区
    for _ in range(30):
        th.update(16)
    th.draw(api.cv)
    ok = check(api.cv.buf, "PC sim")
    # 可视化
    out = bytearray(W * H * 3)
    for i in range(W * H):
        v = (api.cv.buf[i * 2] << 8) | api.cv.buf[i * 2 + 1]
        out[i * 3] = ((v >> 11) & 31) * 255 // 31
        out[i * 3 + 1] = ((v >> 5) & 63) * 255 // 63
        out[i * 3 + 2] = (v & 31) * 255 // 31
    p = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha/verify_shrine_pc.png"
    Image.frombytes("RGB", (W, H), bytes(out)).save(p)
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
