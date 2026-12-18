# -*- coding: utf-8 -*-
"""_bikini_bake.py —— bikini 主题精灵烘焙（源 PNG → 区段化 RGB565 bin + 索引）

格式与 neon 逐字节兼容（复用 bake_neon_sprites.py 写入端约定）：
  bin  = 各帧裁到包围盒后的整块 RGB565（w*h*2 字节，黑=透明），顺序拼接
  index: name -> (w, h, offset, ax, ay)
         ax/ay = 帧包围盒在 240x240 烘焙画布内的偏移
         anchor 语义照抄 neon blit_sprite：实体逻辑中心 = 烘焙画布中心 (120,120)
         屏幕定位: px = x - 120 + ax ; py = y - 120 + ay
  命名: <key>_<dir>_<frame>，dir∈{1,-1}
帧动画全部烘焙期形变（同源轮廓重采样后逐帧变形，帧间形状一致）。
"""
import math
import os
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

DEV = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(DEV, "docs", "ref", "bikini", "src")
OUT = os.path.join(DEV, "firmware", "themes", "bikini")
MONTAGE = os.path.join(DEV, "docs", "ref", "bikini", "preview_montage.png")

CW = CH = 240          # 烘焙画布（所有精灵统一，anchor = 画布中心 120,120）
CX = CY = 120
SS = 3                 # 超采样倍率
THR = 150              # 核心亮线灰度阈值（取高，排除柔光晕）
CLOSE_K = 7            # 形态学 CLOSE 核
EPS_K = 0.0015         # approxPolyDP eps = k * 周长
RESAMPLE_STEP = 1.4    # 目标尺度下按弧长均匀重采样步长(px)

def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

# key: (目标高px, 宽上限px, 帧数, 源图是否需镜像成头朝右, 是否剔除主体 bbox 外的杂散轮廓)
CFG = {
    "sb":     dict(th=64, capw=70,  frames=2, flip=False, drop_outlier=False,
                   fallback=(245, 210, 74)),
    "pj":     dict(th=62, capw=76,  frames=2, flip=False, drop_outlier=False,
                   fallback=(240, 122, 184)),
    "jelly":  dict(th=58, capw=70,  frames=4, flip=False, drop_outlier=False,
                   fallback=(92, 211, 232)),
    "whale":  dict(th=58, capw=132, frames=4, flip=True,  drop_outlier=False,
                   fallback=(130, 216, 235), thin_texture=(0.22, 0.30)),
    "fish_a": dict(th=30, capw=52,  frames=4, flip=True,  drop_outlier=False,
                   fallback=(95, 217, 122)),
    "fish_b": dict(th=30, capw=52,  frames=4, flip=True,  drop_outlier=True,
                   fallback=(249, 160, 63)),
    "weed":   dict(th=80, capw=60,  frames=3, flip=False, drop_outlier=False,
                   fallback=(95, 217, 122)),
}


# ---------------- 提取 ----------------
def extract_contours(path, fallback):
    """返回 (contours, core_rgb)：contours = [(N,2) float64 源图坐标]，core_rgb = 主体色"""
    import colorsys
    img = cv2.imread(path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # 核心亮色 = 高灰度像素均值（排除黑底与光晕）
    bright = gray >= 200
    if bright.sum() < 50:
        bright = gray >= np.percentile(gray, 99)
    b, g, r = [img[:, :, i][bright].mean() for i in range(3)]
    core = (int(min(255, r)), int(min(255, g)), int(min(255, b)))
    # 色相增强：核心线过白（饱和度低）时用保底色相；否则保色相、提饱和度
    hh, ss, vv = colorsys.rgb_to_hsv(core[0] / 255, core[1] / 255, core[2] / 255)
    if ss < 0.30:
        hh, ss, vv = colorsys.rgb_to_hsv(fallback[0] / 255, fallback[1] / 255, fallback[2] / 255)
    ss = max(ss, 0.62)
    rr, gg, bb = colorsys.hsv_to_rgb(hh, ss, 1.0)
    core = (int(rr * 255), int(gg * 255), int(bb * 255))

    mask = (gray >= THR).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (CLOSE_K, CLOSE_K)))
    cs, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    polys = []
    for c in cs:
        per = float(cv2.arcLength(c, True))
        area = cv2.contourArea(c)
        if per < 24 or area < 4:          # 噪点
            continue
        ap = cv2.approxPolyDP(c, EPS_K * per, True)
        polys.append(ap.reshape(-1, 2).astype(np.float64))
    if not polys:
        raise RuntimeError("no contours: %s" % path)
    return polys, core


