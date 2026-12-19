# -*- coding: utf-8 -*-
# themes/guangong/theme.py —— 关公·武财神（永乐宫壁画风 + 1:1 保真 + 4 互动）
# 复用太上老君的保真管线：static.bin 整帧拷贝 + 稀疏光晕连续呼吸 + 程序化香烟。
# 互动：上香(incense) / 敬酒(toast) / 祈财(wealth) / 掷筊(divine) / 熄香(reset)

import math
import random

W = H = 240
TWO_PI = 6.28318530718
FRAME = W * H * 2
FX, FY, FW, FH = 78, 2, 84, 169
BX, BY, BW, BH = 96, 192, 48, 43
MOUTH = 11
DX0, DY0, DX1, DY1 = 90, 175, 150, 205
SLOTS = (112, 120, 128)
BURN_Y = BY + MOUTH

C_STICK = 0xC020
C_EMBER = 0xFFE0
C_EMBER_D = 0xC800
C_SMOKE = 0xE71C
C_SMOKE_D = 0xAD55
C_GOLD = 0xFE6A
C_RED = 0xC800        # 敬酒红光
C_WINE = 0xF810       # 酒液琥珀

# 稀疏光晕加色（viper 快路 / PC 兜底）
try:
    import micropython

    @micropython.viper
    def _glow_add(fb, sp, n: int, k: int):
        pd = ptr8(fb); ps = ptr8(sp)
        i = 0; j = 0
        while j < n:
            off = (ps[i] | (ps[i + 1] << 8)) * 2
            v = (ps[i + 2] << 8) | ps[i + 3]
            r = (((v >> 11) & 31) * k) >> 8
            g = (((v >> 5) & 63) * k) >> 8
            b = ((v & 31) * k) >> 8
            d = ((pd[off] << 8) | pd[off + 1]) + ((r << 11) | (g << 5) | b)
            dr = (d >> 11) & 31; dg = (d >> 5) & 63; db = d & 31
            if dr > 27: dr = 27
            if dg > 58: dg = 58
            if db > 24: db = 24
            q = (dr << 11) | (dg << 5) | db
            pd[off] = q >> 8; pd[off + 1] = q & 0xFF
            i += 4; j += 1

    def glow_k(kf):
        return int(kf * 256)
except ImportError:
    def _glow_add(fb, sp, n, k):
        for j in range(n):
            i = j * 4
            off = (sp[i] | (sp[i + 1] << 8)) * 2
            v = (sp[i + 2] << 8) | sp[i + 3]
            r = int(((v >> 11) & 31) * k); g = int(((v >> 5) & 63) * k); b = int((v & 31) * k)
            d = ((fb[off] << 8) | fb[off + 1]) + ((r << 11) | (g << 5) | b)
            dr = (d >> 11) & 31; dg = (d >> 5) & 63; db = d & 31
            if dr > 27: dr = 27
            if dg > 58: dg = 58
            if db > 24: db = 24
            q = (dr << 11) | (dg << 5) | db
            fb[off] = q >> 8; fb[off + 1] = q & 0xFF
    def glow_k(kf):
        return kf


