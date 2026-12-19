# -*- coding: utf-8 -*-
"""_verify_master.py —— 母版复刻主题 100% 像素复刻验收。
判据：PC 模拟器渲染一帧 → 母版非黑区（master[i]!=0）逐字节与渲染 fb 比对，
diff 必须为 0；黑区允许光效层改动。同时输出统计与可视化对照图。
用法: python tools/_verify_master.py [board_frame.png]
  board_frame.png 可选：真机 /api/frame 抓帧，同样逐字节比对主体区。"""
import os, sys
from PIL import Image

ROOT = r"D:/projeck_work/cyber-suite/device"
sys.path.insert(0, ROOT)
sys.path.insert(0, ROOT + "/firmware")
sys.path.insert(0, ROOT + "/firmware/themes/cyber_buddha")

MASTER = ROOT + "/firmware/themes/" + (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].endswith(".png") else "cyber_buddha") + "/master.bin"
W = H = 240
master = open(MASTER, "rb").read()
assert len(master) == W * H * 2


def check(fb, tag):
    """fb: bytearray(RGB565 大端, 115200B)。只比对母版非黑区。"""
    diff = 0
    total = 0
    first = []
    for i in range(0, len(master), 2):
        if master[i] or master[i + 1]:
            total += 1
            if fb[i] != master[i] or fb[i + 1] != master[i + 1]:
                diff += 1
                if len(first) < 5:
                    first.append((i // 2 % W, i // 2 // W,
                                  (master[i] << 8) | master[i + 1],
                                  (fb[i] << 8) | fb[i + 1]))
    print("%s: subject px %d, diff %d (%.4f%%), first %s" %
          (tag, total, diff, 100.0 * diff / max(1, total), first))
    return diff == 0


def to_png(fb, path):
    out = bytearray(W * H * 3)
    for i in range(W * H):
        v = (fb[i * 2] << 8) | fb[i * 2 + 1]
        out[i * 3] = ((v >> 11) & 31) * 255 // 31
        out[i * 3 + 1] = ((v >> 5) & 63) * 255 // 63
        out[i * 3 + 2] = (v & 31) * 255 // 31
    Image.frombytes("RGB", (W, H), bytes(out)).save(path)


def main():
    # ---- PC 模拟器渲染 ----
    import importlib.util
    spec = importlib.util.spec_from_file_location("buddha", ROOT + "/firmware/themes/" + (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].endswith(".png") else "cyber_buddha") + "/theme.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class Canvas:
        def __init__(self):
            self.buf = bytearray(W * H * 2)
        def clear(self, c):
            self.buf[:] = bytes([c >> 8, c & 0xFF]) * (W * H)
        def rgb(self, r, g, b):
            return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        def circle(self, x, y, r, c):
            pass
        def line(self, x0, y0, x1, y1, c):
            pass

    class Api:
        def __init__(self):
            self.cv = Canvas()
        def tint(self, c, k):
            return c

    api = Api()
    th = mod.Theme(api)
    th.setup({})
    th.update(16)
    th.draw(api.cv)
    ok = check(api.cv.buf, "PC sim")
    to_png(api.cv.buf, r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha/verify_master_pc.png")
    # ---- 真机帧（可选）----
    if len(sys.argv) > 1 and sys.argv[1].endswith(".png"):
        im = Image.open(sys.argv[1]).convert("RGB").resize((W, H))
        px = im.load()
        fb = bytearray(W * H * 2)
        for y in range(H):
            for x in range(W):
                r, g, b = px[x, y]
                v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
                i = (y * W + x) * 2
                fb[i] = v >> 8
                fb[i + 1] = v & 0xFF
        ok = check(fb, "board") and ok
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
