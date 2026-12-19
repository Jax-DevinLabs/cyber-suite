# -*- coding: utf-8 -*-
# themes/dunhuang_shrine/theme.py —— 敦煌佛龛 B 方案（分层合成：佛特写 + 香炉前景）
#
# 老板 2026.12.19 拍板重新设计：竖排两元素必然画成窄条（两侧全空）→ 改分层：
#   层1 buddha.bin   佛陀全身像 120×171（烘焙期缩0.75，上移摆放 x60 y2）
#   层2 burner.bin   香炉 48×42（正中央贴底 x96 y185，与佛像不重叠）
#   层3 程序化        香/香头/青烟/叩拜涟漪（只在动态区）
# 保真：所有层屏幕字节 == bin 字节（1:1）；缩放只在烘焙期一次性完成。
# 构图：佛全身像上部居中（x60 y2，底173），香炉正中央贴底（x96 y185，顶185）——两者不重叠。
# 互动：默认三炷香燃；feed 添香(≤5)；tap 叩拜；reset 熄香。

import math
import random

W = H = 240
TWO_PI = 6.28318530718
FRAME = W * H * 2
FX, FY, FW, FH = 82, 2, 76, 163        # 吕洞宾全身像（上部居中）
BX, BY, BW, BH = 96, 189, 48, 51      # 道教八卦炉（正中央贴底）
MOUTH = 13                              # 炉口在香炉精灵内的 y
# 动态区：香炉上方通道（香身/青烟/涟漪），香短 20px
DX0, DY0, DX1, DY1 = 90, 180, 150, 208
SLOTS = (112, 120, 128)
BURN_Y = BY + MOUTH

C_STICK = 0xC020        # 香身红（RGB≈192,1,0）
C_EMBER = 0xFFE0        # 香头亮金
C_EMBER_D = 0xC800
C_SMOKE = 0xE71C        # 灰烟亮灰白（RGB≈231,225,225）——加强可见度
C_SMOKE_D = 0xAD55      # 灰烟中灰
C_GOLD = 0xFE6A         # 金
C_HALO = 0xFE6A


# 连续强度光晕加色：板端 viper 快路，PC Python 兜底
try:
    import micropython

    @micropython.viper
    def _glow_add(fb, glow, k: int):
        """fb += glow * k/256，封顶加色；只处理 glow 非黑像素。"""
        pd = ptr8(fb); ps = ptr8(glow)
        n = int(len(fb))
        i = 0
        while i < n:
            gh = ps[i]; gl = ps[i + 1]
            if gh or gl:
                v = (gh << 8) | gl
                r = (((v >> 11) & 31) * k) >> 8
                g = (((v >> 5) & 63) * k) >> 8
                b = ((v & 31) * k) >> 8
                d = ((pd[i] << 8) | pd[i + 1]) + ((r << 11) | (g << 5) | b)
                dr = (d >> 11) & 31; dg = (d >> 5) & 63; db = d & 31
                if dr > 27: dr = 27
                if dg > 58: dg = 58
                if db > 24: db = 24
                q = (dr << 11) | (dg << 5) | db
                pd[i] = q >> 8; pd[i + 1] = q & 0xFF
            i += 2

    def glow_k(k_float):
        return int(k_float * 256)
except ImportError:
    def _glow_add(fb, glow, k):
        n = len(fb); i = 0
        while i < n:
            gh = glow[i]; gl = glow[i + 1]
            if gh or gl:
                v = (gh << 8) | gl
                r = int(((v >> 11) & 31) * k)
                g = int(((v >> 5) & 63) * k)
                b = int((v & 31) * k)
                d = ((fb[i] << 8) | fb[i + 1]) + ((r << 11) | (g << 5) | b)
                dr = (d >> 11) & 31; dg = (d >> 5) & 63; db = d & 31
                if dr > 27: dr = 27
                if dg > 58: dg = 58
                if db > 24: db = 24
                q = (dr << 11) | (dg << 5) | db
                fb[i] = q >> 8; fb[i + 1] = q & 0xFF
            i += 2
    def glow_k(k_float):
        return k_float

