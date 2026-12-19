# -*- coding: utf-8 -*-
# themes/dunhuang_shrine/theme.py —— 敦煌佛龛 B 方案（分层合成：佛特写 + 香炉前景）
#
# 老板 2026.12.19 拍板重新设计：竖排两元素必然画成窄条（两侧全空）→ 改分层：
#   层1 bg.bin       佛陀半身特写 240×240 整帧（1:1，黑=0）
#   层2 burner.bin   香炉前景 90×78（烘焙期从母版缩好，运行时 1:1 blit）
#   层3 程序化        香/香头/青烟/叩拜涟漪（只在动态区）
# 保真：所有层屏幕字节 == bin 字节（1:1）；缩放只在烘焙期一次性完成。
# 构图：佛全身像（头顶~莲座完整）居中占主画面，香炉前景缩到右下角（x176 y196），避开莲座不遮佛。
# 互动：默认三炷香燃；feed 添香(≤5)；tap 叩拜；reset 熄香。

import math
import random

W = H = 240
TWO_PI = 6.28318530718
FRAME = W * H * 2
BX, BY, BW, BH = 176, 196, 48, 42     # 香炉摆放（右下角前景，避开佛莲座）
MOUTH = 6                               # 炉口在香炉精灵内的 y
# 动态区：香炉上方通道（香身/青烟/涟漪），香短 20px
DX0, DY0, DX1, DY1 = 182, 178, 218, 208
SLOTS = (190, 200, 210)
BURN_Y = BY + MOUTH

C_STICK = 0x9820        # 香身赭红
C_EMBER = 0xFFE0        # 香头亮金
C_EMBER_D = 0xC800
C_SMOKE = 0xC7FF        # 青烟亮白青
C_SMOKE_D = 0x8D76
C_GOLD = 0xFE6A         # 金
C_HALO = 0xFE6A


class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.bg = None
        self.burner = None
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
        self.bg = None
        self.burner = None
        try:
            import json
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _b = bytearray(FRAME)
            _f = open(_d + "/bg.bin", "rb")
            _n = _f.readinto(_b); _f.close()
            if _n == FRAME:
                self.bg = _b
            _sz = json.load(open(_d + "/sizes.json"))
            bw, bh = _sz["burner"]
            _b2 = bytearray(bw * bh * 2)
            _f2 = open(_d + "/burner.bin", "rb")
            _n2 = _f2.readinto(_b2); _f2.close()
            if _n2 == bw * bh * 2:
                self.burner = (_b2, bw, bh)
        except Exception:
            pass
        if self.bg is None or self.burner is None:
            print("[shrine] layer bins missing -> vector fallback")
        self.sticks = []
        for i in range(3):
            self._add_stick(SLOTS[i], 8.0 + i * 1.5)
        random.seed(31)
        self.part = [[random.uniform(0, W), random.uniform(0, H),
                      random.uniform(0.3, 0.8), random.uniform(0, TWO_PI)] for _ in range(10)]

    def _add_stick(self, x, length):
        smoke = []
        for i in range(6):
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
            head_y = BURN_Y - st[1]
            for p in st[3]:
                p[1] = head_y
                p[2] += dt * (10.0 + 5.0 * p[3]) * k
                if p[2] > 18.0:
                    p[2] = 0.0
                    p[0] = st[0] + random.uniform(-1, 1)
                    p[4] = random.uniform(0, TWO_PI)
                p[0] += math.sin(self.t * 1.3 * k + p[4] + p[2] * 0.08) * dt * 5.0 * k
        self.sticks = [st for st in self.sticks if st[1] > 0.0]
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
        xi = int(x); yi = int(y)
        if xi < 0 or xi >= W or yi < 0 or yi >= H:
            return
        i = (yi * W + xi) * 2
        if self.bg[i] or self.bg[i + 1]:
            return
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        if self.bg is None or self.burner is None:
            cv.clear(0)
            return
        # 层1：佛陀整帧 1:1
        fb[:] = self.bg
        # 佛光粒子（只在佛陀层黑区）
        s = math.sin(self.t * 0.9 * self.speed)
        if s > 0.2:
            for i in range(18):
                a = i * TWO_PI / 18.0 + self.t * 0.05 * self.speed
                self._put_black(fb, 120 + math.cos(a) * 88, 110 + math.sin(a) * 88, C_HALO)
        for p in self.part:
            self._put_black(fb, p[0], p[1], C_HALO if p[2] > 0.55 else C_SMOKE_D)
        # 层2：香炉前景 1:1 blit（黑=透明）
        burn, bw, bh = self.burner
        for y in range(bh):
            sy = BY + y
            if sy < 0 or sy >= H:
                continue
            row = y * bw * 2
            for x in range(bw):
                sx = BX + x
                if sx < 0 or sx >= W:
                    continue
                i = row + x * 2
                if burn[i] or burn[i + 1]:
                    d = (sy * W + sx) * 2
                    fb[d] = burn[i]
                    fb[d + 1] = burn[i + 1]
        # 层3：香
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
        if self.ripple > 0.0:
            r = (1.0 - self.ripple) * 8.0
            for i in range(16):
                a = i * TWO_PI / 16.0
                self._put_dyn(fb, 200 + math.cos(a) * r, BURN_Y + math.sin(a) * r * 0.4, C_GOLD)

    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            if len(self.sticks) >= 5:
                self.sticks.pop(0)
            free = [s for s in SLOTS if s not in [st[0] for st in self.sticks]]
            x = free[0] if free else SLOTS[len(self.sticks) % 3]
            self._add_stick(x, 8.0 + random.uniform(0, 3))
        elif t == "tap":
            self.ripple = 1.0
            self.boost = 1.5
        elif t == "reset":
            self.sticks = []
            self.ripple = 0.0
            self.boost = 0.0

    def state(self):
        return {"theme": "dunhuang_shrine", "bg": 1 if self.bg is not None else 0,
                "burner": 1 if self.burner is not None else 0,
                "sticks": len(self.sticks)}
