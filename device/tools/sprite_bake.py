# -*- coding: utf-8 -*-
"""sprite_bake.py —— 霓虹精灵烘焙通用库（从鱼缸主题的 bake_neon_sprites.py 提炼）

任何主题都能用它在电脑上"画好 → 超采样抗锯齿 → 打成 RGB565 区段帧"，板子端只做 blit。
这就是把赛博鱼缸跑通的管线复用到其它主题的关键。

用法（主题自己的 bake.py）：

    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
    from sprite_bake import build_sprite, quad, cubic, to_rgb565_segs, write_pack

    def draw_ghost(d, cx, cy, phase, mirror, r, g, b, dim):
        # d 是带超采样的 ImageDraw 包装：line/ellipse/polygon/point
        # 只画线条，坐标以 (cx,cy) 为中心；glow 层（dim 粗线）已由 build_sprite 自动加
        pts = [...]
        d.line(pts, fill=(r, g, b, 255), width=1)

    build_sprite(draw_ghost, rgb(200,220,255),
                 phases=6, mirrors=(1, -1),
                 out_dir="themes/halloween",
                 key_prefix="ghost")

产物：
    <key_prefix>_<mirror>_<phase>  每帧一张（w,h,offset,bx,by 写进 index）
    <prefix>_index.py              SPRITES 表 + SPR_SIZE
    <prefix>.bin                   所有帧拼一起（板子一次性 readinto）

板子端用法（theme.py）：
    from <prefix>_index import SPRITES, SPR_SIZE
    buf = bytearray(SPR_SIZE); open(".../<prefix>.bin","rb").readinto(buf)
    info = SPRITES["ghost_1_0"]; w,h,off,bx,by = info
    _fast_blit_alpha(fb, (py)*240*2+px*2, memoryview(buf), off, w, 0)
"""

import math
import os

from PIL import Image, ImageDraw

# ---------------- 颜色 ----------------
def rgb(r, g, b):
    """RGB888 → RGB565（与设备 Canvas.rgb 完全一致）"""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def unpack565(c):
    return ((c >> 11 & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31)


# ---------------- 曲线 ----------------
def quad(p0, p1, p2, n=5):
    """二次贝塞尔采样"""
    out = []
    for i in range(n + 1):
        t = i / float(n); u = 1 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out


def cubic(p0, p1, p2, p3, n=6):
    """三次贝塞尔采样"""
    out = []
    for i in range(n + 1):
        t = i / float(n); u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def ellipse_pts(cx, cy, rx, ry, n=16):
    out = []
    for i in range(n + 1):
        a = i / float(n) * 6.2832
        out.append((cx + math.cos(a) * rx, cy + math.sin(a) * ry))
    return out


def disc_pts(cx, cy, r, n=14):
    return ellipse_pts(cx, cy, r, r, n)


def zigzag(x0, y0, x1, y1, teeth=5, amp=3.0):
    """锯齿线（松树针叶 / 破布边）：每段末端向外分一个短刺"""
    out = [(x0, y0)]
    dx = x1 - x0; dy = y1 - y0
    sp = amp if dx > 0 else -amp
    for i in range(1, teeth + 1):
        t = i / float(teeth)
        nx = x0 + dx * t; ny = y0 + dy * t
        out.append((nx, ny))
        out.append((nx + sp, ny + 1.5))
        out.append((nx, ny))
    return out


# ---------------- 超采样绘图包装 ----------------
class _SD:
    """ImageDraw 包装：坐标/线宽自动 ×SS（超采样），让缩小时自然抗锯齿"""

    def __init__(self, d, ss):
        self.d = d
        self.ss = ss

    def line(self, pts, **kw):
        if "width" in kw:
            kw["width"] = max(1, int(kw["width"] * self.ss))
        self.d.line([(x * self.ss, y * self.ss) for x, y in pts], **kw)

    def ellipse(self, box, **kw):
        self.d.ellipse([box[0] * self.ss, box[1] * self.ss,
                        box[2] * self.ss, box[3] * self.ss], **kw)

    def polygon(self, pts, **kw):
        self.d.polygon([(x * self.ss, y * self.ss) for x, y in pts], **kw)

    def point(self, xy, **kw):
        self.d.point((xy[0] * self.ss, xy[1] * self.ss), **kw)


def render_frame(draw_fn, color, phase=0, mirror=1, w=52, h=44, cx=24, cy=22, ss=3):
    """画一帧：暗光晕粗线打底 + 亮芯细线 → RGBA 图

    draw_fn(d, cx, cy, phase, mirror, r, g, b, dim) 里只画亮芯（width=1），
    光晕由这里统一加：同一批点表再描一遍粗暗线。
    为了让 draw_fn 简单，约定它返回 [(pts, width)] 列表而**不直接画**。
    """
    im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = _SD(ImageDraw.Draw(im), ss)
    r, g, b = unpack565(color)
    dim = (r * 35 // 100, g * 35 // 100, b * 35 // 100)
    segs = draw_fn(d, cx, cy, phase, mirror, r, g, b, dim)
    return im.resize((w, h), Image.LANCZOS), segs


# ---------------- 打包 ----------------
def to_rgb565_segs(im):
    """RGBA → 裁到包围盒的整块 RGB565（透明处=黑），返回 (data, w, h, bx, by)"""
    bbox = im.getbbox()
    if not bbox:
        return b"", 1, 1, 0, 0
    x0, y0, x1, y1 = bbox
    im2 = im.crop(bbox)
    w2, h2 = im2.size
    px = im2.load()
    out = bytearray(w2 * h2 * 2)
    i = 0
    for y in range(h2):
        for x in range(w2):
            r, g, b, a = px[x, y]
            if a < 24:
                out[i] = 0; out[i + 1] = 0
            else:
                v = rgb(r, g, b)
                out[i] = v >> 8
                out[i + 1] = v & 0xFF
            i += 2
    return bytes(out), w2, h2, x0, y0


def build_sprite(draw_fn, color, phases=6, mirrors=(1, -1), out_dir=".",
                 key_prefix="spr", name="", w=52, h=44, cx=24, cy=22,
                 variant=0, extra_frames=None, preview=True):
    """烘焙一个生物的 相位×镜像 帧，返回 (blob, index_dict)

    draw_fn(d, cx, cy, phase, mirror, r, g, b, dim) -> [(pts, width), ...]
        返回要画的线（pts 是 (x,y) 列表，width=1 亮芯 / 3 光晕层由上层处理）
        约定：draw_fn 返回的每段线都会被画两遍（先粗暗光晕、后亮芯）。
    extra_frames: [(key_suffix, phase, kwargs)] 额外帧（如张嘴帧）
    """
    blob = bytearray()
    index = {}
    prefix = key_prefix

    def bake_one(key, ph, mirror):
        im, _ = _render(draw_fn, color, ph, mirror, w, h, cx, cy)
        data, w2, h2, bx2, by2 = to_rgb565_segs(im)
        index[key] = (w2, h2, len(blob), bx2, by2)
        return data

    for mirror in mirrors:
        for ph in range(phases):
            key = "%s_%d_%d" % (prefix, mirror, ph)
            blob += bake_one(key, ph, mirror)
    if extra_frames:
        for mirror in mirrors:
            for suffix, ph, kw in extra_frames:
                key = "%s_%d_%s" % (prefix, mirror, suffix)
                blob += bake_one(key, ph, mirror)

    out_dir = out_dir or "."
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, key_prefix + ".bin"), "wb") as f:
        f.write(blob)
    with open(os.path.join(out_dir, key_prefix + "_index.py"), "w", encoding="utf-8") as f:
        f.write("# 自动生成：%s 精灵索引\nSPRITES = {\n" % key_prefix)
        for k, (w2, h2, off, bx2, by2) in sorted(index.items()):
            f.write('    "%s": (%d, %d, %d, %d, %d),\n' % (k, w2, h2, off, bx2, by2))
        f.write("}\nSPR_SIZE = %d\n" % len(blob))
    if preview:
        for mirror in mirrors:
            im, _ = _render(draw_fn, color, 0, mirror, w, h, cx, cy)
            im.save(os.path.join(out_dir, "%s_%d_preview.png" % (key_prefix, mirror)))
    print("[bake] %s: %d 帧, %.1f KB" % (key_prefix, len(index), len(blob) / 1024.0))
    return bytes(blob), index


