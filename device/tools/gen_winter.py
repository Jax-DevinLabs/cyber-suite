# -*- coding: utf-8 -*-
"""gen_winter.py —— 冬季圣诞主题 v2.3.0 素材生成（一次性脚本）

输入（device/docs/ref/sprites_xmas/，1024×1024 纯黑底 PNG）：
  bg_winter.png   无角色背景（左教堂房群 / 中央大圣诞树 / 右侧雪人 C 位空地）
  snowman.png     大雪人（白身橙鼻红围巾红帽）
  sleigh_a/b.png  横向飞行队两帧（鹿腿换相）

输出（device/firmware/themes/winter/）：
  bg_0/bg_1/bg_2.bin   240×240 RGB565 大端背景三帧（树摆 -1.4°/0°/+1.4°，绕树干基部）
  snowman.bin          雪人贴片（高 88px）
  sleigh_a/sleigh_b.bin 雪橇队贴片（宽 95px）
  sizes.json           每个 bin 的 w×h（另附 tree_star 树顶星坐标）

键色：纯黑底 → RGB565 后 0x0000，blit_key(key=0) 透明。
"""
import json
import os

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites_xmas")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "winter")

TH = 28          # 像素包围盒阈值
SWING = 1.4      # 树摆角度（度）
SNOWMAN_H = 88   # 雪人贴片目标高
SLEIGH_W = 95    # 雪橇贴片目标宽


def bbox_of(im, th=TH):
    g = im.convert("RGB")
    px = g.load()
    w, h = g.size
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            r, gg, b = px[x, y]
            if r > th or gg > th or b > th:
                if x < x0: x0 = x
                if x > x1: x1 = x
                if y < y0: y0 = y
                if y > y1: y1 = y
    return (x0, y0, x1 + 1, y1 + 1)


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
    sizes = {}

    # ---- 背景三帧（树摆） ----
    bg = Image.open(os.path.join(SPR, "bg_winter.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    px = bg.load()

    # 树区域 = 绿色像素集合的 bbox（松绿霓虹：g 明显高于 r/b）
    gx0, gy0, gx1, gy1 = 240, 240, -1, -1
    for y in range(240):
        for x in range(240):
            r, g, b = px[x, y]
            if g > 80 and g > r + 25 and g > b + 25:
                if x < gx0: gx0 = x
                if x > gx1: gx1 = x
                if y < gy0: gy0 = y
                if y > gy1: gy1 = y
    print("绿像素（树）bbox =", (gx0, gy0, gx1, gy1))

    # 树顶星：树冠上方的金色像素质心（星在绿 bbox 上方）
    sx_sum = sy_sum = n = 0
    for y in range(max(0, gy0 - 26), gy0):
        for x in range(gx0, gx1 + 1):
            r, g, b = px[x, y]
            if r > 150 and g > 120 and b < 130 and r > b + 40:
                sx_sum += x; sy_sum += y; n += 1
    if n > 0:
        star = (int(sx_sum / n), int(sy_sum / n))
    else:
        star = ((gx0 + gx1) // 2, max(4, gy0 - 12))
    print("树顶星坐标 =", star, "(采样 %d px)" % n)

    # 旋转区域：树 bbox + 边距（顶部加大把星星包进来；底部只留一点点，
    # 避免把树脚的雪地线一起转出波纹）。pad_x 收紧到 12（±1.4° 树顶最大位移
    # 仅 ~3.4px，仍有 3 倍余量），减少把两侧重叠的房檐一起带转。
    pad_x, pad_top, pad_bot = 12, 34, 6
    rx0 = max(0, gx0 - pad_x)
    ry0 = max(0, gy0 - pad_top)
    rx1 = min(240, gx1 + pad_x)
    pivot_y = gy1                      # 树干基部 = 绿 bbox 底
    ry1 = min(240, pivot_y + pad_bot)
    cx = (gx0 + gx1) // 2
    print("旋转区域 =", (rx0, ry0, rx1, ry1), "枢轴 =", (cx, pivot_y))

    region = bg.crop((rx0, ry0, rx1, ry1))
    for i, ang in enumerate((-SWING, 0.0, SWING)):
        rot = region.rotate(
            ang, resample=Image.BICUBIC,
            center=(cx - rx0, pivot_y - ry0), fillcolor=(0, 0, 0))
        frame = bg.copy()
        frame.paste(rot, (rx0, ry0))
        raw = to565(frame)
        assert len(raw) == 240 * 240 * 2
        name = "bg_%d" % i
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(raw)
        sizes[name] = [240, 240]
        print("  -> %s.bin  240x240  %d bytes  (angle %+.1f)" % (name, len(raw), ang))
    sizes["tree_star"] = [star[0], star[1]]

    # ---- 雪人贴片（高 88px） ----
    im = Image.open(os.path.join(SPR, "snowman.png")).convert("RGB")
    box = (136, 47, 891, 975)
    print("snowman.png 给定包围盒=%s 实测=%s" % (box, bbox_of(im)))
    crop = im.crop(box)
    sh = SNOWMAN_H
    sw = int(round(crop.width * sh / crop.height))
    crop = crop.resize((sw, sh), Image.LANCZOS)
    raw = to565(crop)
    with open(os.path.join(OUT, "snowman.bin"), "wb") as f:
        f.write(raw)
    sizes["snowman"] = [sw, sh]
    print("  -> snowman.bin  %dx%d  %d bytes" % (sw, sh, len(raw)))

    # ---- 雪橇队贴片两帧（宽 95px） ----
    for fn, name, box in (
            ("sleigh_a.png", "sleigh_a", (28, 280, 995, 737)),
            ("sleigh_b.png", "sleigh_b", (46, 280, 995, 737))):
        im = Image.open(os.path.join(SPR, fn)).convert("RGB")
        print("%s 给定包围盒=%s 实测=%s" % (fn, box, bbox_of(im)))
        crop = im.crop(box)
        swd = SLEIGH_W
        shh = int(round(crop.height * swd / crop.width))
        crop = crop.resize((swd, shh), Image.LANCZOS)
        raw = to565(crop)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(raw)
        sizes[name] = [swd, shh]
        print("  -> %s.bin  %dx%d  %d bytes" % (name, swd, shh, len(raw)))

    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    total = 0
    for k in sizes:
        if isinstance(sizes[k], list) and k != "tree_star":
            total += os.path.getsize(os.path.join(OUT, k + ".bin"))
    print("sizes.json 写好，素材总字节 %d" % total)


if __name__ == "__main__":
    main()
