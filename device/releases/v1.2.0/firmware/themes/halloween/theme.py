# -*- coding: utf-8 -*-
# themes/halloween/theme.py —— 万圣节：月亮 + 墓碑 + 南瓜灯 + 幽灵 + 蝙蝠
#
# 复用赛博鱼缸跑通的管线（tools/sprite_bake.py 烘焙 → 板子 _fast_blit_alpha）：
#   幽灵：圆头波浪下摆，6 相位；缓慢漂移 + 上下浮
#   蝙蝠：展翅锯齿膜，6 相位扇翅；中速巡游
#   南瓜灯：贴地左右滚，2 相位
#   墓碑：单帧静态，贴底
#
# 加主题 = 加目录：theme.json（actions）+ theme.py（class Theme）+ 烘焙产物 hw.bin

import math
import random

try:
    from core.canvas import _fast_blit_alpha
except Exception:
    _fast_blit_alpha = None

GROUND = 222


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0

    def setup(self, cfg):
        cv = self.cv
        self.c_moon = cv.rgb(255, 246, 205)
        self.c_ground = cv.rgb(96, 84, 112)
        self.c_grave = cv.rgb(140, 150, 170)
        self.c_owl = cv.rgb(255, 176, 60)

        self.spr = None
        self.idx = None
        try:
            from hw_index import SPRITES, SPR_SIZE
            self.idx = SPRITES
            d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            f = open(d + "/hw.bin", "rb")
            self.spr = bytearray(SPR_SIZE)
            f.readinto(self.spr)
            f.close()
        except Exception:
            pass

        random.seed(7)
        self.graves = []
        for x in (26, 66, 118, 166, 206):
            self.graves.append([x, random.uniform(-0.12, 0.12)])
        self.moon_x = 196
        self.moon_y = 46
        self.reset()

    def reset(self):
        random.seed(11)
        self.creatures = []
        for kind, x, y in (("gho", 60, 90), ("gho", 150, 140),
                           ("bat", 90, 60), ("bat", 180, 80),
                           ("pkn", 92, GROUND - 2)):
            self.creatures.append(self._new(kind, x, y))

    def _new(self, kind, x, y):
        c = [kind, float(x), float(y), 1 if random.random() < 0.5 else -1,
             random.uniform(0, 6), random.uniform(0.8, 2.2)]
        return c

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        cv = self.cv
        for c in self.creatures:
            kind, x, y, d, ph, sp = c[0], c[1], c[2], c[3], c[4], c[5]
            if kind == "bat":
                # 蝙蝠：左右巡游 + 上下起伏 + 相位快（扇翅）
                c[1] += d * sp * 1.5 * k
                c[2] += math.sin(self.t * 1.3 + ph) * 0.9 * k
                if c[1] < 18:
                    c[1] = 18; c[3] = 1
                elif c[1] > cv.w - 18:
                    c[1] = cv.w - 18; c[3] = -1
                if c[2] < 40:
                    c[2] = 40
                elif c[2] > 140:
                    c[2] = 140
            elif kind == "gho":
                # 幽灵：缓慢漂移 + 上下浮
                c[1] += d * sp * 0.5 * k
                c[2] += math.sin(self.t * 0.9 + ph) * 0.7 * k
                if c[1] < 20:
                    c[1] = 20; c[3] = 1
                elif c[1] > cv.w - 20:
                    c[1] = cv.w - 20; c[3] = -1
                if c[2] < 55:
                    c[2] = 55
                elif c[2] > 190:
                    c[2] = 190
            else:
                # 南瓜：贴地左右滚
                c[1] += d * sp * 0.6 * k
                c[2] = GROUND - 2
                if c[1] < 22:
                    c[1] = 22; c[3] = 1
                elif c[1] > cv.w - 22:
                    c[1] = cv.w - 22; c[3] = -1

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        w = cv.w
        # 月亮（右上，圆 + 光晕）
        cv.glow(self.moon_x, self.moon_y, self.c_moon, cv.tint(self.c_moon, 0.35))
        cv.circle(self.moon_x, self.moon_y, 17, self.c_moon)
        cv.circle(self.moon_x, self.moon_y, 16, self.c_moon)
        # 月面环形山（小圆）
        cv.circle(self.moon_x - 5, self.moon_y - 4, 3, cv.tint(self.c_moon, 0.55))
        cv.circle(self.moon_x + 6, self.moon_y + 5, 2, cv.tint(self.c_moon, 0.55))

        # 地面线
        for x in range(0, w, 4):
            y = GROUND + int(1.2 * math.sin(x * 0.06 + 1.5))
            cv.px(x, y, self.c_ground)
            cv.px(x + 1, y, self.c_ground)
            cv.px(x, y + 1, cv.tint(self.c_ground, 0.45))

        # 墓碑（贴地，逐个 blit）
        if self.spr and self.idx:
            info = self.idx.get("grv_1_0")
            if info:
                w2, h2, off, bx2, by2 = info
                for gx, tilt in self.graves:
                    px = int(gx) - w2 // 2
                    py = GROUND - h2 + 2
                    if 0 <= px and px + w2 <= w and py >= 0:
                        mv = memoryview(self.spr)
                        for r in range(h2):
                            _fast_blit_alpha(cv.buf, (py + r) * w * 2 + px * 2, mv,
                                             off + r * w2 * 2, w2, 0)

        # 生物（按 y 排序 → 远的先画）
        if self.spr and self.idx:
            mv = memoryview(self.spr)
            order = sorted(self.creatures, key=lambda c: c[2])
            for c in order:
                kind, x, y, d, ph = c[0], c[1], c[2], c[3], c[4]
                nph = 2 if kind == "pkn" else 6
                idx = int(ph + self.t * (7.0 if kind == "bat" else 3.5)) % nph
                mirror = 1 if d > 0 else -1
                key = "%s_%d_%d" % (kind, mirror, idx)
                info = self.idx.get(key)
                if not info:
                    continue
                w2, h2, off, bx2, by2 = info
                px = int(x) - w2 // 2
                py = int(y) - h2 // 2
                if px < 0 or py < 0 or px + w2 > w or py + h2 > 240:
                    continue
                for r in range(h2):
                    _fast_blit_alpha(cv.buf, (py + r) * w * 2 + px * 2, mv,
                                     off + r * w2 * 2, w2, 0)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "add":
            kind = cmd.get("kind") or "gho"
            if kind not in ("gho", "bat", "pkn"):
                return
            if len(self.creatures) >= 14:
                return
            x = random.uniform(30, self.cv.w - 30)
            y = GROUND - 2 if kind == "pkn" else random.uniform(55, 150)
            self.creatures.append(self._new(kind, x, y))
        elif t == "reset":
            self.reset()

    def state(self):
        return {"count": len(self.creatures)}

    def teardown(self):
        self.creatures = []
