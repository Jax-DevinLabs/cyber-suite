# -*- coding: utf-8 -*-
# themes/sponge/theme.py —— 霓虹线条版「海绵宝宝抓水母」
#
# v2.4.0 挥网改空中挥动（老板反馈：不要把网铺到地上，能挥动就行）：
#   美工重出 sb_down 帧（挥网中、网在头顶前上方空中），尺寸按 sizes.json 读；
# v2.4.1 评审 r6 校准：新网帧基准朝左（网兜画在左上）→ 朝右走用 _l 镜像、
#   朝左走用基准帧（走路帧 sb_a/sb_b 仍沿用 v2.2.1 约定，勿混同）；
#   网口按素材 rim 中心实测：蓄力 (sb_x-d*4,157)、出击 (sb_x+d*9,159)、
#   站姿 (sb_x,162)；抓捕判定 _catch_pass 用 _net_tip 自动跟着上移；
#   自动触发 y 判定以网口为基准 abs(j.y-159)<110（保证触发的挥网必在
#   抓捕半径内，不空挥）；挥网时长 0.9s→0.8s 更利落。
#
# v2.3.0：比奇堡新背景（菠萝屋+花云+珊瑚海葵）+ 派大星迈步巡逻
# （x∈[18,66] 来回走动，迈步两帧交替，朝右走用 _m 镜像）；
# 迈步贴片缺失自动回退呼吸两帧固定站位，不让主题崩。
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


