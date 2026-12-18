# -*- coding: utf-8 -*-
"""tools/bake_bikini_sprites.py —— 矢量生物(vec_bikini.py) → 预烘焙精灵帧 bin + 索引

用途：把 7 个 draw_xxx 矢量函数在 PC 上逐帧烘焙成 RGB565 精灵，供 GPU 弱、
纯 Python 实时绘制慢的 ESP32-S3 板用 viper span blit 直接贴图。

格式与 neon / 旧 bikini 的 blit 读取端逐字节兼容：
  bin   = 每帧裁到非黑包围盒后的整块 RGB565 大端字节流(w*h*2 字节, 黑=透明)顺序拼接
  index = key -> (w, h, offset, ax, ay)
          ax/ay = 该帧包围盒在 240x240 烘焙画布内的左上角偏移
          anchor = 画布中心 (120,120)；屏幕定位 px=x-120+ax, py=y-120+ay

key 契约(共 39 帧)：sb/pj 各 2 帧 idle；puffer/jelly 各 4 帧；
  manta 8 帧×双朝向(dirn=±1 真画)；fish 4 帧×双朝向(dirn=±1 真画)；weed 3 帧。
双朝向一律由 draw_xxx(dirn=-1) 真画，绝不程序镜像像素，保证头/鳍朝向正确。

输出：
  firmware/themes/bikini/bikini_sprites.bin
  firmware/themes/bikini/bikini_index.py
  docs/ref/bikini/vector_baked_montage.png
"""
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.normpath(os.path.join(HERE, ".."))
THEME = os.path.join(DEV, "firmware", "themes", "bikini")
MONTAGE = os.path.join(DEV, "docs", "ref", "bikini", "vector_baked_montage.png")
if THEME not in sys.path:
    sys.path.insert(0, THEME)
import vec_bikini as VB

W = H = 240
CX = CY = 120
TAU = 6.283185307179586
WEED_OY = 150          # weed 的 oy 是根部；抬高根部让整株(高≈68)落在画布内


def build_keys():
    """返回 [(key, draw_fn, dirn, phase, oy), ...] 严格 39 项。"""
    k = []
    # sb/pj：2 帧 idle。注意 draw_spongebob 的 bob=sin(phase)，phase=0/π 时
    # 两帧几乎一致(arm_sw 是死变量未参与绘制)，故把相位落在 sin 峰谷使弹动可见。
    k.append(("sb_1_0",  VB.draw_spongebob, 1, math.pi / 2,           CY))
    k.append(("sb_1_1",  VB.draw_spongebob, 1, math.pi / 2 + math.pi, CY))
    k.append(("pj_1_0",  VB.draw_patrick,  1, math.pi / 2,           CY))
    k.append(("pj_1_1",  VB.draw_patrick,  1, math.pi / 2 + math.pi, CY))
    # puffer 4 帧鼓胀浮沉；jelly 4 帧伞脉动+触须行波(不镜像)
    for fr in range(4):
        k.append(("puffer_1_%d" % fr, VB.draw_puffer, 1, TAU * fr / 4, CY))
    for fr in range(4):
        k.append(("jelly_1_%d" % fr, VB.draw_jelly, 1, TAU * fr / 4, CY))
    # manta 8 帧扇翼 × 双朝向(dirn 真画)
    for d in (1, -1):
        for fr in range(8):
            k.append(("manta_%d_%d" % (d, fr), VB.draw_manta, d, TAU * fr / 8, CY))
    # fish 4 帧摆尾 × 双朝向(dirn 真画)
    for d in (1, -1):
        for fr in range(4):
            k.append(("fish_%d_%d" % (d, fr), VB.draw_fish, d, TAU * fr / 4, CY))
    # weed 3 帧摆动，根部 oy=150
    for fr in range(3):
        k.append(("weed_1_%d" % fr, VB.draw_weed, 1, TAU * fr / 3, WEED_OY))
    return k


KEYS = build_keys()


