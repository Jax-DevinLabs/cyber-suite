# -*- coding: utf-8 -*-
# themes/fireworks/theme.py —— 春节烟花：除夕村口舞狮
#
# v2.0.0 按"先参考景、再分层程序化素材"重做（参考图见
# device/docs/refs/fireworks/除夕舞狮烟花参考.jpg）：
#   远景：夜空 14 颗暗星 + 8 颗会闪的星
#   中景：左侧村口牌坊（红柱春联/金匾/飞檐瓦楞/檐角鞭炮串/两盏红灯笼）
#         右侧村屋（飞檐瓦脊/暖光窗/拱门/两盏小灯笼）
#   地面：暗红舞台地面 + 地砖缝 + 散落彩屑
#   天上：9 种绽放方式的烟花（会自动轮换发射，也可手动点）
#         0 菊花 1 双色环 2 垂柳 3 土星环 4 心形 5 五角星
#         6 风车螺旋 7 银冠闪烁 8 二次爆裂（炸开后再散出 3 团小烟花）
#   地上：舞狮（布身波浪起伏、四腿对角步、狮头随步点头张嘴、偶尔腾空
#         跃起、走到边会原地转身）+ 提灯笼的虎头帽小朋友跟着跑
#
# 性能：静态景在 setup 里预渲染进 self.bg，每帧 cv.buf[:] = self.bg 还原
# （no_clear = True 让主循环跳过清屏）；三角函数全部走 64 点正弦查表 s64()。

import math
import random

TWO_PI = 6.28318
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]
HORIZON = 206


def s64(a):
    return SIN64[int(a * 10.1859) & 63]


def poly(cv, pts, c, closed=False):
    prev = pts[0]
    for i in range(1, len(pts)):
        p = pts[i]
        cv.line(int(prev[0]), int(prev[1]), int(p[0]), int(p[1]), c)
        prev = p
    if closed:
        cv.line(int(prev[0]), int(prev[1]), int(pts[0][0]), int(pts[0][1]), c)


def fill_rect(cv, x, y, w, h, c):
    for yy in range(y, y + h):
        cv.hline(x, yy, w, c)


def fill_ellipse(cv, cx, cy, rx, ry, c):
    for dy in range(-ry, ry + 1):
        q = ry * ry - dy * dy
        if q <= 0:
            half = 0
        else:
            half = int(rx * math.sqrt(q) / ry)
        cv.hline(cx - half, cy + dy, half * 2 + 1, c)


def poly_l(cv, ox, oy, m, pts, c, closed=False):
    """浮点镜像折线（只在舞狮原地转身的十几帧里用）"""
    p0 = pts[0]
    ax = int(ox + m * p0[0])
    ay = int(oy + p0[1])
    for i in range(1, len(pts)):
        p = pts[i]
        bx = int(ox + m * p[0])
        by = int(oy + p[1])
        cv.line(ax, ay, bx, by, c)
        ax = bx
        ay = by
    if closed:
        p0 = pts[0]
        cv.line(ax, ay, int(ox + m * p0[0]), int(oy + p0[1]), c)


def pl_int(cv, ox, oy, pts, c, closed=False):
    """整数偏移折线：屏幕坐标都落在 0..240 → 命中 MicroPython 小整数缓存，零分配"""
    p0 = pts[0]
    ax = ox + p0[0]
    ay = oy + p0[1]
    for i in range(1, len(pts)):
        p = pts[i]
        bx = ox + p[0]
        by = oy + p[1]
        cv.line(ax, ay, bx, by, c)
        ax = bx
        ay = by
    if closed:
        cv.line(ax, ay, ox + p0[0], oy + p0[1], c)


def _ipts(pts):
    out = []
    for i in range(len(pts)):
        x = pts[i][0]
        y = pts[i][1]
        out.append((int(x + 0.5) if x >= 0 else int(x - 0.5),
                    int(y + 0.5) if y >= 0 else int(y - 0.5)))
    return tuple(out)


def _mir(pts):
    out = []
    for i in range(len(pts)):
        out.append((-pts[i][0], pts[i][1]))
    return tuple(out)


# ---- 舞狮布身骨架（面朝 +x，相对脚底基线；下标 0 是脖颈，4 是狮尾）----
L_TX = (8.0, 0.0, -7.0, -14.0, -21.0)
L_TY = (-32.0, -35.0, -34.0, -35.0, -39.0)
L_BY = (-12.0, -11.0, -12.0, -16.0, -22.0)
L_TXP = _ipts(tuple((v, 0) for v in L_TX))
L_TXN = _mir(L_TXP)
# 狮身四条腿：(x, 相位, 髋部 y)
L_LEGS = ((12, 0.0, -12), (6, 3.14159, -12),
          (-6, 0.15, -14), (-12, 3.29159, -16))
# 狮头上颚轮廓（相对狮头中心，面朝 +x）
L_HEAD = ((-1.0, -11.0), (7.0, -11.0), (14.0, -7.0), (18.0, -3.0),
          (19.0, 0.0), (13.0, 2.0), (3.0, 1.0), (-4.0, 3.0),
          (-9.0, 1.0), (-10.0, -5.0), (-7.0, -9.0))
L_HORN = ((-1.0, -11.0), (-3.0, -16.0), (0.0, -20.0))
L_EAR = ((-6.0, -9.0), (-11.0, -13.0), (-12.0, -8.0))
L_HEAD_P = _ipts(L_HEAD)
L_HEAD_N = _mir(L_HEAD_P)
L_HORN_P = _ipts(L_HORN)
L_HORN_N = _mir(L_HORN_P)
L_EAR_P = _ipts(L_EAR)
L_EAR_N = _mir(L_EAR_P)


def _scan_rows(pts, ys):
    """多边形水平扫描线（给狮头画暗红底用）"""
    rows = []
    n = len(pts)
    for y in ys:
        xs = []
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (x1 - x0) * (y - y0) / (y1 - y0))
        if len(xs) >= 2:
            xs.sort()
            rows.append((y, int(xs[0]), int(xs[-1])))
    return tuple(rows)


L_FILL = _scan_rows(L_HEAD, (-10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0, 1))

# ---- 小朋友部件（面朝 +x，相对脚底基线；y 向下为正）----
C_BODY = ((-5, -24), (5, -24), (6, -11), (-6, -11))
C_HAT = ((-6, -31), (-5, -35), (0, -38), (5, -35), (6, -31))
C_EAR1 = ((-5, -35), (-8, -38), (-4, -37))
C_EAR2 = ((5, -35), (8, -38), (4, -37))
C_BODY_P = _ipts(C_BODY)
C_BODY_N = _mir(C_BODY_P)
C_HAT_P = _ipts(C_HAT)
C_HAT_N = _mir(C_HAT_P)
C_EAR1_P = _ipts(C_EAR1)
C_EAR1_N = _mir(C_EAR1_P)
C_EAR2_P = _ipts(C_EAR2)
C_EAR2_N = _mir(C_EAR2_P)


def _face_pts():
    out = []
    for i in range(8):
        a = (i * 45 + 22.5) * 0.0174533
        out.append((5.6 * math.cos(a), -29.0 + 5.6 * math.sin(a)))
    return _ipts(tuple(out))


C_FACE_P = _face_pts()
C_FACE_N = _mir(C_FACE_P)