class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0
        self.sticks = []
        self.speed = 1.0
        self.boost = 0.0
        self.toast = 0.0
        self.wealth = 0.0
        self.divine = 0.0
        self.divine_result = 0
        self.static = None
        self.glow = None

    def setup(self, cfg):
        self.t = 0.0
        self.boost = self.toast = self.wealth = self.divine = 0.0
        self.speed = max(0.0, min(4.0, float(cfg.get("burnSpeed", 100) or 100))) / 100.0
        self.static = None
        self.glow = None
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _sf = bytearray(FRAME)
            _f = open(_d + "/static.bin", "rb")
            if _f.readinto(_sf) == FRAME:
                self.static = _sf
            _f.close()
            self.glow = open(_d + "/glow_sparse.bin", "rb").read()
        except Exception:
            pass
        if self.static is None:
            print("[guangong] static missing -> blank")
        self.sticks = []
        for i in range(3):
            self._add_stick(SLOTS[i], 18.0 + i * 1.5)

    def _add_stick(self, x, length):
        smoke = []
        for i in range(8):
            smoke.append([float(x) + random.uniform(-1, 1), BURN_Y - length,
                          i * 7.0, random.uniform(0.5, 1.0), random.uniform(0, TWO_PI)])
        self.sticks.append([float(x), float(length), random.uniform(0, TWO_PI), smoke])

    def update(self, dt):
        dt = dt * 0.001
        if dt <= 0.0:
            return
        self.t += dt
        k = self.speed
        for st in self.sticks:
            st[1] -= dt * 1.6 * k
            if st[1] < 3.0:
                st[1] = 18.0 + random.uniform(0, 3)
            head = BURN_Y - st[1]
            for p in st[3]:
                p[1] = head
                p[2] += dt * (10.0 + 5.0 * p[3]) * k
                if p[2] > 16.0:
                    p[2] = 0.0
                    p[0] = st[0] + random.uniform(-1, 1)
                    p[4] = random.uniform(0, TWO_PI)
                p[0] += math.sin(self.t * 1.3 * k + p[4] + p[2] * 0.08) * dt * 5.0 * k
        for key in ("boost", "toast", "wealth", "divine"):
            if getattr(self, key) > 0.0:
                setattr(self, key, getattr(self, key) - dt * (0.4 if key == "boost" else 0.3))

    def _put(self, fb, x, y, c):
        xi = int(x); yi = int(y)
        if xi < DX0 or xi > DX1 or yi < DY0 or yi > DY1:
            return
        i = (yi * W + xi) * 2
        fb[i] = c >> 8; fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        if self.static is None:
            cv.clear(0)
            return
        fb[:] = self.static
        if self.glow is not None:
            breath = 0.55 + 0.45 * math.sin(self.t * 2.2 * self.speed * TWO_PI / 3.0)
            if self.boost > 0.0:
                breath = min(1.0, breath + 0.35 * self.boost)
            _glow_add(fb, self.glow, len(self.glow) // 4, glow_k(breath))
        # 香
        for st in self.sticks:
            x, length = st[0], st[1]
            top = BURN_Y - length
            for y in range(int(top), int(BURN_Y)):
                self._put(fb, x, y, C_STICK)
            flick = 0.5 + 0.5 * math.sin(self.t * 7.0 + st[2])
            self._put(fb, x, int(top), C_EMBER if flick > 0.35 or self.boost > 0 else C_EMBER_D)
            self._put(fb, x + 1, int(top), C_EMBER_D)
            for p in st[3]:
                sy = p[1] - p[2]
                self._put(fb, p[0], sy, C_SMOKE)
                self._put(fb, p[0] + 1, sy, C_SMOKE)
                self._put(fb, p[0] - 1, sy, C_SMOKE_D)
                self._put(fb, p[0], sy + 1, C_SMOKE_D)
        # 敬酒：酒杯光粒从底部升起 + 红光
        if self.toast > 0.0:
            n = int(self.toast * 18.0)
            for i in range(n):
                a = i * 2.39996 + self.t
                px = int(120 + math.cos(a) * (4.0 + (1.0 - self.toast) * 18.0))
                py = int(BURN_Y - (1.0 - self.toast) * 30.0 + math.sin(a) * 3.0)
                self._put(fb, px, py, C_WINE if i % 3 else C_RED)
        # 祈财：金币光粒从聚宝盆喷发
        if self.wealth > 0.0:
            n = int(self.wealth * 26.0)
            for i in range(n):
                a = i * 2.39996 + self.t * 0.8
                rad = 5.0 + (1.0 - self.wealth) * 46.0
                px = int(120 + math.cos(a) * rad)
                py = int(BURN_Y - (1.0 - self.wealth) * 34.0 + math.sin(a) * rad * 0.35)
                self._put(fb, px, py, C_GOLD)
        # 掷筊：两片筊杯在炉前旋转，结果金/红闪
        if self.divine > 0.0:
            spin = int(self.divine * 20.0) % 8
            for side in (-1, 1):
                bx = 120 + side * (8 + spin)
                by = BY + 18
                self._put(fb, bx, by, C_GOLD if self.divine_result else C_RED)
                self._put(fb, bx, by + 1, C_GOLD if self.divine_result else C_RED)

    def command(self, cmd):
        t = cmd.get("t")
        if t in ("feed", "incense"):
            if len(self.sticks) >= 5:
                self.sticks.pop(0)
            free = [s for s in SLOTS if s not in [st[0] for st in self.sticks]]
            x = free[0] if free else SLOTS[len(self.sticks) % 3]
            self._add_stick(x, 18.0 + random.uniform(0, 4))
            self.boost = 2.0
        elif t == "toast":
            self.toast = 1.0
        elif t == "wealth":
            self.wealth = 1.0
            self.boost = 1.5
        elif t == "divine":
            self.divine = 1.0
            self.divine_result = random.random() > 0.4
        elif t == "reset":
            self.sticks = []
            self.boost = self.toast = self.wealth = self.divine = 0.0

    def state(self):
        return {"theme": "guangong", "static": 1 if self.static is not None else 0,
                "sticks": len(self.sticks), "divine": self.divine_result}