class Theme:
    no_clear = True

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0
        self.sticks = []
        self.ripple = 0.0
        self.boost = 0.0
        self.bless = 0.0
        self.special = 0.0
        self.speed = 1.0

    def setup(self, cfg):
        self.t = 0.0
        self.ripple = 0.0
        self.boost = 0.0
        self.bless = 0.0
        self.special = 0.0
        self.speed = max(0.0, min(4.0, float(cfg.get("burnSpeed", 100) or 100))) / 100.0
        self.static = None      # 预合成整帧（佛+炉），draw 一次整片拷贝
        self.glow = None        # 神像贴身光晕蒙版（连续强度呼吸，香炉无光）
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _sf = bytearray(FRAME)
            _f = open(_d + "/static.bin", "rb")
            _n = _f.readinto(_sf); _f.close()
            if _n == FRAME:
                self.static = _sf
            _gf = bytearray(FRAME)
            _fg = open(_d + "/glow.bin", "rb")
            _ng = _fg.readinto(_gf); _fg.close()
            if _ng == FRAME:
                self.glow = _gf
        except Exception:
            pass
        if self.static is None:
            print("[taoist] static frame missing -> blank fallback")
        self.sticks = []
        for i in range(3):
            self._add_stick(SLOTS[i], 18.0 + i * 1.5)
        random.seed(31)

    def _add_stick(self, x, length):
        smoke = []
        for i in range(12):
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
            # 香不消失：燃到很短自动续上一炷（老板要画面永远有香，跟参考图一致）
            if st[1] < 3.0:
                st[1] = 18.0 + random.uniform(0, 3)
            head_y = BURN_Y - st[1]
            for p in st[3]:
                p[1] = head_y
                p[2] += dt * (10.0 + 5.0 * p[3]) * k
                if p[2] > 16.0:
                    p[2] = 0.0
                    p[0] = st[0] + random.uniform(-1, 1)
                    p[4] = random.uniform(0, TWO_PI)
                p[0] += math.sin(self.t * 1.3 * k + p[4] + p[2] * 0.08) * dt * 5.0 * k
        if self.ripple > 0.0:
            self.ripple -= dt * 0.9
        if self.boost > 0.0:
            self.boost -= dt * 0.5
        if self.bless > 0.0:
            self.bless -= dt * 0.45
        if self.special > 0.0:
            self.special -= dt * 0.32

    def _put_dyn(self, fb, x, y, c):
        xi = int(x); yi = int(y)
        if xi < DX0 or xi > DX1 or yi < DY0 or yi > DY1:
            return
        i = (yi * W + xi) * 2
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def _put_black(self, fb, x, y, c):
        """只在合成静态帧的黑区写像素（佛光粒子，主体字节不动）。"""
        xi = int(x); yi = int(y)
        if xi < 0 or xi >= W or yi < 0 or yi >= H:
            return
        i = (yi * W + xi) * 2
        if self.static[i] or self.static[i + 1]:
            return
        fb[i] = c >> 8
        fb[i + 1] = c & 0xFF

    def draw(self, cv):
        fb = cv.buf
        if self.static is None:
            cv.clear(0)
            return
        # 神像贴身光晕：连续 sin 强度呼吸（无 8 帧跳变）；香炉无光
        fb[:] = self.static
        if self.glow is not None:
            breath = 0.55 + 0.45 * math.sin(self.t * 2.2 * self.speed * TWO_PI / 3.0)
            if self.boost > 0.0:
                breath = min(1.0, breath + 0.35 * self.boost)
            _glow_add(fb, self.glow, glow_k(breath))
        # 层3：香（香炉已合成进 static）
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
                # 3×3 灰色柔团（烟更明显）
                self._put_dyn(fb, p[0], sy, C_SMOKE)
                self._put_dyn(fb, p[0] + 1, sy, C_SMOKE)
                self._put_dyn(fb, p[0] - 1, sy, C_SMOKE_D)
                self._put_dyn(fb, p[0] + 1, sy + 1, C_SMOKE_D)
                self._put_dyn(fb, p[0], sy + 1, C_SMOKE_D)
                self._put_dyn(fb, p[0], sy - 1, C_SMOKE_D)
        if self.ripple > 0.0:
            r = (1.0 - self.ripple) * 8.0
            for i in range(16):
                a = i * TWO_PI / 16.0
                self._put_dyn(fb, 120 + math.cos(a) * r, BURN_Y + math.sin(a) * r * 0.4, C_GOLD)
        # 祈福：太上老君周围金色光点扩散上升（控制台「祈福」按钮）
        if self.bless > 0.0:
            import math as _m
            n = int(self.bless * 24.0)
            for i in range(n):
                a = i * 2.39996 + self.t * 0.6   # 黄金角螺旋分布
                rad = 20.0 + (1.0 - self.bless) * 70.0 + (i % 3) * 6.0
                bx = 120 + _m.cos(a) * rad
                by = 92 + _m.sin(a) * rad * 0.85 - (1.0 - self.bless) * 20.0
                xi = int(bx); yi = int(by)
                if 0 <= xi < W and 0 <= yi < H:
                    j = (yi * W + xi) * 2
                    if not (fb[j] or fb[j + 1]):
                        fb[j] = C_GOLD >> 8; fb[j + 1] = C_GOLD & 0xFF

        # 炼丹：丹炉口金色光柱+上升光粒（控制台「炼丹」）
        if self.special > 0.0:
            for i in range(24):
                a = i * 2.39996 + self.t * 2.0
                rad = 3.0 + (1.0 - self.special) * 22.0
                px = int(120 + math.cos(a) * rad)
                py = int(BURN_Y - (1.0 - self.special) * 46.0)
                if 0 <= px < W and 0 <= py < H:
                    j = (py * W + px) * 2
                    if not fb[j] and not fb[j + 1]:
                        fb[j] = C_GOLD >> 8; fb[j + 1] = C_GOLD & 0xFF

    def command(self, cmd):
        t = cmd.get("t")
        # 烧香（兼容 feed / incense）：添一炷香、香火转旺
        if t in ("feed", "incense"):
            if len(self.sticks) >= 5:
                self.sticks.pop(0)
            free = [s for s in SLOTS if s not in [st[0] for st in self.sticks]]
            x = free[0] if free else SLOTS[len(self.sticks) % 3]
            self._add_stick(x, 18.0 + random.uniform(0, 4))
            self.boost = 2.0
        # 祈福（兼容 tap / bless）：金色光点扩散 + 香火旺
        elif t in ("tap", "bless"):
            self.ripple = 1.0
            self.bless = 1.0
            self.boost = 2.0
        elif t == "alchemy":
            self.special = 1.0
            self.boost = 2.0
        elif t == "reset":
            self.sticks = []
            self.ripple = 0.0
            self.boost = 0.0
            self.bless = 0.0
            self.special = 0.0

    def state(self):
        return {"theme": "taoist", "static": 1 if self.static is not None else 0,
                "sticks": len(self.sticks)}
