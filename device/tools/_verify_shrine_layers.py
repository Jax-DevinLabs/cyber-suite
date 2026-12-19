# -*- coding: utf-8 -*-
"""_verify_shrine_layers.py —— 分层佛龛逐像素验收。
判据：佛陀层非黑像素、香炉层非黑像素（在其摆放矩形内）渲染后逐字节 == bin；
动态区 (96,140)-(144,178) 允许香/烟覆盖；佛陀层黑区允许佛光粒子。"""
import os, sys
from PIL import Image

ROOT = r"D:/projeck_work/cyber-suite/device"
D = ROOT + "/firmware/themes/dunhuang_shrine"
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + "/firmware")
W = H = 240
BG = open(D + "/bg.bin", "rb").read()
BURN = open(D + "/burner.bin", "rb").read()
BW, BH = 48, 42
BX, BY = 176, 196
DX0, DY0, DX1, DY1 = 182, 178, 218, 208


def check(fb, tag):
    diff = total = 0
    for i in range(0, len(BG), 2):
        p = i // 2; x, y = p % W, p // W
        covered = (BX <= x < BX + BW and BY <= y < BY + BH)  # 香炉前景覆盖区
        if (BG[i] or BG[i + 1]) and not covered and not (DX0 <= x <= DX1 and DY0 <= y <= DY1):
            total += 1
            if fb[i] != BG[i] or fb[i + 1] != BG[i + 1]:
                diff += 1
    # 香炉层：摆放矩形内、非黑、且不在动态区
    for y in range(BH):
        for x in range(BW):
            i = (y * BW + x) * 2
            sx, sy = BX + x, BY + y
            if (BURN[i] or BURN[i + 1]) and not (DX0 <= sx <= DX1 and DY0 <= sy <= DY1):
                total += 1
                d = (sy * W + sx) * 2
                if fb[d] != BURN[i] or fb[d + 1] != BURN[i + 1]:
                    diff += 1
    print("%s: locked px %d, diff %d (%.4f%%)" % (tag, total, diff, 100.0 * diff / max(1, total)))
    return diff == 0


def main():
    import importlib.util
    spec = importlib.util.spec_from_file_location("shrine", D + "/theme.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    class Canvas:
        def __init__(self): self.buf = bytearray(W * H * 2)
        def clear(self, c): self.buf[:] = bytes([c >> 8, c & 0xFF]) * (W * H)
        def rgb(self, r, g, b): return 0
        def line(self, *a): pass
    class Api:
        def __init__(self): self.cv = Canvas()
    api = Api(); th = mod.Theme(api); th.setup({})
    for _ in range(50): th.update(16)
    th.draw(api.cv)
    ok = check(api.cv.buf, "PC sim")
    out = bytearray(W * H * 3)
    for i in range(W * H):
        v = (api.cv.buf[i * 2] << 8) | api.cv.buf[i * 2 + 1]
        out[i * 3] = ((v >> 11) & 31) * 255 // 31
        out[i * 3 + 1] = ((v >> 5) & 63) * 255 // 63
        out[i * 3 + 2] = (v & 31) * 255 // 31
    p = r"C:/Users/q1372/WorkBuddy/2026-12-11-11-43-28/_待删除/cyber_buddha/verify_shrine_layers.png"
    Image.frombytes("RGB", (W, H), bytes(out)).resize((720, 720), Image.NEAREST).save(p)
    print("RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
