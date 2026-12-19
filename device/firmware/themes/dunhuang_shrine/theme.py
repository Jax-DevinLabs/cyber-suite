# -*- coding: utf-8 -*-
# themes/dunhuang_shrine/theme.py —— 敦煌佛龛同屏（佛陀 + 香炉）
#
# 老板拍板：佛陀和香炉要放同一个画面，美工一张母版同时画好大小/位置（上佛下炉、
# 中轴对齐），1:1 烘焙 240×240 整帧 RGB565，屏幕逐像素复刻。
# 构图实测（母版 bunhuang_shrine_240.png）：
#   佛陀 y10~145（高 135），香炉 y155~235（高 80），中间 y150 空带
#   炉口 y≈165；香从炉口向上插到 y≈120（占过渡带，不遮佛）
#   动态区 (100,125)-(140,155)：香身/香头/青烟/叩拜涟漪；其余像素锁死。
# 交互：默认三炷香燃；feed 添香（≤5）；tap 叩拜（金涟漪+香火旺）；reset 熄香。
# 佛光呼吸粒子只画在母版纯黑区（v=0），主体字节不动。

import math
import random

W = H = 240
TWO_PI = 6.28318530718
MASTER_SIZE = W * H * 2
DX0, DY0, DX1, DY1 = 100, 125, 140, 155
SLOTS = (108, 120, 132)
BURN_Y = 148

C_STICK = 0x9820        # 香身赭红（RGB≈158,4,0）
C_EMBER = 0xFFE0        # 香头亮金
C_EMBER_D = 0xC800      # 余烬暗红
C_SMOKE = 0xC7FF        # 青烟亮白青
C_SMOKE_D = 0x8D76
C_GOLD = 0xFE6A
C_HALO = 0xFE6A         # 佛光金点


class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.master = None
        self.t = 0.0
        self.sticks = []
        self.ripple = 0.0
        self.boost = 0.0
        self.speed = 1.0
        self.part = []

    def setup(self, cfg):
        self.t = 0.0
        self.ripple = 0.0
        self.boost = 0.0
        self.speed = max(0.0, min(4.0, float(cfg.get("burnSpeed", 100) or 100))) / 100.0
        self.master = None
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _b = bytearray(MASTER_SIZE)
            _f = open(_d + "/master.bin", "rb")
            _n = _f.readinto(_b)
            _f.close()
            if _n == MASTER_SIZE:
                self.master = _b
        except Exception:
            pass
        if self.master is None:
            print("[shrine] master bin missing -> vector fallback")
        self.sticks = []
        for i in range(3):
            self._add_stick(SLOTS[i], 16.0 + i * 2.0)
        random.seed(31)
        self.part = [[random.uniform(0, W), random.uniform(0, H),
                      random.uniform(0.3, 0.8), random.uniform(0, TWO_PI)] for _ in range(10)]

    def _add_stick(self, x, length):
        smoke = []
        for i in range(8):
            smoke.append([float(x) + random.uniform(-1.2, 1.2), BURN_Y - length,
                          i * 5.0, random.uniform(0.5, 1.0), random.uniform(0, TWO_PI)])
        self.sticks.append([float(x), float(length), random.uniform(0, TWO_PI), smoke])

    def update(self, dt):
        dt = dt * 0.001
        if dt <= 0.0:
            return
        self.t += dt
        k = self.speed
        for st in self.sticks:
            st[1] -= dt * 1.6 * k
            head_y = BURN_Y - st[1]
            for p in st[3]:
                p[1] = head_y
                p[2] += dt * (11.0 + 5.0 * p[3]) * k
                if p[2] > 40.0:
                    p[2] = 0.0
                    p[0] = st[0] + random.uniform(-1.2, 1.2)
                    p[4] = random.uniform(0, TWO_PI)
                p[0] += math.sin(self.t * 1.3 * k + p[4] + p[2] * 0.08) * dt * 6.0 * k
        self.sticks = [st for st in self.sticks if st[1] > 0.0]
        # 佛光粒子（黑区上浮）
        for p in self.part:
            p[1] -= dt * 10.0 * k * p[2]
            p[0] += math.sin(self.t * 0.6 * k + p[3]) * dt * 3.0 * k
            if p[1] < -2.0:
                p[1] = H + 2.0
                p[0] = random.uniform(0, W)
        if self.ripple > 0.0:
            self.ripple -= dt * 0.9
        if self.boost > 0.0:
            self.boost -= dt * 1.2

    def _put_dyn(self, fb, x, y, c):
        xi = int(x); yi = int(y)
        if xi < DX0 or xi > DX1 or yi < DY0 or yi > DY1:
            return
        i = (yi * W + xi) * 2
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def _put_black(self, fb, x, y, c):
        """只在母版纯黑区写（佛光粒子，主体字节不动）。"""
        xi = int(x); yi = int(y)
        if xi < 0 or xi >= W or yi < 0 or yi >= H:
            return
        i = (yi * W + xi) * 2
        m = self.master
        if m[i] or m[i + 1]:
            return
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        m = self.master
        if m is None:
            cv.clear(0)
            return
        fb[:] = m
        # 佛光呼吸点（黑区）
        s = math.sin(self.t * 0.9 * self.speed)
        if s > 0.2:
            for i in range(18):
                a = i * TWO_PI / 18.0 + self.t * 0.05 * self.speed
                self._put_black(fb, 120 + math.cos(a) * 80, 78 + math.sin(a) * 80, C_HALO)
        for p in self.part:
            self._put_black(fb, p[0], p[1], C_HALO if p[2] > 0.55 else C_SMOKE_D)
        # 香
        for st in self.sticks:
            x, length = st[0], st[1]
            top = BURN_Y - length
            for y in range(int(top), int(BURN_Y)):
                self._put_dyn(fb, x, y, C_STICK)
            flick = 0.5 + 0.5 * math.sin(self.t * 7.0 + st[2])
            self._put_dyn(fb, x, int(top), C_EMBER if flick > 0.35 or self.boost > 0 else C_EMBER_D)
            self._put_dyn(fb, x + 1, int(top), C_EMBER_D)
            for p in st[3]:
                sy = p[1] - p[2]
                self._put_dyn(fb, p[0], sy, C_SMOKE)
                self._put_dyn(fb, p[0] + 1, sy, C_SMOKE_D)
                self._put_dyn(fb, p[0], sy + 1, C_SMOKE_D)
        # 叩拜涟漪（香炉上方动态区）
        if self.ripple > 0.0:
            r = (1.0 - self.ripple) * 14.0
            for i in range(16):
                a = i * TWO_PI / 16.0
                self._put_dyn(fb, 120 + math.cos(a) * r, 148 + math.sin(a) * r * 0.4, C_GOLD)

    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            if len(self.sticks) >= 5:
                self.sticks.pop(0)
            free = [s for s in SLOTS if s not in [st[0] for st in self.sticks]]
            x = free[0] if free else SLOTS[len(self.sticks) % 3]
            self._add_stick(x, 16.0 + random.uniform(0, 4))
        elif t == "tap":
            self.ripple = 1.0
            self.boost = 1.5
        elif t == "reset":
            self.sticks = []
            self.ripple = 0.0
            self.boost = 0.0

    def state(self):
        return {"theme": "dunhuang_shrine", "master": 1 if self.master is not None else 0,
                "sticks": len(self.sticks), "smoke": sum(len(st[3]) for st in self.sticks)}
