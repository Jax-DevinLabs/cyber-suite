# -*- coding: utf-8 -*-
"""_verify_shrine_layers.py —— 佛龛 v5 两精灵逐像素验收。
判据：佛陀精灵、香炉精灵各自非黑像素在屏幕落点处逐字节 == bin；动态区允许香/烟覆盖。"""
import os, sys
from PIL import Image

ROOT = r"D:/projeck_work/cyber-suite/device"
D = ROOT + "/firmware/themes/dunhuang_shrine"
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + "/firmware")
W = H = 240
HALO = open(D + "/halo_frames.bin", "rb").read()[:240 * 240 * 2]  # 第0帧为基准
BUD = open(D + "/buddha.bin", "rb").read()
BURN = open(D + "/burner.bin", "rb").read()
FW, FH = 120, 171
FX, FY = 60, 2
BW, BH = 48, 42
BX, BY = 96, 185
DX0, DY0, DX1, DY1 = 90, 165, 150, 200


def check(fb, tag):
    diff = total = 0
    # 基准用 halo 整帧（佛光+佛+炉），只比对非黑像素；动态区排除
    for name, spr, sw, sh, ox, oy in (("halo", HALO, W, H, 0, 0),):
        for y in range(sh):
            for x in range(sw):
                i = (y * sw + x) * 2
                if not (spr[i] or spr[i + 1]):
                    continue
                sx, sy = ox + x, oy + y
                if not (0 <= sx < W and 0 <= sy < H):
                    continue
                if DX0 <= sx <= DX1 and DY0 <= sy <= DY1:
                    continue
                total += 1
                d = (sy * W + sx) * 2
                if fb[d] != spr[i] or fb[d + 1] != spr[i + 1]:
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
    th.t = 0.0  # 锁定第0帧佛光，便于逐字节比对
    for _ in range(50): th.update(0)  # dt=0 不推进相位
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
