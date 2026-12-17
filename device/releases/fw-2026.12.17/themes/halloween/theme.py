# -*- coding: utf-8 -*-
# themes/halloween/theme.py —— 万圣节夜：霓虹线条绘制的"鬼屋山丘"夜景
#
# v2.1.0 性能重构：画面不变，改成"静态景预渲染 + 每帧只画会动的东西"
#   景：先出一张霓虹线条参考景（device/docs/refs/halloween/），按"景"重画整套素材
#   全部程序化霓虹线条，不再用贴纸精灵：
#     远景：满月（带光晕/环形山）+ 薄云 + 星 + 一圈绕月飞行的蝙蝠
#     中景：山丘上的歪斜鬼屋（尖塔/烟囱冒烟/窗内烛光闪烁）、枯树（挂南瓜灯+枝头猫头鹰）
#     地面：起伏山丘线 + 歪斜栅栏 + 四块造型不同的墓碑 + 草丛
#     前景：土丘 + 两个大南瓜灯（烛光忽明忽暗）+ 漂移的低雾
#     角色：白幽灵（波浪下摆左右摆）、蝙蝠（扇翅巡游）、南瓜（可点按钮添加）
#   深色只用紫/橙/琥珀/青白/青绿五色，纯黑底，细线发光，和参考图同一个色脚本。
#
# 性能说明（板子实测，旧版整景每帧重画 ~145ms/frame）：
#   - setup() 里把不动的景（月/鬼屋/枯树/山丘/墓碑/栅栏/前景/大南瓜轮廓）画进一张
#     背景缓冲 self.bg；每帧 draw() 先 cv.buf[:] = self.bg 整帧还原，再叠画动态元素
#     （星、云、烟、窗光、猫头鹰眼、挂灯、南瓜脸、幽灵、蝙蝠、落叶、低雾）。
#   - 每帧会变的几何（南瓜/幽灵/蝙蝠的轮廓、拱窗弧线、月亮外圈）全部在 setup 里
#     预计算成单位模板或点表，draw 只做缩放平移。
#   - math.sin/cos 在板子上一次 ~0.067ms，动画相位统一走 64 点查表 s64()。

import math
import random

TWO_PI = 6.28318

# 64 点正弦查表（下标 = 弧度 * 64/2π，& 63 自动取模；精度足够画 1~5px 的动画）
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]


def s64(a):
    return SIN64[int(a * 10.1859) & 63]


def quad(p0, p1, p2, n=4):
    """二次贝塞尔采样"""
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1.0 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out


def poly(cv, pts, c, closed=False):
    prev = pts[0]
    for i in range(1, len(pts)):
        p = pts[i]
        cv.line(int(prev[0]), int(prev[1]), int(p[0]), int(p[1]), c)
        prev = p
    if closed:
        cv.line(int(prev[0]), int(prev[1]), int(pts[0][0]), int(pts[0][1]), c)


def poly_off(cv, cx, cy, offs, c, closed=False):
    """按相对中心 (cx,cy) 的整数偏移表连线：不建点列表、不碰浮点（板子上浮点会
    每次分配对象，攒多了触发 GC，就是帧耗时的偶发尖峰）"""
    ox, oy = offs[0]
    px_ = cx + ox
    py_ = cy + oy
    for i in range(1, len(offs)):
        ox, oy = offs[i]
        nx = cx + ox
        ny = cy + oy
        cv.line(px_, py_, nx, ny, c)
        px_ = nx
        py_ = ny
    if closed:
        ox, oy = offs[0]
        cv.line(px_, py_, cx + ox, cy + oy, c)


def fill_disc(cv, cx, cy, r, c):
    """实心圆：逐行用 cv.line 画（cv.disc 内部每像素走 Python，r=19 要 ~8ms；
    这里 39 条 viper 直线 ≈ 2.3ms）"""
    rr = r * r
    for dy in range(-r + 1, r):
        half = int(math.sqrt(rr - dy * dy))
        cv.line(cx - half, cy + dy, cx + half, cy + dy, c)


def curve(cv, fn, c, step=10, x0=0, x1=240):
    """按 step 采样函数曲线，用 cv.line 连成折线（比逐像素 px 快一个数量级）"""
    px_ = x0
    py_ = int(fn(x0))
    x = x0 + step
    while x <= x1:
        y = int(fn(x))
        cv.line(px_, py_, x, y, c)
        px_, py_ = x, y
        x += step


def hyp(x):
    """中景山丘线（= 地面）"""
    return 174 + 5.0 * math.sin(x * 0.024 + 0.8) + 2.0 * math.sin(x * 0.061)


def fg(x):
    """前景土丘线"""
    return 211 + 5.0 * math.sin(x * 0.021 + 2.2) + 2.0 * math.sin(x * 0.07)


