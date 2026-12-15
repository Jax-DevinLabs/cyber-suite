# -*- coding: utf-8 -*-
# themes/sponge/theme.py —— 霓虹线条版「海绵宝宝抓水母」
#
# 参考经典抓水母画面：黄色方海绵举网兜、粉色五角海星派大星、小水母群、
# 五瓣花云/海草/沙丘/气泡。线条一律"暗辉光 + 亮芯"两遍画（霓虹风格）。
# 静态景 setup 预烘焙；每帧只画动态角色/水母/气泡。

import math
import random

TWO_PI = 6.28318
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]


def s64(a):
    i = int(a * 10.15625) & 63
    if i < 0:
        i += 64
    return SIN64[i]


def dline(cv, x0, y0, x1, y1, c, halo):
    """暗芯 + 亮线（霓虹线条）"""
    cv.line(x0, y0, x1, y1, halo)
    cv.line(x0, y0, x1, y1, c)


def dpath(cv, pts, c, halo, closed=False):
    n = len(pts)
    for i in range(n - 1):
        dline(cv, pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], c, halo)
    if closed and n > 1:
        dline(cv, pts[n-1][0], pts[n-1][1], pts[0][0], pts[0][1], c, halo)


def fill_poly(cv, pts, c):
    """扫描线填充（派大星暗底）"""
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
            if yy >= min(a[1], b[1]) and yy < max(a[1], b[1]):
                xs.append(a[0] + (b[0] - a[0]) * (yy - a[1]) // (b[1] - a[1]))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            cv.line(int(xs[i]), yy, int(xs[i + 1]), yy, c)


def sand_y(x):
    return int(216 + 3 * math.sin(x * 0.05) + 2 * math.sin(x * 0.11 + 1.0))


class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0

    def setup(self, cfg):
        cv = self.cv
        self.njelly = int(cfg.get("jelly", 3) or 3)
        # 霓虹配色（亮芯 / 暗辉光）
        self.c_yellow = cv.rgb(252, 214, 62)
        self.c_yellow_d = cv.rgb(84, 62, 16)
        self.c_pink = cv.rgb(248, 142, 190)
        self.c_pink_d = cv.rgb(94, 42, 66)
        self.c_cyan = cv.rgb(116, 222, 246)
        self.c_cyan_d = cv.rgb(30, 84, 102)
        self.c_green = cv.rgb(108, 216, 138)
        self.c_green_d = cv.rgb(30, 84, 48)
        self.c_orange = cv.rgb(255, 172, 72)
        self.c_orange_d = cv.rgb(86, 52, 18)
        self.c_white = cv.rgb(232, 246, 255)
        self.c_blue = cv.rgb(94, 166, 236)
        self.c_red = cv.rgb(240, 92, 92)
        self.c_coal = cv.rgb(24, 22, 30)

        self.jellies = []
        for i in range(self.njelly):
            self.jellies.append({"x": random.uniform(36, 204),
                                 "y": random.uniform(38, 126),
                                 "r": 4 + (i % 3),
                                 "ph": random.uniform(0, 6.28),
                                 "vx": random.choice([-0.3, 0.3]),
                                 "caught": False})
        self.jar = []
        self.bubbles = []
        self.swing = 0.0
        self.caught = False
        self.respawn = []
        self.t = 0.0
        self._build_bg()

    def _build_bg(self):
        """纯黑底 + 静态花云/海草/沙丘（霓虹线条一次烘焙）"""
        from core.canvas import Canvas
        bg = Canvas(self.cv.w, self.cv.h)
        bg.clear(0)
        yc, yd = self.c_cyan, self.c_cyan_d
        gc, gd = self.c_green, self.c_green_d
        oc, od = self.c_orange, self.c_orange_d
        # 五瓣花云（参考画面里的花形云）
        for (cx, cy, sc) in ((48, 38, 1.0), (160, 28, 0.9), (208, 64, 1.0), (106, 66, 0.75)):
            for k in range(5):
                a = TWO_PI * k / 5 - 1.5708
                px = int(cx + math.cos(a) * 6 * sc)
                py = int(cy + math.sin(a) * 6 * sc)
                r = max(2, int(5 * sc))
                bg.circle(px, py, r, yd)
                bg.circle(px, py, r, yc)
            bg.circle(cx, cy, max(1, int(2 * sc)), yc)
        # 海草（三丛，静态波浪）
        for bx in (18, 226, 132):
            pts = []
            for s in range(22):
                pts.append((int(bx + math.sin(s * 0.24 + bx) * 4), 214 - s))
            dpath(bg, pts, gc, gd)
        # 沙丘（双线）
        for dy in (0, 3):
            prev = None
            for xx in range(0, 240, 3):
                q = (xx, sand_y(xx) + dy)
                if prev:
                    dline(bg, prev[0], prev[1], q[0], q[1], oc if dy == 0 else od, od)
                prev = q
        self.bg = bg.buf

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        ds = dt / 1000.0
        self.t += k
        if self.swing > 0:
            self.swing -= ds
        rs = []
        for cd in self.respawn:
            cd -= ds
            if cd <= 0:
                self.jellies.append({"x": random.uniform(36, 204), "y": random.uniform(38, 126),
                                     "r": 4 + random.randint(0, 2), "ph": random.uniform(0, 6.28),
                                     "vx": random.choice([-0.3, 0.3]), "caught": False})
            else:
                rs.append(cd)
        self.respawn = rs
        for j in self.jellies:
            if j["caught"]:
                continue
            j["x"] += j["vx"] * k
            j["y"] += s64(self.t * 0.5 + j["ph"]) * 0.14 * k
            if j["x"] < 24:
                j["x"] = 24.0
                j["vx"] = abs(j["vx"])
            elif j["x"] > 216:
                j["x"] = 216.0
                j["vx"] = -abs(j["vx"])
            if j["y"] < 28:
                j["y"] = 28.0
            elif j["y"] > 158:
                j["y"] = 158.0
        if random.random() < 0.035:
            self.bubbles.append([random.uniform(20, 220), 206.0, random.randint(1, 2)])
        bs = []
        for b in self.bubbles:
            b[1] -= 0.45 * k
            if b[1] > 18 and len(bs) < 5:
                bs.append(b)
        self.bubbles = bs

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

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        cv.buf[:] = self.bg
        for b in self.bubbles:
            cv.circle(int(b[0]), int(b[1]), int(b[2]), self.c_cyan)
        # 挥网中段抓最近一只水母
        tip = self._net_tip()
        if 0.15 < self.swing < 0.45 and not self.caught:
            best = None
            bd = 22500.0
            for j in self.jellies:
                if j["caught"]:
                    continue
                dx = j["x"] - tip[0]
                dy = j["y"] - tip[1]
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
            if not j["caught"]:
                self._jelly(cv, int(j["x"]), int(j["y"]), j["r"], self.t * 0.5 + j["ph"])
        self._patrick(cv, 192, 210, self.t)
        self._spongebob(cv, 82, 154, self.t)
        self._jar(cv, 10, 12)

    def _net_tip(self):
        rest = -0.55
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = rest - s64(u * 3.14159) * 0.9
        else:
            ang = rest + s64(self.t * 0.9) * 0.06
        return (94 + math.cos(ang) * 38, 174 + math.sin(ang) * 38)

    def _jelly(self, cv, x, y, r, ph):
        cd, c = self.c_pink_d, self.c_pink
        pts = []
        for i in range(9):
            a = math.pi + math.pi * i / 8
            pts.append((int(x + math.cos(a) * r), int(y + math.sin(a) * r * 0.85)))
        dpath(cv, pts, c, cd)
        dline(cv, x - r, y, x + r, y, c, cd)
        for k in (-1, 0, 1):
            tx = x + k * r // 2
            wv = int(s64(ph + k) * 2)
            cv.line(tx, y + 1, tx + wv, y + 5, c)
            cv.line(tx + wv, y + 5, tx - wv, y + 9, cd)
        cv.px(x - r // 2, y - r // 2, self.c_white)

    def _jar(self, cv, x, y):
        c, cd = self.c_cyan, self.c_cyan_d
        for yy in (y+4, y+24):
            dline(cv, x, yy, x+24, yy, c, cd)
        for xx in (x, x+24):
            dline(cv, xx, y+4, xx, y+24, c, cd)
        dline(cv, x-1, y+3, x+25, y+3, self.c_orange, self.c_orange_d)
        for i in range(len(self.jar)):
            jx = x + 4 + (i % 4) * 5
            jy = y + 10 + (i // 4) * 5
            cv.line(jx - 1, jy, jx + 1, jy, self.c_pink)
            cv.line(jx, jy + 1, jx, jy + 2, self.c_pink)

    def _spongebob(self, cv, x, y, t):
        c, cd = self.c_yellow, self.c_yellow_d
        w, h = 21, 23
        top = []
        for i in range(9):
            top.append((x - w + i * 2 * w // 8, y - h + (1 if i & 1 else 0)))
        dpath(cv, top, c, cd)
        dline(cv, x+w, y-h+2, x+w, y+h-2, c, cd)
        dline(cv, x+w, y+h, x-w, y+h, c, cd)
        dline(cv, x-w, y+h-2, x-w, y-h+2, c, cd)
        # 海绵孔
        for (hx, hy, r) in ((x-12,y-12,2),(x+10,y-13,2),(x-7,y+1,2),(x+12,y+5,1)):
            cv.circle(hx, hy, r, cd)
        # 眼睛（蓝瞳 + 黑点）
        for ex in (x-7, x+7):
            cv.circle(ex, y-7, 6, self.c_cyan_d)
            cv.circle(ex, y-7, 6, self.c_white)
            cv.circle(ex+1, y-7, 3, self.c_blue)
            cv.px(ex+1, y-8, self.c_coal)
        # 鼻 + 嘴 + 龅牙
        dline(cv, x+1, y-2, x+4, y+1, c, cd)
        dpath(cv, [(x-7,y+4),(x-2,y+7),(x+4,y+7),(x+8,y+4)], c, cd)
        for tx in (x-3, x+1):
            cv.line(tx, y+7, tx, y+10, self.c_white)
            cv.line(tx+2, y+7, tx+2, y+10, self.c_white)
            cv.line(tx, y+10, tx+2, y+10, self.c_white)
        # 衬衫 / 领带 / 短裤
        dline(cv, x-w, y+10, x+w, y+10, self.c_white, self.c_cyan_d)
        dline(cv, x-w, y+13, x+w, y+13, self.c_orange, self.c_orange_d)
        dline(cv, x-1, y+11, x+2, y+11, self.c_red, cd)
        dline(cv, x+2, y+11, x, y+15, self.c_red, cd)
        # 手臂 + 腿鞋
        dline(cv, x-w, y, x-w-8, y+5, c, cd)
        dline(cv, x-w-8, y+5, x-w-12, y+1, c, cd)
        dline(cv, x+w, y+2, x+w+7, y+7, c, cd)
        for lx in (x-8, x+8):
            dline(cv, lx, y+h-2, lx, y+h+10, c, cd)
            dline(cv, lx-3, y+h+10, lx+3, y+h+10, self.c_white, self.c_cyan_d)
        # 网兜
        rest = -0.55
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = rest - s64(u * 3.14159) * 0.9
        else:
            ang = rest + s64(t * 0.9) * 0.06
        hx0, hy0 = x+w+7, y+8
        tx = int(hx0 + math.cos(ang) * 38)
        ty = int(hy0 + math.sin(ang) * 38)
        dline(cv, hx0, hy0, tx, ty, self.c_orange, self.c_orange_d)
        for rr in (8, 6):
            pts = []
            for i in range(11):
                a = TWO_PI * i / 10
                pts.append((tx + int(math.cos(a) * rr), ty + int(math.sin(a) * (rr - 1))))
            dpath(cv, pts, self.c_white, self.c_cyan_d)
        for gx in (-5, -2, 1, 4):
            cv.line(tx+gx, ty-4, tx+gx, ty+4, self.c_cyan)

    def _patrick(self, cv, x, y, t):
        c, cd = self.c_pink, self.c_pink_d
        sway = int(s64(t * 0.8) * 2)
        pts = []
        for i in range(10):
            a = -1.5708 + i * math.pi / 5
            r = 25 if i % 2 == 0 else 14
            pts.append((int(x + sway + math.cos(a) * r), int(y + math.sin(a) * r)))
        fill_poly(cv, pts, cd)
        dpath(cv, pts, c, cd, closed=True)
        # 两只靠近的眼睛 + 大笑（参考画面里派大星眼睛很近）
        for ex in (x + sway - 5, x + sway + 5):
            cv.circle(ex, y - 8, 4, self.c_cyan_d)
            cv.circle(ex, y - 8, 4, self.c_white)
            cv.px(ex + 1, y - 8, self.c_coal)
        dpath(cv, [(x+sway-10, y+1), (x+sway-4, y+7), (x+sway+4, y+7), (x+sway+10, y+1)], c, cd)
        # 绿短裤 + 花
        dline(cv, x+sway-13, y+11, x+sway+13, y+11, self.c_green, self.c_green_d)
        dline(cv, x+sway-12, y+19, x+sway+12, y+19, self.c_green, self.c_green_d)
        dline(cv, x+sway-13, y+11, x+sway-12, y+19, self.c_green, self.c_green_d)
        dline(cv, x+sway+13, y+11, x+sway+12, y+19, self.c_green, self.c_green_d)
        for fx in (x+sway-6, x+sway+5):
            cv.px(fx, y+14, self.c_orange)
            cv.px(fx+1, y+13, self.c_orange)
            cv.px(fx-1, y+15, self.c_orange)