NET_SWING_T = 0.8        # 挥网总时长 s（v2.4.0：0.9→0.8，挥动更利落）
NET_TIP_Y = 214 - 55     # 出击段网口空中高度 y=159（v2.4.1：按新 sb_down 素材
                         # 网兜 rim 中心实测校准，评审 r6）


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
        self.pt_x = 42.0          # 派大星巡逻位置（v2.3.0：18~66 来回）
        self.pt_dir = -1          # 派大星朝向：素材腿相位朝左，初始朝左
        self.pt_walk_ph = 0.0     # 派大星迈步相位
        self.t = 0.0
        self._build_bg()
        # v2.2.0：加载背景位图 + 角色贴片（RGB565，纯黑底=键色透明）
        # 任一文件缺失 → 全部回退 v2.1.0 纯位图直显，不让主题崩
        self.scene = None
        self.spr = {}
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _f = open(_d + "/scene.bin", "rb")
            self.scene = bytearray(self.cv.w * self.cv.h * 2)
            _f.readinto(self.scene)
            _f.close()
            import json
            _sz = json.load(open(_d + "/sizes.json"))
            _need = ("sb_a", "sb_a_l", "sb_b", "sb_b_l",
                     "sb_up", "sb_up_l", "sb_down", "sb_down_l",
                     "pt_a", "pt_b")
            for _k in _need:
                _w, _h = _sz[_k]
                _b = bytearray(_w * _h * 2)
                _f = open(_d + "/" + _k + ".bin", "rb")
                _f.readinto(_b)
                _f.close()
                self.spr[_k] = (_w, _h, _b)
            # v2.3.0：派大星迈步贴片为可选——缺失时回退呼吸两帧固定站位
            self.ptw = {}
            try:
                for _k in ("ptw_a", "ptw_a_m", "ptw_b", "ptw_b_m"):
                    _w, _h = _sz[_k]
                    _b = bytearray(_w * _h * 2)
                    _f = open(_d + "/" + _k + ".bin", "rb")
                    _f.readinto(_b)
                    _f.close()
                    self.ptw[_k] = (_w, _h, _b)
            except Exception:
                self.ptw = {}
        except Exception:
            self.spr = {}   # 贴片不齐 → 只用 scene 直显（v2.1.0 行为）
            self.ptw = {}
            if self.scene is None:
                self.scene = None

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
            # 水母在正前方附近 → 自动挥网（按钮也能手动挥）。
            # v2.4.1 网口空中 y=159，自动触发 y 判定以网口为基准 ±110
            # （覆盖水母活动区 y 49~158；顶上 y<49 的够不着——距网口 ≥138px 已出
            # 抓捕半径 150 与 |dx|<62 的合成包络 √(62²+110²)≈126px，判定即保证
            # 触发的挥网必能抓到，不空挥）
            for j in self.jellies:
                if j["caught"]:
                    continue
                dx = j["x"] - self.sb_x
                if abs(dx) < 62 and 0 < dx * self.sb_dir and abs(j["y"] - NET_TIP_Y) < 110:
                    self.sb_dir = 1 if dx > 0 else -1
                    self.swing = NET_SWING_T
                    self.caught = False
                    break
        if self.swing > 0:
            self.swing -= ds
        # ---- 派大星左右巡逻（v2.3.0）：速度约海绵宝宝 0.4 倍，基本区域 18~66，
        # 与海绵宝宝巡逻区（96~150）不重叠；海绵宝宝逼近时立即回头让位
        # （保持间距 ≥62，离线 4000 帧模拟零穿模），远离后恢复 66 上界 ----
        if self.sb_x - self.pt_x < 62.0:
            self.pt_x = min(self.sb_x - 62.0, 66.0)
            self.pt_dir = -1
        moved = self.pt_dir * 0.38 * k
        self.pt_x += moved
        self.pt_walk_ph += abs(moved) * 0.5
        if self.pt_x < 18:
            self.pt_x = 18.0
            self.pt_dir = 1
        elif self.pt_x > 66:
            self.pt_x = 66.0
            self.pt_dir = -1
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
                self.swing = NET_SWING_T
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
        self.scene = None
        self.spr = {}          # 释放 ~70KB 贴片 + 115KB 背景
        self.ptw = {}          # 释放 ~45KB 派大星迈步贴片

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        if self.scene is not None:
            cv.buf[:] = self.scene
            if self.spr:
                # v2.2.0：背景位图 + 角色贴片动画（脚底统一贴海床 y≈214）
                self._patrick_sprite(cv)
                self._catch_pass()
                self._sponge_sprite(cv)
                # 自由水母 + 气泡（保留生机）
                for j in self.jellies:
                    if not j["caught"]:
                        self._jelly(cv, int(j["x"]), int(j["y"]), j["r"], self.t * 0.5 + j["ph"])
                for b in self.bubbles:
                    cv.circle(int(b[0]), int(b[1]), int(b[2]), self.c_cyan)
                return
            # 贴片缺失 → v2.1.0 回退：整屏位图 + 少量动态元素
            for b in self.bubbles:
                cv.circle(int(b[0]), int(b[1]), int(b[2]), self.c_cyan)
            jx = 120 + int(s64(self.t * 0.5) * 60)
            jy = 60 + int(s64(self.t * 0.7) * 12)
            self._jelly(cv, jx, jy, 5, self.t)
            return
        cv.buf[:] = self.bg
        for b in self.bubbles:
            cv.circle(int(b[0]), int(b[1]), int(b[2]), self.c_cyan)
        self._catch_pass()
        for j in self.jellies:
            if not j["caught"]:
                self._jelly(cv, int(j["x"]), int(j["y"]), j["r"], self.t * 0.5 + j["ph"])
        self._patrick(cv, 52, 186, self.t)
        self._spongebob(cv, self.sb_x, 186, self.sb_dir, self.t)

    def _catch_pass(self):
        """挥网出击段抓最近一只水母（位图/矢量分支共用）"""
        tip = self._net_tip()
        if self.swing > 0 and (1.0 - self.swing / NET_SWING_T) >= 0.4 and not self.caught:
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

    def _patrick_sprite(self, cv):
        """派大星贴片 v2.3.0：迈步两帧交替巡逻 x∈[18,66]，脚底贴海床 y≈214。
        素材腿相位朝左 → 朝左走用正向帧、朝右走用 _m 镜像，换向即切镜像；
        迈步贴片缺失 → 回退呼吸两帧固定站位 x≈40（v2.2.1 行为）"""
        if self.ptw:
            k = "ptw_a" if (int(self.pt_walk_ph * 0.5) & 1) == 0 else "ptw_b"
            if self.pt_dir > 0:
                k += "_m"
            w, h, buf = self.ptw[k]
            cv.blit_key(int(self.pt_x) - w // 2, 214 - h, buf, w, h)
            return
        k = "pt_a" if (int(self.t / 0.6) & 1) == 0 else "pt_b"
        w, h, buf = self.spr[k]
        cv.blit_key(40 - w // 2, 214 - h, buf, w, h)

    def _sponge_sprite(self, cv):
        """海绵宝宝贴片 v2.2.1：走路 a/b 交替、挥网两拍（up 蓄力→down 出击）；
        v2.4.0 换美工新 sb_down（网在头顶前上方空中挥动），命名/镜像约定不变；
        朝左用水平镜像（sb_down_l）；脚底贴海床。挥网进度 u∈[0,1]：
        前 40% 蓄力、后 60% 空中挥出"""
        if self.swing > 0:
            u = 1.0 - self.swing / NET_SWING_T
            k = "sb_up" if u < 0.4 else "sb_down"
            # v2.4.1：新网帧基准朝左（网兜画在左上），朝右走时用 _l 镜像
            if self.sb_dir > 0:
                k += "_l"
        else:
            k = "sb_a" if (int(self.walk_ph * 0.5) & 1) == 0 else "sb_b"
            # 走路帧沿用 v2.2.1 约定（基准朝右），朝左走时镜像——勿与网帧混同
            if self.sb_dir < 0:
                k += "_l"
        w, h, buf = self.spr[k]
        cv.blit_key(int(self.sb_x) - w // 2, 214 - h, buf, w, h)

    def _net_tip(self):
        """网口位置（v2.4.1）：举网站位 sb_x、脚底 y≈214。
        网口坐标按新素材网兜 rim 中心实测校准（评审 r6：
        dir=1 用 _l 帧 rim→sb_x-4.1(蓄力)/+8.5(出击)；dir=-1 用基准帧对称）；
        蓄力期网在后上方，出击期网口在头顶前上方空中（不贴地），
        抓捕判定只在出击段生效"""
        d = self.sb_dir
        if self.swing > 0:
            u = 1.0 - self.swing / NET_SWING_T
            if u < 0.4:      # sb_up：网兜在后上方
                return (self.sb_x - d * 4, 157)
            return (self.sb_x + d * 9, NET_TIP_Y)   # sb_down：网口前上方空中
        return (self.sb_x, 162)                     # 举网站姿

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
        """按用户批准素材：波浪边方海绵+大小洞洞+超大白眼蓝瞳+大椭圆鼻+大笑两牙+橙领带蓝衬衫棕短裤+条纹袜"""
        c, cd = self.c_yellow, self.c_yellow_d
        bob = int(abs(s64(self.walk_ph)) * 2)
        cx, cy = int(x), y + bob
        w, h = 19, 22
        # 波浪边方形海绵轮廓（每边轻微起伏）
        pts = []
        for i in range(9):
            pts.append((cx - w + i*2*w//8, cy - h + (1 if i & 1 else 0)))
        for i in range(1, 7):
            pts.append((cx + w + (1 if i & 1 else 0), cy - h + i*2*h//6))
        for i in range(1, 9):
            pts.append((cx + w - i*2*w//8, cy + h - (1 if i & 1 else 0)))
        for i in range(1, 6):
            pts.append((cx - w - (1 if i & 1 else 0), cy + h - i*2*h//5))
        fill_poly(cv, pts, cd, 2, int(self.t) & 1)
        dpath(cv, pts, c, cd, closed=True)
        # 大小洞洞（批准素材：大洞+小洞错落）
        for hole in ((cx-11,cy-11,3),(cx+9,cy-12,2),(cx+13,cy-2,3),(cx-13,cy-2,2),
                     (cx-9,cy+5,2),(cx+10,cy+6,3),(cx+3,cy+1,1),(cx-3,cy-5,1)):
            cv.circle(hole[0], hole[1], hole[2], c)
            cv.circle(hole[0], hole[1], hole[2], cd)
        # 两只超大白眼（蓝瞳）+ 眉
        for ex in (cx-6, cx+6):
            cv.circle(ex, cy-7, 6, self.c_cyan_d)
            cv.circle(ex, cy-7, 6, self.c_white)
            cv.circle(ex+1, cy-7, 3, self.c_blue)
            cv.px(ex+1, cy-7, self.c_coal)
            cv.line(ex-3, cy-14, ex+2, cy-13, c)
        # 大椭圆鼻（橙）
        cv.line(cx+1, cy-2, cx+8, cy+1, self.c_orange)
        cv.line(cx+1, cy-1, cx+8, cy+2, self.c_orange)
        # 大笑露两牙（大弧嘴 + 两方牙）
        dpath(cv, [(cx-9,cy+3),(cx-5,cy+9),(cx+3,cy+10),(cx+9,cy+4)], c, cd)
        for tx in (cx-4, cx+1):
            cv.line(tx, cy+9, tx+2, cy+9, self.c_white)
            cv.line(tx, cy+10, tx+2, cy+10, self.c_white)
            cv.line(tx, cy+11, tx+2, cy+11, self.c_white)
        # 蓝衬衫领 + 橙领带 + 棕短裤
        dline(cv, cx-w+2, cy+10, cx-2, cy+13, self.c_cyan, self.c_cyan_d)
        dline(cv, cx+2, cy+13, cx+w-2, cy+10, self.c_cyan, self.c_cyan_d)
        dline(cv, cx-1, cy+13, cx+2, cy+13, self.c_orange, self.c_orange_d)
        dline(cv, cx+2, cy+13, cx, cy+17, self.c_orange, self.c_orange_d)
        dline(cv, cx-w, cy+14, cx+w, cy+17, self.c_orange, self.c_orange_d)
        dline(cv, cx-w, cy+11, cx+w, cy+11, self.c_orange, self.c_orange_d)
        # 走路腿 + 条纹袜
        st = s64(self.walk_ph * 2.2)
        for sgn in (-1, 1):
            kx = cx + sgn*8
            fx = kx + int(st * 5 * sgn)
            dline(cv, kx, cy+h-4, fx, cy+h+9, self.c_white, self.c_cyan_d)
            cv.line(fx-1, cy+h+3, fx+1, cy+h+3, self.c_cyan)
            cv.line(fx-1, cy+h+6, fx+1, cy+h+6, self.c_cyan)
            cv.line(fx-3, cy+h+9, fx+3, cy+h+9, self.c_white)
        # 双手（左手下垂、右手举网）
        dline(cv, cx-w, cy+2, cx-w-9, cy+10, c, cd)
        dline(cv, cx+w, cy+2, cx+w+8, cy-8, c, cd)
        # 网兜
        hx, hy = cx+w+8, cy-8
        if self.swing > 0:
            u = 1.0 - self.swing / 0.9
            ang = -0.35 - s64(u * 3.14159) * 1.05
        else:
            ang = -0.35 + s64(t * 0.9) * 0.08
        px_ = hx + d*int(math.cos(ang)*10)
        py_ = hy + int(math.sin(ang)*10)
        dline(cv, hx, hy, px_, py_, self.c_orange, self.c_orange_d)
        tx = int(px_ + d*math.cos(ang)*24)
        ty = int(py_ + math.sin(ang)*24)
        dline(cv, px_, py_, tx, ty, self.c_orange, self.c_orange_d)
        pts2 = []
        for i in range(11):
            a = TWO_PI * i / 10
            pts2.append((tx + int(math.cos(a)*8), ty + int(math.sin(a)*7)))
        dpath(cv, pts2, self.c_white, self.c_cyan_d, closed=True)
        for gx in (-4, 0, 4):
            cv.line(tx+gx, ty-4, tx+gx, ty+4, self.c_cyan)

    def _patrick(self, cv, x, y, t):
        """按用户批准素材：单尖顶梯形海星 + 两条斜下手臂 + 紧挨竖椭圆眼 + 粗眉歪笑 + 绿边紫花短裤"""
        c, cd = self.c_pink, self.c_pink_d
        bob = int(abs(s64(t * 1.3)) * 2)
        cx, cy = 60 + int(s64(t*0.7)), y + bob
        # 轮廓：尖顶 → 收腰 → 两条斜下手臂 → 圆底梯形
        pts = [(cx, cy-32), (cx+7, cy-24), (cx+12, cy-13),
               (cx+30, cy+2), (cx+38, cy+10), (cx+24, cy+13),
               (cx+20, cy+20), (cx-20, cy+20), (cx-24, cy+13),
               (cx-38, cy+10), (cx-30, cy+2), (cx-12, cy-13), (cx-7, cy-24)]
        # 只描边不填充（批准素材是空心霓虹轮廓，填充会变成金字塔）
        dpath(cv, pts, c, cd, closed=True)
        # 粗眉（批准素材：倒八字）
        cv.line(cx-11, cy-12, cx-3, cy-9, c_pink_local(c))
        cv.line(cx+3, cy-9, cx+11, cy-12, c_pink_local(c))
        # 两只紧挨的竖椭圆眼 + 黑点瞳
        for ex, ey in ((cx-6, cy-4), (cx+5, cy-4)):
            cv.line(ex-3, ey-4, ex+3, ey-4, self.c_white)
            cv.line(ex-3, ey+4, ex+3, ey+4, self.c_white)
            cv.line(ex-3, ey-4, ex-3, ey+4, self.c_white)
            cv.line(ex+3, ey-4, ex+3, ey+4, self.c_white)
            cv.px(ex+1, ey+2, self.c_coal)
        # 波浪小歪笑 + 一颗牙
        dpath(cv, [(cx-9, cy+3), (cx-4, cy+7), (cx+1, cy+3), (cx+6, cy+7)], c, cd)
        cv.px(cx-6, cy+7, self.c_white)
        # 绿边紫花短裤（批准素材：绿边 + 紫花斑块）
        dline(cv, cx-22, cy+11, cx+22, cy+11, self.c_green, self.c_green_d)
        dline(cv, cx-20, cy+20, cx+20, cy+20, self.c_green, self.c_green_d)
        dline(cv, cx-22, cy+11, cx-20, cy+20, self.c_green, self.c_green_d)
        dline(cv, cx+22, cy+11, cx+20, cy+20, self.c_green, self.c_green_d)
        for fx in (cx-12, cx+10):
            cv.line(fx-2, cy+14, fx+1, cy+14, self.c_cyan)
            cv.line(fx+1, cy+14, fx+2, cy+17, self.c_cyan)
            cv.line(fx+2, cy+17, fx-1, cy+17, self.c_cyan)
        # 两条粉色短腿
        dline(cv, cx-9, cy+20, cx-11, cy+26, c, cd)
        dline(cv, cx+9, cy+20, cx+11, cy+26, c, cd)
        # 身上几个粉点
        for (px_, py_) in ((cx-15,cy-17),(cx+13,cy-18),(cx-16,cy+3),(cx+16,cy+5),(cx,cy-25)):
            cv.px(px_, py_, c)


def c_pink_local(c):
    return c