def filter_outliers(polys):
    """剔除主体（最大周长轮廓）bbox 之外的杂散小轮廓（如 fish_b 的气泡）"""
    main = max(polys, key=lambda p: float(cv2.arcLength(p.reshape(-1, 1, 2).astype(np.float32), True)))
    x0, y0 = main.min(axis=0); x1, y1 = main.max(axis=0)
    m = 0.01 * max(x1 - x0, y1 - y0)
    out = []
    for p in polys:
        px0, py0 = p.min(axis=0); px1, py1 = p.max(axis=0)
        if px0 >= x0 - m and px1 <= x1 + m and py0 >= y0 - m and py1 <= y1 + m:
            out.append(p)
    return out


def thin_texture(polys, frac_range):
    """内部纹理抽稀（whale 专用）：只针对主体 bbox 内部的小纹理轮廓（斑点/短刻线），
    按最小间距贪心抽稀，删除比例落在 frac_range 内；外轮廓与长线条（鳍/鳃）不动。
    多精灵加色重叠时密集纹理会叠加发白，减密 20~30% 改善观感。"""
    main = max(polys, key=lambda p: float(cv2.arcLength(p.reshape(-1, 1, 2).astype(np.float32), True)))
    x0, y0 = main.min(axis=0); x1, y1 = main.max(axis=0)
    m = 0.01 * max(x1 - x0, y1 - y0)
    PER_MAX = 100.0        # 源图尺度：周长低于此 = 纹理点/短刻线
    tex, keep = [], []
    for p in polys:
        per = float(cv2.arcLength(p.reshape(-1, 1, 2).astype(np.float32), True))
        px0, py0 = p.min(axis=0); px1, py1 = p.max(axis=0)
        inside = px0 > x0 + m and px1 < x1 - m and py0 > y0 + m and py1 < y1 - m
        if inside and per < PER_MAX:
            tex.append(p)
        else:
            keep.append(p)
    if len(tex) < 6:
        return polys
    centers = np.array([p.mean(axis=0) for p in tex])
    target = frac_range[0]

    def removal(dist):
        removed = 0
        kept_pts = []
        for i in range(len(tex)):          # 按 y,x 扫描，近邻已留则删
            c = centers[i]
            if any((k[0] - c[0]) ** 2 + (k[1] - c[1]) ** 2 < dist * dist for k in kept_pts):
                removed += 1
            else:
                kept_pts.append(c)
        return removed / len(tex)

    lo, hi = 8.0, 220.0                    # 二分间距使删除比例进入目标区间
    best = None
    for _ in range(24):
        mid = (lo + hi) / 2
        f = removal(mid)
        if f < target:
            lo = mid
        else:
            best = (mid, f)
            hi = mid
        if hi - lo < 0.5:
            break
    if best is None or best[1] > frac_range[1]:
        return polys                       # 达不到目标区间就不动（保守）
    dist, f = best
    out, kept_pts = [], []
    for i in range(len(tex)):
        c = centers[i]
        if any((k[0] - c[0]) ** 2 + (k[1] - c[1]) ** 2 < dist * dist for k in kept_pts):
            continue                       # 丢弃
        kept_pts.append(c)
        out.append(tex[i])
    out.extend(keep)
    print("  thin_texture: %d -> %d 纹理轮廓 (-%.0f%%, dist=%.0f)"
          % (len(tex), len(out) - len(keep), f * 100, dist))
    return out


