# -*- coding: utf-8 -*-
# themes/incense/theme.py —— 赛博烧香（传统香炉母版 1:1 复刻 + 程序化香烟）
#
# 保真契约（同佛陀样板）：master.bin = 母版 240×240 整帧 RGB565（黑=0，原色直转）。
# draw 每帧整帧拷贝母版 → 炉身/供桌/雕花边框像素逐字节锁死（验收 diff=0）。
# 香炉炉口+火焰背光 DYNAMIC box (88,43)-(152,105) 允许程序化绘制：插香/香头明灭/青烟/叩拜涟漪。
#
# 交互：默认三炷香点燃缓燃；feed 添香（≤5 炷，超出最老的先燃尽）；
#       tap 叩拜（金色涟漪 + 香火旺一下）；reset 熄香。

import math
import random

W = H = 240
TWO_PI = 6.28318530718
MASTER_SIZE = W * H * 2
# 炉口动态区（插香+青烟）；炉身/供桌/火焰背光外全锁死
DX0, DY0, DX1, DY1 = 88, 43, 152, 105
# 炉口插香点（y≈95 炉沿，敦煌版）
SLOTS = (104, 120, 136)
BURN_Y = 95

# 香色 RGB565
C_STICK = 0x9820        # 香身赭红（RGB≈158,4,0）
C_EMBER = 0xFFE0        # 香头亮金
C_EMBER_D = 0xC800      # 香头余烬暗红
C_SMOKE = 0xC7FF        # 青烟亮白青（暗棕背景上高对比）
C_SMOKE_D = 0x8D76      # 青烟中青
C_GOLD = 0xFE6A         # 叩拜涟漪金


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
            print("[incense] master bin missing -> vector fallback")
        self.sticks = []
        # 默认三炷香，长度错开（视觉自然）
        for i in range(3):
            self._add_stick(SLOTS[i], 38.0 + i * 7.0)

    def _add_stick(self, x, length):
        # 烟粒子池固定 8 个，高度均布在 0~80 全程 → 一开始就看到完整烟柱
        smoke = []
        for i in range(8):
            smoke.append([float(x) + random.uniform(-1.5, 1.5), BURN_Y - length,
                          i * 10.0, random.uniform(0.5, 1.0), random.uniform(0, TWO_PI)])
        self.sticks.append([float(x), float(length), random.uniform(0, TWO_PI), smoke])   # [x, 剩余长度, 相位, 烟粒子列表]

    def update(self, dt):
        dt = dt * 0.001
        if dt <= 0.0:
            return
        self.t += dt
        k = self.speed
        for st in self.sticks:
            st[1] -= dt * 1.6 * k      # 香缓燃（~25s 一炷）
            # 烟粒子：每炷 4 个，从香头升起
            smoke = st[3]
            head_y = BURN_Y - st[1]
            for p in smoke:
                p[1] = head_y
                p[2] += dt * (11.0 + 5.0 * p[3]) * k
                if p[2] > 80.0:
                    p[2] = 0.0
                    p[0] = st[0] + random.uniform(-1.5, 1.5)
                    p[4] = random.uniform(0, TWO_PI)
                p[0] += math.sin(self.t * 1.4 * k + p[4] + p[2] * 0.08) * dt * 8.0 * k
        self.sticks = [st for st in self.sticks if st[1] > 0.0]
        if self.ripple > 0.0:
            self.ripple -= dt * 0.9
        if self.boost > 0.0:
            self.boost -= dt * 1.2

    def _put(self, fb, x, y, c):
        xi = int(x); yi = int(y)
        if xi < DX0 or xi > DX1 or yi < DY0 or yi > DY1:
            return
        i = (yi * W + xi) * 2
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        m = self.master
        if m is None:
            cv.clear(0)
            cv.line(100, 100, 140, 100, cv.rgb(180, 140, 60))
            return
        fb[:] = m
        # 香身 + 香头（动态区内）
        for st in self.sticks:
            x, length = st[0], st[1]
            top = BURN_Y - length
            for y in range(int(top), BURN_Y):
                self._put(fb, x, y, C_STICK)
            # 香头明灭
            flick = 0.5 + 0.5 * math.sin(self.t * 7.0 + st[2])
            self._put(fb, x, int(top), C_EMBER if flick > 0.35 or self.boost > 0 else C_EMBER_D)
            self._put(fb, x + 1, int(top), C_EMBER_D)
            # 青烟（3×3 柔团，中心亮边缘淡）
            for p in st[3]:
                sy = p[1] - p[2]
                self._put(fb, p[0], sy, C_SMOKE)
                self._put(fb, p[0] + 1, sy, C_SMOKE_D)
                self._put(fb, p[0] - 1, sy, C_SMOKE_D)
                self._put(fb, p[0], sy + 1, C_SMOKE_D)
        # 叩拜涟漪（拱门内金色扩散圈）
        if self.ripple > 0.0:
            r = (1.0 - self.ripple) * 26.0
            for i in range(20):
                a = i * TWO_PI / 20.0
                self._put(fb, 120 + math.cos(a) * r, 72 + math.sin(a) * r * 0.6, C_GOLD)

    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            if len(self.sticks) >= 5:
                self.sticks.pop(0)     # 最老的先燃尽
            free = [s for s in SLOTS if s not in [st[0] for st in self.sticks]]
            x = free[0] if free else SLOTS[len(self.sticks) % 3]
            self._add_stick(x, 36.0 + random.uniform(0, 8))
        elif t == "tap":
            self.ripple = 1.0
            self.boost = 1.5
        elif t == "reset":
            self.sticks = []
            self.ripple = 0.0
            self.boost = 0.0

    def state(self):
        return {"theme": "incense", "master": 1 if self.master is not None else 0,
                "sticks": len(self.sticks), "smoke": sum(len(st[3]) for st in self.sticks)}
