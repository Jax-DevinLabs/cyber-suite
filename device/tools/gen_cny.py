# -*- coding: utf-8 -*-
"""gen_cny.py —— 春节烟花主题 v2.3.1 素材生成（一次性脚本）

输入（device/docs/ref/sprites_cny/，1024×1024 纯黑底 PNG）：
  bg_cny_v2.png 无角色背景 v2（老板反馈：建筑缩小当陪衬、聚焦烟花+舞狮）：
                牌坊/侧屋缩到六成贴左右角落，中部大空地，地面霓虹地线
                （实测 240 缩放后：地线 y≈209，内容 bbox 下沿 y≈223，
                  上 57% 天空纯净留给烟花；水印区已盖黑，烘焙时再兜底抹一遍）
  lion_a.png    舞狮站姿预备   bbox(68,103,961,877)   高 774
  lion_b.png    迈步           bbox(68,103,961,876)   高 773
  lion_c.png    作揖/下蹲      bbox(62,176,961,876)   高 700

输出（device/firmware/themes/fireworks/）：
  bg.bin              240×240 RGB565 大端背景（115200 字节）
  lion_a/b/c.bin      舞狮贴片（统一缩放系数，脚底对齐）
  lion_a/b/c_r.bin    水平镜像帧（回程走位朝右用）
  sizes.json          每个 bin 的 w×h

关键点：三帧 bbox 底部一致（同一地面线）但 c 帧更矮（下蹲），
必须用同一个缩放系数（a 帧高 774 → 240 画布上 96px），
不能各自拉到同高，否则下蹲帧会被拉回站姿。
b/c 帧裁剪底边统一延到 877（补一行纯黑），保证脚底逐像素对齐。
键色：纯黑底 → RGB565 后 0x0000，blit_key(key=0) 透明。
"""
import json
import os

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites_cny")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "fireworks")

# (输出名, 源文件, 裁剪框 x0,y0,x1,y1)；底边统一 877 = 三帧同一地面线
LIONS = [
    ("lion_a", "lion_a.png", (68, 103, 961, 877)),
    ("lion_b", "lion_b.png", (68, 103, 961, 877)),
    ("lion_c", "lion_c.png", (62, 176, 961, 877)),
]
BASE_H = 774.0        # a 帧包围盒高
TARGET_H = 96.0       # 240 画布上的目标高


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
    """水平镜像（朝向翻转，回程走位用）"""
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

    # ---- 背景：240×240，水印兜底抹黑（新图水印区 (840,945)-(1024,1024)，已盖黑再兜底）----
    bg = Image.open(os.path.join(SPR, "bg_cny_v2.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    px = bg.load()
    for y in range(220, 240):          # 水印缩放后 x≥196 / y≥221，多留余量
        for x in range(194, 240):
            px[x, y] = (0, 0, 0)
    raw = to565(bg)
    assert len(raw) == 240 * 240 * 2
    with open(os.path.join(OUT, "bg.bin"), "wb") as f:
        f.write(raw)
    sizes["bg"] = [240, 240]
    print("bg.bin  240x240  %d bytes（水印已抹黑）" % len(raw))

    # ---- 舞狮：统一缩放系数（a 帧高为基准）----
    scale = TARGET_H / BASE_H
    for name, fn, box in LIONS:
        im = Image.open(os.path.join(SPR, fn)).convert("RGB")
        crop = im.crop(box)
        sw = int(round(crop.width * scale))
        sh = int(round(crop.height * scale))
        crop = crop.resize((sw, sh), Image.LANCZOS)
        raw = to565(crop)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(raw)
        sizes[name] = [sw, sh]
        print("%s.bin  %dx%d  %d bytes" % (name, sw, sh, len(raw)))
        # 镜像帧（朝右，回程走位）
        with open(os.path.join(OUT, name + "_r.bin"), "wb") as f:
            f.write(mirror(raw, sw, sh))
        sizes[name + "_r"] = [sw, sh]

    with open(os.path.join(OUT, "sizes.json"), "w") as f:
        json.dump(sizes, f)
    total = sum(os.path.getsize(os.path.join(OUT, k + ".bin")) for k in sizes)
    print("sizes.json 写好，bin 总字节 %d" % total)


if __name__ == "__main__":
    main()