# ---------------- 归一化 / 重采样 ----------------
def normalize_scale(polys, th, capw, flip):
    if flip:                                    # 头统一朝右：x 镜像
        allp = np.vstack(polys)
        cx = (allp[:, 0].min() + allp[:, 0].max()) / 2.0
        polys = [np.stack([cx * 2 - p[:, 0], p[:, 1]], axis=1) for p in polys]
    allp = np.vstack(polys)
    x0, y0 = allp.min(axis=0); x1, y1 = allp.max(axis=0)
    w, h = x1 - x0, y1 - y0
    s = th / h
    if w * s > capw:
        s = capw / w
    out = []
    for p in polys:
        q = (p - [x0, y0]) * s
        out.append(resample(q))
    return out, w * s, h * s


def resample(pts, step=RESAMPLE_STEP, cap=600):
    """闭合折线按弧长均匀重采样"""
    p = pts
    if np.allclose(p[0], p[-1]):
        p = p[:-1]
    seg = np.roll(p, -1, axis=0) - p
    seglen = np.hypot(seg[:, 0], seg[:, 1])
    total = seglen.sum()
    n = max(8, min(cap, int(round(total / step))))
    cum = np.concatenate([[0.0], np.cumsum(seglen)])
    targets = np.linspace(0, total, n, endpoint=False)
    out = np.empty((n, 2))
    j = 0
    for i, t in enumerate(targets):
        while j < len(seglen) - 1 and cum[j + 1] < t:
            j += 1
        f = (t - cum[j]) / max(seglen[j], 1e-6)
        out[i] = p[j] + seg[j] * f
    return out


# ---------------- 帧形变（烘焙期完成） ----------------
def deform(kind, polys, fr, nf):
    """返回变形后的 [(N,2)] 列表"""
    allp = np.vstack(polys)
    x0, y0 = allp.min(axis=0); x1, y1 = allp.max(axis=0)
    w, h = x1 - x0, y1 - y0
    out = []
    if kind in ("sb", "pj"):
        # 2 帧 idle：整体 y ±2px 平移 + 底部锚定 3% 纵向压缩交替
        ybot = y1
        if fr == 1:
            for p in polys:
                q = p.copy()
                q[:, 1] = ybot - (ybot - q[:, 1]) * 0.97 + 2.0
                out.append(q)
        else:
            out = [p.copy() for p in polys]
        return out
    if kind == "jelly":
        # 4 帧：伞绕伞底心 y 缩放 1.0/0.92/0.86/0.92，触须相位滞后
        FAC = (1.0, 0.92, 0.86, 0.92)
        ys = 0.60 * h + y0                     # 伞/须分界
        bell = [p for p in polys if p[:, 1].mean() < ys]
        tent = [p for p in polys if p[:, 1].mean() >= ys]
        ybase = max(p[:, 1].max() for p in bell) if bell else ys
        f = FAC[fr % 4]
        fl = FAC[(fr - 1) % 4]                 # 触须滞后一相
        tmax = max(p[:, 1].max() for p in tent) if tent else y1
        for p in bell:
            q = p.copy()
            q[:, 1] = ybase - (ybase - q[:, 1]) * f
            out.append(q)
        ph = fr * (math.pi / 2)
        for p in tent:
            q = p.copy()
            q[:, 1] = ybase + (q[:, 1] - ybase) * fl
            u = np.clip((q[:, 1] - ybase) / max(tmax - ybase, 1e-6), 0, 1)
            q[:, 0] += math.sin(ph - 1.2) * 2.0 * u * u
            out.append(q)
        return out
    if kind in ("whale", "fish_a", "fish_b"):
        # 4 帧摆尾：尾部 30% 点按 sin(phase-u*1.2)*amp*(u^1.3) 横向偏移
        amp = 0.08 * w
        xroot = x0 + 0.30 * w                  # 头朝右 → 尾在左侧
        ph = fr * (math.pi / 2)
        for p in polys:
            q = p.copy()
            m = q[:, 0] < xroot
            if m.any():
                u = np.clip((xroot - q[m, 0]) / max(xroot - x0, 1e-6), 0, 1)
                q[m, 0] += np.sin(ph - u * 1.2) * amp * (u ** 1.3)
            out.append(q)
        return out
    if kind == "weed":
        # 3 帧摆动：叶顶 x ±3px 正弦，根部钉死
        ybot = y1
        ph = fr * (2 * math.pi / 3)
        for p in polys:
            q = p.copy()
            u = np.clip((ybot - q[:, 1]) / max(ybot - y0, 1e-6), 0, 1)
            q[:, 0] += math.sin(ph) * 3.0 * (u ** 1.5)
            out.append(q)
        return out
    return [p.copy() for p in polys]


