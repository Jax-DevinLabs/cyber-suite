# -*- coding: utf-8 -*-
"""gen_sponge_v23.py —— 海绵宝宝主题 v2.3.0 素材烘焙

老板反馈：比奇堡背景不像 + 派大星要有运动轨迹。
处理：
1) 美工新背景 bg_scene_v2.png（菠萝屋 + 三朵花云 + 珊瑚海葵 + 水草 + 沙丘线）→ scene.bin
2) 派大星迈步两帧 patrick_walk_a/b.png：两帧用统一裁切框（bbox 并集 + 8px pad），
   亮度 ×0.90（与现有贴片一致），缩放到高 95px（与现有 pt_a/pt_b 同规格）
   → ptw_a/ptw_b + _m 水平镜像 ×2 + sizes.json 更新
现有 sb_*/pt_* 不重烘，全部保留。
"""
import json
import os
from PIL import Image, ImageEnhance

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "sponge")

BRIGHT = 0.90           # 亮度系数（与 v2.2.1 贴片一致）
PH = 95                 # 派大星目标高（与 pt_a/pt_b 同规格）
PAD = 8

# 两帧统一裁切框：walk_a bbox(229,49,792,973) ∪ walk_b bbox(229,49,792,963) + pad
CROP = (229 - PAD, 49 - PAD, 792 + PAD, 973 + PAD)   # 221,41,800,981


def to_rgb565(im, bright=1.0):
    """RGB -> RGB565 bytes（大端），可整体调亮度；近黑经 565 量化后仍为 0x0000"""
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


def mirror(im):
    return im.transpose(Image.FLIP_LEFT_RIGHT)


def main():
    # ---- 1) 新背景 scene.bin（240x240 LANCZOS + 整体提亮 1.18，减死黑感）----
    bg = Image.open(os.path.join(SPR, "bg_scene_v2.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    bg = ImageEnhance.Brightness(bg).enhance(1.18)
    raw = to_rgb565(bg)
    assert len(raw) == 240 * 240 * 2
    with open(os.path.join(OUT, "scene.bin"), "wb") as f:
        f.write(raw)
    print("scene.bin  240x240  %d bytes" % len(raw))

    # ---- 2) 派大星迈步两帧（正向 + 镜像）----
    sizes_path = os.path.join(OUT, "sizes.json")
    with open(sizes_path) as f:
        sizes = json.load(f)
    for name, src in (("ptw_a", "patrick_walk_a2.png"), ("ptw_b", "patrick_walk_b2.png")):
        im = Image.open(os.path.join(SPR, src)).convert("RGB")
        im = im.crop(CROP)
        tw = max(1, round(im.width * PH / im.height))
        im = im.resize((tw, PH), Image.LANCZOS)
        sizes[name] = [im.width, im.height]
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(to_rgb565(im, BRIGHT))
        mim = mirror(im)
        sizes[name + "_m"] = [mim.width, mim.height]
        with open(os.path.join(OUT, name + "_m.bin"), "wb") as f:
            f.write(to_rgb565(mim, BRIGHT))
        print(name, im.size, "+ _m")
    with open(sizes_path, "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes)
    total = sum(os.path.getsize(os.path.join(OUT, k + ".bin")) for k in sizes)
    print("贴片总字节 %d" % total)


if __name__ == "__main__":
    main()
