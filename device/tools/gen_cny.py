# -*- coding: utf-8 -*-
"""gen_cny.py —— 春节烟花主题 v2.4.0 素材生成（一次性脚本）

老板反馈 v3（三点）：①狮子底下空了太大区域 ②建筑要贴两边给狮子中间空间
③天空要预留更多地方让烟花绽放 → 美工重排背景为 bg_cny_v4。

背景手术（PIL 切片重组，不重新生成，变形最小）：
源图 device/docs/ref/sprites_cny/bg_cny_v3.png（1024×1024，实测：牌坊含顶饰
x36-455 顶 y336、灯笼群 x408-700 顶 y328 穗底 y636、侧屋 x736-892 顶 y352、
蓝波浪三段 y546-622、地线 y626-674 核心 y652、基座纹理 y672-751）
1) 地线带原位铺（中段 x436-742 + 干净线段平铺接两端建筑切片）
2) 牌坊切片 (36,316,460,760) ×0.84 贴左（内含地线段/左波浪/基座），
   抹掉切片内灯笼残片；顶饰落 y≈385（240 缩放 ≥90）
3) 灯笼群切片 (462,322,704,640) ×0.75，区内蓝波浪碎线按颜色(b≥r)抹除，
   贴顶 y384（240 缩放 y90）→ 天空中部让给烟花
4) 侧屋切片 (724,336,908,764) ×0.85 贴右，地线与中段连续
5) 底部大空白压掉：y750 以下全黑，只加一条前景台面霓虹线 y878
   （240 缩放 y≈205，狮子脚踩位 y200-215 有落点）

输出（device/firmware/themes/fireworks/）：
  bg.bin              240×240 RGB565 大端背景（115200 字节）
  lion_a/b/c.bin      舞狮贴片（统一缩放系数，脚底对齐，沿用 v3 素材不重烘逻辑）
  lion_a/b/c_r.bin    水平镜像帧（回程走位朝右用）
  sizes.json          每个 bin 的 w×h

关键点：三帧 bbox 底部一致（同一地面线）但 c 帧更矮（下蹲），
必须用同一个缩放系数（a 帧高 774 → 240 画布上 96px），
不能各自拉到同高，否则下蹲帧会被拉回站姿。
b/c 帧裁剪底边统一延到 877（补一行纯黑），保证脚底逐像素对齐。
键色：纯黑底 → RGB565 后 0x0000，blit_key(key=0) 透明。

bg_cny_v4 240 缩放实测（开发员工校准用）：
  内容最高点 y≈90（天空 y0-90 全净）
  地线亮线 y≈148-156（核心 y152）
  左牌坊 x≈0-84（基座底 y≈171），右侧屋 x≈204-239（基座底 y≈171）
  两楼间净空 x≈84-204（净宽 ≈120，狮子活动区）
  地面纹理底缘 y≈172，其下压黑；前景台面线 y≈202-208
"""
import json
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SPR = os.path.join(ROOT, "device", "docs", "ref", "sprites_cny")
OUT = os.path.join(ROOT, "device", "firmware", "themes", "fireworks")

S = 0.84    # 牌坊缩放（顶饰 y≥90 的约束）
SL = 0.75   # 灯笼群缩放
SH = 0.85   # 侧屋缩放

# (输出名, 源文件, 裁剪框 x0,y0,x1,y1)；底边统一 877 = 三帧同一地面线
LIONS = [
    ("lion_a", "lion_a.png", (68, 103, 961, 877)),
    ("lion_b", "lion_b.png", (68, 103, 961, 877)),
    ("lion_c", "lion_c.png", (62, 176, 961, 877)),
]
BASE_H = 774.0        # a 帧包围盒高
TARGET_H = 96.0       # 240 画布上的目标高


def erase(img, box):
    p = img.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            p[x, y] = (0, 0, 0)
    return img


def erase_cool(img, box):
    """区内的冷色像素（b≥r，蓝波浪）抹黑，暖色（灯笼穗）保留"""
    p = img.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b = p[x, y]
            if b >= r:
                p[x, y] = (0, 0, 0)
    return img


