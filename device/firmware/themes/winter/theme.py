# -*- coding: utf-8 -*-
# themes/winter/theme.py —— 冬季主题：零星小雪 + 圣诞树 + 雪人 + 圣诞老人雪橇
#
# 画法参考 device/out/refs_winter/（AI 生成的霓虹线条参考图）：
#   圣诞树：单一锥形轮廓 + 3 道锯齿枝层 + 棕色树干（带根须）+ 彩球 + 树尖一颗星
#   雪人：2 雪球 + 红帽白绒球 + 红围巾飘带 + 胡萝卜鼻 + 树枝手 + 煤块纽扣
#   圣诞老人：麋鹿（鹿角/4 条奔跑的腿）在前拉雪橇，沿螺旋轨迹斜着盘旋上升，
#             左右冲出屏幕后绕到另一侧回来，升到屏幕上方外侧再回到墙后
#
# v1.5.0 老板反馈的三处重做：
#   1. 圣诞老人要"从墙（雪线）后面很自然地走出来"，不是从地底下钻出来；
#      所以把他藏到雪线以下（y >= GROUND 的行一律不画），起步时先露鹿角，
#      再整只升起来；尾迹只留在雪线以上、并且很短，落地/墙边不留痕。
#   2. 麋鹿要有奔跑动作（腿在动），不是整张贴纸平移 → 4 条腿两段式奔跑 + 身体起伏。
#   3. 雪：默认是零星小雪（1px 小点），摇一摇才是大雪（猛下 + 大朵 + 树冠落雪）。
#   4. 摇一摇：树干不动，只有枝叶左右摆动（按高度做剪切，越靠树尖摆得越大）。

import math
import random

GROUND = 224          # 雪线（"墙"）：这条线以下一律被墙挡住


