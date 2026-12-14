# -*- coding: utf-8 -*-
# themes/fireworks/theme.py —— 春节烟花主题
#
# 只依赖标准 math/random 和 api 提供的画布，不碰屏幕、网络、文件。
# 表现：黑底上升的引信光点 → 空中开花 → 粒子带重力下坠并逐级变暗（模拟熄灭）。

import math
import random


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0

    def setup(self, cfg):
        cv = self.cv
        self.density = cfg.get("density", 3)      # 1-6 每秒发射概率
        self.size = cfg.get("size", 22)           # 12-40 每朵粒子数
        self.gravity = 0.12

        bases = [
            (255, 82, 82), (255, 166, 68), (255, 232, 92),
            (124, 255, 140), (96, 196, 255), (206, 128, 255),
            (255, 128, 200), (255, 255, 255),
        ]
        # 每个基色预生成 4 级亮度阶梯（熄灭用），避免每帧算子像素
        self.ladder = []
        for (r, g, b) in bases:
            self.ladder.append([
                cv.rgb(r, g, b),
                cv.rgb(r * 3 // 4, g * 3 // 4, b * 3 // 4),
                cv.rgb(r // 2, g // 2, b // 2),
                cv.rgb(r // 4, g // 4, b // 4),
            ])
        self.rockets = []
        self.parts = []
        self.flashes = []
        self.cool = 0
        self.trail = cfg.get("trail", 1)
        # 开场就先放两朵，第一秒就有内容
        for _ in range(2):
            self.spawn()
            self.rockets[-1][1] = float(random.randint(120, 190))

    # ---------------- 逻辑 ----------------
    def spawn(self, big=False):
        cv = self.cv
        x = random.randint(24, cv.w - 24)
        self.rockets.append([
            float(x), float(cv.h - 2),
            random.uniform(-7.2, -5.4),            # 初速
            random.randrange(len(self.ladder)),
            random.randint(46, 132),               # 爆炸高度
            big,
        ])

    def burst(self, x, y, ci, big=False):
        n = self.size * (2 if big else 1)
        for i in range(n):
            a = 6.28318 * i / n + random.uniform(-0.12, 0.12)
            sp = random.uniform(0.5, 2.6) * (1.3 if big else 1.0)
            life = random.uniform(0.7, 1.0)
            self.parts.append([
                x, y, math.cos(a) * sp, math.sin(a) * sp,
                ci, life, life,
            ])
        self.flashes.append([x, y, 4 if big else 3])

    def update(self, dt):
        k = dt / 40.0                       # 以 25fps 为基准的时间步
        if k <= 0:
            k = 1.0
        if k > 3:
            k = 3.0
        self.t += k

        # 引信上升
        for r in self.rockets[:]:
            r[1] += r[2] * k
            r[2] += 0.055 * k               # 逐渐减速
            if r[1] <= r[4] or r[2] >= -0.35:
                self.rockets.remove(r)
                self.burst(r[0], r[1], r[3], r[5])

        # 粒子
        g = self.gravity * k
        drag = 1 - 0.028 * k
        for p in self.parts[:]:
            p[2] *= drag
            p[3] = p[3] * drag + g
            p[0] += p[2] * k
            p[1] += p[3] * k
            p[5] -= 0.024 * k
            if p[5] <= 0:
                self.parts.remove(p)

        for f in self.flashes[:]:
            f[2] -= k
            if f[2] <= 0:
                self.flashes.remove(f)

        # 自动发射
        self.cool -= k
        if self.cool <= 0 and len(self.rockets) < 4:
            if random.random() < self.density / 6.0:
                self.spawn(random.random() < 0.18)
            self.cool = 1

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        # 引信：亮头 + 拖尾
        for r in self.rockets:
            ci = r[3]
            x = int(r[0]); y = int(r[1])
            cv.glow(x, y, self.ladder[ci][0], cv.tint(self.ladder[ci][3], 1))
            if self.trail:
                cv.px(x, y + 1, self.ladder[ci][2])
                cv.px(x, y + 2, self.ladder[ci][3])

        # 开花的白闪
        for f in self.flashes:
            cv.circle(int(f[0]), int(f[1]), int(f[2]) + 2, cv.rgb(90, 90, 100))

        # 粒子：亮核 2px + 拖尾，才不像灰尘
        for p in self.parts:
            f = p[5] / p[6]
            idx = int((1 - f) * 3.99)
            if idx > 3: idx = 3
            lad = self.ladder[p[4]]
            c = lad[idx]
            x = int(p[0]); y = int(p[1])
            cv.px(x, y, c)
            if f > 0.5:
                cv.px(x + 1, y, c)
                cv.px(x, y + 1, c)
            if self.trail:
                tx = int(p[0] - p[2]); ty = int(p[1] - p[3])
                cv.px(tx, ty, lad[3 if idx == 0 else idx - 1])

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "launch":
            self.spawn(True)
        elif t == "burst":
            self.burst(self.cv.w // 2, self.cv.h // 3, random.randrange(len(self.ladder)), True)

    def state(self):
        return {"rockets": len(self.rockets), "parts": len(self.parts)}

    def teardown(self):
        self.rockets = []
        self.parts = []
        self.flashes = []
