# -*- coding: utf-8 -*-
"""gen_v22.py —— 海绵主题 v2.2.0 素材生成（一次性脚本）

输入（device/docs/ref/sprites/，1024×1024 纯黑底 PNG）：
  bg_scene.png            无角色背景
  sponge_net_a/b/c.png    海绵宝宝走路两帧 + 挥网一帧
  patrick_a/b.png         派大星呼吸两帧

输出（device/firmware/themes/sponge/）：
  scene.bin               240×240 RGB565 大端背景（115200 字节）
  sb_a/sb_b/sb_c + _l 镜像.bin   海绵宝宝贴片（裁包围盒→按 a 帧比例统一缩放）
  pt_a/pt_b.bin           派大星贴片
  sizes.json              每个 bin 的 w×h

比例：海绵宝宝（含网兜）在 240 画布上高 70px，用 a 帧的缩放系数统一套到
三帧（避免挥网帧身体忽大忽小）；派大星 1.35:1 → 95px 高。
键色：纯黑底 → RGB565 后 0x0000，blit_key(key=0) 透明。
"""
import json
import os

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "sponge")

TH = 28  # 像素包围盒阈值（与美工自检一致）

# (文件名, 包围盒 x0,y0,x1,y1, 目标高)
SPONGE_SCALE_H = 70.0
SPRITES = [
    ("sponge_net_a.png", (171, 29, 949, 962), None),   # None → 用统一系数
    ("sponge_net_b.png", (171, 29, 948, 960), None),
    ("sponge_net_c.png", (57, 162, 933, 969), None),
    ("patrick_a.png", (236, 55, 788, 967), 95),
    ("patrick_b.png", (236, 55, 788, 967), 95),
]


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


def mirror(raw, w, h):
    """水平镜像（朝向翻转）"""
    out = bytearray(len(raw))
    row = w * 2
    for y in range(h):
        s = raw[y * row:(y + 1) * row]
        for x in range(w):
            sx = row - (x + 1) * 2
            d = y * row + x * 2
            out[d] = s[sx]
            out[d + 1] = s[sx + 1]
    return bytes(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    sizes = {}

    # ---- 背景 ----
    bg = Image.open(os.path.join(SPR, "bg_scene.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    raw = to565(bg)
    assert len(raw) == 240 * 240 * 2
    with open(os.path.join(OUT, "scene.bin"), "wb") as f:
        f.write(raw)
    print("scene.bin  240x240  %d bytes" % len(raw))

    # ---- 海绵宝宝统一缩放系数（按 a 帧包围盒高 933，避免挥网帧身体忽大忽小） ----
    scale = SPONGE_SCALE_H / 933.0

    for fn, box, target_h in SPRITES:
        im = Image.open(os.path.join(SPR, fn)).convert("RGB")
        real = bbox_of(im)
        print("%s 给定包围盒=%s 实测=%s" % (fn, box, real))
        crop = im.crop(box)
        if target_h is None:
            sh = int(round(crop.height * scale))
            sw = int(round(crop.width * scale))
        else:
            sh = target_h
            sw = int(round(crop.width * target_h / crop.height))
        crop = crop.resize((sw, sh), Image.LANCZOS)
        base = os.path.splitext(fn)[0]
        name = {"sponge_net_a": "sb_a", "sponge_net_b": "sb_b",
                "sponge_net_c": "sb_c", "patrick_a": "pt_a",
                "patrick_b": "pt_b"}[base]
        raw = to565(crop)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(raw)
        sizes[name] = [sw, sh]
        print("  -> %s.bin  %dx%d  %d bytes" % (name, sw, sh, len(raw)))
        if name.startswith("sb"):  # 海绵宝宝要左右镜像（朝向翻转）
            with open(os.path.join(OUT, name + "_l.bin"), "wb") as f:
                f.write(mirror(raw, sw, sh))
            sizes[name + "_l"] = [sw, sh]

    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    total = sum(os.path.getsize(os.path.join(OUT, k + ".bin")) for k in sizes)
    print("sizes.json 写好，贴片总字节 %d" % total)


if __name__ == "__main__":
    main()