class Theme:
    no_clear = True     # draw() 每帧整帧还原背景缓冲，主循环不用再 cv.clear()

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0

    # ---------------- 初始化 ----------------
    def setup(self, cfg):
        cv = self.cv
        self.c_moon = cv.rgb(255, 242, 196)
        self.c_star = cv.rgb(190, 200, 255)
        self.c_cloud = cv.rgb(104, 84, 160)
        self.c_vio = cv.rgb(170, 112, 255)        # 鬼屋/枯树/墓碑/栅栏主色
        self.c_vio_d = cv.rgb(92, 62, 156)        # 烟/低雾/远线
        self.c_amber = cv.rgb(255, 168, 64)       # 窗内烛光
        self.c_amber_hi = cv.rgb(255, 214, 130)
        self.c_fire = cv.rgb(255, 138, 32)        # 南瓜灯
        self.c_fire_hi = cv.rgb(255, 200, 110)    # 南瓜灯的脸（更亮）
        self.c_ghost = cv.rgb(210, 242, 255)
        self.c_teal = cv.rgb(120, 232, 200)
        self.c_leaf_o = cv.rgb(255, 150, 60)
        self.c_leaf_t = cv.rgb(110, 220, 190)

        # 星亮度 8 档调色板（查表取色，省掉每帧 16 次 tint）
        self.star_pal = [cv.tint(self.c_star, 0.28 + 0.34 * i / 7.0) for i in range(8)]
        # 窗内暗底光（静态烘焙）
        self.c_win_dim = cv.tint(self.c_amber, 0.34)
        self.c_ghost_glow = cv.tint(self.c_ghost, 0.35)

        # 月亮外圈 24 点（预计算）
        self.mx, self.my, self.mr = 178, 42, 20
        self.moon_pts = []
        for i in range(24):
            a = TWO_PI * i / 24.0
            self.moon_pts.append((self.mx + int(math.cos(a) * self.mr),
                                  self.my + int(math.sin(a) * self.mr)))

        # 前景土丘高度查表（按钮加的南瓜每帧要落位，别每帧再算两条 sin）
        self.fg_tab = [fg(x) for x in range(241)]

        # ---- 动态元素的模板：先算单位形状，再展开成整数偏移表 ----
        # （draw 里只做整数加减 → 不分配对象 → 不触发 GC 尖峰）
        # 南瓜：外轮廓 14 点（扁圆 1.12:1）+ 左右内棱各 7 点 + 弯梗 5 点 + 脸
        n = 14
        pu_out = [(math.cos(TWO_PI * i / n) * 1.12,
                   math.sin(TWO_PI * i / n)) for i in range(n)]
        pu_rib = []
        for sgn in (-1, 1):
            rib = []
            for i in range(7):
                a = math.pi * i / 6.0
                rib.append((sgn * math.sin(a) * 0.52 * 1.12, -math.cos(a) * 0.97))
            pu_rib.append(rib)
        pu_stem = quad((-0.06, -1.0), (0.16, -1.22), (0.02, -1.38), 4)
        pu_eface = []
        for sgn in (-1, 1):
            ex = sgn * 0.42
            pu_eface.append([(ex - 0.30, -0.16 + 0.165),
                             (ex + 0.30, -0.16 + 0.165),
                             (ex, -0.16 - 0.225)])
        pu_nose = [(-0.10, 0.10), (0.10, 0.10), (0.0, -0.04)]
        pu_mouth = []
        for i in range(7):
            tt = i / 6.0
            pu_mouth.append((-0.62 + 1.24 * tt,
                             0.42 + (0.20 if (i & 1) else -0.08) * math.sin(math.pi * tt)))

        def _scl(pts, r):
            return [(int(a * r), int(b * r)) for a, b in pts]

        # 南瓜整型模板按整数半径缓存（挂灯 8、前景 16/18、按钮 8~11）
        self._pu = {}
        for rr in range(8, 19):
            self._pu[rr] = (_scl(pu_out, rr),
                            [_scl(rib, rr) for rib in pu_rib],
                            _scl(pu_stem, rr),
                            [_scl(eye, rr) for eye in pu_eface],
                            _scl(pu_nose, rr),
                            _scl(pu_mouth, rr))

        # 幽灵：头顶上半圆 9 点（x 按 R，y 压扁 0.95）
        gh_head = [(math.cos(math.pi + i * math.pi / 8),
                    math.sin(math.pi + i * math.pi / 8) * 0.95) for i in range(9)]
        # 6 档大小 × 下摆 3 档摆动（-1/0/+1px）
        self.gh_tpl = []
        for sc in (0.85, 0.90, 0.95, 1.00, 1.05, 1.10):
            R = 7.5 * sc
            head = [(int(a * R), int(b * R)) for a, b in gh_head]
            yb = R * 0.92
            tails = []
            for wv in (-1, 0, 1):
                tails.append([(int(R), 0),
                              (int(R * 0.98), int(yb - 1)),
                              (int(R * 0.66), int(yb + R * 0.62 + wv)),
                              (int(R * 0.30), int(yb - 2)),
                              (int(-R * 0.04), int(yb + R * 0.58 - wv)),
                              (int(-R * 0.38), int(yb - 2)),
                              (int(-R * 0.70), int(yb + R * 0.62 + wv)),
                              (int(-R * 0.98), int(yb - 1)),
                              (int(-R), 0)])
            self.gh_tpl.append((R, head, tails))

        # 蝙蝠单侧翅膀 7 点：(kx, 基准 ky, 扇翅系数 kf)  → y = ky + flap*kf
        # 5 档大小 × 8 档扇翅角度，全部预展开成整数偏移
        bat_pts = [(1.0, -1.2, 0.0), (4.6, -1.8, -2.6), (10.0, 0.0, -4.4),
                   (7.4, 1.0, -2.2), (4.8, 2.2, -1.2), (2.4, 1.6, 0.0),
                   (0.8, 1.8, 0.0)]
        self.bat_tpl = []
        for si in range(5):
            sc = 0.80 + 0.05 * si
            rows = []
            for fi in range(8):
                flap = -1.0 + fi / 3.5
                rows.append([(int(kx * sc), int((ky + flap * kf) * sc))
                             for kx, ky, kf in bat_pts])
            self.bat_tpl.append(rows)

        # 拱窗亮框几何（预计算弧线点 + 窗棂位置）
        self.arch_geo = []
        for (x, y, w, h, idx) in ((35, 130, 12, 17, 0), (49, 147, 8, 13, 2),
                                  (79, 140, 12, 16, 3)):
            r = w // 2
            cy = y + r
            pts = []
            for i in range(7):
                a = math.pi + i * math.pi / 6
                pts.append((int(x + r + math.cos(a) * r), int(cy + math.sin(a) * r)))
            self.arch_geo.append((idx, pts, x, y, w, h, r, cy, cy + (h - r) // 2, y + h))
        # 山墙圆窗亮框 12 点
        self.round_geo = []
        for i in range(12):
            a = TWO_PI * i / 12.0
            self.round_geo.append((66 + int(math.cos(a) * 5), 117 + int(math.sin(a) * 5)))
        # 大南瓜灯（简约：前景只留一盏，靠右与鬼屋/枯树平衡）
        self.big_pkns = ((200, int(fg(200)) - 15, 18, 2.1),)

        random.seed(7)
        # 星星 [x, y, 相位]（坐标取整存好）
        self.stars = []
        for i in range(10):
            x = random.uniform(4, 236)
            y = random.uniform(6, 140)
            if 150 < x < 210 and 14 < y < 70:
                y = random.uniform(74, 140)      # 别撒在月亮上
            self.stars.append([int(x), int(y), random.uniform(0, 6.28)])
        # 薄云：简约版不画直线云（像噪点），留空给月亮和蝙蝠
        self.clouds = []
        # 绕月飞行的蝙蝠 [cx, cy, rx, ry, 角速度, 相位, 大小]
        self.flock = [[178.0, 46.0, 44.0, 17.0, 0.055, 0.4, 1.0],
                      [168.0, 58.0, 78.0, 30.0, -0.036, 2.6, 0.85]]
        # 低雾 [x, y, 长, 速度, 相位]
        self.wisps = [[150.0, 190.0, 58.0, 0.11, 1.7],
                      [88.0, 224.0, 74.0, 0.19, 3.1]]
        # 落叶 [x, y, vy, 相位, 颜色(0橙/1青)]
        self.leaves = []
        for i in range(3):
            self.leaves.append([random.uniform(10, 230), random.uniform(0, 180),
                                random.uniform(0.35, 0.7), random.uniform(0, 6.28),
                                i & 1])
        # 烟囱烟 [x, y, r, life]
        self.smoke = []
        self.smoke_t = 0.0
        # 猫头鹰眨眼：倒计时
        self.blink = 0
        self.blink_wait = 70

        # ---- 预渲染静态景 ----
        self._build_bg()
        self.reset()

    def _build_bg(self):
        """把不动的景一次画进背景缓冲（每帧整帧 memcpy 还原，不再逐笔重画）"""
        from core.canvas import Canvas
        bg = Canvas(self.cv.w, self.cv.h)
        bg.clear(0)
        # 月面 + 环形山
        mx, my, mr = self.mx, self.my, self.mr
        fill_disc(bg, mx, my, mr - 1, bg.tint(self.c_moon, 0.74))
        poly(bg, self.moon_pts, self.c_moon, closed=True)
        bg.disc(mx - 6, my - 5, 3, bg.tint(self.c_moon, 0.50))
        bg.disc(mx + 5, my + 6, 2, bg.tint(self.c_moon, 0.46))
        bg.disc(mx + 8, my - 6, 1, bg.tint(self.c_moon, 0.46))
        # 鬼屋（含窗内暗底光，不含烟）
        self._house_static(bg)
        # 枯树（不含挂灯、猫头鹰眼睛）
        self._tree_static(bg)
        # 山丘线 + 草丛
        curve(bg, hyp, self.c_vio, 10)
        curve(bg, lambda xx: hyp(xx) + 1.2, self.c_vio_d, 24)
        for gx in (10, 140, 190, 234):
            gy = int(hyp(gx))
            bg.line(gx, gy, gx - 2, gy - 4, self.c_vio)
            bg.line(gx, gy, gx + 1, gy - 5, self.c_vio_d)
            bg.line(gx, gy, gx + 3, gy - 3, self.c_vio)
        # 墓碑（简约：只留两块，一高一矮）
        for gx, gw, gh, tilt, kind in ((152, 13, 20, -0.06, 0),
                                       (174, 10, 14, 0.05, 1)):
            self._grave(bg, gx, hyp(gx) + 1, gw, gh, tilt, kind)
        # 前景土丘 + 草丛 + 两盏大南瓜灯的壳（脸每帧闪）
        curve(bg, fg, self.c_vio, 10)
        curve(bg, lambda xx: fg(xx) + 1.2, self.c_vio_d, 24)
        body_c = bg.tint(self.c_fire, 0.82)
        for bx, by, br, _ph in self.big_pkns:
            self._pumpkin_body(bg, bx, by, br, body_c)
        for gx in (16, 74, 136, 234):
            gy = int(fg(gx))
            bg.line(gx, gy, gx - 2, gy - 4, self.c_vio)
            bg.line(gx, gy, gx + 1, gy - 5, self.c_vio)
            bg.line(gx, gy, gx + 3, gy - 3, self.c_vio)
        self.bg = bg.buf

    def reset(self):
        self.dance_t = 0.0   # 幽灵群舞剩余帧（由控制台「群舞」触发）
        self.scatter_t = 0.0 # 蝙蝠惊飞剩余帧
        # 幽灵 [x, y, vx, 相位, 大小]
        self.ghosts = [[108.0, 84.0, 0.28, 0.0, 1.0]]
        # 按钮添加的南瓜 [x, 相位, 大小]
        self.pkns = []
        del self.flock[3:]          # 后加的蝙蝠也一起清掉，只留 3 只绕月的原生蝙蝠

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        w = self.cv.w

        for c in self.clouds:
            c[0] -= c[3] * k
            if c[0] + c[2] < 0:
                c[0] = w + c[2]
        for p in self.wisps:
            p[0] -= p[3] * k
            if p[0] + p[2] < -4:
                p[0] = w + 4
        # 控制台集体动作计时推进
        if getattr(self, 'dance_t', 0) > 0:
            self.dance_t -= k
            if self.dance_t < 0: self.dance_t = 0
        if getattr(self, 'scatter_t', 0) > 0:
            self.scatter_t -= k
            if self.scatter_t < 0: self.scatter_t = 0
        dmul = 2.0 if self.dance_t > 0 else 1.0
        smul = 3.0 if self.scatter_t > 0 else 1.0
        for g in self.ghosts:
            g[0] += g[2] * k * dmul
            g[3] += 0.08 * k * dmul   # 群舞时相位快转=摆动更欢
            if g[0] < -18:
                g[0] = w + 16
            elif g[0] > w + 18:
                g[0] = -16
        for lf in self.leaves:
            lf[1] += lf[2] * k
            lf[3] += 0.06 * k
            if lf[1] > 232:
                lf[1] = -4.0
                lf[0] = random.uniform(10, 230)
        # 烟囱：每 ~10 帧冒一颗烟，向上飘并散开
        self.smoke_t += k
        if self.smoke_t > 9.0:
            self.smoke_t = 0.0
            self.smoke.append([77.0, 102.0, 1.5, 1.0])
        sm = []
        for s in self.smoke:
            s[1] -= 0.42 * k
            s[0] += 0.16 * k + s64(s[1] * 0.08) * 0.18 * k
            s[2] += 0.07 * k
            s[3] -= 0.012 * k
            if s[3] > 0 and s[1] > 30:
                sm.append(s)
        self.smoke = sm
        # 猫头鹰眨眼
        if self.blink > 0:
            self.blink -= k
        else:
            self.blink_wait -= k
            if self.blink_wait <= 0:
                self.blink = 5
                self.blink_wait = random.uniform(70, 150)

    # ---------------- 绘制（每帧） ----------------
    def draw(self, cv):
        w = cv.w
        t = self.t
        # 0. 静态景整帧还原
        cv.buf[:] = self.bg

        # ---- 1. 星星（亮度查表）----
        for st in self.stars:
            idx = int((1.0 + s64(t * 0.10 + st[2])) * 3.5)
            if idx < 0: idx = 0
            if idx > 7: idx = 7
            cv.px(st[0], st[1], self.star_pal[idx])

        # ---- 2. 薄云（三条直线段叠出来的薄云，横着慢慢飘过月亮）----
        for c in self.clouds:
            cx, cy, L = c[0], c[1], c[2]
            for j, (dy, k) in enumerate(((-2, 0.62), (0, 1.0), (2, 0.72))):
                ln = L * k
                x0 = int(cx - ln)
                x1 = int(cx + ln)
                if x1 < 0 or x0 > w - 1:
                    continue
                if x0 < 0: x0 = 0
                if x1 > w - 1: x1 = w - 1
                if x1 - x0 < 2:
                    continue
                yy = int(cy + dy)
                cv.line(x0, yy, x1, yy + (1 if j == 1 else 0), self.c_cloud)

        # ---- 3. 烟囱的烟 ----
        for s in self.smoke:
            r = int(s[2])
            if r < 1:
                continue
            cv.circle(int(s[0]), int(s[1]), r,
                      cv.tint(self.c_vio_d, 0.5 + 0.5 * s[3]))

        # ---- 4. 窗内烛光（亮框 + 窗棂，呼吸+偶发变暗）----
        for idx, pts, x, y, ww, hh, r, cy, myy, yb in self.arch_geo:
            f = self._flick(idx)
            c = cv.tint(self.c_amber, f)
            hi = cv.tint(self.c_amber_hi, f)
            poly(cv, pts, hi)
            cv.line(x, cy, x, yb, hi)
            cv.line(x + ww, cy, x + ww, yb, hi)
            cv.line(x, yb, x + ww, yb, hi)
            mid = cv.tint(c, 0.85)
            cv.line(x + r, y + 1, x + r, yb, mid)
            cv.line(x, myy, x + ww, myy, mid)
        f = self._flick(1)
        c = cv.tint(self.c_amber, f)
        poly(cv, self.round_geo, cv.tint(self.c_amber_hi, f), closed=True)
        mid = cv.tint(c, 0.85)
        cv.line(61, 117, 71, 117, mid)
        cv.line(66, 112, 66, 122, mid)

        # ---- 5. 猫头鹰眼睛 ----
        ox, oy = 213, 94
        if self.blink > 0:
            cv.line(ox - 4, oy - 1, ox - 2, oy - 1, self.c_amber)
            cv.line(ox + 2, oy - 1, ox + 4, oy - 1, self.c_amber)
        else:
            cv.px(ox - 3, oy - 1, self.c_amber); cv.px(ox - 3, oy - 2, self.c_amber)
            cv.px(ox + 3, oy - 1, self.c_amber); cv.px(ox + 3, oy - 2, self.c_amber)

        # ---- 6. 挂在树枝上的南瓜灯（钟摆式轻晃）----
        sw = s64(t * 0.085) * 4.0
        cv.line(170, 118, int(176 + sw), 104, self.c_vio_d)
        self._pumpkin(cv, int(176 + sw), 111, 8, 1.3)

        # ---- 7. 前景两盏大南瓜灯的脸（烛光忽明忽暗）----
        for bx, by, br, ph in self.big_pkns:
            b = 0.80 + 0.20 * s64(t * 0.21 + ph) + 0.06 * s64(t * 0.66 + ph * 2.0)
            if b > 1.0: b = 1.0
            if b < 0.45: b = 0.45
            self._pumpkin_face(cv, bx, by, br,
                               cv.tint(self.c_fire_hi, 0.55 + 0.45 * b))

        # ---- 8. 幽灵 ----
        for g in self.ghosts:
            gy = g[1] + s64(t * 0.075 + g[3]) * 5.0
            self._ghost(cv, int(g[0]), int(gy), t * 0.22 + g[3], g[4])

        # ---- 9. 绕月飞行的蝙蝠 ----
        for b in self.flock:
            a = b[5] + b[4] * t
            bx = b[0] + s64(a + 1.5708) * b[2]
            by = b[1] + s64(a) * b[3]
            if -14 < bx < w + 14:
                self._bat(cv, bx, by, s64(t * 0.62 + b[5] * 2.0), b[6], self.c_teal)

        # ---- 10. 按钮添的南瓜（坐在前景土丘上，烛光闪）----
        for p in self.pkns:
            px_ = int(p[0])
            r = int(10.0 * p[2] + 0.5)
            self._pumpkin(cv, px_, int(self.fg_tab[px_] - r * 0.80), r, p[1])

        # ---- 11. 落叶 ----
        for lf in self.leaves:
            lx = int(lf[0] + s64(t * 0.06 + lf[3]) * 4.0)
            ly = int(lf[1])
            c = self.c_leaf_o if lf[4] == 0 else self.c_leaf_t
            fl = s64(t * 0.16 + lf[3])          # 翻转
            if fl > 0.2:
                cv.px(lx, ly - 1, c); cv.px(lx - 1, ly, c)
                cv.px(lx + 1, ly, c); cv.px(lx, ly + 1, c)
            elif fl < -0.2:
                cv.px(lx - 2, ly, c); cv.px(lx - 1, ly, c)
                cv.px(lx + 1, ly, c); cv.px(lx + 2, ly, c)
            else:
                cv.px(lx, ly, c); cv.px(lx + 1, ly, c)

        # ---- 12. 低雾（贴地飘；每道雾 4 段折线近似波浪）----
        for wp in self.wisps:
            x0, y0, L, ph = wp[0], wp[1], wp[2], wp[4]
            sl = L / 4.0
            lx = int(x0)
            ly = int(y0 + s64(ph + t * 0.02) * 2.0)
            for i in range(1, 5):
                nx = int(x0 + sl * i)
                ny = int(y0 + s64(ph + i * 1.1 + t * 0.02) * 2.2)
                if 0 <= lx < w and 0 <= nx < w:
                    cv.line(lx, ly, nx, ny, self.c_vio_d)
                lx, ly = nx, ny

    # ---------------- 静态：鬼屋 ----------------
    def _house_static(self, cv):
        v = self.c_vio
        # 尖塔（左）：歪着往上收
        poly(cv, [(20, 121), (34, 82), (50, 121)], v)
        cv.line(23, 121, 47, 121, v)
        cv.line(24, 121, 24, int(hyp(24)), v)     # 塔左墙（一直立到山丘线，被地面吃掉）
        cv.line(46, 121, 46, int(hyp(46)), v)     # 塔右墙
        # 塔尖小旗
        cv.line(34, 82, 34, 74, v)
        poly(cv, [(34, 74), (42, 77), (34, 80)], v)
        # 主屋身
        cv.line(96, 132, 96, int(hyp(96)), v)
        cv.line(46, 132, 46, int(hyp(46)), v)
        # 主屋顶（山墙）
        poly(cv, [(42, 132), (66, 96), (100, 132)], v)
        cv.line(42, 132, 100, 132, v)
        # 烟囱（架在右侧屋坡上，顶高出屋脊）
        cv.line(79, 111, 79, 96, v)
        cv.line(87, 119, 87, 96, v)
        cv.line(77, 96, 89, 96, v)
        cv.line(77, 99, 89, 99, v)
        # 门（拱形，在屋身中间偏左）
        dcx, dtop, dbot = 65, 158, int(hyp(65)) + 1
        cv.line(59, dbot, 59, dtop + 4, v)
        cv.line(71, dbot, 71, dtop + 4, v)
        pts = []
        for i in range(7):
            a = math.pi + i * math.pi / 6
            pts.append((dcx + math.cos(a) * 6, dtop + 4 + math.sin(a) * 5))
        poly(cv, pts, v)
        cv.px(68, 166, self.c_amber)
        # 窗内暗底光（亮框/窗棂每帧叠画，负责闪烁）
        for idx, pts, x, y, ww, hh, r, cy, myy, yb in self.arch_geo:
            self._win_fill(cv, x, y, ww, hh)
        fill_disc(cv, 66, 117, 4, self.c_win_dim)
        # 屋顶木纹（几道短斜线，让屋顶不空）
        cv.line(58, 122, 61, 116, self.c_vio_d)
        cv.line(72, 118, 75, 124, self.c_vio_d)
        cv.line(50, 129, 54, 125, self.c_vio_d)

    def _win_fill(self, cv, x, y, w, h):
        """拱窗暗琥珀底光（只画一次进背景）"""
        dim = self.c_win_dim
        r = w // 2
        cy = y + r
        for dy in range(-r, 0):
            q = r * r - dy * dy
            if q < 0:
                continue
            half = int(math.sqrt(q))
            cv.line(x + r - half, cy + dy, x + r + half, cy + dy, dim)
        for yy in range(cy, y + h):
            cv.line(x, yy, x + w, yy, dim)

    def _flick(self, i):
        """烛光亮度：慢呼吸 + 偶发一下暗下去"""
        f = 0.74 + 0.26 * s64(self.t * 0.10 + i * 1.9)
        if s64(self.t * 0.53 + i * 3.1) > 0.93:
            f *= 0.55
        return f

    # ---------------- 静态：枯树 ----------------
    def _tree_static(self, cv):
        v = self.c_vio
        vd = self.c_vio_d
        tyb = int(hyp(198)) + 2
        trunk = quad((198, tyb), (204, 154), (192, 132), 6)
        for i in range(1, len(trunk)):
            cv.line(int(trunk[i - 1][0]), int(trunk[i - 1][1]),
                    int(trunk[i][0]), int(trunk[i][1]), v)
            cv.line(int(trunk[i - 1][0]) + 2, int(trunk[i - 1][1]),
                    int(trunk[i][0]) + 2, int(trunk[i][1]), v)
        # 根须
        cv.line(196, tyb - 1, 184, int(hyp(184)) + 2, v)
        cv.line(200, tyb, 213, int(hyp(214)) + 2, v)
        cv.line(203, tyb, 224, int(hyp(224)) + 2, vd)
        # 树皮纹
        cv.line(197, 168, 195, 158, vd)
        cv.line(201, 164, 200, 152, vd)
        # 主枝
        branches = [
            ((192, 134), (180, 128), (170, 118), 1),   # 左枝（挂灯）
            ((192, 134), (200, 118), (210, 100), 1),   # 右上枝（猫头鹰）
            ((192, 134), (186, 116), (176, 100), 1),   # 中枝
            ((176, 100), (168, 88), (158, 82), 0),
            ((176, 100), (180, 86), (186, 76), 0),
            ((210, 100), (222, 92), (232, 80), 0),
            ((210, 100), (206, 84), (202, 72), 0),
            ((170, 118), (160, 112), (150, 114), 0),
        ]
        for p0, p1, p2, w in branches:
            pts = quad(p0, p1, p2, 4)
            for i in range(1, len(pts)):
                cv.line(int(pts[i - 1][0]), int(pts[i - 1][1]),
                        int(pts[i][0]), int(pts[i][1]), v if w else vd)
            if w:
                tx, ty = pts[-1]
                cv.line(int(tx), int(ty), int(tx) - 3, int(ty) - 4, v)
                cv.line(int(tx), int(ty), int(tx) + 3, int(ty) - 4, v)
        # 枝头猫头鹰（身体/耳/翅/爪/喙；眼睛每帧画）
        ox, oy = 213, 94
        cv.circle(ox, oy, 6, v)
        poly(cv, [(ox - 5, oy - 4), (ox - 6, oy - 9), (ox - 2, oy - 6)], v)
        poly(cv, [(ox + 5, oy - 4), (ox + 6, oy - 9), (ox + 2, oy - 6)], v)
        cv.line(ox - 5, oy + 3, ox - 2, oy + 6, vd)
        cv.line(ox + 5, oy + 3, ox + 2, oy + 6, vd)
        cv.line(ox - 2, oy + 6, ox - 2, oy + 9, vd)
        cv.line(ox + 2, oy + 6, ox + 2, oy + 9, vd)
        cv.px(ox, oy + 1, self.c_amber); cv.px(ox, oy + 2, self.c_amber)

    # ---------------- 静态：墓碑 ----------------
    def _grave(self, cv, bx, by, w, h, tilt, kind):
        v = self.c_vio
        vd = self.c_vio_d
        ct = math.cos(tilt)
        st = math.sin(tilt)

        def tp(dx, dy):
            return (bx + dx * ct - dy * st, by + dx * st + dy * ct - h)

        if kind == 1:
            cv.line(int(tp(0, 0)[0]), int(tp(0, 0)[1]), int(tp(0, h)[0]), int(tp(0, h)[1]), v)
            cv.line(int(tp(-7, h * 0.66)[0]), int(tp(-7, h * 0.66)[1]),
                    int(tp(7, h * 0.66)[0]), int(tp(7, h * 0.66)[1]), v)
            cv.line(int(tp(0, h)[0]) - 1, int(tp(0, h)[1]),
                    int(tp(0, h)[0]) + 1, int(tp(0, h)[1]), v)
        else:
            hw = w / 2.0
            pts = [tp(-hw, 0), tp(-hw, -h + hw)]
            for i in range(1, 6):
                a = math.pi + i * math.pi / 6
                pts.append(tp(math.cos(a) * hw, -h + hw + math.sin(a) * hw))
            pts.append(tp(hw, 0))
            pts.append(tp(-hw, 0))
            poly(cv, pts, v)
            cv.line(int(tp(-hw + 3, 0)[0]), int(tp(-hw + 3, 0)[1]),
                    int(tp(-hw + 3, -h * 0.30)[0]), int(tp(-hw + 3, -h * 0.30)[1]), vd)
            cv.line(int(tp(hw - 3, 0)[0]), int(tp(hw - 3, 0)[1]),
                    int(tp(hw - 3, -h * 0.30)[0]), int(tp(hw - 3, -h * 0.30)[1]), vd)
            cv.line(int(tp(-hw - 4, 0)[0]), int(tp(-hw - 4, 0)[1]),
                    int(tp(-hw - 5, 0)[0]) + 2, int(tp(-hw - 5, 0)[1]) - 3, vd)
        cv.line(int(bx - w * 0.55), int(by), int(bx + w * 0.55), int(by), vd)

    # ---------------- 静态：栅栏 ----------------
    def _fence(self, cv, x0, x1):
        v = self.c_vio
        vd = self.c_vio_d
        n = 5
        step = (x1 - x0 - 4) / float(n - 1)
        tops = []
        for i in range(n):
            px = int(x0 + i * step)
            base = hyp(px) + 1
            hh = 14 + (i % 2) * 2
            lean = -1 if (i % 2) else 1
            cv.line(px, int(base), px + lean, int(base - hh), v)
            cv.line(px + 3, int(base), px + 3 + lean, int(base - hh), v)
            mxp = int(px + 1.5 + lean)
            cv.line(px + lean, int(base - hh), mxp, int(base - hh - 4), v)
            cv.line(px + 3 + lean, int(base - hh), mxp, int(base - hh - 4), v)
            tops.append((px, base, hh, lean))
        for f in (0.42, 0.78):
            prev = None
            for px, base, hh, lean in tops:
                q = (px + 1.5 + lean * f, base - hh * f)
                if prev:
                    cv.line(int(prev[0]), int(prev[1]), int(q[0]), int(q[1]), vd)
                prev = q

    # ---------------- 南瓜灯 ----------------
    def _pumpkin_body(self, cv, cx, cy, r, c):
        """南瓜壳：外轮廓 + 两瓣内棱 + 弯梗（整数模板，只做加法）"""
        tpl = self._pu[r]
        poly_off(cv, cx, cy, tpl[0], c, closed=True)
        for rib in tpl[1]:
            poly_off(cv, cx, cy, rib, c)
        poly_off(cv, cx, cy, tpl[2], c)

    def _pumpkin_face(self, cv, cx, cy, r, fc):
        """南瓜脸：三角眼×2 + 小三角鼻 + 锯齿嘴"""
        tpl = self._pu[r]
        for eye in tpl[3]:
            poly_off(cv, cx, cy, eye, fc)
        poly_off(cv, cx, cy, tpl[4], fc)
        poly_off(cv, cx, cy, tpl[5], fc)

    def _pumpkin(self, cv, cx, cy, r, ph):
        """整只动态南瓜（挂灯 / 按钮添加）：壳 + 脸，亮度随烛光呼吸"""
        b = 0.80 + 0.20 * s64(self.t * 0.21 + ph) + 0.06 * s64(self.t * 0.66 + ph * 2.0)
        if b > 1.0: b = 1.0
        if b < 0.45: b = 0.45
        self._pumpkin_body(cv, cx, cy, r, cv.tint(self.c_fire, b))
        self._pumpkin_face(cv, cx, cy, r, cv.tint(self.c_fire_hi, 0.55 + 0.45 * b))

    # ---------------- 幽灵 ----------------
    def _ghost(self, cv, x, y, ph, sc):
        c = self.c_ghost
        si = int((sc - 0.85) * 20.0 + 0.5)
        if si < 0: si = 0
        if si > 5: si = 5
        R, head, tails = self.gh_tpl[si]
        # 头（上半圆）
        poly_off(cv, x, y, head, c)
        # 右身 → 波浪下摆 → 左身（下摆摆动量化成 -1/0/+1 px）
        wi = int(s64(ph) * 1.4) + 1
        if wi < 0: wi = 0
        if wi > 2: wi = 2
        poly_off(cv, x, y, tails[wi], c)
        # 眼睛（两个小方块）+ 嘴
        ex = int(3.0 * sc)
        cv.px(x - ex - 1, y - 2, c); cv.px(x - ex, y - 2, c); cv.px(x - ex - 1, y - 1, c); cv.px(x - ex, y - 1, c)
        cv.px(x + ex - 1, y - 2, c); cv.px(x + ex, y - 2, c); cv.px(x + ex - 1, y - 1, c); cv.px(x + ex, y - 1, c)
        cv.px(x - 1, y + 2, c); cv.px(x, y + 2, c)
        # 头顶一点柔光
        cv.glow(x, y - int(R) - 1, c, self.c_ghost_glow)

    # ---------------- 蝙蝠 ----------------
    def _bat(self, cv, x, y, flap, sc, c):
        """flap ∈ [-1,1]：+1 翅膀向上抬，-1 向下压（整数模板查表）"""
        x = int(x); y = int(y)
        # 身体
        cv.line(x, y - int(2 * sc), x, y + int(2 * sc), c)
        fi = int((flap + 1.0) * 3.5)
        if fi < 0: fi = 0
        if fi > 7: fi = 7
        si = int(sc * 20.0 + 0.5) - 16
        if si < 0: si = 0
        if si > 4: si = 4
        wing = self.bat_tpl[si][fi]
        for sgn in (1, -1):
            ox, oy = wing[0]
            px_ = x + sgn * ox
            py_ = y + oy
            for i in range(1, 7):
                ox, oy = wing[i]
                nx = x + sgn * ox
                ny = y + oy
                cv.line(px_, py_, nx, ny, c)
                px_ = nx
                py_ = ny
        # 耳
        cv.px(x - int(1.4 * sc), y - int(3 * sc), c)
        cv.px(x + int(1.4 * sc), y - int(3 * sc), c)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "add":
            kind = cmd.get("kind") or "gho"
            if kind == "gho":
                if len(self.ghosts) >= 6:
                    return
                self.ghosts.append([random.uniform(24, 216), random.uniform(62, 140),
                                    random.choice((-1, 1)) * random.uniform(0.2, 0.34),
                                    random.uniform(0, 6.28), random.uniform(0.85, 1.1)])
            elif kind == "bat":
                if len(self.flock) >= 8:
                    return
                self.flock.append([random.uniform(90, 190), random.uniform(40, 80),
                                   random.uniform(40, 80), random.uniform(16, 30),
                                   random.choice((-1, 1)) * random.uniform(0.03, 0.06),
                                   random.uniform(0, 6.28), random.uniform(0.8, 1.0)])
            elif kind == "pkn":
                if len(self.pkns) >= 6:
                    return
                x = random.uniform(80, 164)
                for _try in range(12):
                    cand = random.uniform(80, 164)
                    ok = True
                    for p in self.pkns:
                        if abs(p[0] - cand) < 20:
                            ok = False
                            break
                    if ok:
                        x = cand
                        break
                self.pkns.append([x, random.uniform(0, 6.28),
                                  random.uniform(0.8, 1.05)])
        elif t == "dance":
            # 幽灵群舞：全场幽灵加速摆动 3 秒
            self.dance_t = 75.0
            if len(self.ghosts) < 3:
                for _ in range(3 - len(self.ghosts)):
                    self.ghosts.append([random.uniform(40, 200), random.uniform(64, 140),
                                        random.choice((-1, 1)) * random.uniform(0.2, 0.34),
                                        random.uniform(0, 6.28), random.uniform(0.85, 1.1)])
        elif t == "scatter":
            # 蝙蝠惊飞：所有蝙蝠加速乱飞 3 秒
            self.scatter_t = 75.0
        elif t == "reset":
            self.reset()

    def freebats(self):
        return self.flock[3:]

    def state(self):
        return {"count": len(self.ghosts) + len(self.flock[3:]) + len(self.pkns)}

    def teardown(self):
        self.ghosts = []
        self.pkns = []
        self.smoke = []
        self.bg = None
