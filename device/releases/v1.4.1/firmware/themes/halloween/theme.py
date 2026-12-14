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


def quad(p0, p1, p2, n=4):
    """二次贝塞尔采样（主题自带，不依赖 PC 端烘焙库）"""
    out = []
    for i in range(n + 1):
        t = i / float(n)
        u = 1 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out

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
        self.c_grave = cv.rgb(178, 132, 255)   # 墓碑改紫霓虹（评审：灰实线在霓虹风里发脏）
        self.c_owl = cv.rgb(255, 176, 60)
        self.c_dry = cv.rgb(120, 96, 78)      # 枯树（灰褐）
        self.c_dirt = cv.rgb(74, 62, 52)      # 土堆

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
        for x in (22, 96, 142, 176, 210):
            self.graves.append([x, random.uniform(-0.12, 0.12)])
        self.mounds = [52, 120, 168, 196]     # 土堆
        # 枯树（左侧主体）：主干弯曲 + 枯枝，树上挂南瓜、站蝙蝠
        self.tree_x = 62
        self.tree_base = GROUND - 2
        self.tree_h = 98
        self.tree_pkn = (self.tree_x + 16, self.tree_base - 64)    # 挂着的南瓜
        self.tree_bat = (self.tree_x - 22, self.tree_base - 80)    # 站在枝头的蝙蝠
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
        # 弯月（右上，C 形月牙 + 光晕）——圆月加环形山会被看成"脸"，改纯弯月
        mx0, my0 = self.moon_x, self.moon_y
        cv.glow(mx0 + 4, my0, self.c_moon, cv.tint(self.c_moon, 0.35))
        # 外弧：右半圆（从 -70° 到 +70°）
        prev = None
        for deg in range(-75, 76, 6):
            a = math.radians(deg)
            px = mx0 + int(math.cos(a) * 14)
            py = my0 + int(math.sin(a) * 14)
            if prev:
                cv.line(prev[0], prev[1], px, py, self.c_moon)
            prev = (px, py)
        # 内弧：小圆偏移，形成月牙缺口（左凸）
        prev = None
        for deg in range(-70, 71, 6):
            a = math.radians(deg)
            px = mx0 + 7 + int(math.cos(a) * 12)
            py = my0 + int(math.sin(a) * 12)
            if prev:
                cv.line(prev[0], prev[1], px, py, cv.tint(self.c_moon, 0.55))
            prev = (px, py)

        # 地面线
        for x in range(0, w, 4):
            y = GROUND + int(1.2 * math.sin(x * 0.06 + 1.5))
            cv.px(x, y, self.c_ground)
            cv.px(x + 1, y, self.c_ground)
            cv.px(x, y + 1, cv.tint(self.c_ground, 0.45))

        # 土堆（先画，垫在碑后）
        for mx in self.mounds:
            for dx in range(-9, 10):
                dy = int((1 - (dx * dx) / 81.0) * 4)
                cv.px(mx + dx, GROUND - dy, self.c_dirt)
                cv.px(mx + dx, GROUND - dy + 1, cv.tint(self.c_dirt, 0.6))

        # 枯树（弯曲主干 + 枯枝 + 分叉）
        self.dead_tree(cv)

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
            # 树上挂件（南瓜/蝙蝠）最后画，保证在枯树前面
            self.draw_on_tree(cv)

    def dead_tree(self, cv):
        """枯树：弯曲主干（2px）+ 5 根枯枝（分段弯折 + 末端分叉）"""
        c = self.c_dry
        cx, by, h = self.tree_x, self.tree_base, self.tree_h
        # 主干：控制点 → 贝塞尔平滑成 2px 粗线
        ctrl = [(cx, by), (cx - 5, by - h * 0.30), (cx - 8, by - h * 0.55),
                (cx - 3, by - h * 0.78), (cx + 4, by - h)]
        trunk = []
        for i in range(len(ctrl) - 1):
            mid = ((ctrl[i][0] + ctrl[i + 1][0]) * 0.5, (ctrl[i][1] + ctrl[i + 1][1]) * 0.5)
            seg = quad(ctrl[i], mid, ctrl[i + 1], 4)
            trunk += seg[:-1] if i < len(ctrl) - 2 else seg
        for i in range(1, len(trunk)):
            x0, y0 = int(trunk[i - 1][0]), int(trunk[i - 1][1])
            x1, y1 = int(trunk[i][0]), int(trunk[i][1])
            cv.line(x0, y0, x1, y1, c)
            cv.line(x0 + 1, y0, x1 + 1, y1, c)
        # 枯枝：从主干不同高度伸出，弯折向上，末端分叉
        for tp, d, ln, up, seg in ((0.30, -1, 20, 15, 2), (0.46, 1, 22, 17, 2),
                                   (0.60, -1, 17, 13, 2), (0.74, 1, 14, 11, 1),
                                   (0.86, -1, 11, 9, 1)):
            idx = int(tp * (len(trunk) - 1))
            x, y = trunk[idx]
            for s_i in range(seg):
                nx = x + d * ln * (0.62 if s_i == 0 else 0.42)
                ny = y - up * (0.72 if s_i == 0 else 0.34)
                cv.line(int(x), int(y), int(nx), int(ny), c)
                x, y = nx, ny
            # 枝尖两根小叉
            cv.line(int(x), int(y), int(x + d * 4), int(y - 3), c)
            cv.line(int(x), int(y), int(x + d * 2), int(y - 6), c)

    def draw_on_tree(self, cv):
        """树上挂件：挂着南瓜灯 + 枝头站蝙蝠（精灵）"""
        if not (self.spr and self.idx):
            return
        mv = memoryview(self.spr)
        # 挂南瓜（微微摆动）
        px, py = self.tree_pkn
        sw = int(math.sin(self.t * 1.6) * 1.2)
        info = self.idx.get("pkn_1_%d" % (int(self.t * 2) % 2))
        if info:
            w2, h2, off, bx2, by2 = info
            sx = px - w2 // 2 + sw
            sy = py - h2 // 2
            if 0 <= sx and sx + w2 <= cv.w and 0 <= sy and sy + h2 <= 240:
                for r in range(h2):
                    _fast_blit_alpha(cv.buf, (sy + r) * cv.w * 2 + sx * 2, mv,
                                     off + r * w2 * 2, w2, 0)
        # 枝头站蝙蝠（小幅扇翅）
        bx, by = self.tree_bat
        info = self.idx.get("bat_1_%d" % (int(self.t * 5) % 6))
        if info:
            w2, h2, off, bx2, by2 = info
            sx = bx - w2 // 2
            sy = by - h2 // 2
            if 0 <= sx and sx + w2 <= cv.w and 0 <= sy and sy + h2 <= 240:
                for r in range(h2):
                    _fast_blit_alpha(cv.buf, (sy + r) * cv.w * 2 + sx * 2, mv,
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