def bake_frame(fn, dirn, phase, oy):
    """在 240x240 画布调 draw_xxx，裁非黑 bbox，返回 (data,w,h,ax,ay,edge,white)。"""
    buf = bytearray(W * H * 2)
    fn(buf, W, CX, oy, 1.0, phase, dirn, None)
    minx = miny = 1 << 30
    maxx = maxy = -1
    edge = False
    for y in range(H):
        row = y * W * 2
        for x in range(W):
            j = row + x * 2
            if buf[j] or buf[j + 1]:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
                if x == 0 or x == W - 1 or y == 0 or y == H - 1:
                    edge = True
    if maxx < 0:
        raise RuntimeError("空帧(全黑)：draw 未落笔")
    w = maxx - minx + 1
    h = maxy - miny + 1
    data = bytearray()
    white = False
    for y in range(miny, maxy + 1):
        s = (y * W + minx) * 2
        e = (y * W + maxx + 1) * 2
        seg = buf[s:e]
        data += seg
        for j in range(0, len(seg), 2):
            if seg[j] == 0xFF and seg[j + 1] == 0xFF:
                white = True
    return bytes(data), w, h, minx, miny, edge, white


# ---------- 逐字节复刻 neon/旧 bikini 的 blit 读取端(用于解码落位验证) ----------
def _fast_blit_add(dst, doff, src, soff, npix):
    for i in range(npix):
        j = i * 2
        vh = src[soff + j]; vl = src[soff + j + 1]
        if vh or vl:
            v = (vh << 8) | vl
            o = (dst[doff + j] << 8) | dst[doff + j + 1]
            r = min(31, ((o >> 11) & 31) + ((v >> 11) & 31))
            g = min(63, ((o >> 5) & 63) + ((v >> 5) & 63))
            b = min(31, (o & 31) + (v & 31))
            nv = (r << 11) | (g << 5) | b
            dst[doff + j] = nv >> 8
            dst[doff + j + 1] = nv & 0xFF


def blit_sprite(fb, mv, info, x, y):
    """逐字节复刻 neon/旧 bikini theme.py 的 blit_sprite(anchor=120,120)。"""
    w, h, off, bx, by = info
    x = int(x) - CX + bx
    y = int(y) - CY + by
    sx0 = sy0 = 0
    if x < 0: sx0 = -x; x = 0
    if y < 0: sy0 = -y; y = 0
    w2 = min(w - sx0, W - x)
    h2 = min(h - sy0, H - y)
    if w2 <= 0 or h2 <= 0:
        return
    row = W * 2
    drow0 = y * row + x * 2
    srow0 = off + sy0 * w * 2 + sx0 * 2
    for r in range(h2):
        _fast_blit_add(fb, drow0 + r * row, mv, srow0 + r * w * 2, w2)


def fb_bbox(fb):
    minx = miny = 1 << 30
    maxx = maxy = -1
    for y in range(H):
        row = y * W * 2
        for x in range(W):
            j = row + x * 2
            if fb[j] or fb[j + 1]:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
    return minx, miny, maxx, maxy


def frame_image(blob, w, h, off):
    """从 bin 按 (w,h,off) 解码单帧 RGB565 → RGB PIL 图。"""
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        row = off + y * w * 2
        for x in range(w):
            j = row + x * 2
            v = (blob[j] << 8) | blob[j + 1]
            px[x, y] = (((v >> 11) & 0x1F) << 3,
                        ((v >> 5) & 0x3F) << 2,
                        (v & 0x1F) << 3)
    return im


GROUPS = [
    ("spongebob",   ["sb_1_0", "sb_1_1"]),
    ("patrick",     ["pj_1_0", "pj_1_1"]),
    ("puffer",      ["puffer_1_%d" % i for i in range(4)]),
    ("jelly",       ["jelly_1_%d" % i for i in range(4)]),
    ("manta dir=+1", ["manta_1_%d" % i for i in range(8)]),
    ("manta dir=-1", ["manta_-1_%d" % i for i in range(8)]),
    ("fish dir=+1",  ["fish_1_%d" % i for i in range(4)]),
    ("fish dir=-1",  ["fish_-1_%d" % i for i in range(4)]),
    ("weed",        ["weed_1_%d" % i for i in range(3)]),
]


