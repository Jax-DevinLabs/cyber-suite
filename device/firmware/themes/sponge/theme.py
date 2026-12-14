# -*- coding: utf-8 -*-
# themes/sponge/theme.py —— 海绵宝宝抓水母（比奇堡海底 240x240）
#
# 结构与 fireworks 同一套管线：
#   setup 预渲染静态景（渐变海水/花云/珊瑚/沙地）→ 每帧 memcpy 还原
#   动态层：海绵宝宝（举网兜）+ 派大星 + 小水母群 + 气泡，全部整数/查表画
#   交互：挥网 → 网范围内的水母被捞走，游进左上角水母罐（计数展示）

import math
import random

TWO_PI = 6.28318
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]


def s64(a):
    """查表正弦（-1~1），省掉每帧浮点 sin"""
    i = int(a * 10.15625) & 63
    if i < 0:
        i += 64
    return SIN64[i]


def sand_y(x):
    return int(214.0 + 3.5 * math.sin(x * 0.045) + 2.0 * math.sin(x * 0.09 + 1.3))


class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0

    # ---------------- 初始化 ----------------
    def setup(self, cfg):
        cv = self.cv
        self.njelly = int(cfg.get("jelly", 4) or 4)
        # ---- 配色 ----
        self.c_sky_hi = cv.rgb(8, 38, 68)
        self.c_sky_lo = cv.rgb(14, 78, 104)
        self.c_sand = cv.rgb(216, 186, 118)
        self.c_sand_d = cv.rgb(178, 140, 82)
        self.c_flower = cv.rgb(108, 190, 160)
        self.c_flower2 = cv.rgb(146, 214, 186)
        self.c_coral = cv.rgb(216, 116, 88)
        self.c_sponge = cv.rgb(246, 208, 58)
        self.c_sponge_d = cv.rgb(206, 160, 34)
        self.c_hole = cv.rgb(220, 172, 40)
        self.c_brown = cv.rgb(146, 100, 58)
        self.c_white = cv.rgb(240, 246, 255)
        self.c_coal = cv.rgb(30, 28, 34)
        self.c_eye = cv.rgb(84, 164, 224)
        self.c_red = cv.rgb(214, 56, 52)
        self.c_pink = cv.rgb(240, 148, 188)
        self.c_pink_d = cv.rgb(204, 106, 156)
        self.c_green = cv.rgb(104, 196, 116)
        self.c_net = cv.rgb(238, 224, 188)
        self.c_bubble = cv.rgb(164, 214, 236)
        self.c_jelly = cv.rgb(240, 150, 190)
        self.c_jelly_d = cv.rgb(200, 106, 156)

        # ---- 星（当"闪鳞"用）----
        random.seed(5)
        self.sparks = []
        for i in range(10):
            x = random.uniform(6, 234)
            y = random.uniform(8, 120)
            if 30 < x < 200 and 30 < y < 130:
                y = random.uniform(8, 28)
            self.sparks.append([int(x), int(y), random.uniform(0, 6.28)])

        # ---- 气泡 ----
        self.bubbles = []

        # ---- 水母群 [x, y, r, 相位, 漂速, 是否被抓住] ----
        self.jellies = []
        for i in range(self.njelly):
            self.jellies.append({
                "x": random.uniform(40, 200),
                "y": random.uniform(40, 130),
                "r": 5 + (i % 3),
                "ph": random.uniform(0, 6.28),
                "vx": random.choice([-0.35, 0.35]),
                "caught": False,
            })
        # 抓到罐子里的水母（罐内位置固定）
        self.jar = []
        # 挥网状态：0 = 收网待机；>0 = 挥网剩余帧时间（秒）
        self.swing = 0.0
        self.caught = False        # 本次挥网是否已捞到
        self.respawn = []          # 抓走后延时补一只
        self.t = 0.0

        self._build_bg()

    # ---------------- 静态景 ----------------
    def _build_bg(self):
        from core.canvas import Canvas
        cv = Canvas(self.cv.w, self.cv.h)
        w = self.cv.w
        # 海水渐变（逐行，避免色带）
        for yy in range(0, 210):
            f = min(1.0, yy / 200.0)
            c = cv.rgb(int(10 + 8 * f), int(44 + 40 * f), int(74 + 36 * f))
            cv.hline(0, yy, w, c)
        # 花云（比奇堡标志：7 瓣小花）
        random.seed(9)
        for (fx, fy, fs) in ((48, 36, 1.0), (148, 26, 0.8), (208, 58, 0.9), (100, 62, 0.7), (18, 88, 0.7)):
            for a in range(7):
                ang = TWO_PI * a / 7
                cx = fx + math.cos(ang) * 7 * fs
                cy = fy + math.sin(ang) * 7 * fs
                fdisc_c(cv, int(cx), int(cy), max(2, int(4 * fs)),
                        self.c_flower if a % 2 else self.c_flower2)
            fdisc_c(cv, fx, fy, max(2, int(3 * fs)), self.c_sand_d)
        # 珊瑚（三丛）
        for (bx, bh) in ((22, 14), (228, 18), (120, 10)):
            cv.line(bx, 226, bx, 226 - bh, self.c_coral)
            cv.line(bx, 226 - bh // 2, bx - 5, 226 - bh, self.c_coral)
            cv.line(bx, 226 - bh // 2, bx + 5, 226 - bh + 2, self.c_coral)
        # 沙地（横行填充，缓弯）
        for yy in range(210, self.cv.h):
            cv.hline(0, yy, w, self.c_sand)
        prev = None
        for xx in range(0, w, 2):
            sy = sand_y(xx)
            if prev is not None:
                cv.line(prev[0], prev[1], xx, sy, self.c_sand_d)
            prev = (xx, sy)
            if (xx // 2) % 7 == 0:
                cv.px(xx + 1, sy + 3, self.c_sand_d)
        self.bg = cv.buf

    # ---------------- 更新 ----------------
    def update(self, dt):
        k = dt / 40.0
        ds = dt / 1000.0          # 真实秒（挥网/补生成计时用）
        self.t += k
        w = self.cv.w
        if self.swing > 0:
            self.swing -= ds
        rs = []
        for cd in self.respawn:
            cd -= ds
            if cd <= 0:
                self.jellies.append({"x": random.uniform(40, 200), "y": random.uniform(40, 150),
                                     "r": 5 + random.randint(0, 2), "ph": random.uniform(0, 6.28),
                                     "vx": random.choice([-0.35, 0.35]), "caught": False})
            else:
                rs.append(cd)
        self.respawn = rs
        for j in self.jellies:
            if j["caught"]:
                continue
            j["x"] += j["vx"] * k
            j["y"] += s64(self.t * 0.5 + j["ph"]) * 0.16 * k
            if j["x"] < 16:
                j["x"] = 16.0
                j["vx"] = abs(j["vx"])
            elif j["x"] > w - 16:
                j["x"] = w - 16.0
                j["vx"] = -abs(j["vx"])
            if j["y"] < 30:
                j["y"] = 30.0
            elif j["y"] > 168:
                j["y"] = 168.0
        # 气泡
        if random.random() < 0.04:
            self.bubbles.append([random.uniform(20, 220), 200.0, random.randint(1, 2)])
        bs = []
        for b in self.bubbles:
            b[1] -= 0.5 * k
            if b[1] > 16:
                bs.append(b)
        if len(bs) > 5:
            bs = bs[-5:]
        self.bubbles = bs

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t in ("swing", "net"):
            if self.swing <= 0:
                self.swing = 0.9
                self.caught = False
        elif t == "reset":
            self.setup({"jelly": self.njelly})

    def actions(self):
        return [
            {"k": "swing", "label": "挥网抓水母", "icon": "net"},
            {"k": "reset", "label": "重置", "style": "danger"},
        ]

    def state(self):
        return {"count": len(self.jar), "free": sum(1 for j in self.jellies if not j["caught"])}

    def teardown(self):
        self.jellies = []
        self.jar = []
        self.bubbles = []
        self.bg = None

    # ---------------- 每帧绘制 ----------------
    def draw(self, cv):
        cv.buf[:] = self.bg
        t = self.t
        # 闪鳞
        for sp in self.sparks:
            b = s64(t * 0.09 + sp[2])
            if b > 0.55:
                cv.px(sp[0], sp[1], self.c_white)
            elif b > -0.2:
                cv.px(sp[0], sp[1], self.c_bubble)
        # 气泡
        for b in self.bubbles:
            cv.circle(int(b[0]), int(b[1]), int(b[2]), self.c_bubble)
        # 水母
        tip = self._net_tip()
        net_tip = (tip[0], tip[1])
        # 挥网中段：锁定网口最近的一只水母捞走（保证每次挥网有收获）
        if 0.15 < self.swing < 0.45 and not self.caught:
            best = None
            bd = 19600.0
            for j in self.jellies:
                if j["caught"]:
                    continue
                dx = j["x"] - net_tip[0]
                dy = j["y"] - net_tip[1]
                d2 = dx * dx + dy * dy
                if d2 < bd:
                    bd = d2
                    best = j
            if best is None:
                for j in self.jellies:
                    if not j["caught"]:
                        best = j
                        break
            if best is not None:
                best["caught"] = True
                self.caught = True
                self.jar.append(True)
                self.respawn.append(4.0)
        for j in self.jellies:
            if j["caught"]:
                continue
            self._jelly(cv, int(j["x"]), int(j["y"]), j["r"], t * 0.5 + j["ph"])
        # 角色（海绵宝宝在左，派大星在右）
        self._patrick(cv, 196, 232, t)
        self._spongebob(cv, 78, 234, t)
        # 水母罐（左上角）
        self._jar(cv, 12, 14)

    # ---------------- 元素 ----------------
    def _jelly(self, cv, x, y, r, ph):
        c = self.c_jelly
        cd = self.c_jelly_d
        # 伞盖（半圆，随相位微缩涨）
        sq = 1.0 + s64(ph) * 0.08
        rx = int(r * sq)
        for dy in range(-r, 1):
            hw = int(rx * math.sqrt(max(0, r * r - dy * dy)) / r)
            cv.line(x - hw, y + dy, x + hw, y + dy, c)
        cv.line(x - rx, y, x + rx, y, cd)
        # 斑点
        for i in (1, 2):
            sx = x - rx + i * (2 * rx) // 3
            cv.px(sx, y - r // 2, cd)
        # 触须（3 条短波浪，每条 2 段）
        for k in (-1, 0, 1):
            tx = x + k * (rx // 2)
            for s in range(2):
                xx = tx + int(s64(ph + s * 0.8 + k) * 2)
                cv.line(xx, y + 1 + s * 2, xx, y + 3 + s * 2, cd)
        # 微光
        cv.px(x - rx // 2, y - r, self.c_white)

    def _jar(self, cv, x, y):
        # 玻璃罐 + 盖子 + 罐里的水母（每个 3px 小点）
        cv.rect(x, y + 4, 26, 22, self.c_bubble)
        cv.line(x, y + 4, x + 26, y + 4, self.c_white)
        cv.hline(x - 1, y + 3, 28, self.c_sand_d)
        cv.hline(x - 1, y + 2, 28, self.c_sand)
        for i in range(len(self.jar)):
            jx = x + 5 + (i % 4) * 5
            jy = y + 10 + (i // 4) * 5
            cv.line(jx - 1, jy, jx + 1, jy, self.c_jelly)
            cv.line(jx, jy + 1, jx, jy + 2, self.c_jelly_d)
        # 罐口高光
        cv.line(x + 2, y + 7, x + 2, y + 22, self.c_white)

    def _net_tip(self):
        """网口当前位置（挥网动画用）"""
        rest = -0.55
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = rest - s64(u * 3.14159) * 0.9
        else:
            ang = rest + s64(self.t * 0.9) * 0.06
        px_, py_ = 92, 200
        return (px_ + math.cos(ang) * 34, py_ + math.sin(ang) * 34, ang, px_, py_)

    def _spongebob(self, cv, x, y, t):
        # y = 脚底；身体随步伐轻微起伏
        bob = int(s64(t * 1.1) * 1.0)
        body_w, body_h = 34, 40
        bx0 = x - body_w // 2
        by0 = y - body_h + bob
        step = s64(t * 2.2)
        # 腿（黑线 + 鞋）
        for sgn in (-1, 1):
            kx = x + sgn * 8
            fx = kx + sgn * (2 + int(step * 2 * sgn))
            cv.line(kx, by0 + body_h - 8, fx - sgn, y - 2 + bob, self.c_coal)
            cv.line(fx - sgn - 2, y - 2 + bob, fx + sgn + 1, y - 2 + bob, self.c_coal)
        # 身体（海绵方块 + 圆角）
        for dy in range(0, body_h - 8):
            hw = body_w // 2 - (1 if dy < 2 or dy > body_h - 11 else 0)
            cv.line(bx0 + (body_w // 2 - hw), by0 + dy, bx0 + (body_w // 2 + hw), by0 + dy, self.c_sponge)
        cv.line(bx0 + 1, by0, bx0 + body_w - 1, by0, self.c_sponge_d)
        cv.line(bx0 + 1, by0 + body_h - 9, bx0 + body_w - 1, by0 + body_h - 9, self.c_sponge_d)
        # 海绵孔
        for (hx, hy, hr) in ((bx0 + 7, by0 + 8, 2), (bx0 + 24, by0 + 6, 1), (bx0 + 12, by0 + 22, 2),
                             (bx0 + 27, by0 + 19, 1), (bx0 + 5, by0 + 28, 1)):
            fdisc_c(cv, hx, hy, hr, self.c_hole)
        # 裤子 + 衬衫
        cv.rect(bx0, by0 + body_h - 14, body_w, 6, self.c_brown)
        cv.line(bx0, by0 + body_h - 15, bx0 + body_w, by0 + body_h - 15, self.c_white)
        cv.line(bx0, by0 + body_h - 14, bx0 + body_w, by0 + body_h - 14, self.c_brown)
        # 领带
        cv.line(x, by0 + body_h - 18, x + 2, by0 + body_h - 18, self.c_red)
        cv.line(x + 2, by0 + body_h - 18, x + 1, by0 + body_h - 13, self.c_red)
        cv.px(x, by0 + body_h - 17, self.c_red)
        # 眼睛
        for ex in (x - 6, x + 6):
            fdisc_c(cv, ex, by0 + 11, 4, self.c_white)
            fdisc_c(cv, ex + 1, by0 + 11, 2, self.c_eye)
            fdisc_c(cv, ex + 1, by0 + 11, 1, self.c_coal)
        # 嘴 + 龅牙
        cv.line(x - 6, by0 + 18, x - 3, by0 + 20, self.c_coal)
        cv.line(x + 3, by0 + 20, x + 6, by0 + 18, self.c_coal)
        cv.line(x - 3, by0 + 20, x + 3, by0 + 20, self.c_coal)
        cv.line(x - 2, by0 + 21, x - 2, by0 + 23, self.c_white)
        cv.line(x + 1, by0 + 21, x + 1, by0 + 23, self.c_white)
        # 左手臂（垂下）
        cv.line(x - 12, by0 + 18, x - 17, by0 + 26, self.c_coal)
        # 右手臂 + 网兜（挥网动画）
        rest = -0.55
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = rest - s64(u * 3.14159) * 0.9
        else:
            ang = rest + s64(t * 0.9) * 0.06
        px_, py_ = x + 12, by0 + 16
        tipx = px_ + math.cos(ang) * 30
        tipy = py_ + math.sin(ang) * 30
        cv.line(px_, py_, int(tipx), int(tipy), self.c_brown)
        cv.line(px_ + 1, py_, int(tipx), int(tipy), self.c_sponge_d)
        tx, ty = int(tipx), int(tipy)
        # 网口（椭圆框 + 十字网线）
        cv.line(tx - 6, ty - 3, tx + 6, ty - 3, self.c_net)
        cv.line(tx - 6, ty + 2, tx + 6, ty + 2, self.c_net)
        cv.line(tx - 7, ty - 1, tx + 7, ty - 1, self.c_net)
        cv.line(tx - 6, ty - 3, tx - 7, ty + 2, self.c_net)
        cv.line(tx + 6, ty - 3, tx + 7, ty + 2, self.c_net)
        cv.line(tx, ty - 3, tx, ty + 2, self.c_net)
        cv.line(tx - 6, ty - 1, tx + 6, ty - 1, self.c_net)
        # 挥网轨迹残影
        if self.swing > 0.3:
            for f in (0.3, 0.5):
                gx = px_ + math.cos(rest - f) * 30
                gy = py_ + math.sin(rest - f) * 30
                cv.line(int(tipx), int(tipy), int(gx), int(gy), self.c_bubble)

    def _patrick(self, cv, x, y, t):
        # 粉色海星，随节奏左右轻摆
        sway = int(s64(t * 0.8) * 2.0)
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 22 if i % 2 == 0 else 10
            pts.append((int(x + sway + math.cos(a) * r), int(y - 24 + math.sin(a) * r)))
        fill_poly(cv, pts, self.c_pink)
        for i in range(10):
            p0 = pts[i]
            p1 = pts[(i + 1) % 10]
            cv.line(p0[0], p0[1], p1[0], p1[1], self.c_pink_d)
        # 眼 + 笑
        for ex in (x + sway - 4, x + sway + 4):
            fdisc_c(cv, ex, y - 26, 2, self.c_white)
            cv.px(ex + 1, y - 26, self.c_coal)
        cv.line(x + sway - 5, y - 21, x + sway + 5, y - 19, self.c_coal)
        # 绿花短裤
        cv.rect(x + sway - 10, y - 12, 20, 8, self.c_green)
        for (fx, fy) in ((x + sway - 6, y - 9), (x + sway + 2, y - 7), (x + sway + 7, y - 10)):
            cv.px(fx, fy, self.c_flower2)


def fill_poly(cv, pts, c):
    """扫描线填充凸/简单多边形（派大星/装饰用，顶点少，每帧开销可控）"""
    ys = [p[1] for p in pts]
    y0 = int(min(ys)); y1 = int(max(ys))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            if a[1] == b[1]:
                continue
            if (yy >= min(a[1], b[1])) and (yy < max(a[1], b[1])):
                xs.append(a[0] + (b[0] - a[0]) * (yy - a[1]) // (b[1] - a[1]))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            cv.line(int(xs[i]), yy, int(xs[i + 1]), yy, c)


# ---------------- 局部填充工具（ setup/动态共用） ----------------
_SPANS = []
for _r in range(0, 9):
    _rows = []
    for _dy in range(-_r, _r + 1):
        _q = _r * _r - _dy * _dy
        _dx = 0 if _q <= 0 else int(_q ** 0.5)
        _rows.append((_dy, _dx))
    _SPANS.append(tuple(_rows))


def fdisc_c(cv, cx, cy, r, c):
    rows = _SPANS[r]
    for i in range(len(rows)):
        rw = rows[i]
        cv.line(cx - rw[1], cy + rw[0], cx + rw[1], cy + rw[0], c)