class Theme:
    no_clear = True       # draw() 自己整帧还原背景，主循环免清屏

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0

    # ---------------- 初始化 ----------------
    def setup(self, cfg):
        cv = self.cv
        self.density = int(cfg.get("density", 3) or 3)
        self.size = int(cfg.get("size", 22) or 22)
        self.trail = cfg.get("trail", 1)
        self.pscale = self.size / 20.0

        # ---- 配色：红/金/暖木 + 夜空 ----
        self.c_red = cv.rgb(255, 72, 70)
        self.c_red_m = cv.rgb(236, 108, 86)
        self.c_red_d = cv.rgb(152, 42, 38)
        self.c_gold = cv.rgb(255, 212, 100)
        self.c_gold_d = cv.rgb(138, 98, 38)
        self.c_amber = cv.rgb(255, 168, 68)
        self.c_amber_hi = cv.rgb(255, 226, 150)
        self.c_amber_d = cv.tint(self.c_amber, 0.45)
        self.c_pink = cv.rgb(255, 128, 188)
        self.c_cyan = cv.rgb(104, 206, 255)
        self.c_green = cv.rgb(108, 232, 138)
        self.c_purple = cv.rgb(190, 130, 255)
        self.c_white = cv.rgb(244, 246, 255)
        self.c_star_d = cv.tint(self.c_white, 0.45)
        self.c_star_d2 = cv.tint(self.c_white, 0.27)
        self.c_wood = cv.rgb(150, 100, 58)
        self.c_wood_hi = cv.rgb(198, 144, 84)
        self.c_tile = cv.rgb(86, 34, 28)
        self.c_tile_hi = cv.rgb(134, 60, 40)
        self.c_wall = cv.rgb(58, 36, 30)
        self.c_wall_d = cv.rgb(38, 22, 20)
        self.c_plaque = cv.rgb(28, 50, 88)
        self.c_ground = cv.rgb(126, 54, 48)
        self.c_ground_d = cv.rgb(40, 18, 20)
        self.c_ground_m = cv.rgb(72, 30, 30)
        self.c_win_dim = cv.rgb(118, 70, 26)
        self.c_face = cv.rgb(244, 200, 156)
        self.c_coal = cv.rgb(42, 34, 40)
        self.c_core = cv.rgb(255, 248, 224)

        # ---- 烟花 8 色 × 4 档亮度 ----
        bases = ((255, 82, 82), (255, 196, 92), (255, 232, 110), (255, 128, 200),
                 (104, 204, 255), (132, 255, 152), (204, 136, 255), (246, 246, 255))
        self.pal = []
        for (r, g_, b) in bases:
            c0 = cv.rgb(r, g_, b)
            self.pal.append((c0, cv.tint(c0, 0.78), cv.tint(c0, 0.52),
                             cv.tint(c0, 0.27)))

        # ---- 会闪的星 [x, y, 相位] ----
        random.seed(29)
        self.stars1 = []
        for i in range(8):
            x = random.randint(8, 232)
            y = random.randint(6, 84)
            if 100 < x < 150 and y > 70:      # 别压住牌坊檐口附近的烟花位
                y = y - 20
            self.stars1.append([x, y, random.uniform(0, 6.28)])

        # ---- 窗（动态烛火点在窗格里闪）----
        self.wins = [(177, 166, 14, 14), (215, 166, 15, 14)]
        # 灯笼流苏挂点 (x, y)
        self.tassels = [(34, 177), (52, 177), (166, 168), (235, 168)]
        self.tassel_t = 0.0

        # ---- 预渲染静态景 ----
        self._build_bg()

        # ---- 烟花状态 ----
        self.parts = []        # [x,y,px,py,vx,vy,g,life,maxlife,ci,tw]
        self.flashes = []      # [x,y,life,ci]
        self.rockets = []      # [x,y,vy,ty,kind,ci]
        self.pending = []      # [delay,x,y,kind,ci,sc]
        self.next_kind = 0
        self.launch_t = 8.0

        # ---- 舞狮状态 ----
        self.lion_x = 132.0
        self.lion_dir = 1
        self.lion_ph = 0.0
        self.lion_hop = 0.0
        self.lion_hop_y = 0.0
        self.lion_tuck = 0.0
        self.lion_turn = 0.0
        self.lion_flip = False
        self.lion_blink = 0.0
        self.blink_wait = 90.0
        self.hop_cd = 30.0

        # 舞狮布身坐标缓存（预分配，避免每帧新建列表）
        self._xt = [0, 0, 0, 0, 0]
        self._yt = [0, 0, 0, 0, 0]
        self._yb = [0, 0, 0, 0, 0]
        self._ym = [0, 0, 0, 0, 0]

        # ---- 小朋友状态 ----
        self.child_x = 162.0
        self.child_dir = 1
        self.child_ph = 0.0
        self.child_hop = 0.0
        self.child_hop_y = 0.0
        self.c_blink = 0.0
        self.c_wait = 120.0

        # 开场先补三朵，第一帧就满
        self._spawn_burst(140, 56, 0, 1, 1.0)
        self._spawn_burst(204, 72, 1, 4, 1.0)
        self._spawn_burst(126, 74, 5, 1, 1.0)

    # ---------------- 静态景 ----------------
    def _build_bg(self):
        from core.canvas import Canvas
        bg = Canvas(self.cv.w, self.cv.h)
        random.seed(23)
        for i in range(14):
            x = random.randint(4, 235)
            y = random.randint(4, 86)
            bg.px(x, y, self.c_star_d2 if (i & 3) == 0 else self.c_star_d)
        self._gate(bg)
        self._house(bg)
        self._ground(bg)
        self.bg = bg.buf

    def _lantern(self, bg, cx, cy, rx, ry):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        # 挂绳 + 顶盖
        bg.vline(cx, cy - ry - 10, 9, c_gold_d)
        bg.hline(cx - rx // 2 - 1, cy - ry - 1, rx + 2, c_gold)
        # 灯身
        fill_ellipse(bg, cx, cy, rx, ry, c_red)
        bg.vline(cx - rx // 2, cy - ry + 2, ry * 2 - 3, c_red_d)
        bg.vline(cx + rx // 2, cy - ry + 2, ry * 2 - 3, c_red_d)
        bg.vline(cx - rx + 2, cy - 2, 5, c_red_m)
        # 底盖
        bg.hline(cx - rx // 2 - 1, cy + ry, rx + 2, c_gold)

    def _gate(self, bg):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        # ---- 柱基 ----
        for px_ in (15, 57):
            fill_rect(bg, px_, 200, 15, 8, self.c_ground_d)
            bg.hline(px_, 200, 15, self.c_ground)
        # ---- 红柱 + 铜箍 + 春联金字 ----
        for px_ in (19, 61):
            fill_rect(bg, px_, 128, 7, 72, c_red_d)
            bg.vline(px_, 129, 71, c_red)
            bg.vline(px_ + 1, 129, 71, c_red_m)
            bg.vline(px_ + 6, 129, 71, c_red)
            for yy in (147, 189):
                bg.hline(px_, yy, 7, c_gold_d)
            for yy in (154, 162, 170, 178, 185):
                bg.hline(px_ + 2, yy, 3, c_gold)
        # ---- 下横梁 ----
        fill_rect(bg, 12, 146, 64, 6, c_red_d)
        bg.hline(12, 146, 64, c_red)
        bg.hline(12, 151, 64, c_red)
        for xx in range(18, 72, 9):
            bg.px(xx, 148, c_gold)
        # ---- 上横梁 ----
        fill_rect(bg, 8, 118, 72, 7, c_red_d)
        bg.hline(8, 118, 72, c_red)
        bg.hline(8, 124, 72, c_red)
        bg.hline(10, 121, 68, c_gold_d)
        for xx in range(14, 78, 10):
            bg.px(xx, 120, c_gold)
        # ---- 短柱 + 牌匾 ----
        bg.vline(28, 125, 21, c_red)
        bg.vline(60, 125, 21, c_red)
        fill_rect(bg, 31, 127, 27, 19, self.c_plaque)
        bg.hline(31, 127, 27, c_gold)
        bg.hline(31, 145, 27, c_gold)
        bg.vline(31, 128, 17, c_gold)
        bg.vline(57, 128, 17, c_gold)
        poly(bg, [(44, 131), (51, 136), (44, 142), (37, 136)], c_red, closed=True)
        bg.hline(42, 135, 5, c_gold)
        bg.px(44, 133, c_gold)
        bg.px(44, 138, c_gold)
        # ---- 飞檐屋顶：瓦面填色 ----
        for xx in range(6, 91):
            u = (xx - 48.0) / 42.0
            ytop = int(104.0 - 10.0 * (1.0 - u * u))
            if xx < 12:
                y1 = 104 + (xx - 6) * 2
            elif xx > 84:
                y1 = 104 + (90 - xx) * 2
            else:
                y1 = 117
            bg.vline(xx, ytop, y1 - ytop + 1, self.c_tile)
        # 瓦楞
        for xx in range(16, 82, 6):
            u = (xx - 48.0) / 42.0
            ytop = int(104.0 - 10.0 * (1.0 - u * u))
            bg.vline(xx, ytop + 2, 115 - ytop, self.c_tile_hi)
        # 屋脊 + 宝顶
        poly(bg, [(16, 104), (28, 98), (48, 94), (68, 98), (80, 104)], c_gold)
        bg.circle(48, 90, 2, c_gold)
        bg.px(48, 90, c_red)
        # 檐口（两端翘角）
        poly(bg, [(2, 107), (6, 112), (12, 117), (84, 117), (90, 112), (94, 107)], c_gold)
        bg.hline(12, 118, 73, self.c_red_d)
        bg.px(2, 106, c_red)
        bg.px(94, 106, c_red)
        bg.px(3, 105, c_red_d)
        bg.px(93, 105, c_red_d)
        # ---- 檐角鞭炮串 ----
        bg.vline(86, 118, 32, c_gold_d)
        for i in range(6):
            yy = 121 + i * 5
            xx = 84 + ((i & 1) << 1)
            fill_rect(bg, xx, yy, 4, 4, c_red)
            bg.hline(xx, yy + 1, 4, c_gold)
            bg.px(xx + 1, yy + 3, c_red_d)
        # ---- 两盏红灯笼 ----
        self._lantern(bg, 34, 169, 6, 7)
        self._lantern(bg, 52, 169, 6, 7)

    def _house(self, bg):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        # ---- 屋身 ----
        fill_rect(bg, 172, 158, 67, 49, self.c_wall)
        for yy in (176, 188, 198):
            bg.hline(173, yy, 65, self.c_wall_d)
        bg.vline(172, 158, 48, self.c_wood)
        bg.vline(238, 158, 48, self.c_wood)
        bg.hline(172, 157, 67, c_gold_d)
        # 檐下阴影带
        fill_rect(bg, 176, 151, 62, 6, self.c_wall_d)
        # ---- 屋顶瓦面 ----
        for yy in range(130, 151):
            tt = (yy - 130) * 0.05
            xl = int(190 - 36 * tt)
            xr = int(220 + 20 * tt)
            bg.hline(xl, yy, xr - xl + 1, self.c_tile)
        # 瓦楞
        for xx in range(160, 240, 7):
            d = xx - 205
            if d < 0:
                d = -d
            y0 = 130 + (d - 15) * 0.70
            if y0 < 130.0:
                y0 = 130.0
            y0 = int(y0) + 1
            if y0 < 150:
                bg.vline(xx, y0, 150 - y0, self.c_tile_hi)
        # 屋脊 + 吻兽
        bg.hline(190, 130, 31, c_gold)
        bg.vline(189, 125, 5, c_gold)
        bg.vline(221, 125, 5, c_gold)
        bg.px(189, 124, c_red)
        bg.px(221, 124, c_red)
        # 檐口（两端翘）
        bg.line(152, 143, 161, 150, c_gold)
        bg.hline(161, 150, 79, c_gold)
        bg.line(226, 150, 239, 143, c_gold)
        bg.hline(162, 151, 76, c_red_d)
        bg.px(152, 142, c_red)
        bg.px(239, 142, c_red)
        # ---- 两扇暖窗 ----
        for (wx, wy, ww, wh) in self.wins:
            fill_rect(bg, wx, wy, ww, wh, self.c_win_dim)
            bg.hline(wx, wy, ww, c_gold)
            bg.hline(wx, wy + wh - 1, ww, c_gold)
            bg.vline(wx, wy, wh, c_gold)
            bg.vline(wx + ww - 1, wy, wh, c_gold)
            bg.vline(wx + ww // 2, wy + 1, wh - 2, c_gold_d)
            bg.hline(wx + 1, wy + wh // 2, ww - 2, c_gold_d)
            bg.hline(wx - 1, wy + wh, ww + 2, self.c_wood)
        # ---- 拱门 ----
        for dy in range(-9, 1):
            q = 81 - dy * dy
            if q < 0:
                continue
            hw = int(10 * math.sqrt(q) / 9.0)
            bg.hline(203 - hw, 190 + dy, hw * 2 + 1, self.c_wood)
        fill_rect(bg, 193, 190, 21, 16, self.c_wood)
        for dy in range(-10, 1):
            q = 100 - dy * dy
            if q < 0:
                continue
            hw = int(11 * math.sqrt(q) / 10.0)
            bg.px(203 - hw, 190 + dy, c_gold_d)
            bg.px(203 + hw, 190 + dy, c_gold_d)
        bg.vline(203, 184, 22, self.c_wood_hi)
        bg.hline(192, 206, 23, c_gold_d)
        bg.px(200, 197, c_gold)
        bg.px(206, 197, c_gold)
        # ---- 檐下小灯笼 ----
        self._lantern(bg, 166, 161, 5, 6)
        self._lantern(bg, 235, 161, 5, 6)

    def _ground(self, bg):
        fill_rect(bg, 0, HORIZON, 240, 34, self.c_ground_d)
        bg.hline(0, HORIZON, 240, self.c_ground)
        bg.hline(0, 220, 240, self.c_ground_m)
        bg.hline(0, 237, 240, self.c_ground_m)
        for xx in range(14, 240, 34):
            bg.vline(xx, 208, 11, self.c_ground_m)
        for xx in range(30, 240, 42):
            bg.vline(xx, 222, 14, self.c_ground_m)
        # 散落彩屑
        random.seed(37)
        cc = (bg.tint(self.c_red, 0.62), bg.tint(self.c_gold, 0.62),
              bg.tint(self.c_amber, 0.60), bg.tint(self.c_pink, 0.55),
              bg.tint(self.c_red_m, 0.62))
        for i in range(30):
            x = random.randint(4, 234)
            y = random.randint(209, 235)
            c = cc[i % 5]
            if i & 1:
                bg.hline(x, y, 2, c)
            else:
                bg.px(x, y, c)

    # ---------------- 烟花生成 ----------------
    def _launch(self, kind=None):
        if random.random() < 0.42:
            x = random.randint(154, 200)
            y = 124.0
            ty = float(random.randint(52, 98))
        else:
            x = random.randint(108, 150)
            y = 202.0
            ty = float(random.randint(46, 88))
        if kind is None:
            kind = self.next_kind
            self.next_kind = (self.next_kind + 1) % 9
        ci = random.randrange(8)
        if kind == 2:
            ci = 1 if (ci & 1) else 2
        elif kind == 4:
            ci = 3 if (ci & 1) else 0
        elif kind == 5:
            ci = 1 if (ci & 1) else 0
        elif kind == 7:
            ci = 7
        self.rockets.append([float(x), y, -3.25, ty, kind, ci])

    def _part(self, x, y, vx, vy, g, life, ci, tw, grp=0):
        # [x,y,尾巴x,尾巴y,vx,vy,g,life,lvl,ci,tw,grp,(降档阈值)]
        self.parts.append([x, y, x, y, vx, vy, g, life, 0, ci, tw, grp,
                           (life * 0.66, life * 0.42, life * 0.21)])

    def _spawn_burst(self, x, y, kind, ci, sc=1.0):
        parts = self.parts
        n_scale = self.pscale * sc
        if n_scale < 0.35:
            n_scale = 0.35
        if kind == 0:                       # 菊花：均匀向四周放射
            n = int(17 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.07, 0.07)
                v = random.uniform(3.3, 4.1) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                           0.032, random.uniform(58, 74), ci, 0)
            c2 = 7 if ci != 7 else 1
            for i in range(5):               # 亮芯
                a = 1.0472 * i + 0.3
                self._part(x, y, math.cos(a) * 1.6, math.sin(a) * 1.6,
                           0.032, 40, c2, 0)
        elif kind == 1:                     # 双色环：外环 + 内环异色
            c2 = (ci + 3) % 8
            n = int(14 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 4.6 * sc, math.sin(a) * 4.6 * sc,
                           0.024, 68, ci, 0)
            n = int(9 * n_scale)
            if n < 5:
                n = 5
            for i in range(n):
                a = TWO_PI * i / n + 0.26
                self._part(x, y, math.cos(a) * 2.4 * sc, math.sin(a) * 2.4 * sc,
                           0.024, 62, c2, 0)
        elif kind == 2:                     # 垂柳：慢外扩 + 大重力下垂
            n = int(17 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.08, 0.08)
                v = random.uniform(2.5, 3.2) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v - 0.9,
                           0.150, random.uniform(74, 90), ci, 0)
        elif kind == 3:                     # 土星环：扁环 + 中心球
            c2 = (ci + 4) % 8
            n = int(15 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 4.8 * sc,
                           math.sin(a) * 4.8 * 0.36 * sc - 0.2, 0.030, 66, ci, 0)
            n = int(8 * n_scale)
            if n < 5:
                n = 5
            for i in range(n):
                a = TWO_PI * i / n + 0.36
                self._part(x, y, math.cos(a) * 2.0 * sc, math.sin(a) * 2.0 * sc,
                           0.032, 60, c2, 0)
        elif kind == 4:                     # 心形（连成轮廓）
            if ci != 3 and ci != 0:
                ci = 3 if (ci & 1) else 0
            n = 20
            for i in range(n + 1):
                th = TWO_PI * (i % n) / n
                s = math.sin(th)
                vx = s * s * s * 16.0 * 0.225 * sc
                vy = -(13.0 * math.cos(th) - 5.0 * math.cos(2.0 * th)
                       - 2.0 * math.cos(3.0 * th) - math.cos(4.0 * th)) * 0.20 * sc
                self._part(x, y, vx, vy, 0.022, 62, ci, 0, 1)
        elif kind == 5:                     # 五角星（之字形连成星形轮廓）
            for i in range(5):
                a = -1.5708 + TWO_PI * i / 5.0
                self._part(x, y, math.cos(a) * 3.9 * sc, math.sin(a) * 3.9 * sc,
                           0.026, 68, ci, 1, 1)
                a2 = a + 0.6283
                self._part(x, y, math.cos(a2) * 1.6 * sc, math.sin(a2) * 1.6 * sc,
                           0.026, 64, ci, 0, 1)
            a = -1.5708
            self._part(x, y, math.cos(a) * 3.9 * sc, math.sin(a) * 3.9 * sc,
                       0.026, 68, ci, 1, 1)
            c2 = (ci + 4) % 8
            for i in range(5):
                a = 1.2566 * i + 0.39
                self._part(x, y, math.cos(a) * 2.7 * sc, math.sin(a) * 2.7 * sc,
                           0.026, 60, c2, 0)
        elif kind == 6:                     # 风车螺旋：两条旋臂连成螺旋线
            c2 = (ci + 4) % 8
            for arm in (0, 1):
                for j in range(1, 10):
                    a = arm * 3.14159 + j * 0.40
                    v = (0.75 + j * 0.27) * sc
                    self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                               0.022, 66, ci, 0, arm + 1)
            for i in range(3):
                a = 2.0944 * i + 0.4
                self._part(x, y, math.cos(a) * 0.85, math.sin(a) * 0.85,
                           0.020, 40, c2, 0)
        elif kind == 7:                     # 银冠闪烁：明灭交替
            n = int(18 * n_scale)
            if n < 8:
                n = 8
            for i in range(n):
                a = TWO_PI * i / n + random.uniform(-0.12, 0.12)
                v = random.uniform(2.4, 3.6) * sc
                self._part(x, y, math.cos(a) * v, math.sin(a) * v,
                           0.032, random.uniform(62, 78), 7, 1)
        else:                               # 二次爆裂：小壳 + 延迟散出 3 团
            n = int(8 * n_scale)
            if n < 6:
                n = 6
            for i in range(n):
                a = TWO_PI * i / n
                self._part(x, y, math.cos(a) * 2.8 * sc, math.sin(a) * 2.8 * sc,
                           0.020, 34, ci, 0)
            ks = (0, 1, 7)
            for i in range(3):
                ang = 2.0944 * i + 0.5
                dx = math.cos(ang) * 13.0 * sc
                dy = math.sin(ang) * 10.0 * sc
                self.pending.append([16.0 + i * 5.0, x + dx, y + dy,
                                     ks[i], (ci + 2 + i) % 8, 0.62 * sc])
        self.flashes.append([x, y, 8.0, ci])
        if len(parts) > 220:
            del parts[:len(parts) - 220]

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0:
            k = 1.0
        elif k > 3:
            k = 3.0
        self.t += k
        t = self.t
        self.tassel_t += 0.02 * k

        # ---- 烟花：自动轮换种类发射 ----
        self.launch_t -= k
        if self.launch_t <= 0:
            if len(self.parts) < 190:
                self._launch()
                span = 22 - self.density * 3
                if span < 10:
                    span = 10
                self.launch_t = span + random.uniform(0, 6)
            else:
                self.launch_t = 6.0

        # 火箭上升
        rocks = self.rockets
        i = 0
        while i < len(rocks):
            r = rocks[i]
            r[1] += r[2] * k
            if r[1] <= r[3]:
                rocks.pop(i)
                self._spawn_burst(r[0], r[3], r[4], r[5], 1.0)
            else:
                i += 1

        # 延迟的二段爆
        pend = self.pending
        i = 0
        while i < len(pend):
            p = pend[i]
            p[0] -= k
            if p[0] <= 0:
                pend.pop(i)
                self._spawn_burst(p[1], p[2], p[3], p[4], p[5])
            else:
                i += 1

        # 粒子（重力 + 阻力；尾巴点直接算好，draw 只做整数转换）
        parts = self.parts
        drag = 1.0 - 0.080 * k
        tfk = 3.4 * k
        tfk2 = 0.8 * k
        i = 0
        while i < len(parts):
            p = parts[i]
            vx = p[4] * drag
            vy = p[5] * drag + p[6] * k
            nx = p[0] + vx * k
            ny = p[1] + vy * k
            p[4] = vx
            p[5] = vy
            p[0] = nx
            p[1] = ny
            if p[10]:
                p[2] = nx - vx * tfk2
                p[3] = ny - vy * tfk2
            else:
                p[2] = nx - vx * tfk
                p[3] = ny - vy * tfk
            lf = p[7] - k
            p[7] = lf
            lv = p[8]
            if lv < 3 and lf <= p[12][lv]:
                p[8] = lv + 1
            if lf <= 0.0 or ny > 244.0:
                parts.pop(i)
            else:
                i += 1

        # 爆闪
        fls = self.flashes
        i = 0
        while i < len(fls):
            f = fls[i]
            f[2] -= k
            if f[2] <= 0:
                fls.pop(i)
            else:
                i += 1

        # ---- 舞狮 ----
        spd = 0.55 + 0.40 * s64(t * 0.045 + 0.7)
        if spd < 0.18:
            spd = 0.18
        if self.hop_cd > 0:
            self.hop_cd -= k
        if self.lion_hop > 0:
            self.lion_hop -= k
            u = 1.0 - self.lion_hop / 26.0
            if u < 0.0:
                u = 0.0
            elif u > 1.0:
                u = 1.0
            arc = s64(u * 3.14159)
            self.lion_hop_y = -arc * 13.0
            self.lion_tuck = arc
            if self.lion_hop <= 0:
                self.lion_hop = 0.0
                self.lion_hop_y = 0.0
                self.lion_tuck = 0.0
        if self.lion_turn > 0:
            # 原地转身：前半段压扁到 0，后半段从 0 展开（方向在中点翻转）
            self.lion_turn -= k
            if self.lion_turn <= 7.0 and not self.lion_flip:
                self.lion_flip = True
                self.lion_dir = -self.lion_dir
                self.lion_ph += 1.2
            if self.lion_turn <= 0:
                self.lion_turn = 0.0
                self.lion_flip = False
            self.lion_ph += (0.14 + 0.10 * spd) * k
        else:
            self.lion_x += self.lion_dir * spd * k
            self.lion_ph += (0.30 * spd + 0.035) * k
            if self.lion_x > 166.0 and self.lion_dir > 0:
                self.lion_x = 166.0
                self.lion_turn = 14.0
                self.lion_flip = False
            elif self.lion_x < 100.0 and self.lion_dir < 0:
                self.lion_x = 100.0
                self.lion_turn = 14.0
                self.lion_flip = False
            elif self.lion_hop <= 0 and self.hop_cd <= 0 and s64(t * 0.06 + 2.1) > 0.975:
                self.lion_hop = 26.0
                self.hop_cd = 80.0
        # 眨眼
        if self.lion_blink > 0:
            self.lion_blink -= k
        else:
            self.blink_wait -= k
            if self.blink_wait <= 0:
                self.lion_blink = 4.5
                self.blink_wait = 80.0 + random.uniform(0, 90)

        # ---- 小朋友：跟着狮子跑 ----
        target = self.lion_x + self.lion_dir * 50.0
        if target < 22.0:
            target = 22.0
        elif target > 214.0:
            target = 214.0
        d = target - self.child_x
        step = d * 0.065
        if step > 1.5:
            step = 1.5
        elif step < -1.5:
            step = -1.5
        self.child_x += step * k
        if d > 0.6 and self.child_dir < 0:
            self.child_dir = 1
            if self.child_hop <= 0:
                self.child_hop = 12.0
        elif d < -0.6 and self.child_dir > 0:
            self.child_dir = -1
            if self.child_hop <= 0:
                self.child_hop = 12.0
        sp = step if step >= 0 else -step
        if sp < 0.06:
            self.child_ph += 0.04 * k
        else:
            self.child_ph += (0.14 + sp * 0.26) * k
        if self.child_hop > 0:
            self.child_hop -= k
            u = 1.0 - self.child_hop / 12.0
            if u < 0.0:
                u = 0.0
            elif u > 1.0:
                u = 1.0
            self.child_hop_y = -s64(u * 3.14159) * 5.0
            if self.child_hop <= 0:
                self.child_hop = 0.0
                self.child_hop_y = 0.0
        # 眨眼
        if self.c_blink > 0:
            self.c_blink -= k
        else:
            self.c_wait -= k
            if self.c_wait <= 0:
                self.c_blink = 4.5
                self.c_wait = 100.0 + random.uniform(0, 120)

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        cv.buf[:] = self.bg
        t = self.t
        # 会闪的星
        for s in self.stars1:
            b = s64(t * 0.07 + s[2])
            if b > 0.55:
                cv.px(s[0], s[1], self.c_white)
                cv.px(s[0] + 1, s[1], self.c_star_d)
                cv.px(s[0], s[1] + 1, self.c_star_d)
            elif b > -0.2:
                cv.px(s[0], s[1], self.c_star_d)
        # 灯笼流苏轻摆
        tt = self.tassel_t
        for i in range(len(self.tassels)):
            cx = self.tassels[i][0]
            cy = self.tassels[i][1]
            dx = int(s64(tt + i * 1.3) * 2.2)
            cv.line(cx, cy, cx + dx, cy + 5, self.c_gold)
            cv.px(cx + dx, cy + 6, self.c_red)
        # 窗内烛火闪
        for i in range(len(self.wins)):
            wx = self.wins[i][0]
            wy = self.wins[i][1]
            ww = self.wins[i][2]
            wh = self.wins[i][3]
            f = s64(t * 0.11 + i * 1.9)
            if f > 0.15:
                c = self.c_amber_hi
            elif f > -0.45:
                c = self.c_amber
            else:
                c = self.c_win_dim
            fx = wx + (ww >> 1) - 4
            fy = wy + (wh >> 1) + 2
            cv.px(fx, fy, c)
            cv.px(fx + 1, fy, c)
            cv.px(fx, fy + 1, self.c_amber)
            cv.px(fx + 1, fy + 1, self.c_amber)

        # 火箭
        for r in self.rockets:
            rx = int(r[0])
            ry = int(r[1])
            pal = self.pal[r[5]]
            if self.trail:
                cv.line(rx, ry + 2, rx, ry + 9, pal[2])
                cv.px(rx, ry + 2, pal[1])
                cv.px(rx, ry + 4, pal[1])
            cv.glow(rx, ry, self.c_core, pal[1])

        # 爆闪
        for f in self.flashes:
            fx = int(f[0])
            fy = int(f[1])
            pal = self.pal[f[3]]
            cv.line(fx - 4, fy, fx + 4, fy, pal[0])
            cv.line(fx, fy - 4, fx, fy + 4, pal[0])
            cv.line(fx - 3, fy - 3, fx + 3, fy + 3, pal[1])
            cv.line(fx - 3, fy + 3, fx + 3, fy - 3, pal[1])
            cv.glow(fx, fy, self.c_core, pal[0])

        # 烟花粒子（沿速度方向拉出彗尾；同组粒子依次连线成花型）
        lastg = 0
        lpx = 0
        lpy = 0
        t55 = t * 0.55
        for p in self.parts:
            pal = self.pal[p[9]]
            lv = p[8]
            c = pal[lv]
            if p[10]:
                if s64(t55 + p[0] * 0.37) < 0.0:
                    c = pal[2] if lv < 2 else pal[3]
            ix = int(p[0])
            iy = int(p[1])
            cv.line(int(p[2]), int(p[3]), ix, iy, c)
            gp = p[11]
            if gp and gp == lastg:
                cv.line(lpx, lpy, ix, iy, c)
            lastg = gp
            lpx = ix
            lpy = iy

        # 地面角色（在烟花之前层，画在最上面）
        self._draw_lion(cv)
        self._draw_child(cv)

    def _draw_lion(self, cv):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_amber = self.c_amber
        m = self.lion_dir
        turning = False
        if self.lion_turn > 0:
            tt = self.lion_turn
            if tt < 7.0:
                m = m * (1.0 - tt / 7.0)
            else:
                m = m * ((tt - 7.0) / 7.0)
            turning = True
        ox = int(self.lion_x)
        g = self.lion_ph
        oy = int(236.0 + self.lion_hop_y + int(s64(g * 2.0 + 0.5) * 1.5))

        # ---- 布身节点（预分配数组，整数坐标）----
        xt = self._xt
        yt = self._yt
        yb = self._yb
        ym = self._ym
        if not turning:
            if m > 0:
                for i in range(5):
                    xt[i] = ox + L_TXP[i][0]
            else:
                for i in range(5):
                    xt[i] = ox + L_TXN[i][0]
        else:
            for i in range(5):
                xt[i] = ox + int(m * L_TX[i])
        for i in range(5):
            wv = s64(g * 2.0 - i * 0.9 - 0.4) * (1.2 + i * 0.6)
            a_ = oy + int(L_TY[i] + wv)
            b_ = oy + int(L_BY[i] + wv * 0.8)
            yt[i] = a_
            yb[i] = b_
            ym[i] = a_ + ((b_ - a_) >> 1)

        sgn = 1 if m > 0 else -1
        # ---- 布面填充（整数分段，无浮点分配）+ 金线 ----
        for i in range(4):
            x0 = xt[i]
            x1 = xt[i + 1]
            a0 = yt[i]
            b0 = yb[i]
            a1 = yt[i + 1]
            b1 = yb[i + 1]
            d0 = b0 - a0
            d1 = b1 - a1
            q0 = d0 >> 3
            q1 = d1 >> 3
            cv.line(x0, a0 + q0, x1, a1 + q1, c_red_d)
            cv.line(x0, a0 + (d0 >> 2), x1, a1 + (d1 >> 2), c_red_d)
            cv.line(x0, a0 + (d0 >> 2) + q0, x1, a1 + (d1 >> 2) + q1, c_red_d)
            cv.line(x0, a0 + (d0 >> 1), x1, a1 + (d1 >> 1), c_red_d)
            cv.line(x0, a0 + (d0 >> 1) + (d0 >> 2), x1,
                    a1 + (d1 >> 1) + (d1 >> 2), c_red_d)
            cv.line(x0, a0 + d0 - q0, x1, a1 + d1 - q1, c_red_d)
            cv.line(x0, a0 + 2, x1, a1 + 2, c_gold_d)
        # 上沿亮红 / 下摆金边 / 中脊金线
        for i in range(4):
            cv.line(xt[i], yt[i], xt[i + 1], yt[i + 1], c_red)
            cv.line(xt[i], yb[i], xt[i + 1], yb[i + 1], c_amber)
            cv.line(xt[i], ym[i], xt[i + 1], ym[i + 1], c_gold_d)
        # 金扣点 + 下摆穗子
        for i in (1, 2, 3):
            cv.px(xt[i], ym[i], c_gold)
            cv.px(xt[i] + sgn, ym[i], c_gold)
        for i in range(5):
            dx = 1 + int(s64(g * 2.0 - i) * 0.8)
            cv.line(xt[i], yb[i], xt[i] + dx * sgn, yb[i] + 2, c_gold)

        # ---- 狮尾（三绺摆动的尾毛）----
        tx_ = xt[4]
        ty_ = ym[4]
        e1 = oy + yt[4] - 1 + int(s64(g * 2.0 - 5.0) * 2.0)
        e2 = ty_ + int(s64(g * 2.0 - 5.6) * 2.6)
        e3 = oy + yb[4] + 2 + int(s64(g * 2.0 - 6.2) * 1.5)
        if not turning:
            tx1 = ox - 28 * sgn
            tx2 = ox - 30 * sgn
            tx3 = ox - 27 * sgn
        else:
            tx1 = ox + int(m * -28.0)
            tx2 = ox + int(m * -30.0)
            tx3 = ox + int(m * -27.0)
        cv.line(tx_, ty_, tx1, e1, c_gold)
        cv.line(tx_, ty_, tx2, e2, c_gold)
        cv.line(tx_, ty_, tx3, e3, c_gold_d)

        # ---- 四条腿（对角步 + 抬蹄；腾空收腿）----
        tuck = int(self.lion_tuck * 4.5)
        for (lx, ph, yt0) in L_LEGS:
            sw = int(s64(g + ph) * 3.4)
            lift = s64(g + ph + 1.1)
            if lift < 0.0:
                lift = 0.0
            fyo = oy + int(-2.0 - lift * 2.6) - tuck
            kx_ = lx + ((sw * 11) // 20) + 1
            kyo = ((oy + yt0 + fyo) >> 1) - 1
            if not turning:
                xh = ox + lx * sgn
                xk = ox + kx_ * sgn
                xf = ox + (lx + sw) * sgn
            else:
                xh = ox + int(m * lx)
                xk = ox + int(m * kx_)
                xf = ox + int(m * (lx + sw))
            # 两像素宽：同一条腿上下错 1px 再画一遍
            cv.line(xh, oy + yt0, xk, kyo, c_gold)
            cv.line(xk, kyo, xf, fyo, c_gold)
            cv.line(xh, oy + yt0 + 1, xk, kyo + 1, c_gold)
            cv.line(xk, kyo + 1, xf, fyo + 1, c_gold)
            cv.line(xk - 1, kyo - 1, xk + 1, kyo + 1, c_red_m)
            cv.line(xf - 2 * sgn, fyo, xf + 2 * sgn, fyo, c_amber)
            cv.line(xf - 2 * sgn, fyo + 1, xf + 2 * sgn, fyo + 1, c_red_m)

        # ---- 狮头 ----
        jaw = 1.8 + 1.8 * s64(g * 2.0 + 0.4)
        if jaw < 0.0:
            jaw = 0.0
        hsx = int(s64(g * 2.0 + 1.0) * 1.5)
        hsink = int(s64(g * 2.0 + 2.0) * 1.1) - int(self.lion_tuck * 2.0)
        if not turning:
            HX = ox + (15 + hsx) * sgn
            HY = oy - 37 + hsink
            j1 = HY + int(2.0 + jaw)
            j2 = HY + int(5.0 + jaw * 0.85)
            j3 = HY + int(5.0 + jaw * 0.6)
            # 下颌 + 舌头（先画）
            cv.line(HX + 15 * sgn, j1, HX + 10 * sgn, j2, c_red)
            cv.line(HX + 10 * sgn, j2, HX + 2 * sgn, j3, c_red)
            cv.line(HX + 2 * sgn, j3, HX - 2 * sgn, HY + 3, c_red)
            cv.line(HX - 2 * sgn, HY + 3, HX + 15 * sgn, j1, c_red)
            cv.line(HX + 8 * sgn, HY + int(3.2 + jaw * 0.7),
                    HX + 13 * sgn, HY + int(2.2 + jaw * 0.9), self.c_pink)
            # 上颚暗红底
            if sgn > 0:
                for (ry, rx0, rx1) in L_FILL:
                    cv.line(HX + rx0, HY + ry, HX + rx1, HY + ry, c_red_d)
                pl_int(cv, HX, HY, L_HEAD_P, c_red, True)
                pl_int(cv, HX, HY, L_HORN_P, c_gold)
                pl_int(cv, HX, HY, L_EAR_P, c_gold)
                cv.line(HX - 1, HY - 11, HX - 2, HY - 15, c_gold_d)
                cv.line(HX - 2, HY - 15, HX, HY - 19, c_gold_d)
                cv.line(HX - 7, HY - 9, HX - 10, HY - 11, c_red_m)
                cv.line(HX - 2, HY - 10, HX + 4, HY - 11, c_gold)
                cv.line(HX + 4, HY - 11, HX + 10, HY - 9, c_gold)
                cv.line(HX + 13, HY - 6, HX + 17, HY - 4, c_gold)
                cv.line(HX + 18, HY, HX + 22, HY + 2, self.c_white)
                cv.line(HX + 18, HY - 2, HX + 22, HY - 3, self.c_white)
                cv.px(HX + 13, HY + 2, self.c_white)
                for i in range(3):
                    wv = int(s64(g * 2.0 - i * 0.8) * 1.8)
                    cv.line(HX - 9, HY - 5 + i * 4, HX - 15 + wv, HY - 7 + i * 4, c_amber)
                ex = HX + 5
                px_ = HX + 6
            else:
                for (ry, rx0, rx1) in L_FILL:
                    cv.line(HX - rx1, HY + ry, HX - rx0, HY + ry, c_red_d)
                pl_int(cv, HX, HY, L_HEAD_N, c_red, True)
                pl_int(cv, HX, HY, L_HORN_N, c_gold)
                pl_int(cv, HX, HY, L_EAR_N, c_gold)
                cv.line(HX + 1, HY - 11, HX + 2, HY - 15, c_gold_d)
                cv.line(HX + 2, HY - 15, HX, HY - 19, c_gold_d)
                cv.line(HX + 7, HY - 9, HX + 10, HY - 11, c_red_m)
                cv.line(HX + 2, HY - 10, HX - 4, HY - 11, c_gold)
                cv.line(HX - 4, HY - 11, HX - 10, HY - 9, c_gold)
                cv.line(HX - 13, HY - 6, HX - 17, HY - 4, c_gold)
                cv.line(HX - 18, HY, HX - 22, HY + 2, self.c_white)
                cv.line(HX - 18, HY - 2, HX - 22, HY - 3, self.c_white)
                cv.px(HX - 13, HY + 2, self.c_white)
                for i in range(3):
                    wv = int(s64(g * 2.0 - i * 0.8) * 1.8)
                    cv.line(HX + 9, HY - 5 + i * 4, HX + 15 - wv, HY - 7 + i * 4, c_amber)
                ex = HX - 5
                px_ = HX - 6
            # 眼
            ey = HY - 4
            if self.lion_blink > 0:
                cv.line(ex - 3, ey + 1, ex + 3, ey + 1, self.c_white)
            else:
                cv.disc(ex, ey, 2, self.c_white)
                cv.px(ex, ey, self.c_coal)
                cv.px(ex + sgn, ey, self.c_coal)
            # 额头绒球
            cv.circle(px_, HY - 13, 2, c_red_m)
            cv.px(px_, HY - 13, c_gold)
        else:
            # 原地转身被压扁的几帧：走简化浮点路径
            HX = ox + int(m * (15 + hsx))
            HY = oy - 37 + hsink
            poly_l(cv, HX, HY, m, ((15.0, 2.0 + jaw), (10.0, 5.0 + jaw * 0.85),
                                   (2.0, 5.0 + jaw * 0.6), (-2.0, 3.0)), c_red, True)
            for (ry, rx0, rx1) in L_FILL:
                cv.line(int(HX + m * rx0), HY + ry, int(HX + m * rx1), HY + ry, c_red_d)
            poly_l(cv, HX, HY, m, L_HEAD, c_red, True)
            poly_l(cv, HX, HY, m, L_HORN, c_gold)
            poly_l(cv, HX, HY, m, L_EAR, c_gold)
            cv.line(int(HX + m * -2.0), HY - 10, int(HX + m * 4.0), HY - 11, c_gold)
            cv.line(int(HX + m * 4.0), HY - 11, int(HX + m * 10.0), HY - 9, c_gold)
            ex = int(HX + m * 5.0)
            ey = HY - 4
            if self.lion_blink > 0:
                cv.line(ex - 3, ey + 1, ex + 3, ey + 1, self.c_white)
            else:
                cv.disc(ex, ey, 2, self.c_white)
                cv.px(ex, ey, self.c_coal)
            cv.px(int(HX + m * 6.0), HY - 13, c_red_m)
            cv.px(int(HX + m * 6.0), HY - 13, c_gold)

    def _draw_child(self, cv):
        c_red = self.c_red
        c_red_m = self.c_red_m
        c_red_d = self.c_red_d
        c_gold = self.c_gold
        c_gold_d = self.c_gold_d
        c_amber = self.c_amber
        c_amber_hi = self.c_amber_hi
        sgn = self.child_dir
        ox = int(self.child_x)
        oy = int(238.0 + self.child_hop_y)
        g = self.child_ph
        bb = int(s64(g * 2.0 + 0.3))
        oy2 = oy + bb

        # ---- 腿（裤 + 鞋，交替迈步）----
        for (lx, ph) in ((-2, 3.14159), (2, 0.0)):
            sw = int(s64(g + ph) * 2.6)
            lift = s64(g + ph + 1.1) * 1.8
            if lift < 0.0:
                lift = 0.0
            fyo = oy + int(-1.5 - lift)
            kxo = lx + (sw >> 1)
            ky_ = oy - 6
            cv.line(ox + lx * sgn, oy - 11, ox + kxo * sgn, ky_, c_gold_d)
            cv.line(ox + kxo * sgn, ky_, ox + (lx + sw) * sgn, fyo, c_gold_d)
            cv.line(ox + lx * sgn + sgn, oy - 11, ox + kxo * sgn + sgn, ky_, c_gold_d)
            cv.line(ox + kxo * sgn + sgn, ky_, ox + (lx + sw) * sgn + sgn, fyo, c_gold_d)
            fx_ = ox + (lx + sw) * sgn
            cv.line(fx_ - sgn, fyo, fx_ + 2 * sgn, fyo, c_red)
            cv.line(fx_ - sgn, fyo + 1, fx_ + 2 * sgn, fyo + 1, c_red_m)

        # ---- 后手（摆臂）----
        sw1 = int(s64(g) * 2.2)
        sw2 = int(s64(g + 0.3) * 3.4)
        cv.line(ox - 4 * sgn, oy2 - 22, ox + (-6 + sw1) * sgn, oy2 - 19, c_red_m)
        cv.line(ox + (-6 + sw1) * sgn, oy2 - 19, ox + (-7 + sw2) * sgn, oy2 - 16, c_red_m)

        # ---- 围巾飘带（先画，压在身后）----
        wv = int(s64(g * 2.0 + 0.6) * 2.2)
        cv.line(ox - 5 * sgn, oy2 - 23, ox - 10 * sgn, oy2 - 22 + (wv >> 1), c_gold)
        cv.line(ox - 10 * sgn, oy2 - 22 + (wv >> 1), ox - 12 * sgn, oy2 - 18 + wv, c_gold)

        # ---- 唐装（暗红底 + 亮边）----
        for (ry_, rw_) in ((-22, 4), (-20, 5), (-18, 5), (-16, 5), (-14, 5), (-12, 5)):
            cv.line(ox - rw_, oy2 + ry_, ox + rw_, oy2 + ry_, c_red_d)
        pl_int(cv, ox, oy2, C_BODY_P if sgn > 0 else C_BODY_N, c_red_d, True)
        cv.line(ox - 5 * sgn, oy2 - 24, ox + 5 * sgn, oy2 - 24, c_red)
        cv.line(ox + 1 * sgn, oy2 - 23, ox + 2 * sgn, oy2 - 12, c_gold)
        cv.line(ox - 6 * sgn, oy2 - 11, ox + 6 * sgn, oy2 - 11, c_gold)
        bx_ = ox + 2 * sgn
        for by_ in (20, 17, 14):
            cv.px(bx_, oy2 - by_, c_gold)
        # 围巾绕颈
        cv.line(ox - 5 * sgn, oy2 - 23, ox + 5 * sgn, oy2 - 23, c_gold)

        # ---- 前手（举灯笼）----
        cv.line(ox + 4 * sgn, oy2 - 22, ox + 8 * sgn, oy2 - 18, c_red)
        cv.line(ox + 8 * sgn, oy2 - 18, ox + 10 * sgn, oy2 - 17, c_red)

        # ---- 小灯笼（挂在手下方，随步轻摆）----
        swl = int(s64(g * 1.3 + 3.0) * 1.5)
        hx_ = ox + 10 * sgn
        hy_ = oy2 - 17
        lx_ = hx_ + swl * sgn
        ly_ = oy2 - 13
        cv.line(hx_, hy_, lx_, ly_ - 3, c_gold_d)
        cv.line(lx_ - 2, ly_ - 3, lx_ + 2, ly_ - 3, c_gold)
        cv.line(lx_ - 2, ly_ - 2, lx_ + 2, ly_ - 2, c_red)
        cv.line(lx_ - 3, ly_ - 1, lx_ + 3, ly_ - 1, c_red)
        cv.line(lx_ - 3, ly_, lx_ + 3, ly_, c_red)
        cv.line(lx_ - 3, ly_ + 1, lx_ + 3, ly_ + 1, c_red)
        cv.line(lx_ - 2, ly_ + 2, lx_ + 2, ly_ + 2, c_red_d)
        cv.line(lx_ - 2, ly_ + 3, lx_ + 2, ly_ + 3, c_gold)
        cv.px(lx_, ly_ + 4, c_red)
        cv.px(lx_, ly_ + 5, c_red)
        cv.px(lx_ - 3, ly_ - 4, self.c_amber_d)
        cv.px(lx_ + 3, ly_ - 4, self.c_amber_d)
        cv.px(lx_, ly_ - 4, self.c_amber_d)
        cv.glow(lx_, ly_, c_amber_hi, c_amber)

        # ---- 头（八角圆脸）+ 虎头帽 ----
        oy3 = oy2 + int(s64(g * 2.0 + 1.2) * 0.7)
        # 脸底填充（八角形内水平线）+ 轮廓
        for (ry_, rw_) in ((-33, 3), (-32, 4), (-31, 5), (-30, 5), (-29, 5),
                           (-28, 5), (-27, 5), (-26, 4), (-25, 3), (-24, 2)):
            cv.line(ox - rw_, oy3 + ry_, ox + rw_, oy3 + ry_, self.c_face)
        pl_int(cv, ox, oy3, C_FACE_P if sgn > 0 else C_FACE_N, self.c_face, True)
        # 眼睛
        ey_ = oy3 - 29
        if self.c_blink > 0:
            cv.line(ox - 3, ey_, ox - 1, ey_, self.c_coal)
            cv.line(ox + 1, ey_, ox + 3, ey_, self.c_coal)
        else:
            cv.px(ox - 2, ey_, self.c_coal)
            cv.px(ox - 2, ey_ + 1, self.c_coal)
            cv.px(ox + 2, ey_, self.c_coal)
            cv.px(ox + 2, ey_ + 1, self.c_coal)
        # 腮红 + 嘴
        cv.px(ox - 4, oy3 - 27, self.c_pink)
        cv.px(ox + 4, oy3 - 27, self.c_pink)
        cv.line(ox - 1, oy3 - 25, ox + 1, oy3 - 25, c_red)
        # 虎头帽
        pl_int(cv, ox, oy3, C_HAT_P if sgn > 0 else C_HAT_N, c_gold, True)
        pl_int(cv, ox, oy3, C_EAR1_P if sgn > 0 else C_EAR1_N, c_gold, True)
        pl_int(cv, ox, oy3, C_EAR2_P if sgn > 0 else C_EAR2_N, c_gold, True)
        cv.px(ox - 6, oy3 - 36, c_red)
        cv.px(ox + 6, oy3 - 36, c_red)
        cv.line(ox - 2, oy3 - 34, ox + 2, oy3 - 34, c_red)
        cv.line(ox - 1, oy3 - 33, ox + 1, oy3 - 33, c_red)
        cv.line(ox - 2, oy3 - 32, ox + 2, oy3 - 32, c_red)
        cv.line(ox - 6, oy3 - 31, ox + 6, oy3 - 31, c_red_m)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t in ("launch", "fire"):
            self._launch()
        elif t in ("burst", "boom"):
            self._spawn_burst(random.randint(70, 190), random.randint(44, 86),
                              random.randrange(9), random.randrange(8), 1.05)
        elif t in ("hop", "jump"):
            if self.lion_turn <= 0 and self.lion_hop <= 0:
                self.lion_hop = 26.0
            if self.child_hop <= 0:
                self.child_hop = 12.0
        elif t == "reset":
            self.parts = []
            self.rockets = []
            self.flashes = []
            self.pending = []
            self.lion_x = 132.0
            self.lion_dir = 1
            self.lion_ph = 0.0
            self.lion_turn = 0.0
            self.lion_flip = False
            self.lion_hop = 0.0
            self.lion_hop_y = 0.0
            self.lion_tuck = 0.0
            self.hop_cd = 30.0
            self.child_x = 162.0
            self.child_dir = 1
            self.child_hop = 0.0
            self.child_hop_y = 0.0
            self.next_kind = 0
            self.launch_t = 8.0

    def actions(self):
        return [
            {"k": "launch", "label": "放一朵烟花", "icon": "rocket"},
            {"k": "burst", "label": "空中开花", "icon": "burst"},
            {"k": "hop", "label": "舞狮跃起", "icon": "lion"},
            {"k": "reset", "label": "重置", "style": "danger"},
        ]

    def state(self):
        return {"count": len(self.parts)}

    def teardown(self):
        self.parts = []
        self.rockets = []
        self.flashes = []
        self.pending = []
        self.bg = None