def make_montage(index, blob):
    cell = 112
    label_w = 120
    max_cols = max(len(keys) for _, keys in GROUPS)
    Wm = label_w + max_cols * cell + 12
    Hm = len(GROUPS) * (cell + 22) + 34
    M = Image.new("RGB", (Wm, Hm), (10, 10, 14))
    dr = ImageDraw.Draw(M)
    dr.text((6, 6), "vector-baked sprites decode check (%d frames, bin %.1f KB, neon viper-blit path)"
            % (len(index), len(blob) / 1024.0), fill=(150, 220, 180))
    y0 = 26
    for gi, (gname, keys) in enumerate(GROUPS):
        gy = y0 + gi * (cell + 22)
        dr.text((6, gy + cell // 2), gname, fill=(235, 238, 248))
        for ci, key in enumerate(keys):
            w, h, off, ax, ay = index[key]
            im = frame_image(blob, w, h, off)
            sc = min((cell - 8) / w, (cell - 8) / h, 1.0)
            im = im.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.NEAREST)
            gx = label_w + ci * cell
            M.paste(im, (gx + (cell - im.width) // 2, gy + (cell - im.height) // 2))
            dr.text((gx + 2, gy + cell + 2), key, fill=(120, 200, 160))
    os.makedirs(os.path.dirname(MONTAGE), exist_ok=True)
    M.save(MONTAGE)
    return MONTAGE


def main():
    blob = bytearray()
    index = {}
    edge_warn = []
    for key, fn, dirn, phase, oy in KEYS:
        if key in index:
            raise RuntimeError("duplicate key: %s" % key)
        data, w, h, ax, ay, edge, white = bake_frame(fn, dirn, phase, oy)
        if edge:
            edge_warn.append(key)
        if white:
            raise RuntimeError("%s: 出现纯白 0xFFFF" % key)
        index[key] = (w, h, len(blob), ax, ay)
        blob += data
    blob = bytes(blob)

    # 自检 1：offset 连续 + bbox 边界
    off = 0
    for key, (w, h, o, ax, ay) in sorted(index.items(), key=lambda kv: kv[1][2]):
        if o != off:
            raise RuntimeError("offset 不连续: %s %d != %d" % (key, o, off))
        if ax < 0 or ay < 0 or ax + w > W or ay + h > H:
            raise RuntimeError("%s bbox 越界: (%d,%d,%d,%d)" % (key, ax, ay, w, h))
        off += w * h * 2
    if off != len(blob):
        raise RuntimeError("bin 大小不符: %d != %d" % (off, len(blob)))

    # 自检 2：blit 读取端解码落位 == 索引 bbox（anchor 语义正确）
    mv = memoryview(blob)
    for key, info in index.items():
        fb = bytearray(W * H * 2)
        blit_sprite(fb, mv, info, CX, CY)
        w, h, _, ax, ay = info
        minx, miny, maxx, maxy = fb_bbox(fb)
        if (minx, miny, maxx, maxy) != (ax, ay, ax + w - 1, ay + h - 1):
            raise RuntimeError("%s blit 落位不符: got %s expect %s"
                               % (key, (minx, miny, maxx, maxy),
                                  (ax, ay, ax + w - 1, ay + h - 1)))

    # 写 bin
    with open(os.path.join(THEME, "bikini_sprites.bin"), "wb") as f:
        f.write(blob)
    # 写 index
    lines = [
        "# 自动生成：vec_bikini.py 矢量生物预烘焙精灵索引 name -> (w,h,offset,ax,ay)",
        "# anchor 语义同 neon/viper blit_sprite：实体逻辑中心 = 烘焙画布中心(120,120)",
        "# 屏幕定位: px = x - 120 + ax ; py = y - 120 + ay",
        "# dir=-1 帧由 draw_xxx(dirn=-1) 真画(头/鳍朝向正确)，非像素镜像。",
        "# weed 根部在烘焙画布 y=150(比中心低 30px)，dev 定位草根时相应 -30。",
        "SPRITES = {",
    ]
    for k in sorted(index):
        w, h, o, ax, ay = index[k]
        lines.append('    "%s": (%d, %d, %d, %d, %d),' % (k, w, h, o, ax, ay))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    with open(os.path.join(THEME, "bikini_index.py"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    montage = make_montage(index, blob)

    # 报告
    dims = {}
    for k, (w, h, o, ax, ay) in index.items():
        grp = k.rsplit("_", 2)[0]
        dims.setdefault(grp, []).append((w, h))
    print("帧数: %d" % len(index))
    print("bin : %d 字节 (%.1f KB)" % (len(blob), len(blob) / 1024.0))
    for grp, ds in dims.items():
        ws = [d[0] for d in ds]; hs = [d[1] for d in ds]
        print("  %-10s %2d帧  w=%d~%d h=%d~%d" %
              (grp, len(ds), min(ws), max(ws), min(hs), max(hs)))
    print("offset 连续 / bin 大小 / bbox 边界 / blit 落位: 全部通过")
    print("边缘裁切警告: %s" % (edge_warn if edge_warn else "无"))
    print("montage -> %s" % montage)
    return index, blob


if __name__ == "__main__":
    main()
