# -*- coding: utf-8 -*-
# themes/fireworks/theme.py —— 春节烟花主题
#
# 黑底：放射线大烟花（长射线+火花点+重力下坠）+ 两侧红灯笼（春节符号）
# 只依赖 math/random 和 api 画布，不碰屏幕/网络/文件。

import math
import random


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0

    def setup(self, cfg):
        cv = self.cv
        self.density = cfg.get("density", 3)
        self.size = cfg.get("size", 20)
        self.gravity = 0.12
        self.trail = cfg.get("trail", 1)

        bases = [
            (255, 82, 82), (255, 166, 68), (255, 232, 92),
            (124, 255, 140), (96, 196, 255), (206, 128, 255),
            (255, 128, 200), (255, 255, 255),
        ]
        self.ladder = []
        for (r, g, b) in bases:
            self.ladder.append([
                cv.rgb(r, g, b),
                cv.rgb(r * 3 // 4, g * 3 // 4, b * 3 // 4),
                cv.rgb(r // 2, g // 2, b // 2),
                cv.rgb(r // 4, g // 4, b // 4),
            ])
        self.c_red = cv.rgb(255, 64, 64)
        self.c_red_d = cv.rgb(140, 30, 30)
        self.c_gold = cv.rgb(255, 214, 90)
        self.c_gold_d = cv.rgb(120, 90, 30)

        self.rockets = []
        self.parts = []       # 火花点
        self.rays = []        # 放射线 [x,y,角度,长度,颜色idx,life,maxlife]
        self.flashes = []
        self.cool = 0

        # 灯笼：两侧挂饰（静态画，春节符号）
        self.lanterns = [
            [26.0, 46.0, 0.0],      # x, y, 摆动相位
            [cv.w - 26.0, 58.0, 1.6],
        ]
        # 开场先铺 3 朵（不同高度/颜色），第一帧就满
        for i in range(3):
            self.spawn()
            self.rockets[-1][1] = float(random.randint(70 + i * 30, 120 + i * 30))
        # 直接预爆两朵放射线烟花，避免开场空窗
        self.burst(70, 76, 0, True)
        self.burst(cv.w - 68, 108, 2, True)

    # ---------------- 逻辑 ----------------
    def spawn(self, big=False):
        cv = self.cv
        x = random.randint(24, cv.w - 24)
        self.rockets.append([
            float(x), float(cv.h - 2),
            random.uniform(-7.2, -5.4),
            random.randrange(len(self.ladder)),
            random.randint(44, 120),
            big,
        ])

    def burst(self, x, y, ci, big=False):
        n = self.size * (2 if big else 1)
        # 火花点
        for i in range(n):
            a = 6.28318 * i / n + random.uniform(-0.12, 0.12)
            sp = random.uniform(0.9, 3.6) * (1.4 if big else 1.0)
            life = random.uniform(0.7, 1.0)
            self.parts.append([
                x, y, math.cos(a) * sp, math.sin(a) * sp,
                ci, life, life,
            ])
        # 放射线：从中心向外的长射线（烟花"骨架"）
        nr = (9 if big else 6)
        for i in range(nr):
            a = 6.28318 * i / nr + random.uniform(-0.05, 0.05)
            ln = random.uniform(16, 30) if big else random.uniform(10, 20)
            life = random.uniform(15, 24)
            self.rays.append([x, y, a, ln, ci, life, life])
        # 硬上限：避免连发时粒子/射线暴涨压帧率
        if len(self.parts) > 160:
            del self.parts[:len(self.parts) - 160]
        if len(self.rays) > 70:
            del self.rays[:len(self.rays) - 70]
        self.flashes.append([x, y, 5 if big else 3])

    def update(self, dt):
        k = dt / 40.0
        if k <= 0:
            k = 1.0
        if k > 3:
            k = 3.0
        self.t += k

        # 灯笼轻摆
        for la in self.lanterns:
            la[2] += 0.04 * k

        # 引信上升
        for r in self.rockets[:]:
            r[1] += r[2] * k
            r[2] += 0.055 * k
            if r[1] <= r[4] or r[2] >= -0.35:
                self.rockets.remove(r)
                self.burst(r[0], r[1], r[3], r[5])

        # 火花点（带重力）
        g = self.gravity * k
        drag = 1 - 0.028 * k
        for p in self.parts[:]:
            p[2] *= drag
            p[3] = p[3] * drag + g
            p[0] += p[2] * k
            p[1] += p[3] * k
            p[5] -= 0.026 * k
            if p[5] <= 0:
                self.parts.remove(p)

        # 放射线（向内收缩熄灭）
        for ray in self.rays[:]:
            ray[3] -= 0.45 * k
            ray[5] -= k
            if ray[3] <= 0 or ray[5] <= 0:
                self.rays.remove(ray)

        for f in self.flashes[:]:
            f[2] -= k
            if f[2] <= 0:
                self.flashes.remove(f)

        # 自动发射：提高频率（原 density/6 太稀）
        self.cool -= k
        if self.cool <= 0 and len(self.rockets) < 5:
            if random.random() < 0.28 + self.density * 0.10:
                self.spawn(random.random() < 0.25)
            self.cool = 1

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        # 灯笼（先画，做背景挂饰）
        for la in self.lanterns:
            self.draw_lantern(cv, int(la[0] + math.sin(la[2]) * 2), int(la[1]))

        # 放射线（烟花骨架）
        for ray in self.rays:
            x, y, a, ln, ci, life, mx = ray
            f = life / mx
            lad = self.ladder[ci]
            c = lad[0] if f > 0.55 else lad[min(2, int((1 - f) * 3))]
            ex = int(x + math.cos(a) * ln)
            ey = int(y + math.sin(a) * ln)
            cv.line(int(x), int(y), ex, ey, c)
            # 射线末端火花
            if f > 0.35:
                cv.px(ex, ey, lad[0])

        # 引信：亮头 + 拖尾
        for r in self.rockets:
            ci = r[3]
            x = int(r[0]); y = int(r[1])
            cv.glow(x, y, self.ladder[ci][0], cv.tint(self.ladder[ci][3], 1))
            if self.trail:
                cv.px(x, y + 1, self.ladder[ci][2])
                cv.px(x, y + 2, self.ladder[ci][3])

        # 开花的白闪（提亮）
        for f in self.flashes:
            fx, fy, fr = int(f[0]), int(f[1]), int(f[2])
            fl = cv.rgb(150, 150, 165)
            cv.px(fx, fy, fl)
            for d in range(2, fr + 3, 2):
                cv.px(fx - d, fy, fl); cv.px(fx + d, fy, fl)
                cv.px(fx, fy - d, fl); cv.px(fx, fy + d, fl)

        # 火花点
        for p in self.parts:
            f = p[5] / p[6]
            idx = int((1 - f) * 3.99)
            if idx > 3:
                idx = 3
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

    def draw_lantern(self, cv, x, y):
        """红灯笼：挂绳 + 椭圆红灯身 + 金色顶盖/流苏（春节符号）"""
        # 挂绳
        cv.line(x, 0, x, y - 12, cv.tint(self.c_gold, 0.6))
        # 顶盖
        cv.hline(x - 4, y - 12, 9, self.c_gold)
        # 灯笼身（椭圆轮廓，红色）
        cv.circle(x, y, 9, self.c_red)
        cv.circle(x, y, 8, self.c_red)
        # 竖向金线（灯笼骨架）
        cv.vline(x - 4, y - 7, 14, self.c_gold_d)
        cv.vline(x + 4, y - 7, 14, self.c_gold_d)
        # 底部盖 + 流苏
        cv.hline(x - 4, y + 9, 9, self.c_gold)
        cv.vline(x, y + 10, 5, self.c_red)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "launch":
            self.spawn(True)
        elif t == "burst":
            self.burst(self.cv.w // 2, self.cv.h // 3,
                       random.randrange(len(self.ladder)), True)

    def state(self):
        return {"rockets": len(self.rockets), "parts": len(self.parts)}

    def teardown(self):
        self.rockets = []
        self.parts = []
        self.rays = []
        self.flashes = []
