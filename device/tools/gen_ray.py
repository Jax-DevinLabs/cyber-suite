# -*- coding: utf-8 -*-
"""gen_ray.py —— 霓虹主题鳐鱼贴片烘焙（v2.5.7 尾鞭波浪版）

老板 2026-12-17 反馈（三点，全改）：
  1) 尾巴全程静止很假 → 尾鞭做程序化波浪变形，每翅膀帧烘 2 个尾相
     （尾尖上扬 t0 / 下压 t1 交替），运行时翅膀循环+尾相交替 = 尾巴持续摆；
  2) 前后翘不要 → 删 5 档俯仰（v2.5.2 的 TILTS），永远平游；
  3) （滑翔定格假 → 运行时端 theme.py 改，本脚本只管出帧。）

输入（device/docs/ref/sprites_ray/，16:9 纯黑底霓虹线稿，正背视、头朝左）：
  ray_top_a.png 双翅上扬后收（上拍相位，轮廓变窄）
  ray_top_b.png 双翅平展（滑翔相位，标准菱形飞毯）
  ray_top_c.png 双翅下压（下拍相位，前缘弓形外弓、轮廓略宽）

做法：
1) 三帧各自实测非黑 bbox，取并集 + 8px 边距 = 统一裁切框
2) 同一缩放系数把统一裁切框缩到体宽 TARGET_W
3) 右下角水印兜底抹黑
4) 尾鞭波浪：缩放后图上检测体盘右缘（列非黑像素计数谷），尾区逐列垂直偏移
   dy(t) = A·t·sin(k·t + φ)，t=(x-x0)/(尾区长)∈[0,1]，k=π/2，φ∈{0,π}
   → t=0 处 dy=0 与体盘无缝衔接；两相尾尖差 2A。A=2.2px（70px 体宽）
5) RGB565 大端（黑=0x0000，_fast_blit_add 加色天然透明），另存水平镜像 _m 帧

产物（device/firmware/themes/neon/）：
  ray_{a,b,c}_{t0,t1}.bin × 镜像 = 12 个 bin + sizes.json（w/h）
  硬约束：12 个 bin 同一 (w,h)。
"""
import json
import math
import os

from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "device", "docs", "ref", "sprites_ray")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "neon")

TH = 40         # 非黑像素阈值（滤掉 AI 图角落的孤立暗噪点）
PAD = 8         # 统一裁切框外边距
TARGET_W = 70   # 目标体宽 px
TAIL_A = 2.2    # 尾鞭最大摆幅 px（尾尖处，两相位差 2×TAIL_A）
TAIL_PAD = 4    # 统一画布上下余量（容纳尾鞭 ±TAIL_A 偏移）


def bbox_img(im):
    px = im.load()
    w, h = im.size
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > TH or g > TH or b > TH:
                if x < x0: x0 = x
                if x > x1: x1 = x
                if y < y0: y0 = y
                if y > y1: y1 = y
    return (x0, y0, x1 + 1, y1 + 1)


def wipe_watermark(im):
    """右下角水印兜底抹黑（AI 生成角标区域）"""
    px = im.load()
    w, h = im.size
    for y in range(int(h * 0.92), h):
        for x in range(int(w * 0.90), w):
            px[x, y] = (0, 0, 0)
    return im


def black_point(im, bp=40):
    """黑场色阶：亮度 <= bp 的像素压成纯黑，以上按 0~255 线性拉伸。
    正背视 a 帧底图编辑后带亮度<=39 的灰纱和原翼重影，
    加色混合下会烘成灰框，必须裁掉；霓虹主线亮度远高于 bp 不受影响。"""
    px = im.load()
    w, h = im.size
    k = 255.0 / (255 - bp)
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            px[x, y] = (max(0, int((r - bp) * k)),
                        max(0, int((g - bp) * k)),
                        max(0, int((b - bp) * k)))
    return im


def neon_boost(im, floor=16, gain=2.8):
    """霓虹提亮曲线：黑保持纯黑，线稿（含缩放后变暗的亚像素线）拉到接近
    满亮度——2026px 源图缩到 84px 后线条能量被摊薄成暗灰，不提亮会在
    加色混合下若隐若现（老板看板实测：鳐鱼像影子）。"""
    lut = [min(255, int(max(0, i - floor) * gain)) for i in range(256)]
    return im.point(lut * 3)


def thicken(im, mf=15):
    """线稿加粗：源图线宽 ~7px，缩到 84px 后只剩 0.5px（亚像素稀点）。
    MaxFilter 在源分辨率上把线加粗 ~15px → 终图 ~1.4px 实线，
    平均亮度从 73 拉到 172（与鱼/水母同量级）。尾鞭/犄角同步加粗，霓虹风无害。"""
    return im.filter(ImageFilter.MaxFilter(mf))


def to565(im):
    """RGB888 → RGB565 大端 bytes"""
    im = im.convert("RGB")
    out = bytearray(im.width * im.height * 2)
    px = im.load()
    i = 0
    for y in range(im.height):
        for x in range(im.width):
            r, g, b = px[x, y]
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            out[i] = v >> 8
            out[i + 1] = v & 0xFF
            i += 2
    return bytes(out)


def tail_body_edge(im, th_ratio=0.22):
    """检测体盘右缘（尾根 x0）：列非黑像素计数从右往左第一个 > 高度×th_ratio 的列。
    体盘列有几十像素的翼线，尾区只有细鞭几像素 → 计数谷即是分界。"""
    px = im.load()
    w, h = im.size
    lim = max(2, int(h * th_ratio))
    for x in range(w - 1, 0, -1):
        n = 0
        for y in range(h):
            r, g, b = px[x, y]
            if r > TH or g > TH or b > TH:
                n += 1
                if n >= lim:
                    return x
    return int(w * 0.62)     # 兜底：按源图体盘占比


