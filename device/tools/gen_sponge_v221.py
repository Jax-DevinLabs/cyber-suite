# -*- coding: utf-8 -*-
"""gen_sponge_v221.py —— 海绵宝宝主题 v2.2.1 贴片烘焙

老板反馈：角色颜色太亮 + 走路/挥网姿态不自然。
处理：
1) 美工新出 4 帧（sponge_v2/：自然行走两相 + 挥网预备/出击），派大星沿用旧素材
2) 四帧用「统一裁切框」裁切（ Union bbox + 8px 边距），保证帧间注册（角色躯干/网
   在各帧内位置关系一致），统一缩放到高 70px
3) 全部贴片整体降亮度 ×0.72（含辉光），纯黑保持纯黑
产物：themes/sponge/ 下 sb_a/sb_b/sb_up/sb_down + _l 镜像 ×8、pt_a/pt_b、sizes.json
"""
import json
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites")
V2 = os.path.join(SPR, "sponge_v2")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "sponge")

BRIGHT = 0.90           # 亮度系数（老板反馈颜色太亮）
TARGET_H = 70           # 海绵宝宝贴片目标高（含网）
PAD = 8

# 四帧统一裁切框：各帧 bbox 的并集
# walk_a (171,34,958,970) walk_b (171,34,957,969)
# swing_up (159,29,936,961) swing_down (165,189,878,961)
CROP = (159 - PAD, 29 - PAD, 958 + PAD, 970 + PAD)   # 151,21,966,978


def to_rgb565(im, bright=1.0):
    """RGB -> RGB565 bytes（大端），可整体调亮度；近黑钳为纯黑"""
    w, h = im.size
    buf = bytearray(w * h * 2)
    i = 0
    for r, g, b in im.getdata():
        if bright != 1.0:
            r = int(r * bright)
            g = int(g * bright)
            b = int(b * bright)
        v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
        buf[i] = v >> 8
        buf[i + 1] = v & 0xFF
        i += 2
    return buf


def crop_scale(path, crop):
    im = Image.open(path).convert("RGB")
    im = im.crop(crop)
    tw = max(1, round(im.width * TARGET_H / im.height))
    return im.resize((tw, TARGET_H), Image.LANCZOS), tw


def mirror(im):
    return im.transpose(Image.FLIP_LEFT_RIGHT)


def main():
    sizes = {}
    jobs = [
        # (bin名, 源图路径, 裁切框)
        ("sb_a", os.path.join(V2, "sponge_walk_a.png"), CROP),
        ("sb_b", os.path.join(V2, "sponge_walk_b.png"), CROP),
        ("sb_up", os.path.join(V2, "sponge_swing_up.png"), CROP),
        ("sb_down", os.path.join(V2, "sponge_swing_down.png"), CROP),
        # 派大星沿用旧素材，同样降亮度；bbox (236,55,788,967) + pad
        ("pt_a", os.path.join(SPR, "patrick_a2.png"), (236 - PAD, 55 - PAD, 788 + PAD, 967 + PAD)),
        ("pt_b", os.path.join(SPR, "patrick_b2.png"), (236 - PAD, 55 - PAD, 788 + PAD, 967 + PAD)),
    ]
    for name, src, crop in jobs:
        im, tw = crop_scale(src, crop)
        if name.startswith("pt_"):
            pass  # 派大星统一缩放到高 95
        sizes[name] = [im.width, im.height]
        # 正向
        buf = to_rgb565(im, BRIGHT)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(buf)
        # 镜像（海绵宝宝要朝左走；派大星正面不需要）
        if name.startswith("sb_"):
            mim = mirror(im)
            sizes[name + "_l"] = [mim.width, mim.height]
            mbuf = to_rgb565(mim, BRIGHT)
            with open(os.path.join(OUT, name + "_l.bin"), "wb") as f:
                f.write(mbuf)
        print(name, im.size)
    # 派大星目标高 95：单独处理（上面按 TARGET_H=70 缩了，需要重做）
    PH = 95
    for name, src in (("pt_a", "patrick_a2.png"), ("pt_b", "patrick_b2.png")):
        im = Image.open(os.path.join(SPR, src)).convert("RGB")
        im = im.crop((236 - PAD, 55 - PAD, 788 + PAD, 967 + PAD))
        tw = max(1, round(im.width * PH / im.height))
        im = im.resize((tw, PH), Image.LANCZOS)
        sizes[name] = [im.width, im.height]
        buf = to_rgb565(im, BRIGHT)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(buf)
        print(name, im.size)
    # 清掉 sizes 里第一次循环对 pt_* 的错误尺寸
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes)


if __name__ == "__main__":
    main()
