# -*- coding: utf-8 -*-
"""gen_ray.py —— 霓虹主题 v2.5.3 鳐鱼贴片烘焙（正背视重制版）

老板三轮反馈否掉侧视图（驼帆不像蝠鲼、无菱形盘、头像怪物）。
改用正背视（俯视"飞毯"）——无人机航拍标志画面，菱形盘+对开三角翅一眼可读。

输入（device/docs/ref/sprites_ray/，16:9 纯黑底霓虹线稿，正背视、头朝左）：
  ray_top_a.png 双翅上扬后收（上拍相位，轮廓变窄）
  ray_top_b.png 双翅平展（滑翔相位，标准菱形飞毯）
  ray_top_c.png 双翅下压（下拍相位，前缘弓形外弓、轮廓略宽）
  （旧侧视素材 ray_side_a/b/c.png 保留作参考，不再使用）

做法（沿用统一裁切框工艺，注册对齐最重要）：
1) 三帧各自实测非黑 bbox，取并集 + 8px 边距 = 统一裁切框
   （后两帧以第一帧为底图编辑生成，躯干/头/尾位置一致，只有翅膀形态不同）
2) 同一缩放系数把统一裁切框缩到体宽 TARGET_W
3) 右下角水印兜底抹黑（ImageGen 会盖 "AI生成 WORKBUDDY" 角标）
4) RGB565 大端（黑=0x0000，_fast_blit_add 加色天然透明），
   另存水平镜像 _m 帧（掉头换向用）

产物（device/firmware/themes/neon/）：
  ray_a/ray_b/ray_c.bin × 5 档俯仰 × 镜像 = 30 个 bin + sizes.json（w/h）
  硬约束：30 个 bin 同一 (w,h)。
"""
import json
import os

from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "device", "docs", "ref", "sprites_ray")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "neon")

TH = 40         # 非黑像素阈值（比 gen_winter.py 的 28 略高：滤掉 AI 图角落的孤立暗噪点）
PAD = 8         # 统一裁切框外边距
TARGET_W = 70   # 目标体宽 px（v2.5.1 老板反馈：120 太大，缩到比小鱼(48x44画布)略大）

# v2.5.2 姿态自由化：预烘 5 档俯仰（头随移动方向抬/压），运行时按速度方向选档
# 正角度 = 头抬高（基准帧头朝左，PIL rotate 正角 = 逆时针 = 左侧抬起）
# 统一 pad 到同一画布，保证 30 个 bin 同一 (w,h)
TILTS = (
    ("_u2", 17.0),   # 头抬 17°（陡升）
    ("_u1", 8.5),    # 头抬 8.5°（缓升）
    ("",    0.0),    # 平游
    ("_d1", -8.5),   # 头压 8.5°（缓降）
    ("_d2", -17.0),  # 头压 17°（陡降）
)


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


def main():
    os.makedirs(OUT, exist_ok=True)
    frames = ("ray_top_a", "ray_top_b", "ray_top_c")
    out_names = {"ray_top_a": "ray_a", "ray_top_b": "ray_b", "ray_top_c": "ray_c"}

    # ---- 0) 先抹水印，bbox 也对抹黑后的图测（防止水印污染统一裁切框）----
    imgs = {}
    for name in frames:
        im = Image.open(os.path.join(SRC, name + ".png")).convert("RGB")
        im = wipe_watermark(im)
        imgs[name] = black_point(im)

    # ---- 1) 实测各帧 bbox，取并集 + 边距 = 统一裁切框 ----
    boxes = {}
    for name in frames:
        boxes[name] = bbox_img(imgs[name])
        print("%s bbox = %s" % (name, boxes[name]))
    ux0 = min(b[0] for b in boxes.values()) - PAD
    uy0 = min(b[1] for b in boxes.values()) - PAD
    ux1 = max(b[2] for b in boxes.values()) + PAD
    uy1 = max(b[3] for b in boxes.values()) + PAD
    crop = (max(0, ux0), max(0, uy0), min(imgs[frames[0]].width, ux1),
            min(imgs[frames[0]].height, uy1))
    print("统一裁切框 =", crop, "尺寸", (crop[2] - crop[0], crop[3] - crop[1]))

    # ---- 2) 统一裁切 + 缩放 → 体宽 TARGET_W ----
    cw = crop[2] - crop[0]
    ch = crop[3] - crop[1]
    tw = TARGET_W
    th = max(1, round(ch * tw / cw))
    print("统一缩放 %dx%d -> %dx%d (系数 %.4f)" % (cw, ch, tw, th, tw / cw))

    # ---- 3) 每帧 × 5 档俯仰旋转，pad 到统一画布（30 bin 同一 (w,h)）----
    flats = []
    for name in frames:
        im = thicken(imgs[name].crop(crop))          # 源分辨率上加粗线稿
        im = neon_boost(im.resize((tw, th), Image.LANCZOS))
        flats.append((name, im))
    rots = []   # (name, suffix, rotated_im)
    for name, im in flats:
        for suf, ang in TILTS:
            if ang:
                r = im.rotate(ang, resample=Image.BICUBIC, expand=True,
                              fillcolor=(0, 0, 0))
            else:
                r = im
            rots.append((name, suf, r))
    pw = max(r.width for _, _, r in rots)
    ph = max(r.height for _, _, r in rots)
    print("统一画布 %dx%d（容纳最大俯仰外接框）" % (pw, ph))

    sizes = {"w": pw, "h": ph}
    for name, suf, r in rots:
        canvas = Image.new("RGB", (pw, ph), (0, 0, 0))
        canvas.paste(r, ((pw - r.width) // 2, (ph - r.height) // 2))
        base = out_names[name]
        for mir, tag in ((False, ""), (True, "_m")):
            im2 = canvas.transpose(Image.FLIP_LEFT_RIGHT) if mir else canvas
            raw = to565(im2)
            fn = os.path.join(OUT, "%s%s%s.bin" % (base, suf, tag))
            with open(fn, "wb") as f:
                f.write(raw)
            print("  -> %s%s%s.bin  %dx%d  %d bytes"
                  % (base, suf, tag, pw, ph, len(raw)))
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes, "共 %d bin" % (len(rots) * 2))


if __name__ == "__main__":
    main()
