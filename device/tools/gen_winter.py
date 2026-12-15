# -*- coding: utf-8 -*-
"""gen_winter.py —— 冬季圣诞主题 v2.4.0 素材生成（一次性脚本）

输入（device/docs/ref/sprites_xmas/，1024×1024 纯黑底 PNG）：
  bg_winter_v2.png  无树无雪花背景（教堂房群原位 / 月 / 雪堆线 / 右 1/4 雪人空地）
  tree_sway_a/b/c.png  同一棵树三帧（a 左摆 / b 正立 / c 右摆 ±2°，含树顶金星/挂饰/树干）
  snowman.png       大雪人（白身橙鼻红围巾红帽）
  sleigh_a/b.png    横向飞行队两帧（鹿腿换相）

输出（device/firmware/themes/winter/）：
  bg.bin            240×240 RGB565 大端背景单帧（树不再烘进背景，废除 v2.3.0 三帧旋转）
  tree_a/b/c.bin    树贴片三帧：统一裁切窗口（各帧以自身树干基部锚点对齐 b 帧
                    锚点 (509,921)），统一缩放到树高约 112px —— 三帧裁出的树干
                    基部落在本贴片同一像素位，blit 时钉死在雪堆线上不跳
  snowman.bin       雪人贴片（高 88px）
  sleigh_a/b.bin    雪橇队贴片（宽 95px）
  sizes.json        每个 bin 的 w×h；tree_anchor=树锚点在贴片内坐标（三帧统一）；
                    tree_star=三帧树顶金星在贴片内坐标（星闪随摆动微移）

树干基部锚点（1024 空间，美工提供）：a(515,919) b(509,921) c(507,921)。
键色：纯黑底 → RGB565 后 0x0000，blit_key(key=0) 透明。
"""
import json
import os

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites_xmas")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "winter")

TH = 28          # 像素包围盒阈值
SNOWMAN_H = 88   # 雪人贴片目标高
SLEIGH_W = 95    # 雪橇贴片目标宽

TREE_H = 112         # 树贴片目标高（树顶到树干基部）
WIN_CX = 280         # 统一裁切窗口：锚点距左右缘（1024 空间）
WIN_TOP = 830        # 锚点距窗口上缘
WIN_BOT = 60         # 锚点距窗口下缘
# 树干基部锚点（1024 空间）
ANCHORS = {
    "tree_a": (515, 919),
    "tree_b": (509, 921),
    "tree_c": (507, 921),
}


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


def star_centroid(im, top_y, y_lim):
    """树冠上方金星像素质心（金色：亮且偏暖）"""
    px = im.load()
    sx = sy = n = 0
    for y in range(top_y, y_lim):
        for x in range(im.width):
            r, g, b = px[x, y]
            if r > 150 and g > 120 and b < 130 and r > b + 40:
                sx += x; sy += y; n += 1
    return (sx / n, sy / n, n) if n else None


def main():
    os.makedirs(OUT, exist_ok=True)
    sizes = {}

    # ---- 背景单帧（无树：树全部走贴片层） ----
    bg = Image.open(os.path.join(SPR, "bg_winter_v2.png")).convert("RGB")
    bg = bg.resize((240, 240), Image.LANCZOS)
    raw = to565(bg)
    assert len(raw) == 240 * 240 * 2
    with open(os.path.join(OUT, "bg.bin"), "wb") as f:
        f.write(raw)
    sizes["bg"] = [240, 240]
    print("  -> bg.bin  240x240  %d bytes（单帧，无树）" % len(raw))

    # ---- 树贴片三帧：统一裁切窗口 + 各帧锚点对齐 b 帧锚点 ----
    tb = Image.open(os.path.join(SPR, "tree_sway_b.png")).convert("RGB")
    tb_bbox = bbox_of(tb)
    ax_b, ay_b = ANCHORS["tree_b"]
    tree_h_1024 = ay_b - tb_bbox[1]        # 树顶到树干基部（含金星）
    s = TREE_H / float(tree_h_1024)
    sw = int(round((WIN_CX * 2) * s))
    sh = int(round((WIN_TOP + WIN_BOT) * s))
    anchor = (int(round(WIN_CX * sw / float(WIN_CX * 2))),
              int(round(WIN_TOP * sh / float(WIN_TOP + WIN_BOT))))
    print("树高 1024 空间 = %d px → 缩放系数 %.5f，贴片 %dx%d，锚点在贴片内 %s"
          % (tree_h_1024, s, sw, sh, anchor))

    stars = []
    for fn, name in (("tree_sway_a.png", "tree_a"),
                     ("tree_sway_b.png", "tree_b"),
                     ("tree_sway_c.png", "tree_c")):
        im = Image.open(os.path.join(SPR, fn)).convert("RGB")
        ax, ay = ANCHORS[name]
        bb = bbox_of(im)
        # 窗口以「自身锚点」为基准裁 → 三帧树干基部落在贴片同一像素位
        x0, y0 = ax - WIN_CX, ay - WIN_TOP
        x1, y1 = ax + WIN_CX, ay + WIN_BOT
        assert 0 <= x0 and x1 <= im.width and 0 <= y0 and y1 <= im.height
        assert bb[0] >= x0 and bb[2] <= x1 and bb[1] >= y0 and bb[3] <= y1, \
            "%s bbox %s 超出窗口 %s" % (fn, bb, (x0, y0, x1, y1))
        crop = im.crop((x0, y0, x1, y1)).resize((sw, sh), Image.LANCZOS)
        raw = to565(crop)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            f.write(raw)
        sizes[name] = [sw, sh]
        # 树顶金星：贴片内坐标（相对贴片左上角），随摆动帧微移
        st = star_centroid(im, bb[1], bb[1] + 170)
        if st:
            stx = int(round((st[0] - x0) * s))
            sty = int(round((st[1] - y0) * s))
        else:
            stx, sty = anchor[0], max(2, anchor[1] - TREE_H - 4)
        stars.append([stx, sty])
        print("  -> %s.bin  %dx%d  %d bytes  (锚点 1024=%s, 星=%s)"
              % (name, sw, sh, len(raw), (ax, ay), (stx, sty)))
    sizes["tree_anchor"] = [anchor[0], anchor[1]]
    sizes["tree_star"] = stars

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
        if isinstance(sizes[k], list) and k not in ("tree_anchor", "tree_star"):
            total += os.path.getsize(os.path.join(OUT, k + ".bin"))
    print("sizes.json 写好，素材总字节 %d（bg 115KB + 树三帧 + 雪人/雪橇）" % total)


if __name__ == "__main__":
    main()
