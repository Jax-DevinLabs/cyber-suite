# -*- coding: utf-8 -*-
"""_vec_tank_sim.py —— bikini v2 矢量引擎无头仿真：40s 抓 8 帧拼图 + 逻辑/性能自检。

用法: python _vec_tank_sim.py [out.png]
检查项:
  A. 帧耗时 median / p90 / max
  B. 游动生物位置越界 / 静止（速度=0）检测
  C. 气泡数量（常驻 8 + 爆发上限）
  D. 画面统计：非黑像素数、纯白饱和像素(0xFFFF)、各帧像素变化量（帧间差异）
  E. 指令链路：feed / add fish / add jelly / add whale / tap / reset 不报错且生效
产出：device/docs/ref/bikini/vec_tank_sim.png（4x2 拼图，2x 放大）
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.abspath(os.path.join(HERE, "..", "firmware"))
if not os.path.isdir(FW):
    FW = r"D:\projeck_work\cyber-suite\device\firmware"
OUT = r"D:\projeck_work\cyber-suite\device\docs\ref\bikini\blit_tank_sim.png"
if len(sys.argv) > 1:
    OUT = sys.argv[1]
sys.path.insert(0, FW)
sys.path.insert(0, os.path.join(FW, "themes", "bikini"))
os.chdir(FW)

from core.canvas import Canvas
from themes.bikini import theme
from PIL import Image

cv = Canvas(240, 240)


class _FakeApi:
    cv = cv

    def get(self, k, d=None):
        return d

    def set(self, k, v):
        pass

    def emit(self, *a):
        pass


TH = theme.Theme(_FakeApi())
TH.setup({})
print("sprites loaded:", theme._SPR is not None, " sprites:", len(theme.SPRITES))
W, H = cv.w, cv.h

# 指令时间表（验证互动链路）
CMDS = [
    (8.0, {"t": "feed"}),
    (12.0, {"t": "add", "kind": "fish"}),
    (13.0, {"t": "add", "kind": "jelly"}),
    (14.0, {"t": "add", "kind": "whale"}),
    (18.5, {"t": "tap"}),
    (30.5, {"t": "reset"}),
]

t = 0.0
DT = 1.0 / 15.0
TOTAL = 40.0
shots = [1.0, 6.0, 11.0, 16.0, 21.0, 26.0, 31.0, 36.0]
ci = 0
shots_done = {}
frame_ms = []
prev_buf = None
diff_frames = []       # 相邻帧像素变化数
nonblack = {}          # shot -> 非黑像素
white_max = 0
oob = 0
feed_seen = 0
bub_max = 0
bub_min = 999
swim_hist = {}         # idx/kind -> [(x,y,dirn,ph)]
errors = []


def px_stats(buf):
    nb = 0
    wh = 0
    d = 0
    pb = prev_buf
    for i in range(0, len(buf), 2):
        hi = buf[i]
        lo = buf[i + 1]
        if hi or lo:
            nb += 1
            if hi == 0xFF and lo == 0xFF:
                wh += 1
        if pb is not None and (pb[i] != hi or pb[i + 1] != lo):
            d += 1
    return nb, wh, d


n_frames = 0
while t < TOTAL:
    while ci < len(CMDS) and t >= CMDS[ci][0]:
        try:
            TH.command(CMDS[ci][1])
        except Exception as e:
            errors.append("cmd %r: %r" % (CMDS[ci][1], e))
        ci += 1
    t0 = time.perf_counter()
    try:
        TH.update(DT * 1000.0)
        TH.draw(cv)
    except Exception as e:
        import traceback
        traceback.print_exc()
        errors.append("frame t=%.2f: %r" % (t, e))
        break
    frame_ms.append((time.perf_counter() - t0) * 1000.0)
    t += DT
    n_frames += 1
    buf = cv.buf
    nb, wh, d = px_stats(buf)
    prev_buf = bytes(buf)
    if wh > white_max:
        white_max = wh
    if n_frames > 3:
        diff_frames.append(d)
    # 生物越界 & 记录轨迹
    for s in TH.swimmers:
        if s.x < 2 or s.x > W - 2 or s.y < 2 or s.y > H - 2:
            oob += 1
        key = "%d:%s" % (s.idx, s.kind)
        swim_hist.setdefault(key, []).append((s.x, s.y, s.dirn, s.ph))
    feed_seen = max(feed_seen, len(theme.FOODS))
    nbub = len(theme.BUBBLES)
    if nbub > bub_max:
        bub_max = nbub
    if nbub < bub_min:
        bub_min = nbub
    for sh in shots:
        if sh not in shots_done and abs(t - sh) < DT * 0.5:
            shots_done[sh] = (bytes(buf), nb, wh, [(s.kind, round(s.x, 1), round(s.y, 1), s.dirn) for s in TH.swimmers])

fm = sorted(frame_ms)
print("frames=%d  err=%d" % (n_frames, len(errors)))
for e in errors[:6]:
    print("  ERR", e)
print("frame ms: median %.2f  p90 %.2f  max %.2f" % (fm[len(fm) // 2], fm[int(len(fm) * 0.9)], fm[-1]))
print("oob points: %d   feed_max=%d   bubbles base=[%d..%d] max=%d" % (oob, feed_seen, bub_min, bub_max, bub_max))
print("white(0xFFFF) max px: %d" % white_max)
print("frame diff px: min=%d median=%d max=%d" % (min(diff_frames), sorted(diff_frames)[len(diff_frames) // 2], max(diff_frames)))
print("swimmers seen:")
for key in sorted(swim_hist):
    h = swim_hist[key]
    xs = [p[0] for p in h]
    ys = [p[1] for p in h]
    dn = set(p[2] for p in h)
    ph = h[-1][3] - h[0][3]
    print("  %-10s x[%.0f..%.0f] y[%.0f..%.0f] dirn=%s dphase=%.1f" %
          (key, min(xs), max(xs), min(ys), max(ys), sorted(dn), ph))
for sh in shots:
    if sh in shots_done:
        b, nb, wh, sw = shots_done[sh]
        print("  shot t=%4.1f nonblack=%6d white=%d  %s" % (sh, nb, wh, " ".join("%s(%.0f,%.0f,%+d)" % s for s in sw)))

# 拼图 4x2
cell, gap, cols = 2, 6, 4
grid = Image.new("RGB", ((W * cell + gap) * cols + gap, (H * cell + gap) * 2 + gap), (8, 8, 20))
for si, sh in enumerate(shots):
    if sh not in shots_done:
        continue
    buf = shots_done[sh][0]
    im = Image.new("RGB", (W, H), (0, 0, 0))
    px = im.load()
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 2
            v = (buf[i] << 8) | buf[i + 1]
            if v:
                r = ((v >> 11) & 0x1F) << 3
                g = ((v >> 5) & 0x3F) << 2
                b = (v & 0x1F) << 3
                px[x, y] = (max(r, 6), max(g, 6), max(b, 8))
            else:
                px[x, y] = (4, 4, 8)
    big = im.resize((W * cell, H * cell), Image.NEAREST)
    gx = gap + (si % cols) * (W * cell + gap)
    gy = gap + (si // cols) * (H * cell + gap)
    grid.paste(big, (gx, gy))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
grid.save(OUT)
print("saved:", OUT)
ok = len(errors) == 0 and fm[len(fm) // 2] <= 15.0 and oob == 0
print("VERIFY:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
