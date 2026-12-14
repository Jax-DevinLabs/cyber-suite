# -*- coding: utf-8 -*-
# core/scene.py —— 河床 / 水草 / 气泡 / 远景礁石
#
# 参考 6xdax 源码的造景层：
#   - 底砂在 y=bottom_sand_y(218) 附近，有起伏
#   - 水草每根独立 phase/lean/growth，水流用慢正弦叠加
#   - 气泡从固定 point 串状上升，近大远小
#   - 远景礁石在最后层，暗色
#
# 分层顺序（由远到近）：礁石 → 远草 → 鱼 → 近草 → 气泡 → 底砂前景

import math
import random


def _dim_sprite(sp, dim):
    """把精灵颜色乘 dim（0-1），返回新精灵 dict（初始化时算一次）"""
    out = {"w": sp["w"], "h": sp["h"], "px": [], "a": sp["a"]}
    for c in sp["px"]:
        if c == 0:
            out["px"].append(0); continue
        r = ((c >> 11) & 0x1F) * 255 // 31
        g = ((c >> 5) & 0x3F) * 255 // 63
        b = (c & 0x1F) * 255 // 31
        out["px"].append(((int(r * dim) & 0xF8) << 8) |
                         ((int(g * dim) & 0xFC) << 3) |
                         (int(b * dim) >> 3))
    return out


def _blit(cv, sp, cx, base_y):
    """把精灵贴到画布（底边对齐 base_y）"""
    w, h = sp["w"], sp["h"]
    x0 = int(cx - w / 2); y0 = int(base_y - h)
    for y in range(h):
        yy = y0 + y
        if not (0 <= yy < cv.h):
            continue
        for x in range(w):
            xx = x0 + x
            if not (0 <= xx < cv.w):
                continue
            i = y * w + x
            if sp["a"][i]:
                cv.px(xx, yy, sp["px"][i])