def _render(draw_fn, color, phase, mirror, w, h, cx, cy, ss=3):
    im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    d = _SD(ImageDraw.Draw(im), ss)
    r, g, b = unpack565(color)
    dim = (r * 35 // 100, g * 35 // 100, b * 35 // 100)
    segs = draw_fn(d, cx, cy, phase, mirror, r, g, b, dim)
    for pts, wd in segs:
        p = [(cx + x * mirror, cy + y) for x, y in pts]
        d.line(p, fill=dim + (255,), width=3)
    for pts, wd in segs:
        p = [(cx + x * mirror, cy + y) for x, y in pts]
        d.line(p, fill=(r, g, b, 255), width=1)
    return im.resize((w, h), Image.LANCZOS), segs


def pack_into(target_dir, name, blob, index, merge=True):
    """把多生物的帧合并到一个 bin（可选）：读取已有 index 追加 offset"""
    bin_path = os.path.join(target_dir, name + ".bin")
    idx_path = os.path.join(target_dir, name + "_index.py")
    base = 0
    old = {}
    if merge and os.path.exists(bin_path) and os.path.exists(idx_path):
        old_blob = open(bin_path, "rb").read()
        base = len(old_blob)
        try:
            ns = {}
            exec(open(idx_path, encoding="utf-8").read(), ns)
            old = dict(ns.get("SPRITES") or {})
        except Exception:
            old = {}
        with open(bin_path, "ab") as f:
            f.write(blob)
    else:
        with open(bin_path, "wb") as f:
            f.write(blob)
    for k, (w2, h2, off, bx2, by2) in index.items():
        old[k] = (w2, h2, off + base, bx2, by2)
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write("# 自动生成：精灵索引\nSPRITES = {\n")
        for k, (w2, h2, off, bx2, by2) in sorted(old.items()):
            f.write('    "%s": (%d, %d, %d, %d, %d),\n' % (k, w2, h2, off, bx2, by2))
        f.write("}\nSPR_SIZE = %d\n" % (base + len(blob)))
    return base + len(blob)