# ---------------- 渲染 ----------------
def render(polys, core_rgb):
    """轮廓画到 240x240@SS 画布（居中）：2px 暗色打底 + 1px 亮核心线"""
    allp = np.vstack(polys)
    cx = (allp[:, 0].min() + allp[:, 0].max()) / 2.0
    cy = (allp[:, 1].min() + allp[:, 1].max()) / 2.0
    r, g, b = core_rgb
    dim = (r * 35 // 100, g * 35 // 100, b * 35 // 100)
    im = Image.new("RGBA", (CW * SS, CH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ox = (CX - cx) * SS
    oy = (CY - cy) * SS
    segs = [[(p[i, 0] * SS + ox, p[i, 1] * SS + oy) for i in range(len(p))] +
            [(p[0, 0] * SS + ox, p[0, 1] * SS + oy)] for p in polys]
    for pts in segs:                            # 打底层：暗色同色相 ~35%
        d.line(pts, fill=dim + (255,), width=2 * SS)
    for pts in segs:                            # 亮核心线
        d.line(pts, fill=(r, g, b, 255), width=1 * SS)
    return im.resize((CW, CH), Image.LANCZOS)


def to_rgb565(im):
    """RGBA → 裁包围盒整块 RGB565（透明=黑）；返回 (data,w,h,ax,ay)"""
    bbox = im.getbbox()
    ax, ay = 0, 0
    if bbox:
        ax, ay = bbox[0], bbox[1]
        im = im.crop(bbox)
    w, h = im.size
    px = im.load()
    out = bytearray()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            v = rgb565(r, g, b) if a > 40 else 0
            out.append(v >> 8); out.append(v & 0xFF)
    return bytes(out), w, h, ax, ay


# ---------------- 主流程 ----------------
def main():
    blob = bytearray()
    index = {}
    stats = {}
    frames_cache = {}
    for key, cfg in CFG.items():
        polys, core = extract_contours(os.path.join(SRC, key + ".png"), cfg["fallback"])
        if cfg["drop_outlier"]:
            polys = filter_outliers(polys)
        if "thin_texture" in cfg:
            polys = thin_texture(polys, cfg["thin_texture"])
        base, w, h = normalize_scale(polys, cfg["th"], cfg["capw"], cfg["flip"])
        n = cfg["frames"]
        for d in ((1, -1) if cfg["flip"] else (1,)):
            for fr in range(n):
                pts = deform(key, base, fr, n)
                if d == -1:                     # 镜像整套（画布内 x 翻转）
                    pts = [(np.stack([(CW - 1) - p[:, 0], p[:, 1]], axis=1)) for p in pts]
                im = render(pts, core)
                data, fw, fh, ax, ay = to_rgb565(im)
                name = "%s_%d_%d" % (key, d, fr)
                index[name] = (fw, fh, len(blob), ax, ay)
                blob += data
                frames_cache[name] = (im, core)
        stats[key] = dict(frames=n * (2 if cfg["flip"] else 1), w=round(w, 1),
                          h=round(h, 1), rgb=core, contours=len(base),
                          pts=sum(len(p) for p in base))
    with open(os.path.join(OUT, "bikini_sprites.bin"), "wb") as f:
        f.write(blob)
    lines = ["# 自动生成：bikini 主题精灵索引 name -> (w,h,offset,ax,ay)",
             "# anchor 语义同 neon blit_sprite：实体中心 = 烘焙画布中心(120,120)",
             "# 屏幕定位: px = x - 120 + ax ; py = y - 120 + ay",
             "SPRITES = {"]
    for k, (w2, h2, off, ax, ay) in sorted(index.items()):
        lines.append('    "%s": (%d, %d, %d, %d, %d),' % (k, w2, h2, off, ax, ay))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    with open(os.path.join(OUT, "bikini_index.py"), "w") as f:
        f.write("\n".join(lines) + "\n")
    for k, s in stats.items():
        print("%-7s %2d帧 基准%5.1fx%-5.1f 色RGB%s 轮廓%3d 点%4d"
              % (k, s["frames"], s["w"], s["h"], str(s["rgb"]), s["contours"], s["pts"]))
    print("索引 %d 项 | bin %.1f KB" % (len(index), len(blob) / 1024))
    return index, blob, frames_cache


# ---------------- 解码验证（neon blit 代码路径 + 本 bin） ----------------
def _fast_blit_add(dst, doff, src, soff, npix):
    pd = doff; ps = soff
    for i in range(npix):
        j = i * 2
        vh = src[ps + j]; vl = src[ps + j + 1]
        if vh or vl:
            v = (vh << 8) | vl
            o = (dst[pd + j] << 8) | dst[pd + j + 1]
            r = min(31, ((o >> 11) & 31) + ((v >> 11) & 31))
            g = min(63, ((o >> 5) & 63) + ((v >> 5) & 63))
            b = min(31, (o & 31) + (v & 31))
            nv = (r << 11) | (g << 5) | b
            dst[pd + j] = nv >> 8
            dst[pd + j + 1] = nv & 0xFF


def blit_sprite(fb, mv, info, x, y):
    """逐字节复刻 neon/theme.py blit_sprite（仅 anchor 常量换成 120/120）"""
    w, h, off, bx, by = info
    x = int(x) - CX + bx
    y = int(y) - CY + by
    sx0 = 0; sy0 = 0
    if x < 0: sx0 = -x; x = 0
    if y < 0: sy0 = -y; y = 0
    W2, H2 = CW, CH
    w2 = min(w - sx0, W2 - x)
    h2 = min(h - sy0, H2 - y)
    if w2 <= 0 or h2 <= 0:
        return
    row = W2 * 2
    drow0 = y * row + x * 2
    srow0 = off + sy0 * w * 2 + sx0 * 2
    for r in range(h2):
        d = drow0 + r * row
        src = srow0 + r * w * 2
        _fast_blit_add(fb, d, mv, src, w2)


def verify(index, blob):
    """解码全部帧 → 240x240 缓冲（加色叠加）→ 拼 montage"""
    mv = memoryview(bytes(blob))
    keys = sorted(index.keys())
    cols = 7
    rows = (len(keys) + cols - 1) // cols
    cell = 96
    M = Image.new("RGB", (cols * cell, rows * cell + 16), (8, 8, 12))
    from PIL import ImageDraw as _ID
    dr = _ID.Draw(M)
    for i, k in enumerate(keys):
        fb = bytearray(CW * CH * 2)
        blit_sprite(fb, mv, index[k], CX, CY)
        arr = np.frombuffer(bytes(fb), dtype=np.uint8).reshape(CH, CW, 2)
        v = (arr[:, :, 0].astype(np.uint32) << 8) | arr[:, :, 1]
        r = ((v >> 11) & 31) * 255 // 31
        g = ((v >> 5) & 63) * 255 // 63
        b = (v & 31) * 255 // 31
        tile = Image.fromarray(np.stack([r, g, b], axis=2).astype(np.uint8), "RGB")
        # 96 格内按精灵尺寸缩放展示（保持黑底）
        w2, h2 = tile.size
        sc = min((cell - 10) / w2, (cell - 10) / h2, 1.0)
        tile = tile.resize((max(1, int(w2 * sc)), max(1, int(h2 * sc))), Image.NEAREST)
        gx, gy = (i % cols) * cell, (i // cols) * cell
        M.paste(tile, (gx + (cell - tile.size[0]) // 2, gy + (cell - tile.size[1]) // 2))
        dr.text((gx + 3, gy + 1), k, fill=(120, 200, 160))
    dr.text((4, rows * cell + 2), "bikini sprites decode-check (neon blit path + bikini_sprites.bin)",
            fill=(90, 90, 110))
    M.save(MONTAGE)
    print("montage ->", MONTAGE, "(%d 帧)" % len(keys))


if __name__ == "__main__":
    idx, blb, _fc = main()
    verify(idx, blb)