def build_bg_v4():
    """bg_cny_v3.png → bg_cny_v4.png（PIL 手术重排）"""
    im = Image.open(os.path.join(SPR, "bg_cny_v3.png")).convert("RGB")
    canvas = Image.new("RGB", (1024, 1024), (0, 0, 0))

    # 1) 灯笼群切片：抹区内蓝波浪碎线（波浪冷色与灯笼穗暖色交错，按颜色判别）
    lant = im.crop((462, 322, 704, 640))
    lant = erase_cool(lant, (0, 544 - 322, lant.width, 640 - 322))
    lant = erase(lant, (0, 112, 32, 182))            # 灯笼#2 右半残片
    lant = lant.resize((round(lant.width * SL), round(lant.height * SL)), Image.LANCZOS)
    lant_top = 384
    lant_x = 530 - lant.width // 2

    # 2) 中段地线带（先铺，建筑切片后覆盖两端；避开牌坊腿 ≤432 与侧屋 ≥736）
    band = im.crop((436, 626, 742, 674))
    band = erase(band, (520 - 436, 0, 545 - 436, 640 - 626))   # 牌坊旁灯笼穗
    canvas.paste(band, (436, 626))
    canvas.paste(im.crop((440, 626, 494, 674)), (382, 626))    # 接牌坊切片右缘
    canvas.paste(im.crop((560, 626, 680, 674)), (742, 626))    # 接侧屋切片左缘

    # 3) 牌坊切片 ×0.84 贴左（内含地线段/左波浪/基座），抹掉灯笼残片
    arch = im.crop((36, 316, 460, 760))
    arch = arch.resize((round(arch.width * S), round(arch.height * S)), Image.LANCZOS)
    arch = erase(arch, (342, 102, 356, 156))         # 灯笼#2 左半残片
    arch = erase(arch, (311, 9, 356, 82))            # 灯笼#1（顶部侵入天空）
    arch_top = 650 - round((652 - 316) * S) + 2      # 370（再压 2px 保证顶饰 ≥y90）
    canvas.paste(arch, (0, arch_top))

    # 4) 灯笼群（贴顶 y384）
    canvas.paste(lant, (lant_x, lant_top))

    # 5) 侧屋切片 ×0.85 贴右
    house = im.crop((724, 336, 908, 764))
    house = house.resize((round(house.width * SH), round(house.height * SH)), Image.LANCZOS)
    house_top = 650 - round((652 - 336) * SH)        # 381
    canvas.paste(house, (1024 - house.width, house_top))

    # 6) 前景台面线 y878 + 辉光（加色叠加），狮子脚位 y853-917 有落点
    glow = Image.new("RGB", (1024, 1024), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.line([(24, 878), (1000, 878)], fill=(200, 120, 45), width=9)
    glow = glow.filter(ImageFilter.GaussianBlur(6))
    core = Image.new("RGB", (1024, 1024), (0, 0, 0))
    cd = ImageDraw.Draw(core)
    cd.line([(26, 878), (998, 878)], fill=(241, 169, 93), width=3)
    cd.line([(26, 878), (998, 878)], fill=(255, 196, 120), width=1)
    cp = canvas.load(); gp = glow.load(); kp = core.load()
    for y in range(855, 905):
        for x in range(1024):
            r1, g1, b1 = cp[x, y]
            r2, g2, b2 = gp[x, y]
            r3, g3, b3 = kp[x, y]
            cp[x, y] = (max(r1, r2, r3), max(g1, g2, g3), max(b1, b2, b3))

    out = os.path.join(SPR, "bg_cny_v4.png")
    canvas.save(out)
    print("bg_cny_v4.png 已组装 ->", out)
    return canvas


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

    # ---- 背景：bg_cny_v4 → 240×240，水印兜底抹黑 ----
    bg = build_bg_v4()
    bg = bg.resize((240, 240), Image.LANCZOS)
    px = bg.load()
    for y in range(218, 240):          # 水印角兜底（v3 系图右下角，实测已纯黑）
        for x in range(194, 240):
            px[x, y] = (0, 0, 0)
    raw = to565(bg)
    assert len(raw) == 240 * 240 * 2
    with open(os.path.join(OUT, "bg.bin"), "wb") as f:
        f.write(raw)
    sizes["bg"] = [240, 240]
    print("bg.bin  240x240  %d bytes" % len(raw))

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
