# -*- coding: utf-8 -*-
"""gen_sponge_net.py —— 海绵宝宝主题 v2.4.1 挥网帧重制（一次性脚本）

老板反馈：sb_down 现在是把网"铺到地上"，要求改成在空中挥网。
处理：
1) 美工用 ImageGen image-to-image（以 sponge_swing_up.png 为底图保身份）
   重出一帧"挥网中"：双手把网杆挥到头顶前上方空中，网兜悬空张开（网口离地）。
   新源图 sponge_swing_down_v2.png（1536×1536，先归一到 1024×1024）。
2) 裁切与 sb_up 尽量同框：窗口尺寸与 v2.2.1 的 CROP 完全一致（815×957），
   锚定方式 = 角色 bbox 底边对齐（脚踩同一地面线）+ bbox 中心 x 对齐
   （两帧的网分别在右上/左上，bbox 中心近似躯干中心），
   保证 sb_up → sb_down 切换时角色躯干不跳变。
3) 缩放到高 70px（与 sb_up 同规格 → 60×70），亮度 ×0.90（与现有贴片一致），
   右下角水印兜底抹黑，RGB565 大端（黑=0x0000 键控透明）。

产物（device/firmware/themes/sponge/）：
  sb_down.bin + sb_down_l.bin（水平镜像），并更新 sizes.json 对应键。
"""
import json
import os

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V2 = os.path.join(ROOT, "device", "docs", "ref", "sprites", "sponge_v2")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "sponge")

BRIGHT = 0.90     # 亮度系数（与 v2.2.1 贴片一致）
TARGET_H = 70     # 与 sb_up 同规格
TH = 28           # 非黑像素阈值

# v2.2.1 四帧统一裁切框（151,21,966,978），窗口尺寸必须与它一致
REF_CROP = (151, 21, 966, 978)
WIN_W = REF_CROP[2] - REF_CROP[0]   # 815
WIN_H = REF_CROP[3] - REF_CROP[1]   # 957
# sb_up bbox(157,26,938,963) 在 REF_CROP 内的锚点：
#   脚底距裁切框底边 15px；躯干中心距裁切框左缘 396.5px
SB_UP_BBOX = (157, 26, 938, 963)
FOOT_MARGIN = REF_CROP[3] - SB_UP_BBOX[3]                        # 15
TORSO_CX_OFFSET = (SB_UP_BBOX[0] + SB_UP_BBOX[2]) / 2.0 - REF_CROP[0]  # 396.5


def wipe_watermark(im):
    """右下角水印兜底抹黑（1024 空间；实测水印占 x903-1013 / y963-1013，
    抹黑框 x≥890 / y≥950 内无高饱和霓虹内容，安全）"""
    px = im.load()
    w, h = im.size
    for y in range(int(h * 0.928), h):
        for x in range(int(w * 0.87), w):
            px[x, y] = (0, 0, 0)
    return im


def bbox_of(im):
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


def main():
    # ---- 1) 源图归一到 1024 + 抹水印 ----
    src = os.path.join(V2, "sponge_swing_down_v2.png")
    if not os.path.exists(src):  # ImageGen 落盘名可能带 -2 后缀
        src = os.path.join(V2, "sponge_swing_down_v2-2.png")
    im = Image.open(src).convert("RGB")
    if im.size != (1024, 1024):
        im = im.resize((1024, 1024), Image.LANCZOS)
    im = wipe_watermark(im)

    # ---- 2) 按角色 bbox 锚定裁切框（底边 + 中心 x 与 sb_up 对齐）----
    bb = bbox_of(im)
    print("新帧 bbox =", bb)
    cx = (bb[0] + bb[2]) / 2.0
    x0 = int(round(cx - TORSO_CX_OFFSET))
    y1 = bb[3] + FOOT_MARGIN
    y0 = y1 - WIN_H
    # 越界钳制（窗口尺寸不变，只平移）
    if x0 < 0: x0 = 0
    if x0 + WIN_W > 1024: x0 = 1024 - WIN_W
    if y0 < 0: y0 = 0
    if y1 > 1024: y1 = 1024; y0 = 1024 - WIN_H
    crop = (x0, y0, x0 + WIN_W, y0 + WIN_H)
    print("对齐裁切框 =", crop, "（窗口 %dx%d 与 v2.2.1 CROP 一致）" % (WIN_W, WIN_H))

    # ---- 3) 缩放到高 70 + 烘 bin（正向 + 水平镜像）----
    im = im.crop(crop)
    tw = max(1, round(im.width * TARGET_H / im.height))
    im = im.resize((tw, TARGET_H), Image.LANCZOS)
    print("缩放 -> %dx%d" % (tw, TARGET_H))
    sizes_path = os.path.join(OUT, "sizes.json")
    with open(sizes_path) as f:
        sizes = json.load(f)
    for name, img in (("sb_down", im), ("sb_down_l", im.transpose(Image.FLIP_LEFT_RIGHT))):
        buf = to_rgb565(img, BRIGHT)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(buf)
        sizes[name] = [img.width, img.height]
        print("  -> %s.bin  %dx%d  %d bytes" % (name, img.width, img.height, len(buf)))
    with open(sizes_path, "w") as f:
        json.dump(sizes, f)
    print("sizes.json 已更新 sb_down/sb_down_l")


if __name__ == "__main__":
    main()