class Scene:
    def __init__(self, w, h, sprites=None):
        self.w = w
        self.h = h
        self.t = 0.0
        # 底砂高度（每列的起伏，固定一次）
        self.sand = []
        for x in range(w):
            self.sand.append(h - 14 + int(3 * math.sin(x * 0.035) +
                                          2 * math.sin(x * 0.11 + 1.7)))
        # 水草：每根独立相位/倾斜/高度/生长
        self.weeds = []
        for i in range(11):
            self.weeds.append({
                "x": random.randint(12, w - 12),
                "base": h - 10 - random.randint(0, 6),
                "h": random.randint(22, 58),
                "phase": random.uniform(0, 6.28),
                "lean": random.uniform(-0.35, 0.35),
                "seg": 4,
                "front": i % 3 == 0,     # 1/3 是前景草，画在鱼之后
                "shade": random.randint(0, 1),
            })
        # 造景装饰（ImageGen 精灵暗化）：后景礁石 / 中景珊瑚 / 前景草
        self.decor_back = []
        self.decor_mid = []
        self.decor_front = []
        if sprites:
            rock = _dim_sprite(sprites["rock"], 0.28)
            coral = _dim_sprite(sprites["coral"], 0.42)
            plant = _dim_sprite(sprites["plant"], 0.55)
            plant_d = _dim_sprite(sprites["plant"], 0.30)
            for cx, sc, sp2 in ((46, 2.4, rock), (150, 2.0, rock), (215, 1.6, rock)):
                self.decor_back.append((cx, sc, sp2))
            self.decor_mid.append((108, 1.5, coral))
            self.decor_front.append((28, 1.4, plant))
            self.decor_front.append((196, 1.2, plant_d))
        # 气泡源：从底砂随机位置串状冒出
        self.bubbles = []
        self.sources = [(random.randint(20, w - 20), h - 12) for _ in range(3)]
        self.bubble_timer = [random.uniform(0, 90) for _ in self.sources]

    def update(self, dt_k, feeding=False):
        self.t += dt_k
        # 气泡：每个源定时吐一串 2-5 颗
        for si, (sx, sy) in enumerate(self.sources):
            self.bubble_timer[si] -= dt_k
            if self.bubble_timer[si] <= 0:
                self.bubble_timer[si] = random.uniform(150, 300)
                n = random.randint(1, 3)
                for k in range(n):
                    self.bubbles.append([float(sx) + random.uniform(-3, 3),
                                         float(sy) - k * 5,
                                         random.uniform(0.7, 1.2),
                                         random.uniform(0, 6.28),
                                         random.uniform(0.4, 1.0)])
        for b in self.bubbles[:]:
            b[1] -= b[2] * dt_k
            b[0] += math.sin(b[3] + self.t * 0.04) * 0.3 * dt_k
            if b[1] < 20:
                self.bubbles.remove(b)
        # 投喂时水面加一圈涟漪（气泡源附近额外冒）
        if feeding and random.random() < 0.06:
            sx, sy = random.choice(self.sources)
            self.bubbles.append([sx, sy, 0.7, 0, 1.0])

    def _current(self):
        """水流：两个慢正弦叠加（周期 20-40 秒），不是常量"""
        return (math.sin(self.t * 0.016) * 1.0 +
                math.sin(self.t * 0.009 + 1.1) * 0.6)

    def draw_surface(self, cv):
        """水面动态：顶部缓慢起伏的波纹线 + 亮度呼吸"""
        y0 = 22
        cur = self._current()
        for row in range(2):
            yy = y0 + row * 3
            base = int(math.sin(self.t * 0.03 + row) * 1.5)
            prev = None
            for x in range(0, cv.w, 3):
                y = yy + base + int(math.sin(x * 0.06 + self.t * 0.05 + row * 1.7) * 2)
                if prev is not None:
                    c = cv.rgb(16, 34, 42) if row == 0 else cv.rgb(9, 20, 26)
                    cv.line(prev[0], prev[1], x, y, c)
                prev = (x, y)
        # 偶尔一个亮点在波峰滑过（像水面反光）
        lx = int((self.t * 0.6) % cv.w)
        ly = y0 + int(math.sin(lx * 0.06 + self.t * 0.05) * 2)
        cv.px(lx, ly, cv.rgb(70, 110, 125))

    def draw_back(self, cv):
        """远景：礁石剪影 + 后层水草（画在鱼之前）"""
        dark = cv.rgb(4, 10, 12)      # 全黑底：礁石只剩极暗轮廓
        dark2 = cv.rgb(3, 7, 9)
        # 远景礁石：三个暗色椭圆堆
        for cx, cy, rx, ry in ((52, 196, 46, 32), (176, 205, 38, 26), (120, 214, 30, 18)):
            for y in range(cy - ry, cy + ry):
                if 0 <= y < cv.h:
                    q = 1.0 - ((y - cy) / float(ry)) ** 2
                    if q > 0:
                        dx = int(rx * math.sqrt(q))
                        cv.hline(cx - dx, y, dx * 2 + 1, dark2)
        for cx, sc, sp2 in self.decor_back:      # 暗礁石精灵
            _blit(cv, sp2, cx, self.h - 10)      # rock 固定原尺寸贴底
        self._weeds(cv, front=False)

    def draw_front(self, cv):
        """前景：河床底砂 + 前层水草 + 气泡（画在鱼之后）"""
        sand = cv.rgb(34, 40, 38)
        sand_d = cv.rgb(18, 22, 21)
        for x in range(cv.w):
            y = self.sand[x]
            cv.vline(x, y, 2, sand_d)
            cv.px(x, y, sand)
        self._weeds(cv, front=True)
        for cx, sc, sp2 in self.decor_front:     # 前景水草精灵
            _blit(cv, sp2, cx, self.h - 8)
        # 气泡：近大远小，亮边
        cur = self._current()
        for b in self.bubbles:
            x = int(b[0] + cur * b[4] * 2)
            y = int(b[1])
            r = int(b[4] * 1.4) + 1
            c = cv.rgb(120, 190, 215)
            cv.circle(x, y, r, c)
            cv.px(x - 1, y - 1, cv.rgb(210, 240, 255))

    def _weeds(self, cv, front):
        cur = self._current()
        for w in self.weeds:
            if w["front"] != front:
                continue
            c = cv.rgb(18, 72, 46) if w["shade"] else cv.rgb(28, 100, 62)
            hi = cv.rgb(58, 150, 96)
            seg = w["seg"]
            for s in range(seg):
                t0 = s / float(seg)
                t1 = (s + 1) / float(seg)
                y0 = int(w["base"] - w["h"] * t0)
                y1 = int(w["base"] - w["h"] * t1)
                sway = (cur * 5 + w["lean"] * 8) * t0 * t0 + math.sin(w["phase"] + self.t * 0.05) * t0 * 2
                x0 = int(w["x"] + sway)
                x1 = int(w["x"] + (cur * 5 + w["lean"] * 8) * t1 * t1 +
                         math.sin(w["phase"] + self.t * 0.05) * t1 * 2)
                cv.line(x0, y0, x1, y1, c)
                if s == seg - 1:
                    cv.px(x1, y1, hi)