def tail_wave(im, x0, phase):
    """尾鞭波浪变形：x>=x0 的列垂直偏移 dy(t)=A·t·sin(k·t+φ)。
    t=(x-x0)/(w-1-x0)∈[0,1]，k=π/2，φ∈{0,π} → 尾根无缝、尾尖上扬/下压交替。"""
    w, h = im.size
    px = im.load()
    span = max(1, w - 1 - x0)
    k = 3.14159 / 2.0
    out = Image.new("RGB", (w, h), (0, 0, 0))
    po = out.load()
    for x in range(w):
        if x < x0:
            for y in range(h):
                po[x, y] = px[x, y]
            continue
        t = (x - x0) / span
        dy = TAIL_A * t * math.sin(k * t + phase)
        ioff = int(round(dy))
        if ioff == 0:
            for y in range(h):
                po[x, y] = px[x, y]
            continue
        for y in range(h):
            yy = y + ioff
            if 0 <= yy < h:
                po[x, yy] = px[x, y]
    return out


def wing_tuck(im, k=0.55):
    """程序化上拍收翼帧（替代 ray_top_a 源图——其残影翼亮度 <15，black_point
    无法捞回，烘出来只剩窄梭身体，循环播放宽翼→窄梭闪跳）。
    对整帧像素围绕体盘中轴 y 做垂直压缩：y' = cy + (y-cy)*k。
    头鳍距中轴近、位移小，翼尖收窄最明显 → 一眼可读的"翼上抬"相位。"""
    w, h = im.size
    px = im.load()
    # 中轴 = 非黑像素质心 y（体盘亮线集中处）
    s = 0.0
    n = 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > TH or g > TH or b > TH:
                s += y
                n += 1
    cy = s / max(1, n)
    out = Image.new("RGB", (w, h), (0, 0, 0))
    po = out.load()
    for y in range(h):
        yy = int(round(cy + (y - cy) * k))
        if yy < 0 or yy >= h:
            continue
        for x in range(w):
            po[x, yy] = px[x, y]
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    out_names = ("ray_a", "ray_b", "ray_c")
    tail_phases = (("_t0", 0.0), ("_t1", 3.14159))   # 尾尖上扬 / 下压

    # ---- 0) 只用 b/c 源图（a 帧程序化生成），先抹水印再测 bbox ----
    imgs = {}
    for name in ("ray_top_b", "ray_top_c"):
        im = Image.open(os.path.join(SRC, name + ".png")).convert("RGB")
        im = wipe_watermark(im)
        imgs[name] = black_point(im)

    # ---- 1) 实测 b/c bbox，取并集 + 边距 = 统一裁切框 ----
    boxes = {}
    for name, im in imgs.items():
        boxes[name] = bbox_img(im)
        print("%s bbox = %s" % (name, boxes[name]))
    ux0 = min(b[0] for b in boxes.values()) - PAD
    uy0 = min(b[1] for b in boxes.values()) - PAD
    ux1 = max(b[2] for b in boxes.values()) + PAD
    uy1 = max(b[3] for b in boxes.values()) + PAD
    crop = (max(0, ux0), max(0, uy0), min(imgs["ray_top_b"].width, ux1),
            min(imgs["ray_top_b"].height, uy1))
    print("统一裁切框 =", crop, "尺寸", (crop[2] - crop[0], crop[3] - crop[1]))

    # ---- 2) 统一裁切 + 缩放 → 体宽 TARGET_W ----
    cw = crop[2] - crop[0]
    ch = crop[3] - crop[1]
    tw = TARGET_W
    th = max(1, round(ch * tw / cw))
    print("统一缩放 %dx%d -> %dx%d (系数 %.4f)" % (cw, ch, tw, th, tw / cw))

    # ---- 3) 缩放提亮：b/c 源图帧 + a=程序化收翼(b)，尾缘检测取 b 帧 ----
    flats = []
    for name in ("ray_top_b", "ray_top_c"):
        im = thicken(imgs[name].crop(crop))          # 源分辨率上加粗线稿
        im = neon_boost(im.resize((tw, th), Image.LANCZOS))
        flats.append(im)
    x0 = tail_body_edge(flats[0])
    a_frame = wing_tuck(flats[0])                    # ray_a = 收翼(b)
    print("体盘右缘 x0 =", x0, "（尾区 %d px）" % (tw - x0))
    flats.insert(0, a_frame)
    # flats: [a(程序化), b(源图), c(源图)]，与 out_names 一一对应

    # ---- 4) pad 到统一画布（上下留尾鞭摆动余量），12 bin 同一 (w,h) ----
    pw = tw
    ph = th + TAIL_PAD * 2
    print("统一画布 %dx%d" % (pw, ph))
    sizes = {"w": pw, "h": ph}
    count = 0
    for name, im in zip(out_names, flats):
        base_c = Image.new("RGB", (pw, ph), (0, 0, 0))
        base_c.paste(im, (0, (ph - th) // 2))
        for tsuf, ph_ in tail_phases:
            waved = tail_wave(base_c, x0, ph_)
            for mir, mtag in ((False, ""), (True, "_m")):
                im2 = waved.transpose(Image.FLIP_LEFT_RIGHT) if mir else waved
                raw = to565(im2)
                fn = os.path.join(OUT, "%s%s%s.bin" % (name, tsuf, mtag))
                with open(fn, "wb") as f:
                    f.write(raw)
                count += 1
                print("  -> %s%s%s.bin  %dx%d  %d bytes"
                      % (name, tsuf, mtag, pw, ph, len(raw)))
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes, "共 %d bin" % count)


if __name__ == "__main__":
    main()
