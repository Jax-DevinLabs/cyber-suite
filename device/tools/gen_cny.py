# -*- coding: utf-8 -*-
"""gen_cny.py —— 春节烟花主题 v2.3.2 素材生成（一次性脚本）

输入（device/docs/ref/sprites_cny/，1024×1024 纯黑底 PNG）：
  bg_cny_v3.png 无角色背景 v3（老板反馈 v2 建筑全压角落不对，v3 按回 v1 布局：
                牌坊左侧 x37-511、侧屋右侧 x740-972，中部灯笼串+霓虹地线。
                240 缩放实测：地线 y150-155，左牌坊基座底 y≈171（x33-94），
                右侧屋基座底 y≈175（x176-208），两楼空地 x103~171（上空挂灯笼，
                垂到 y≈143），内容最高点 y77（上部 2/3 天空纯净）；
                美工已盖水印，右下角阈值 8 扫描无残留，脚本保留兜底抹黑）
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

    # ---- 背景：240×240，水印兜底抹黑 ----
    # v3 实测：水印应盖在原图右下 (840,945)-(1024,1024) → 240 缩放 x≥197/y≥221，
    # 实际扫描（阈值 8）该区已纯黑零残留；兜底区按同一角坐标留 x≥194/y≥218（多留余量）
    bg = Image.open(os.path.join(SPR, "bg_cny_v3.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    px = bg.load()
    for y in range(218, 240):          # 水印角：x≥194 / y≥218（实测已纯黑，兜底无害）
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
