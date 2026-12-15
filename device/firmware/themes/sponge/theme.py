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


def fill_poly(cv, pts, c, step=2, offset=0):
    """扫描线填充（派大星暗底）"""
    ys = [p[1] for p in pts]
    y0 = int(min(ys)); y1 = int(max(ys))
    n = len(pts)
    for yy in range(y0 + offset, y1 + 1, step):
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
        self.sb_x = 84.0          # 海绵宝宝在沙地上的位置（左右来回走）
        self.sb_dir = 1           # 朝向：1 朝右 / -1 朝左
        self.walk_ph = 0.0        # 走路循环相位（随实际移动距离累计）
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
        # ---- 海绵宝宝左右来回走（挥网时停下）----
        if self.swing <= 0:
            moved = self.sb_dir * 0.95 * k
            self.sb_x += moved
            self.walk_ph += abs(moved) * 0.5
            if self.sb_x < 96:
                self.sb_x = 96.0
                self.sb_dir = 1
            elif self.sb_x > 150:
                self.sb_x = 150.0
                self.sb_dir = -1
            # 水母在正前方附近 → 自动挥网（按钮也能手动挥）
            for j in self.jellies:
                if j["caught"]:
                    continue
                dx = j["x"] - self.sb_x
                if abs(dx) < 62 and 0 < dx * self.sb_dir and abs(j["y"] - 150) < 60:
                    self.sb_dir = 1 if dx > 0 else -1
                    self.swing = 0.9
                    self.caught = False
                    break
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
            if b[1] > 18 and len(bs) < 2:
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
        self._patrick(cv, 52, 186, self.t)
        self._spongebob(cv, self.sb_x, 186, self.sb_dir, self.t)

    def _net_tip(self):
        """网口位置：跟海绵宝宝站位与朝向（抓捕判定用）"""
        d = self.sb_dir
        hx = self.sb_x + d * 24
        hy = 186 - 8
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = -0.35 - s64(u * 3.14159) * 1.05
        else:
            ang = -0.35
        return (hx + math.cos(ang) * 26 * d, hy + math.sin(ang) * 26)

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

    def _spongebob(self, cv, x, y, d, t):
        """经典动作：在沙地上左右来回走，单手举网，走到水母跟前挥网
        立体感：亮黄填充 + 洞洞圆环（AI 素材风格）"""
        c, cd = self.c_yellow, self.c_yellow_d
        bob = int(abs(s64(self.walk_ph)) * 2)
        cx, cy = int(x), y + bob
        w, h = 18, 21
        body = [(cx-w+2, cy-h), (cx+w-2, cy-h), (cx+w, cy-h+2),
                (cx+w, cy+h-2), (cx+w-2, cy+h), (cx-w+2, cy+h),
                (cx-w, cy+h-2), (cx-w, cy-h+2)]
        fill_poly(cv, body, cd, 2, int(self.t) & 1)
        dpath(cv, body, c, cd, closed=True)
        # 洞洞：圆环（AI 素材里海绵的立体感主要来自这些洞）
        for (hx, hy, r) in ((cx-10,cy-11,3),(cx+7,cy-12,2),(cx-5,cy-2,2),
                            (cx+10,cy+3,3),(cx-3,cy+6,2),(cx+11,cy-4,1)):
            cv.circle(hx, hy, r, cd)
        for ex in (cx-6, cx+6):
            cv.circle(ex, cy-7, 5, self.c_cyan_d)
            cv.circle(ex, cy-7, 5, self.c_white)
            cv.circle(ex+1, cy-7, 2, self.c_blue)
            cv.px(ex+1, cy-8, self.c_coal)
        dpath(cv, [(cx-9,cy+2),(cx-4,cy+8),(cx+4,cy+8),(cx+9,cy+2)], c, cd)
        for tx in (cx-4, cx+1):
            cv.line(tx, cy+8, tx, cy+11, self.c_white)
            cv.line(tx+2, cy+8, tx+2, cy+11, self.c_white)
            cv.line(tx, cy+11, tx+2, cy+11, self.c_white)
        dpath(cv, [(cx-2,cy+11),(cx,cy+13),(cx+2,cy+11)], self.c_pink, self.c_pink_d)
        cv.line(cx-w, cy+10, cx+w, cy+10, self.c_white)
        dline(cv, cx-w, cy+13, cx+w, cy+13, self.c_orange, self.c_orange_d)
        dline(cv, cx-2, cy+11, cx+2, cy+11, self.c_red, cd)
        dline(cv, cx+2, cy+11, cx, cy+15, self.c_red, cd)
        st = s64(self.walk_ph * 2.2)
        for sgn in (-1, 1):
            kx = cx + sgn*8
            fx = kx + int(st * 6 * sgn)
            lift = int(abs(st) * 3 * sgn)
            dline(cv, kx, cy+h-3, fx, cy+h+10 - lift, c, cd)
            dline(cv, fx-3, cy+h+10 - lift, fx+3, cy+h+10 - lift, self.c_white, self.c_cyan_d)
        hx2 = cx - d*(w+9)
        hy2 = cy - 12 + int(s64(t * 1.6) * 3)
        dline(cv, cx - d*w, cy, hx2, hy2, c, cd)
        for k in (-2, 0, 2):
            cv.line(hx2 + k, hy2, hx2 + k + 1, hy2 - 3, c)
        hx = cx + d*(w+6)
        hy = cy - 9
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = -0.35 - s64(u * 3.14159) * 1.05
        else:
            ang = -0.35 + s64(t * 0.9) * 0.08
        px_, py_ = hx + d*int(math.cos(ang)*10), hy + int(math.sin(ang)*10)
        dline(cv, hx, hy, px_, py_, c, cd)
        tx = int(px_ + d*math.cos(ang)*24)
        ty = int(py_ + math.sin(ang)*24)
        dline(cv, px_, py_, tx, ty, self.c_orange, self.c_orange_d)
        pts = []
        for i in range(11):
            a = TWO_PI * i / 10
            pts.append((tx + int(math.cos(a) * 8), ty + int(math.sin(a) * 7)))
        dpath(cv, pts, self.c_white, self.c_cyan_d, closed=True)
        for gx in (-4, 0, 4):
            cv.line(tx+gx, ty-4, tx+gx, ty+4, self.c_cyan)
        if self.swing > 0.3:
            gx = px_ + d*int(math.cos(ang + 0.9)*24)
            gy = py_ + int(math.sin(ang + 0.9)*24)
            cv.line(tx, ty, gx, gy, self.c_cyan)

    def _patrick(self, cv, x, y, t):
        """按真实帧+AI素材B：圆润五角海星、绿花短裤、大笑，站在左侧"""
        c, cd = self.c_pink, self.c_pink_d
        bob = int(abs(s64(t * 1.3)) * 3)
        cx, cy = x, y + bob
        # 圆润五角：头顶一叶、左右斜上两叶(手臂)、左右下两叶(脚)，用平滑半径
        pts = []
        for i in range(20):
            a = -1.5708 + TWO_PI * i / 20
            rr = 22.0 * (0.70 + 0.30 * math.cos(5 * (a + 1.5708)))
            pts.append((int(cx + math.cos(a) * rr * 0.88), int(cy + math.sin(a) * rr * 1.22)))
        fill_poly(cv, pts, cd, 2, int(self.t) & 1)
        dpath(cv, pts, c, cd, closed=True)
        # 脸（真实帧里两眼一高一低、大张笑）
        blink = s64(t * 0.4 + 2.0) > 0.75
        for ex, ey in ((cx-5, cy-9), (cx+5, cy-5)):
            if blink:
                dpath(cv, [(ex-3, ey), (ex, ey+2), (ex+3, ey)], c, cd)
            else:
                cv.circle(ex, ey, 3, self.c_cyan_d)
                cv.circle(ex, ey, 3, self.c_white)
                cv.px(ex+1, ey, self.c_coal)
        dpath(cv, [(cx-9, cy+1), (cx-4, cy+7), (cx+4, cy+7), (cx+9, cy+1)], c, cd)
        # 绿花短裤（真实帧：紫花）
        dline(cv, cx-13, cy+8, cx+13, cy+8, self.c_green, self.c_green_d)
        dline(cv, cx-12, cy+16, cx+12, cy+16, self.c_green, self.c_green_d)
        dline(cv, cx-13, cy+8, cx-12, cy+16, self.c_green, self.c_green_d)
        dline(cv, cx+13, cy+8, cx+12, cy+16, self.c_green, self.c_green_d)
        for fx in (cx-8, cx, cx+8):
            cv.px(fx, cy+12, self.c_orange)
            cv.px(fx+1, cy+11, self.c_orange)
            cv.px(fx-1, cy+13, self.c_orange)
        # 双脚轻晃（原地蹦）
        lift = int(abs(s64(t * 1.3)) * 4)
        dline(cv, cx-5, cy+16, cx-9, cy+23 - lift, c, cd)
        dline(cv, cx+5, cy+16, cx+9, cy+23, c, cd)

