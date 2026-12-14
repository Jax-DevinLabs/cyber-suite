# -*- coding: utf-8 -*-
# themes/winter/theme.py —— 冬季主题：飘雪 + 圣诞树 + 圣诞老人雪橇掠过
#
# 与烟花主题共用同一套 api，互不影响。这就是主题插件机制的意义。

import math
import random


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0

    def setup(self, cfg):
        cv = self.cv
        self.count = cfg.get("snow", 55)          # 20-90
        self.wind = cfg.get("wind", 1)            # 0-3
        self.santa_on = cfg.get("santa", 1)
        self.shake = 0

        self.c_snow = cv.rgb(230, 244, 255)
        self.c_snow2 = cv.rgb(120, 150, 180)
        self.c_tree = cv.rgb(40, 230, 120)
        self.c_tree_d = cv.rgb(10, 60, 34)
        self.c_star = cv.rgb(255, 226, 110)
        self.c_ball = [cv.rgb(255, 70, 80), cv.rgb(90, 190, 255), cv.rgb(255, 210, 90)]
        self.c_santa = cv.rgb(255, 255, 255)
        self.c_red = cv.rgb(255, 64, 64)

        self.flakes = []
        for i in range(self.count):
            self.flakes.append([random.uniform(0, cv.w), random.uniform(0, cv.h),
                                random.uniform(0.2, 0.75), random.uniform(0, 6.28),
                                random.choice((1, 1, 2))])
        self.sled_x = cv.w + 40.0
        self.sled_y = 52.0
        self.next_sled = 160

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        if self.shake > 0:
            self.shake -= k
        speed = 1.6 + (self.wind * 0.9) + (2.5 if self.shake > 0 else 0)
        cv = self.cv

        for f in self.flakes:
            f[1] += f[2] * speed * k
            f[0] += (0.22 + self.wind * 0.28) * k + math.sin(f[3] + self.t * 0.16) * 0.55 * k
            f[3] += 0.05 * k
            if f[1] > cv.h + 2 or f[0] > cv.w + 2:
                f[0] = random.uniform(-20, cv.w)
                f[1] = -2.0

        if self.santa_on:
            self.sled_x -= (1.1 + self.wind * 0.2) * k
            if self.sled_x < -60:
                self.next_sled -= k
                if self.next_sled <= 0:
                    self.sled_x = cv.w + 40.0
                    self.sled_y = random.uniform(40, 70)
                    self.next_sled = random.randint(300, 600)

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        w = cv.w

        # 地面积雪线
        for x in range(0, w, 2):
            y = 224 + int(1.4 * math.sin(x * 0.05 + self.t * 0.03))
            cv.hline(x, y, 2, self.c_snow2)

        # 圣诞树（左侧）
        self.tree(cv, 62, 214, 108)

        # 雪人（右下角）—— 两个圆 + 眼睛
        self.snowman(cv, 196, 200)

        # 圣诞老人雪橇（掠过天空）
        if self.santa_on and -60 < self.sled_x < w + 60:
            self.santa(cv, int(self.sled_x), int(self.sled_y))

        # 飘雪最后画，盖在上面更像下雪
        for f in self.flakes:
            x = int(f[0]); y = int(f[1])
            if f[4] == 2:
                cv.glow(x, y, self.c_snow, self.c_snow2)
            else:
                cv.px(x, y, self.c_snow)

    def tree(self, cv, cx, base_y, h):
        g = self.c_tree
        for tier in range(3):
            top = base_y - h + tier * (h // 3)
            bw = 12 + tier * 10
            cv.line(cx, top, cx - bw, top + h // 3, g)
            cv.line(cx, top, cx + bw, top + h // 3, g)
            cv.hline(cx - bw, top + h // 3, bw * 2 + 1, g)
        # 树顶星
        sy = base_y - h
        cv.glow(cx, sy, self.c_star, cv.tint(self.c_star, 0.28))
        cv.px(cx - 2, sy, self.c_star); cv.px(cx + 2, sy, self.c_star)
        cv.px(cx, sy - 2, self.c_star)
        # 彩球
        spots = ((-18, 40), (14, 40), (-26, 62), (22, 62), (-10, 82), (16, 82))
        for i, (dx, dy) in enumerate(spots):
            cv.px(cx + dx, base_y - dy, self.c_ball[i % 3])
        # 树干
        cv.hline(cx - 3, base_y, 7, self.c_tree_d)
        cv.hline(cx - 3, base_y + 1, 7, self.c_tree_d)

    def snowman(self, cv, cx, cy):
        cv.circle(cx, cy + 14, 11, self.c_snow)
        cv.circle(cx, cy - 1, 7, self.c_snow)
        cv.px(cx - 2, cy - 3, self.c_red)
        cv.px(cx + 2, cy - 3, self.c_red)
        cv.hline(cx - 1, cy + 1, 3, self.c_red)

    def santa(self, cv, x, y):
        c = self.c_santa
        r = self.c_red
        # 雪橇
        cv.line(x, y, x + 24, y - 2, c)
        cv.line(x + 1, y + 4, x + 23, y + 2, c)
        cv.line(x, y, x + 1, y + 4, c)
        cv.line(x + 24, y - 2, x + 23, y + 2, c)
        # 圣诞老人（坐着，红帽）
        cv.line(x + 10, y - 3, x + 10, y - 8, r)
        cv.px(x + 10, y - 9, r)
        cv.px(x + 11, y - 9, c)
        # 两只驯鹿在前方
        for k in range(2):
            rx = x - 6 - k * 11
            cv.line(rx, y + 1, rx - 2, y - 2, c)
            cv.line(rx, y + 1, rx + 2, y - 2, c)
            cv.line(rx, y + 1, rx, y - 3, c)
        # 领头鹿的红鼻子
        cv.glow(x - 6, y - 1, r, cv.tint(r, 0.3))

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "shake":                 # 摇一摇：暴雪
            self.shake = 60
        elif t == "santa":               # 立刻召唤圣诞老人
            self.sled_x = self.cv.w + 40.0
            self.sled_y = random.uniform(44, 68)
        elif t == "add_snow":
            self.count = min(90, self.count + 10)
            self.setup({"snow": self.count, "wind": self.wind, "santa": self.santa_on})

    def state(self):
        return {"snow": len(self.flakes)}

    def teardown(self):
        self.flakes = []