class Theme:
    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0

    def setup(self, cfg):
        cv = self.cv
        self.count = cfg.get("snow", 26)          # 12-60，默认零星小雪
        self.wind = cfg.get("wind", 1)            # 0-3
        self.shake = 0.0                          # 摇一摇剩余时间（k 单位）
        self.boost = 0.0                          # 暴雪强度 0..1

        self.c_snow = cv.rgb(236, 246, 255)
        self.c_snow2 = cv.rgb(120, 150, 182)
        self.c_tree = cv.rgb(40, 230, 120)
        self.c_tree_d = cv.rgb(10, 60, 34)
        self.c_wood = cv.rgb(150, 96, 46)         # 树干 / 树枝手
        self.c_wood_hi = cv.rgb(198, 140, 78)     # 树干中间那道亮棕
        self.c_star = cv.rgb(255, 226, 110)
        self.c_ball = [cv.rgb(255, 70, 80), cv.rgb(90, 190, 255), cv.rgb(255, 210, 90)]
        self.c_santa = cv.rgb(255, 255, 255)
        self.c_red = cv.rgb(255, 64, 64)
        self.c_nose = cv.rgb(255, 150, 40)        # 胡萝卜鼻
        self.c_coal = cv.rgb(80, 84, 92)          # 煤块眼 / 纽扣

        # 默认零星小雪：小、慢、稀；恢复参数时把旧的特大雪花（size=2）丢掉
        self.flakes = []
        for i in range(self.count):
            self.flakes.append([random.uniform(0, cv.w), random.uniform(0, cv.h),
                                random.uniform(0.18, 0.5), random.uniform(0, 6.28),
                                1 if random.random() < 0.82 else 0])

        # 圣诞老人：默认不出场，点管理页「召唤圣诞老人」才从墙后走出来
        self.santa_on = 0
        self.u = 0.0              # 一趟的进度 0(墙后)→1(屏上外侧)
        self.sled_x = cv.w * 0.5
        self.sled_y = GROUND + 20.0
        self.sled_spd = 0.0040    # 每帧进度（≈8 秒一趟）
        self.sled_dir = 1         # 生成在左侧、朝右走
        self.trail = []           # 飞行尾迹 [x, y, life]
        self.gait = 0.0           # 麋鹿奔跑相位

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        cv = self.cv
        w = cv.w

        # ---- 摇一摇：暴雪 ----
        if self.shake > 0:
            self.shake -= k
            self.boost = self.shake / 34.0
            if self.boost > 1.0: self.boost = 1.0
            if self.boost < 0.0: self.boost = 0.0
        elif self.boost > 0:
            self.boost -= 0.035 * k
            if self.boost < 0: self.boost = 0.0

        # 暴雪：全屏猛下大雪（新雪花更大、更快）；树冠也往下掉雪
        if self.boost > 0.12:
            nsp = 1 + int(self.boost * 4.0)
            for _ in range(nsp):
                self.flakes.append([random.uniform(-8, w + 8), -2.0,
                                    random.uniform(0.5, 1.05),
                                    random.uniform(0, 6.28),
                                    2 if random.random() < 0.32 else 1])
            if random.random() < 0.5 * self.boost:
                self.flakes.append([random.uniform(18, 108), random.uniform(96, 190),
                                    random.uniform(0.7, 1.2), random.uniform(0, 6.28), 2])

        speed = 1.15 + (self.wind * 0.55) + (self.boost * 3.4)
        for f in self.flakes:
            f[1] += f[2] * speed * k
            f[0] += (0.16 + self.wind * 0.24 + self.boost * 0.9) * k + \
                    math.sin(f[3] + self.t * 0.14) * (0.45 + self.boost * 0.5) * k
            f[3] += 0.05 * k
            if f[1] > cv.h + 2 or f[0] > w + 10:
                f[0] = random.uniform(-12, w)
                f[1] = -2.0
        # 数量上限：平时贴住 count（零星小雪），暴雪时才放开
        cap = self.count + 8
        if self.boost > 0.06:
            cap = 150
        n = len(self.flakes)
        if n > cap:
            del self.flakes[:n - cap]

        # ---- 圣诞老人雪橇：从雪线（墙）后面升起 → 斜着盘旋上升 → 屏外复位 ----
        if self.santa_on:
            h = cv.h
            spd = self.sled_spd * (1.0 + self.wind * 0.10)
            self.u += spd * k
            if self.u >= 1.0:
                self.u -= 1.0
                self.trail = []                 # 复位时清尾迹（两端都在屏外，看不见跳变）
            u = self.u
            # 起点在墙后（雪线以下，整只看不见），先贴着墙从左侧冒头，
            # 再斜着盘旋上升：一趟 2 圈，横向半径大于半屏 → 冲出右边后
            # 绕到左边进来（wrap），看起来就是"飞到屏幕外、从另一侧回来"。
            y0 = GROUND + 16.0
            y1 = -52.0
            self.sled_y = y0 - u * (y0 - y1)
            # 半径从小慢慢放大（先贴着树/雪人之间的空地拔起来，再越盘越大），
            # 所以出场那一小段几乎是竖着从墙后升起来，不会横着扫过整排布景。
            amp = 26.0 + 175.0 * (u ** 0.85)
            theta = 3.14159 + 6.2832 * 2.0 * u
            nx = 150.0 + math.cos(theta) * amp
            wrapped = False
            if nx > w + 58.0:
                nx -= (w + 116.0)
                wrapped = True
            elif nx < -58.0:
                nx += (w + 116.0)
                wrapped = True
            if wrapped:
                self.trail = []                 # 换边时清尾迹，墙边/屏边不留痕
            if -20.0 < nx < w + 20.0:
                dx = nx - self.sled_x
                if 0.4 < dx < 40.0:
                    self.sled_dir = 1
                elif -40.0 < dx < -0.4:
                    self.sled_dir = -1
            self.sled_x = nx
            self.gait += 0.46 * k
            # 尾迹：只在雪线以上记录，并且短命（0.3 秒内散掉），墙边/地下不留痕
            if -24.0 < nx < w + 24.0 and -12.0 < self.sled_y < GROUND - 10:
                self.trail.append([nx - 22 * self.sled_dir, self.sled_y + 2, 9.0])
            if len(self.trail) > 16:
                del self.trail[:len(self.trail) - 16]
        for tr in self.trail:
            tr[2] -= k
        self.trail[:] = [tr for tr in self.trail if tr[2] > 0]

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        w = cv.w

        # 地面积雪线（= 墙）
        for x in range(0, w, 2):
            y = GROUND + int(1.4 * math.sin(x * 0.05 + self.t * 0.03))
            cv.hline(x, y, 2, self.c_snow2)

        # 圣诞树：树干不动，只有枝叶随高度左右摆动（摇一摇时摆得又快又大）
        amp = 1.6 + self.boost * 5.6
        phase = self.t * (0.07 + self.boost * 1.05)
        self.tree(cv, 62, 196, 112, amp, phase)

        # 雪人（右下）
        self.snowman(cv, 215, 211)

        # 飞行尾迹（只画雪线以上的星尘，很短很淡）
        if self.trail:
            for tr in self.trail:
                ty = tr[1]
                if ty >= GROUND - 3:
                    continue
                f = tr[2] / 9.0
                if f < 0: continue
                cv.glow(int(tr[0]), int(ty),
                        cv.tint(self.c_snow, 0.22 + f * 0.5),
                        cv.tint(self.c_snow2, 0.25))

        # 圣诞老人雪橇：雪线以下一律不画（被墙挡住）→ 从墙后自然走出
        if self.santa_on and -70 < self.sled_x < w + 70 and self.sled_y < GROUND + 22:
            self.santa(cv, int(self.sled_x), int(self.sled_y),
                       -self.sled_dir, self.gait, GROUND)

        # 飘雪最后画，盖在上面更像下雪
        for f in self.flakes:
            x = int(f[0]); y = int(f[1])
            if f[4] == 2:
                cv.glow(x, y, self.c_snow, self.c_snow2)
            elif f[4] == 1:
                cv.px(x, y, self.c_snow)
            else:
                cv.px(x, y, cv.tint(self.c_snow2, 0.75))

    def _saw(self, cv, x0, y0, x1, y1, c, teeth, sx):
        """锯齿 / 松针边：沿直线走，每段末端向外分一个短刺（sx 为摆动偏移函数）"""
        prevx, prevy = x0, y0
        dx = x1 - x0
        dy = y1 - y0
        sp = 4.2 if dx > 0 else -4.2
        for i in range(1, teeth + 1):
            t = i / float(teeth)
            nx = x0 + dx * t
            ny = y0 + dy * t
            # 注意：坐标必须 int——cv.line 底层是 viper（float 会 TypeError / 越界）
            cv.line(int(sx(prevx, prevy)), int(prevy),
                    int(sx(nx, ny)), int(ny), c)
            cv.line(int(sx(nx, ny)), int(ny),
                    int(sx(nx + sp, ny + 1.5)), int(ny + 1.5), c)
            prevx, prevy = nx, ny

    def _zig(self, cv, x0, x1, y, depth, teeth, c, sx):
        """锯齿横线（针叶边 / 树枝层裙）：左右来回一格深一格浅"""
        if teeth < 1:
            return
        prevx = x0
        prevy = y
        for i in range(1, teeth + 1):
            nx = x0 + (x1 - x0) * i // teeth
            ny = y + (depth if (i & 1) else 0)
            cv.line(int(sx(prevx, prevy)), int(prevy),
                    int(sx(nx, ny)), int(ny), c)
            prevx = nx
            prevy = ny

    def tree(self, cv, cx, base_y, h, amp=0.0, phase=0.0):
        """圣诞树：树干（不动） + 单一锥形轮廓 + 3 道树枝层裙 + 彩球/灯串 + 树尖一颗星

        摆动：按"离树干的相对高度"做水平剪切（swoff[i]，i = 离地高度），
        树根/树干处偏移恒为 0，越靠树尖摆幅度越大 → 树干不动、枝叶在晃。
        """
        # 预计算每个高度上的摆动偏移（i = base_y - y 的像素距离）
        swoff = []
        n = h + 24
        for i in range(n):
            f = i / float(h)
            swoff.append(int(amp * f * math.sin(phase - f * 2.2)))

        def sx(x, y):
            i = int(base_y - y)
            if i < 0: i = 0
            elif i >= n: i = n - 1
            return x + swoff[i]

        # ---- 树干（固定不动，不加偏移）----
        wood = self.c_wood
        tw = 7
        tht = 22
        ty = base_y + 2
        cv.rect(cx - tw // 2, ty, tw, tht, wood)
        cv.vline(cx, ty + 1, tht - 2, self.c_wood_hi)
        cv.line(cx - 3, ty + tht - 2, cx - 11, ty + tht + 2, wood)
        cv.line(cx + 3, ty + tht - 2, cx + 11, ty + tht + 2, wood)

        # ---- 树冠（枝叶会晃）----
        g = self.c_tree
        half = 52
        top0 = base_y - h
        # 左右斜边（锯齿松针，针尖朝外）
        self._saw(cv, cx, top0, cx - half, base_y, g, 14, sx)
        self._saw(cv, cx, top0, cx + half, base_y, g, 14, sx)
        # 底部针叶边
        self._zig(cv, cx - half, cx + half, base_y, 4, 10, g, sx)
        # 3 道树枝层裙
        for f in (0.34, 0.56, 0.76):
            yy = top0 + int(h * f)
            hh = int(half * f * 1.08)
            self._zig(cv, cx - hh, cx + hh, yy + 4, 4, 8, g, sx)

        # 彩球：按锥体在这一高度的实际宽度摆在轮廓内侧（跟着枝叶一起摆）
        for i, f in enumerate((0.22, 0.40, 0.50, 0.62, 0.72, 0.84)):
            yy = top0 + int(h * f)
            ww = int(half * f * 0.52)
            if ww < 3:
                continue
            cv.circle(int(sx(cx - ww, yy)), yy, 2, self.c_ball[i % 3])
            cv.circle(int(sx(cx + ww, yy)), yy, 2, self.c_ball[(i + 1) % 3])
            if f > 0.5:
                cv.circle(int(sx(cx, yy + 6)), yy + 6, 2, self.c_ball[(i + 2) % 3])
        # 层裙上的小灯串
        for f in (0.34, 0.56, 0.76):
            yy = top0 + int(h * f) + 1
            hh = int(half * f * 0.86)
            for k, dx in enumerate(range(-hh, hh + 1, 9)):
                if dx:
                    cv.px(int(sx(cx + dx, yy)), yy, self.c_ball[k % 3])

        # 树尖一颗星（抬到树尖上方 14px）
        sy = top0 - 14
        sx0 = int(sx(cx, top0))
        cv.glow(sx0, sy, self.c_star, cv.tint(self.c_star, 0.32))
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 8.0 if (i % 2) == 0 else 3.4
            pts.append((sx0 + int(math.cos(a) * r), sy + int(math.sin(a) * r)))
        for i in range(10):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % 10]
            cv.line(x0, y0, x1, y1, self.c_star)

    def snowman(self, cv, cx, cy):
        """雪人：2 雪球 + 红帽白绒球 + 红围巾飘带 + 胡萝卜鼻 + 树枝手 + 煤块纽扣"""
        w = self.c_snow
        cv.circle(cx, cy + 15, 12, w)
        cv.circle(cx, cy - 2, 8, w)
        for ex in (cx - 3, cx + 2):
            cv.px(ex, cy - 5, self.c_coal)
            cv.px(ex + 1, cy - 5, self.c_coal)
            cv.px(ex, cy - 4, self.c_coal)
            cv.px(ex + 1, cy - 4, self.c_coal)
        cv.line(cx + 1, cy - 1, cx + 9, cy - 2, self.c_nose)
        cv.line(cx + 1, cy, cx + 9, cy - 1, self.c_nose)
        cv.hline(cx - 7, cy + 5, 15, self.c_red)
        cv.hline(cx - 7, cy + 6, 15, self.c_red)
        cv.line(cx + 7, cy + 6, cx + 14, cy + 9, self.c_red)
        cv.line(cx + 14, cy + 9, cx + 19, cy + 6, self.c_red)
        for by in (cy + 9, cy + 14, cy + 19):
            cv.px(cx, by, self.c_red)
            cv.px(cx + 1, by, self.c_red)
        cv.hline(cx - 8, cy - 9, 17, w)
        cv.hline(cx - 8, cy - 8, 17, w)
        cv.line(cx - 8, cy - 9, cx - 12, cy - 14, self.c_red)
        cv.line(cx - 12, cy - 14, cx - 2, cy - 20, self.c_red)
        cv.line(cx - 2, cy - 20, cx + 6, cy - 17, self.c_red)
        cv.line(cx + 6, cy - 17, cx + 8, cy - 9, self.c_red)
        cv.glow(cx - 2, cy - 20, w, cv.tint(w, 0.4))
        cv.line(cx - 9, cy + 2, cx - 21, cy - 2, self.c_wood)
        cv.line(cx - 16, cy, cx - 15, cy - 5, self.c_wood)
        cv.line(cx + 9, cy + 2, cx + 21, cy - 2, self.c_wood)
        cv.line(cx + 16, cy, cx + 15, cy - 5, self.c_wood)

    def santa(self, cv, x, y, mirror=1, gait=0.0, clip_y=GROUND):
        """圣诞老人雪橇：麋鹿（鹿角 + 4 条奔跑的腿）+ 缰绳 + 雪橇 + 红帽白胡子 + 袋子

        mirror=-1 时整体水平翻转（向左飞），鹿头始终朝前进方向。
        所有笔画都走 ln()/pt()：y >= clip_y 的部分直接截掉（= 被雪线/墙挡住），
        所以他是从墙后升起来，而不是从地里钻出来。
        """
        c = self.c_santa
        r = self.c_red
        m = mirror

        def ln(x0, y0, x1, y1, col):
            X0 = x + x0 * m
            Y0 = y + y0
            X1 = x + x1 * m
            Y1 = y + y1
            if Y0 >= clip_y and Y1 >= clip_y:
                return
            if Y0 >= clip_y:
                Y0f = float(Y0); Y1f = float(Y1)
                t = (clip_y - 1.0 - Y1f) / (Y0f - Y1f)
                X0 = X1 + (X0 - X1) * t
                Y0 = clip_y - 1.0
            elif Y1 >= clip_y:
                Y0f = float(Y0); Y1f = float(Y1)
                t = (clip_y - 1.0 - Y0f) / (Y1f - Y0f)
                X1 = X0 + (X1 - X0) * t
                Y1 = clip_y - 1.0
            cv.line(int(X0), int(Y0), int(X1), int(Y1), col)

        def pt(px, py, col):
            if y + py < clip_y:
                cv.px(int(x + px * m), int(y + py), col)

        # ---- 麋鹿（在前进方向一侧，即 x 负半轴；镜像后自动到另一侧）----
        dx = -30
        g = gait
        bob = math.sin(g * 2.0) * 0.9             # 奔跑时身体上下起伏
        nod = math.sin(g + 0.7) * 0.8             # 鹿头轻微点头
        ln(dx - 6, 0 + bob, dx + 8, 0 + bob, c)            # 腹
        ln(dx - 6, -5 + bob, dx + 8, -5 + bob, c)          # 背
        ln(dx - 6, 0 + bob, dx - 6, -5 + bob, c)           # 臀
        ln(dx + 8, 0 + bob, dx + 8, -5 + bob, c)           # 胸
        ln(dx - 6, -4 + bob, dx - 13, -7 + nod, c)         # 颈
        ln(dx - 13, -7 + nod, dx - 18, -6 + nod, c)        # 口鼻
        # 鹿角（分叉，随头轻微动）
        ln(dx - 13, -8 + nod, dx - 16, -14 + nod, c)
        ln(dx - 16, -14 + nod, dx - 19, -16 + nod, c)
        ln(dx - 16, -14 + nod, dx - 13, -17 + nod, c)
        ln(dx - 10, -7 + nod, dx - 11, -13 + nod, c)
        ln(dx - 11, -13 + nod, dx - 8, -15 + nod, c)

        # 4 条腿：前后两对交替奔跑（大腿+小腿两段，膝盖随摆动屈伸）
        # (腿根 x, 相位, 腿长, 是否靠外)
        for lx, ph, lg in ((-5.0, 3.14159, 1.0), (-2.6, 3.14159 + 0.45, 0.85),
                           (4.6, 0.0, 1.0), (6.4, 0.45, 0.85)):
            a = math.sin(g + ph)
            a2 = math.cos(g + ph)
            hipx = dx + lx
            hipy = bob
            # 膝：摆动方向伸出
            kx = hipx + a * 3.2
            ky = hipy + 2.6 - abs(a2) * 0.5
            # 蹄：小腿继续摆，向后撩起来（奔跑的收腿）
            hx = kx + a * 2.4 + a2 * 0.8
            hy = ky + 3.4 * lg - max(0.0, -a) * 1.6
            ln(hipx, hipy - 0.5, kx, ky, c)
            ln(kx, ky, hx, hy, c)
        # 缰绳（随风轻晃）
        ln(dx + 8, -3 + bob, -5, -2 + math.sin(g) * 0.6, self.c_ball[1])
        # ---- 雪橇 ----
        ln(-9, 9, 14, 9, c)                      # 滑板
        ln(-9, 9, -12, 5, c)                     # 前端上翘
        ln(14, 9, 18, 6, c)                      # 后端上翘
        ln(-7, 3, 12, 3, c)                      # 车身底
        ln(-7, 3, -7, -3, c)                     # 前挡
        ln(12, 3, 12, -7, c)                     # 后壁
        ln(-7, -3, -1, -5, c)                    # 前挡上沿
        # ---- 圣诞老人（红帽 + 白胡子）----
        ln(-4, -4, -4, -10, r)                   # 帽身
        ln(-4, -10, 1, -13, r)                   # 帽尖
        ln(1, -13, 3, -9, r)                     # 帽后
        pt(-5, -14, c)                           # 帽尖白球
        ln(-5, -8, 1, -8, c)                     # 胡子
        ln(-5, -6, 1, -6, c)
        # ---- 礼物袋（小圆，八段折线）----
        bx0, by0 = 8.0, -9.0
        px0 = bx0 + 5.0
        py0 = by0
        for i in range(1, 9):
            a = i * 0.7854
            px1 = bx0 + math.cos(a) * 5.0
            py1 = by0 + math.sin(a) * 5.0
            ln(px0, py0, px1, py1, c)
            px0, py0 = px1, py1
        ln(6, -14, 10, -14, c)                   # 袋口

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "shake":                 # 摇一摇：大雪 + 枝叶摆动
            self.shake = 78.0
        elif t in ("santa", "summon"):   # 召唤圣诞老人：从墙后重新走出来
            self.santa_on = 1
            self.u = 0.0
            self.trail = []
            self.sled_dir = 1
            self.gait = 0.0
            self.sled_x = 124.0
            self.sled_y = GROUND + 16.0
        elif t == "dismiss":             # 送走圣诞老人
            self.santa_on = 0
            self.trail = []
        elif t == "add_snow":
            self.count = min(60, self.count + 8)
            self.setup({"snow": self.count, "wind": self.wind})

    def actions(self):
        """管理页按钮：圣诞老人没召唤时不出现「送走」，召唤后不出现「召唤」"""
        if self.santa_on:
            return [
                {"k": "shake", "label": "摇一摇（大雪）", "icon": "snow"},
                {"k": "dismiss", "label": "送走圣诞老人", "icon": "santa"},
            ]
        return [
            {"k": "shake", "label": "摇一摇（大雪）", "icon": "snow"},
            {"k": "summon", "label": "召唤圣诞老人", "icon": "santa"},
        ]

    def state(self):
        return {"snow": len(self.flakes)}

    def teardown(self):
        self.flakes = []
        self.trail = []
