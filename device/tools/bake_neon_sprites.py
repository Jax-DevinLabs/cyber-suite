# -*- coding: utf-8 -*-
"""bake_neon_sprites.py —— 霓虹线条生物 → 区段化帧数据（设备端 blit 用）

画法 = 网页版 neon_exact.html 的轮廓点表（PIL 重现）：
  细亮线 + 微光晕（粗暗线打底），黑底透明区段化存储
每生物 4 个摆尾相位 × 2 镜像 = 8 帧
输出：neon_sprites.bin + neon_index.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware"))
from PIL import Image, ImageDraw

# 设备端点表（与 themes/neon/theme.py 保持一致——直接 import 会带 MicroPython 依赖，
# 这里复制关键定义，保持同步注释）
def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

def seabed(x):
    # 与 themes/neon/theme.py 的 seabed 保持一致
    return int(219.0 + 3.4 * math.sin(x * 0.026) + 1.8 * math.sin(x * 0.061 + 1.1))


def quad(p0, p1, p2, n=5):
    pts = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        pts.append((u*u*p0[0] + 2*u*t*p1[0] + t*t*p2[0],
                    u*u*p0[1] + 2*u*t*p1[1] + t*t*p2[1]))
    return pts

def cubic(p0, p1, p2, p3, n=6):
    pts = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        pts.append((u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0],
                    u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]))
    return pts

def close(pts):
    out = list(pts); out.append(pts[0]); return out

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware",
                     "themes", "neon")

# 与 theme.py 相同的轮廓
FISH_BODY = (
    [(12, 1)] + quad((13, -5), (6, -9), (-4, -8), 4) +
    quad((-4, -8), (-12, -5), (-13, 2), 3) +
    quad((-13, 2), (-5, 8), (4, 8), 4) +
    quad((4, 8), (12, 5), (12, 1), 2)
)
FISH_TAIL = [(-13, -4), (-19, -7), (-16, 0), (-19, 7), (-13, 4)]
FISH_DORSAL = quad((2, -9), (0, -13), (-4, -12), 3)

JELLY_BELL = (
    quad((-10, 2), (-10, -13), (0, -13), 4) +
    quad((0, -13), (10, -13), (10, 2), 4) +
    quad((10, 2), (0, 5), (-10, 2), 3)
)
JELLY_LINE = [(-10, 0), (10, 0)]
JELLY_TENT = [
    [(-7, 3), (-7, 9), (-8, 15)], [(-3.5, 3), (-3.5, 10), (-2.5, 16)],
    [(0, 3), (0, 10), (0, 16)], [(3.5, 3), (4.5, 10), (3.5, 16)],
    [(7, 3), (6, 9), (8, 15)],
]

# 螃蟹（宽扁甲壳 + 2 长眼柄 + 4 腿 + 2 只明显开口大钳，红色线条）
CRAB_BODY = []
for _i in range(21):
    _a = _i / 20.0 * 6.2832
    CRAB_BODY.append((round(10.5 * math.cos(_a), 2), round(5.5 * math.sin(_a), 2)))
CRAB_EYE_STALKS = [((-3.5, -5), (-3.5, -8.5)), ((3.5, -5), (3.5, -8.5))]
CRAB_EYE_POS = [(-3.5, -9), (3.5, -9)]
CRAB_SCALE = 0.76          # 小屏上螃蟹要小一点，别压住河床
# 4 条腿：从甲壳两侧向外下伸（腿尖到 +9，贴住精灵底边不悬空）
CRAB_LEGS = [((-9, 1), (-11.5, 5), (-14.5, 8.5)), ((-8, 3.5), (-9.5, 7.5), (-10.5, 10.5)),
             ((8, 3.5), (9.5, 7.5), (10.5, 10.5)), ((9, 1), (11.5, 5), (14.5, 8.5))]
# 2 只大钳：上臂 + 明显张开的钳口（V 形）
CRAB_CLAWS = [((9.5, -2), (13, -5)), ((-9.5, -2), (-13, -5))]
CRAB_CLAW_JAWS = [((13, -5), (15.5, -6.5)), ((13, -5), (15, -2.5)),
                  ((-13, -5), (-15.5, -6.5)), ((-13, -5), (-15, -2.5))]

STAR_OUT = []
for i in range(10):
    a = -math.pi / 2 + i * math.pi / 5
    r = 8.5 if i % 2 == 0 else 3.2
    STAR_OUT.append((round(math.cos(a) * r, 2), round(math.sin(a) * r, 2)))
STAR_IN = []
for i in range(10):
    a = -math.pi / 2 + i * math.pi / 5
    r = 2.6 if i % 2 == 0 else 1
    STAR_IN.append((round(math.cos(a) * r, 2), round(math.sin(a) * r, 2)))

# 鳐鱼（头朝右，宽三角翼 + 细长尾；比普通鱼略大）
RAY_BODY = (
    quad((16, 0), (12, -6), (6, -11), 4) +        # 头前 → 上翼前缘
    quad((6, -11), (-6, -17), (-18, -14), 5) +    # 前缘 → 上翼尖（后掠）
    [(-18, -14), (-12, -5)] +                     # 翼尖 → 后缘内凹
    [(-12, -5), (-9, 0)] +                        # 尾根
    [(-9, 0), (-12, 5)] +
    [(-12, 5), (-18, 14)] +                       # 尾根 → 下翼尖
    quad((-18, 14), (-6, 17), (6, 11), 5) +       # 下翼尖 → 下翼前缘
    quad((6, 11), (12, 6), (16, 0), 4)            # → 头
)
RAY_TAIL = [(-9, 0), (-14, 0.8), (-19, 1.8), (-24, 3.0), (-29, 4.2)]
RAY_EYES = [(12, -2.4), (12, 2.4)]
RAY_GILLS = [((8, -4), (4, -6)), ((9, -1), (5, -2)), ((9, 2), (5, 3)), ((8, 5), (4, 7))]
RAY_BANDS = [quad((-16, -11), (-6, -9), (5, -6), 4),
             quad((-16, 11), (-6, 9), (5, 6), 4)]

# 海马（完整连续线条；短粗吻 / 圆头带冠 / 细颈 / 粗壮弓背 / 鼓腹 / 紧卷尾，直立）
SEAHORSE_MAIN = (
    [(9, -11), (5, -12)] +                        # 短粗吻（水平略下垂）
    quad((5, -12), (4, -15), (2, -15.5), 3) +     # 前额 → 圆头顶
    [(2, -15.5), (1.5, -18.5), (0.5, -16),        # 头顶冠（3 齿）
     (-0.5, -18), (-1.5, -15.5)] +
    quad((-1.5, -15.5), (-2.5, -11), (-1.5, -7), 3) +  # 后脑 → 细颈
    quad((-1.5, -7), (3, -3), (4, 2), 4) +        # 颈 → 背弓（右凸，身体粗）
    quad((4, 2), (3.5, 6), (1, 9), 3) +           # 背 → 尾根
    quad((1, 9), (0, 12), (-3.5, 12), 4) +        # 尾根 → 尾底（左下）
    quad((-3.5, 12), (-6.5, 10), (-6.5, 7), 3) +  # 尾左下 → 尾左
    quad((-6.5, 7), (-5, 4.5), (-2.5, 5), 3) +    # 尾左 → 尾内上
    quad((-2.5, 5), (-1, 6.8), (-2.8, 7.6), 3) +  # 内卷（一圈半，简化掉第二小圈）
    quad((-2.8, 7.6), (-4.2, 7.2), (-3.8, 5.8), 2) + # 卷心
    quad((-2.6, 6.2), (-2, 4), (-2, 2), 2) +      # 卷心 → 腹部下方
    quad((-2, 2), (-3, -2), (-1, -6), 3) +        # 鼓腹（左膨）
    quad((-1, -6), (2, -8.5), (5, -12), 2)        # 腹 → 颌下 → 吻根
)
SEAHORSE_SPINES = [((3, -5), (5.5, -7)), ((4, 0), (6.5, -2)), ((3.5, 5), (5.5, 3))]   # 背鳍 3 根

# ---------- 色板（RGB565） ----------
COLORS = {
    "fish": [rgb(94, 143, 232), rgb(240, 122, 184), rgb(245, 210, 74), rgb(95, 217, 122), rgb(249, 160, 63)],
    "jelly": [rgb(185, 140, 232), rgb(110, 225, 240), rgb(250, 150, 205)],   # 水母 3 色：紫/青/粉（添加时选未用色）
    "crab": rgb(235, 62, 62),   # 红色线条
    "star": rgb(240, 122, 184),
    "seahorse": rgb(249, 160, 63),
    "snail": rgb(249, 160, 63),
    "ray": rgb(120, 200, 255),   # 鳐鱼：青蓝
}

# ---------- 渲染参数 ----------
SPR_W = 52          # 精灵画布宽（含摆尾摆幅）
SPR_H = 44
CX = 24             # 鱼中心（头朝右）
CY = 22
PHASES = 6          # 摆尾相位（抗锯齿后 6 相位视觉已够）

def lines_for(kind, phase):
    """返回 [(点表, 摆尾系数)] 该相位该生物的所有轮廓"""
    wag = math.sin(phase * math.pi / 2) * 5.0
    if kind == "fish":
        body = [(x + (math.sin(i * 0.7) * wag * 0.25 if x < -4 else 0), y)
                for i, (x, y) in enumerate(FISH_BODY)]
        tail = [(x + wag * (1.6 if abs(x) > 15 else 0.9 if abs(x) > 13 else 0.2), y) for x, y in FISH_TAIL]
        return [(body, 1), (tail, 1), (FISH_DORSAL, 0)]
    if kind == "jelly":
        # 伞盖脉动：收缩时上抬且变窄、舒张时下压变宽（±4px，明显可见）
        p = math.sin(phase * math.pi / 2) * 4.0
        sq = math.cos(phase * math.pi / 2) * 0.10        # 伞宽涨缩 ±10%
        bell = [(x * (1.0 - sq), y - p) for x, y in JELLY_BELL]
        line = [(x * (1.0 - sq), y - p * 0.4) for x, y in JELLY_LINE]
        tent = [[(x + math.sin(phase * 1.4 + i * 1.3 + k * 0.5) * 2.6, y - p * 0.3)
                 for k, (x, y) in enumerate(tp)]
                for i, tp in enumerate(JELLY_TENT)]
        return [(bell, 1), (line, 1)] + [(t, 1) for t in tent]
    if kind == "snail":
        shell = []
        for i in range(28):
            a = i / 27.0 * 6.2832 * 2.2
            rr = 6.5 - i * 0.18
            shell.append((math.cos(a) * rr + 1, math.sin(a) * rr + 1 - i * 0.05))
        return [(shell, 0), ([(3, -4), (2, -9)], 0), ([(5, -3), (7, -8)], 0),
                ([(-7, 8), (8, 8)], 0)]
    if kind == "fish":
        # 大白眼：白色椭圆 + 蓝瞳（网页版原式：eye ellipse 2.6x3 + pupil 1）
        ex = CX + 7 * mirror
        d.ellipse([ex - 2.6, CY - 6, ex + 2.6, CY], fill=(255, 255, 255, 255))
        px_ = CX + 8 * mirror
        d.ellipse([px_ - 1, CY - 4, px_ + 1, CY - 2], fill=(r, g, b, 255))
        if mouth:
            # 张口：白色大三角口 + 上下唇（抢食）
            mx0 = CX + 12 * mirror
            d.polygon([(mx0, CY + 1.0), (mx0 + 3.2 * mirror, CY + 3.6), (mx0, CY + 4.2)],
                      fill=(255, 255, 255, 255), outline=(r, g, b, 255))
        else:
            # 锯齿小嘴（3 个小三角）
            for k in range(3):
                x0 = CX + (11.3 + k * 0.9) * mirror
                d.line([(x0, CY + 2.2), (x0 + 0.5 * mirror, CY + 3), (x0 + 0.8 * mirror, CY + 2.2)],
                       fill=(r, g, b, 255), width=1)
    if kind == "crab":
        # 四条腿走二次曲线（折线有"铁丝感"），左右交替抬起落下；钳口随相位张合
        cs = CRAB_SCALE
        sc = lambda pts: [(x * cs, y * cs) for x, y in pts]
        wob = math.sin(phase * math.pi / 6) * 0.8
        out = [(sc(CRAB_BODY), 1)] + [(sc([a, b]), 0) for a, b in CRAB_EYE_STALKS]
        for li, (a, b, c) in enumerate(CRAB_LEGS):
            lift = max(0.0, math.sin(phase * math.pi / 3 + li * 1.6)) * 2.2
            side = -1.0 if c[0] < 0 else 1.0
            b2 = (b[0] + side * lift * 0.35, b[1] - lift * 0.5)
            c2 = (c[0] + side * (lift * 0.9 + wob), c[1] - lift * 1.2)
            out.append((sc(quad(a, b2, c2, 5)), 0))
        claws = [((a[0], a[1]), (b[0], b[1] + wob * 0.5)) for a, b in CRAB_CLAWS]
        jaws = [((a[0], a[1]), (b[0], b[1] + wob * 0.4)) for a, b in CRAB_CLAW_JAWS]
        return out + [(sc([a, b]), 0) for a, b in claws] + [(sc([a, b]), 0) for a, b in jaws]
    if kind == "star":
        return [(STAR_OUT, 1), (STAR_IN, 1)]
    if kind == "ray":
        # 蝠鲼式扇翼：波沿翼展从尾传到头，翼尖幅度最大；加翼带/鳃线增加体积感
        ph = phase * math.pi / 3
        wv = lambda x: math.sin(ph - x * 0.16) * (abs(x) / 18.0) * 6.2
        body = [(x, y + wv(x)) for x, y in RAY_BODY]
        tail = []
        for i, (x, y) in enumerate(RAY_TAIL):
            tail.append((x, y + math.sin(ph + 1.0 + i * 0.5) * (1.2 + i * 0.8)))
        # 头鳍（蝠鲼标志：嘴前两个前突的"耳朵"）
        fin_top = [(12, -3), (16, -6), (18, -5), (15, -2)]
        fin_bot = [(12, 3), (16, 6), (18, 5), (15, 2)]
        fw = math.sin(ph) * 1.0
        fin_top = [(x, y + fw) for x, y in fin_top]
        fin_bot = [(x, y - fw) for x, y in fin_bot]
        bands = [[(x, y + wv(x) * 0.9) for x, y in band] for band in RAY_BANDS]
        gills = [[(x, y + wv(x) * 0.3) for x, y in g] for g in RAY_GILLS]
        return ([(body, 1), (tail, 0), (fin_top, 1), (fin_bot, 1)] +
                [(b, 0) for b in bands] + [(g, 0) for g in gills])
    if kind == "seahorse":
        # 相位动作：身体起伏 + 卷尾摆动 + 背鳍波动（6 相位各有明显不同姿态）
        bob = math.sin(phase * math.pi / 2) * 2.2         # 身体上下起伏
        tailw = math.sin(phase * math.pi / 2 + 1.0) * 3.5 # 卷尾伸缩摆动
        main = [(x + (tailw if y >= 5 else 0), y + bob * (1.0 if y < 4 else 0.35))
                for x, y in SEAHORSE_MAIN]
        fins = [((a[0], a[1] + math.sin(phase * math.pi / 2 + i) * 1.8),
                 (b[0], b[1] + math.sin(phase * math.pi / 2 + i) * 1.8))
                for i, (a, b) in enumerate(SEAHORSE_SPINES)]
        return [(main, 1)] + [(sp, 0) for sp in fins]
    return []

class _SD:
    """ImageDraw 包装：所有坐标与线宽自动 ×SS（超采样用）"""
    def __init__(self, d, ss):
        self.d = d
        self.ss = ss

    def line(self, pts, **kw):
        if "width" in kw:
            kw["width"] = max(1, int(kw["width"] * self.ss))
        self.d.line([(x * self.ss, y * self.ss) for x, y in pts], **kw)

    def ellipse(self, box, **kw):
        self.d.ellipse([box[0] * self.ss, box[1] * self.ss,
                        box[2] * self.ss, box[3] * self.ss], **kw)

    def polygon(self, pts, **kw):
        self.d.polygon([(x * self.ss, y * self.ss) for x, y in pts], **kw)


def render_coral(ctype):
    """珊瑚精灵（type 0 扇形 / type 1 半球），底部对齐画布下方，供动态增删时 blit"""
    SS = 3
    im = Image.new("RGBA", (SPR_W * SS, SPR_H * SS), (0, 0, 0, 0))
    d = _SD(ImageDraw.Draw(im), SS)
    color = rgb(240, 122, 184)      # C_PINK2
    r, g, b = (color >> 11 & 31) * 255 // 31, (color >> 5 & 63) * 255 // 63, (color & 31) * 255 // 31
    dim = (r * 35 // 100, g * 35 // 100, b * 35 // 100)
    base_y = 12                      # 底部基准（相对 CY）
    segs = []
    if ctype == 0:
        for a in (-0.7, -0.35, 0, 0.35, 0.7):
            segs.append([(0, base_y), (a * 5, base_y - 12)])
            segs.append([(a * 5, base_y - 12), (a * 12, base_y - 20)])
            segs.append([(a * 12, base_y - 20), (a * 12 + a * 4, base_y - 24)])
    else:
        for dx in range(-13, 14):
            dy = int((1 - (dx * dx) / (13.0 * 13.0)) * 9)
            segs.append([(dx, base_y - dy), (dx, base_y)])
        for i in (-2, -1, 0, 1, 2):
            segs.append([(0, base_y), (i * 5, base_y - 7 + abs(i) * 2)])
    for seg in segs:
        pts = [(CX + x, CY + y) for x, y in seg]
        d.line(pts, fill=dim + (255,), width=3)
        d.line(pts, fill=(r, g, b, 255), width=1)
    return im.resize((SPR_W, SPR_H), Image.LANCZOS)


RAY_ROLL = (0.0, 0.30, 0.72, 1.0, 0.72, 0.30)   # 6 帧：展翼→侧倾→刃身→反向侧倾→展翼
RAY_BANK = (0.0, 1.0, 1.0, 0.0, -1.0, -1.0)      # 哪一侧翼翻向观众


def ray_turn_map(x, y, phase):
    """按滚转相位把翼面压扁/拉长，做出"侧身翻转"而不是整图镜像"""
    f = RAY_ROLL[phase]
    bank = RAY_BANK[phase]
    # 滚转时一侧翼向观察者翻出（拉长），另一侧收窄；整体向尾压缩
    up = 1.0 - 0.82 * f if bank >= 0 else 1.0 + 0.18 * f
    dn = 1.0 + 0.18 * f if bank >= 0 else 1.0 - 0.82 * f
    ys = up if y < 0 else dn
    return (x * (1.0 - 0.42 * f), y * ys + bank * f * 1.4)


def ray_belly(phase):
    """翻转中露出的浅色腹面弧线（在 render_sprite 里用亮白补一笔）"""
    bank = RAY_BANK[phase]
    if bank == 0 or phase == 0 or phase == 5:
        return []
    src = RAY_BANDS[0] if bank > 0 else RAY_BANDS[1]
    return [ray_turn_map(x, y, phase) for x, y in src]


def lines_for_ray_turn(phase):
    """鳐鱼翻转六帧：翼面侧倾、腹面露出、尾鞭甩动；不是整图硬翻"""
    f = RAY_ROLL[phase]
    bank = RAY_BANK[phase]
    body = [ray_turn_map(x, y, phase) for x, y in RAY_BODY]
    tail = []
    for i, (x, y) in enumerate(RAY_TAIL):
        tail.append((x * (1.0 - 0.3 * f), y + bank * f * (2.0 + i * 1.0)))
    fins = []
    for src in ((12, -3), (16, -6), (18, -5), (15, -2)), ((12, 3), (16, 6), (18, 5), (15, 2)):
        fins.append([ray_turn_map(x, y, phase) for x, y in src])
    bands = [[ray_turn_map(x, y, phase) for x, y in band] for band in RAY_BANDS]
    gills = [[ray_turn_map(x, y, phase) for x, y in g] for g in RAY_GILLS]
    return ([(body, 1), (tail, 0), (fins[0], 1), (fins[1], 1)] +
            [(b, 0) for b in bands] + [(g, 0) for g in gills])


def render_sprite(name, phase, mirror, color, mouth=False, tilt=0.0, turn=False):
    """PIL 画一只 → RGBA 图（2x 超采样，缩小后抗锯齿+柔和辉光）"""
    kind = name.split("_")[0]      # fish_0 → fish
    SS = 3
    im = Image.new("RGBA", (SPR_W * SS, SPR_H * SS), (0, 0, 0, 0))
    d = _SD(ImageDraw.Draw(im), SS)
    r, g, b = (color >> 11 & 31) * 255 // 31, (color >> 5 & 63) * 255 // 63, (color & 31) * 255 // 31
    dim = (r * 35 // 100, g * 35 // 100, b * 35 // 100)      # 暗光晕色
    for pt_list, _ in (lines_for_ray_turn(phase) if turn else lines_for(kind, phase)):
        pts = [(CX + x * (mirror if True else 1), CY + y) for x, y in pt_list]
        d.line(pts, fill=dim + (255,), width=3)              # 光晕层（粗暗线）
        d.line(pts, fill=(r, g, b, 255), width=1)            # 亮芯
    if turn:
        belly = ray_belly(phase)
        if belly:
            pts = [(CX + x * mirror, CY + y) for x, y in belly]
            d.line(pts, fill=(150, 210, 232, 255), width=1)  # 翻转时露出的腹面
    # 眼（白点）
    if kind == "fish":
        # 大白眼：白色椭圆 + 蓝瞳（网页版原式：eye ellipse 2.6x3 + pupil 1）
        ex = CX + 7 * mirror
        d.ellipse([ex - 2.6, CY - 6, ex + 2.6, CY], fill=(255, 255, 255, 255))
        px_ = CX + 8 * mirror
        d.ellipse([px_ - 1, CY - 4, px_ + 1, CY - 2], fill=(r, g, b, 255))
        if mouth:
            # 张口：白色大三角口 + 上下唇（抢食）
            mx0 = CX + 12 * mirror
            d.polygon([(mx0, CY + 1.0), (mx0 + 3.2 * mirror, CY + 3.6), (mx0, CY + 4.2)],
                      fill=(255, 255, 255, 255), outline=(r, g, b, 255))
        else:
            # 锯齿小嘴（3 个小三角）
            for k in range(3):
                x0 = CX + (11.3 + k * 0.9) * mirror
                d.line([(x0, CY + 2.2), (x0 + 0.5 * mirror, CY + 3), (x0 + 0.8 * mirror, CY + 2.2)],
                       fill=(r, g, b, 255), width=1)
    if kind == "crab":
        for ex, ey in CRAB_EYE_POS:
            x = CX + ex * mirror * CRAB_SCALE
            yeye = CY + ey * CRAB_SCALE
            d.ellipse([x - 1.2, yeye - 1.2, x + 1.2, yeye + 1.2], fill=(r, g, b, 255))
    else:
        if kind == "ray":
            for ex, ey in RAY_EYES:
                x = CX + ex * mirror
                d.ellipse([x - 1.0, CY + ey - 1.0, x + 1.0, CY + ey + 1.0], fill=(r, g, b, 255))
        eye_pos = {"seahorse": (2, -13), "star": (1, -1)}
        if kind in eye_pos:
            ex, ey = eye_pos[kind]
            x = CX + ex * mirror
            d.ellipse([x - 1.2, CY + ey - 1.2, x + 1.2, CY + ey + 1.2], fill=(255, 255, 255, 255))
    im = im.resize((SPR_W, SPR_H), Image.LANCZOS)   # 超采样缩小 = 抗锯齿 + 柔光
    if tilt:
        im = im.rotate(tilt, resample=Image.BICUBIC, expand=True)   # 鱼身随游动方向倾斜
    return im

def to_rgb565_segs(im):
    """RGBA → 裁剪到包围盒的整块矩形 RGB565（透明处=黑）——单次 memcpy blit
    返回 (data, w, h, bx, by) 包围盒在原画布中的偏移"""
    bbox = im.getbbox()          # 非透明包围盒
    bx, by = 0, 0
    if bbox:
        bx, by = bbox[0], bbox[1]
        im = im.crop(bbox)
    w, h = im.size
    px = im.load()
    out = bytearray()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            v = rgb(r, g, b) if a > 40 else 0
            out.append(v >> 8); out.append(v & 0xFF)
    return bytes(out), w, h, bx, by

def main():
    ROOT = _ROOT
    blob = bytearray()
    index = {}
    for kind in ("fish", "jelly", "crab", "star", "seahorse", "snail", "ray"):
        col = COLORS[kind]
        variants = []
        if kind == "fish":
            for c in COLORS["fish"]:
                variants.append(("%s_%d" % (kind, COLORS["fish"].index(c)), c))
        elif kind == "jelly":
            for i, c in enumerate(COLORS["jelly"]):     # 水母 3 色版本
                variants.append(("%s_%d" % (kind, i), c))
        else:
            variants.append((kind, col))
        for name, c in variants:
            if kind == "fish":
                for mirror in (1, -1):
                    for tilt_i, tilt_deg in ((0, -20), (1, 0), (2, 20)):
                        for ph in range(2):     # 倾斜档只用 2 相位（体积控制）
                            im = render_sprite(name, ph, mirror, c, tilt=tilt_deg)
                            data, w2, h2, bx2, by2 = to_rgb565_segs(im)
                            key = "%s_%d_%d_a%d" % (name, mirror, ph, tilt_i)
                            index[key] = (w2, h2, len(blob), bx2, by2)
                            blob += data
            else:
                for mirror in (1, -1):
                    for ph in range(PHASES):
                        im = render_sprite(name, ph, mirror, c)
                        data, w2, h2, bx2, by2 = to_rgb565_segs(im)
                        key = "%s_%d_%d" % (name, mirror, ph)
                        index[key] = (w2, h2, len(blob), bx2, by2)
                        blob += data
            if kind == "ray":
                for mirror in (1, -1):
                    for ph in range(6):
                        im = render_sprite(name, ph, mirror, c, turn=True)
                        data, w2, h2, bx2, by2 = to_rgb565_segs(im)
                        index["ray_T_%d_%d" % (mirror, ph)] = (w2, h2, len(blob), bx2, by2)
                        blob += data
            # 鱼额外烘：张嘴帧（抢食时用，相位 0）
            if kind == "fish":
                for mirror in (1, -1):
                    im = render_sprite(name, 0, mirror, c, mouth=True)
                    data, w2, h2, bx2, by2 = to_rgb565_segs(im)
                    key = "%s_%d_M" % (name, mirror)
                    index[key] = (w2, h2, len(blob), bx2, by2)
                    blob += data
            # 网页预览 PNG（正向 phase0）
            im.save(os.path.join(ROOT, "spr_%s.png" % name))
    # 珊瑚精灵（2 种 type，各 1 帧；动态增删珊瑚时 blit 用）
    for ctype in (0, 1):
        im = render_coral(ctype)
        data, w2, h2, bx2, by2 = to_rgb565_segs(im)
        key = "coral_%d" % ctype
        index[key] = (w2, h2, len(blob), bx2, by2)
        blob += data
        im.save(os.path.join(ROOT, "spr_coral_%d.png" % ctype))
    with open(os.path.join(ROOT, "neon_sprites.bin"), "wb") as f:
        f.write(blob)
    lines = ["# 自动生成：霓虹精灵索引 name -> (w,h,offset)",
             "SPRITES = {"]
    for k, (w, h, off, bx, by) in sorted(index.items()):
        lines.append('    "%s": (%d, %d, %d, %d, %d),' % (k, w, h, off, bx, by))
    lines.append("}")
    lines.append("SPR_SIZE = %d" % len(blob))
    with open(os.path.join(ROOT, "neon_index.py"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("精灵:", len(index), "帧 | bin %.1f KB" % (len(blob) / 1024))
    return blob, index


def bake_plants_phases(blob, index):
    lb_blob = blob
    lb_index = index
    """水草 3 个摆动相位 → 底部 80 行整帧带（PSRAM 存，低频轮换推屏）"""
    import random
    PIN_W, PIN_H = 240, 240
    BED_Y, BED = 150, 228      # 水草带加高到 78 行，把整条弯曲河床包进去
    phases = []
    N_PH = 12   # 12 相位连续摆动（替代原 3 档跳变，v2 效果）
    for ph in range(N_PH):
        im = Image.new("RGB", (PIN_W, PIN_H), (0, 0, 0))
        d = ImageDraw.Draw(im)
        random.seed(7)
        plant_cols = [(95, 217, 122), (92, 211, 232), (240, 122, 184)]
        ph_ang = ph * (2 * math.pi / N_PH)   # 每档 30°，均匀覆盖完整摆动周期
        for i in range(6):
            px = 15 + (i * 38 + random.randint(0, 14)) % (PIN_W - 30)
            hh = 22 + random.randint(0, 30)   # 水草长一点：22-52
            base = seabed(px)                 # 水草跟着弯曲河床走
            c = plant_cols[i % 3]
            # v2 draw_kelp 画法：二次振幅（根部不动、顶部摆更宽）+ 连续相位 + 交替叶片
            pts = []
            for s in range(hh):
                frac = s / float(hh)
                amp = 7.0 * frac * frac
                xx = px + amp * math.sin(ph_ang + s * 0.13 + i)
                yy = base - s
                pts.append((int(xx), int(yy)))
            d.line(pts, fill=c, width=1)
            for s in range(8, hh, 4):
                sg = 1 if (s // 4) % 2 == 0 else -1
                frac = s / float(hh)
                amp = 7.0 * frac * frac
                xx = int(px + amp * math.sin(ph_ang + s * 0.13 + i))
                yy = int(base - s)
                d.line([(xx + sg * 2, yy), (xx, yy)], fill=c, width=1)
                d.point((xx + sg * 3, yy - 1), fill=c)
        # 河床：弯曲主线 + 下方一道暗色等高线 + 稀疏沙点（都在水草带里，不会被覆盖）
        prev = None
        for xx in range(0, PIN_W, 2):
            q = (xx, seabed(xx))
            if prev is not None:
                d.line([prev, q], fill=(249, 176, 84), width=1)
            prev = q
        prev = None
        for xx in range(0, PIN_W, 3):
            q = (xx, seabed(xx) + 4)
            if prev is not None:
                d.line([prev, q], fill=(112, 62, 46), width=1)
            prev = q
        for xx in range(4, PIN_W, 13):
            sy = seabed(xx) + 2 + (xx // 13 % 3)
            d.point((xx, sy), fill=(150, 94, 62))
        # 珊瑚不烘进水草带：改由 coral_0/1 精灵在 draw 时 blit（支持动态增删）
        # 贴底生物不烘进相位带：theme.py 动态层已绘制 crab/star/seahorse（避免重复）
        # 裁底部 78 行（150~228）
        band = im.crop((0, BED_Y, PIN_W, BED))
        raw = bytearray()
        pximg = band.load()
        for y in range(band.size[1]):
            for x in range(PIN_W):
                r, g, b = pximg[x, y][:3]
                v = rgb(r, g, b)
                raw.append(v >> 8); raw.append(v & 0xFF)
        phases.append(bytes(raw))
    with open(os.path.join(_ROOT, "plant_phases.bin"), "wb") as f:
        f.write(b"".join(phases))
    print("水草相位带: %d x" % N_PH, len(phases[0]), "B")

if __name__ == "__main__":
    blob, index = main()
    bake_plants_phases(blob, index)
