# -*- coding: utf-8 -*-
"""gen_ray.py —— 霓虹主题 v2.4.0 鳐鱼贴片烘焙（一次性脚本）

输入（device/docs/ref/sprites_ray/，1024×1024 纯黑底霓虹线稿，正面朝镜头）：
  ray_a.png 两翼上扬 / ray_b.png 放平 / ray_c.png 下压（美工自检合格）

做法（对齐 gen_sponge_v221.py 的统一裁切框工艺）：
1) 三帧各自实测非黑 bbox，取并集 + 8px 边距 = 统一裁切框（帧间注册：
   躯干/尾巴在三帧内位置关系一致，扇鳍时不会整体跳动）
2) 同一缩放系数把统一裁切框缩到翼展 76px（以 b 帧 bbox 宽为基准量级，
   鱼缸里比螃蟹大、不抢主角）
3) RGB565 大端（黑=0x0000，_fast_blit_add 加色天然透明），
   另存水平镜像 _m 帧（掉头换向用）

产物（device/firmware/themes/neon/）：
  ray_a/ray_b/ray_c.bin + ray_a_m/ray_b_m/ray_c_m.bin + sizes.json（w/h）
"""
import json
import os

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "device", "docs", "ref", "sprites_ray")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "neon")

TH = 28        # 非黑像素阈值（与 gen_winter.py 一致）
PAD = 8        # 统一裁切框外边距
TARGET_W = 76  # 目标翼展 px


def bbox_of(path):
    im = Image.open(path).convert("RGB")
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
    frames = ("ray_a", "ray_b", "ray_c")

    # ---- 1) 实测各帧 bbox，取并集 + 边距 = 统一裁切框 ----
    boxes = {}
    for name in frames:
        boxes[name] = bbox_of(os.path.join(SRC, name + ".png"))
        print("%s bbox = %s" % (name, boxes[name]))
    ux0 = min(b[0] for b in boxes.values()) - PAD
    uy0 = min(b[1] for b in boxes.values()) - PAD
    ux1 = max(b[2] for b in boxes.values()) + PAD
    uy1 = max(b[3] for b in boxes.values()) + PAD
    crop = (max(0, ux0), max(0, uy0), min(1024, ux1), min(1024, uy1))
    print("统一裁切框 =", crop, "尺寸", (crop[2] - crop[0], crop[3] - crop[1]))

    # ---- 2) 同一裁切框 + 同一缩放系数 → 翼展 76px ----
    cw = crop[2] - crop[0]
    ch = crop[3] - crop[1]
    tw = TARGET_W
    th = max(1, round(ch * tw / cw))
    print("统一缩放 %dx%d -> %dx%d (系数 %.4f)" % (cw, ch, tw, th, tw / cw))

    sizes = {"w": tw, "h": th}
    for name in frames:
        im = Image.open(os.path.join(SRC, name + ".png")).convert("RGB").crop(crop)
        im = im.resize((tw, th), Image.LANCZOS)
        for suffix, img in (("", im), ("_m", im.transpose(Image.FLIP_LEFT_RIGHT))):
            raw = to565(img)
            fn = os.path.join(OUT, name + suffix + ".bin")
            with open(fn, "wb") as f:
                f.write(raw)
            print("  -> %s.bin  %dx%d  %d bytes" % (name + suffix, tw, th, len(raw)))
    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    print("sizes.json:", sizes)


if __name__ == "__main__":
    main()
