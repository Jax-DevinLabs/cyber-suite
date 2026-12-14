# -*- coding: utf-8 -*-
# themes/winter/theme.py —— 冬季主题：飘雪 + 圣诞树 + 雪人 + 圣诞老人雪橇
#
# 画法参考 device/out/refs_winter/（AI 生成的霓虹线条参考图）：
#   圣诞树：4 层锯齿三角（松针边）+ 棕色树干 Y 形根 + 彩球 + 五角星
#   雪人：2 雪球 + 红帽白绒球 + 红围巾飘带 + 胡萝卜鼻 + 树枝手 + 煤块纽扣
#   圣诞老人：麋鹿（鹿角/4 腿）+ 缰绳 + 雪橇滑板车身 + 红帽白胡子 + 袋子
#
# 与其它主题共用同一套 api，互不影响。这就是主题插件机制的意义。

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
        self.c_wood = cv.rgb(150, 96, 46)         # 树干 / 树枝手
        self.c_star = cv.rgb(255, 226, 110)
        self.c_ball = [cv.rgb(255, 70, 80), cv.rgb(90, 190, 255), cv.rgb(255, 210, 90)]
        self.c_santa = cv.rgb(255, 255, 255)
        self.c_red = cv.rgb(255, 64, 64)
        self.c_nose = cv.rgb(255, 150, 40)        # 胡萝卜鼻
        self.c_coal = cv.rgb(80, 84, 92)          # 煤块眼 / 纽扣

        self.flakes = []
        for i in range(self.count):
            self.flakes.append([random.uniform(0, cv.w), random.uniform(0, cv.h),
                                random.uniform(0.2, 0.75), random.uniform(0, 6.28),
                                random.choice((1, 1, 2))])
        self.sled_x = cv.w + 40.0
        self.sled_y = 120.0
        self.sled_ang = 0.0
        self.rise = 0.0            # 螺旋上升进度 0(底)→1(顶)
        self.sled_spd = 0.030
        self.sled_dir = 1
        self.trail = []           # 飞行尾迹 [x, y, life]
        self.sled_on = 0           # 出场倒计时（归零前不画）

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        if self.shake > 0:
            self.shake -= k
            # 摇一摇：从树冠抖落雪花
            if random.random() < 0.4:
                # 小雪花（px 白点，不要大光晕——否则整屏泛蓝把星星/帽子淹没）
                self.flakes.append([random.uniform(26, 100), random.uniform(112, 200),
                                    0.6, random.uniform(0, 6.28), 1])
        speed = 1.6 + (self.wind * 0.9) + (2.5 if self.shake > 0 else 0)
        cv = self.cv

        for f in self.flakes:
            f[1] += f[2] * speed * k
            f[0] += (0.22 + self.wind * 0.28) * k + math.sin(f[3] + self.t * 0.16) * 0.55 * k
            f[3] += 0.05 * k
            if f[1] > cv.h + 2 or f[0] > cv.w + 2:
                f[0] = random.uniform(-20, cv.w)
                f[1] = -2.0
        # 雪花上限（摇一摇会补很多，防爆）
        n = len(self.flakes)
        if n > 120:
            del self.flakes[:n - 120]

        # 圣诞老人：斜着盘旋上升（螺旋轨迹）
        #   小鹿在前主导 → 雪橇跟在后面；x 绕中心左右摆，y 持续向上（屏幕 y 减小）
        #   到顶后从底部重新升起，循环往复
        if self.santa_on:
            sp = self.sled_spd * (1.0 + self.wind * 0.08)
            prev_x = self.sled_x
            self.sled_ang += sp * 2.2 * k          # 绕圈相位（加快，螺旋感明显）
            if self.sled_ang > 6.2832:
                self.sled_ang -= 6.2832
            a = self.sled_ang
            cv_w, cv_h = cv.w, cv.h
            # x：绕中心左右摆（幅度随上升略收，像漏斗螺旋）
            self.rise = getattr(self, "rise", 0.0) + 0.85 * k   # 上升进度 0→1
            if self.rise >= 1.0:
                self.rise -= 1.0
                self.trail = []                     # 新一趟清尾迹，避免横穿全屏的长线
            amp = cv_w * 0.38                       # 全宽摆动，不和树/雪人挤在中间
            self.sled_x = cv_w * 0.5 + math.cos(a) * amp
            # y：从底部升到顶部（y 从 h-10 → 34）
            self.sled_y = (cv_h * 0.62) - self.rise * (cv_h * 0.62 - 34)   # 149→34，避开树根/雪人
            # 朝向：x 轴向速度 < 0 向左飞（镜像 -1），小鹿始终在行进方向前
            dx = self.sled_x - prev_x
            if dx > 0.15:
                self.sled_dir = 1
            elif dx < -0.15:
                self.sled_dir = -1
            # 尾迹（小鹿前方为尾，跟在雪橇后）
            self.trail.append([self.sled_x - 26 * self.sled_dir, self.sled_y + 2, 14])
            if len(self.trail) > 36:
                del self.trail[:len(self.trail) - 36]
        for tr in self.trail:
            tr[2] -= k
        self.trail[:] = [tr for tr in self.trail if tr[2] > 0]

    # ---------------- 绘制 ----------------
    def draw(self, cv):
        w = cv.w

        # 地面积雪线
        for x in range(0, w, 2):
            y = 224 + int(1.4 * math.sin(x * 0.05 + self.t * 0.03))
            cv.hline(x, y, 2, self.c_snow2)

        # 圣诞树（左侧；摇一摇时整体颤抖）
        # 注意：不要做"逐行切片缓存 blit"——MicroPython 的 bytearray 切片赋值极慢
        # （140 行约 350ms，实测比实时画 12ms 还慢 30 倍）。实时画树即可。
        wob = 0
        if self.shake > 0:
            wob = int(math.sin(self.t * 26.0) * 2.2)
        self.tree(cv, 62 + wob, 214, 112)

        # 雪人（右下）
        self.snowman(cv, 194, 202)

        # 圣诞老人雪橇（绕屏飞行 + 尾迹星尘）
        if self.trail:
            for tr in self.trail:
                f = tr[2] / 14.0
                cv.glow(int(tr[0]), int(tr[1]), cv.tint(self.c_star, 0.35 + f * 0.6),
                        cv.tint(self.c_star, 0.18))
        if self.santa_on:
            self.santa(cv, int(self.sled_x), int(self.sled_y), self.sled_dir)

        # 飘雪最后画，盖在上面更像下雪
        for f in self.flakes:
            x = int(f[0]); y = int(f[1])
            if f[4] == 2:
                cv.glow(x, y, self.c_snow, self.c_snow2)
            else:
                cv.px(x, y, self.c_snow)

    def _saw(self, cv, x0, y0, x1, y1, c, teeth):
        """锯齿 / 松针边：沿直线走，每段末端向外分一个短刺"""
        prevx, prevy = x0, y0
        dx = x1 - x0
        dy = y1 - y0
        sp = 4.2 if dx > 0 else -4.2
        for i in range(1, teeth + 1):
            t = i / float(teeth)
            nx = x0 + dx * t
            ny = y0 + dy * t
            # 注意：坐标必须 int——cv.line 底层是 viper（float 会 TypeError / 越界）
            cv.line(int(prevx), int(prevy), int(nx), int(ny), c)
            cv.line(int(nx), int(ny), int(nx + sp), int(ny + 1.5), c)
            prevx, prevy = nx, ny

    def tree(self, cv, cx, base_y, h):
        """4 层锯齿三角 + 树干 Y 根 + 彩球 + 五角星（按参考图）"""
        g = self.c_tree
        tiers = 4
        th = h // tiers
        for tier in range(tiers):
            top = base_y - h + tier * th
            bw = 14 + tier * 13
            # 左右斜边（锯齿松针）
            self._saw(cv, cx, top, cx - bw, top + th, g, 6)
            self._saw(cv, cx, top, cx + bw, top + th, g, 6)
            # 层底横线 + 两侧外扩树枝尖
            cv.hline(cx - bw, top + th, bw * 2 + 1, g)
            cv.line(cx - bw, top + th, cx - bw - 3, top + th + 2, g)
            cv.line(cx + bw, top + th, cx + bw + 3, top + th + 2, g)

        # 树干（棕色，粗一点）+ 向两侧的根须
        cv.vline(cx - 2, base_y - 2, 10, self.c_wood)
        cv.vline(cx - 1, base_y - 2, 10, self.c_wood)
        cv.vline(cx, base_y - 2, 10, self.c_wood)
        cv.hline(cx - 6, base_y + 7, 13, self.c_wood)
        cv.line(cx - 6, base_y + 7, cx - 9, base_y + 5, self.c_wood)
        cv.line(cx + 6, base_y + 7, cx + 9, base_y + 5, self.c_wood)

        # 彩球：左右对称挂满（评审要求"树填满挂饰+对称"）
        spots = ((-20, 30), (20, 30), (-30, 52), (30, 52),
                 (-40, 74), (40, 74), (-15, 76), (15, 76),
                 (-26, 96), (26, 96), (0, 108))
        for i, (dx, dy) in enumerate(spots):
            cv.circle(cx + dx, base_y - dy, 2, self.c_ball[i % 3])
        # 层间小灯串（细碎亮点，让树不空）
        for dy, half in ((42, 26), (64, 36), (86, 44)):
            for dx in range(-half, half + 1, 8):
                if dx == 0:
                    continue
                cv.px(cx + dx, base_y - dy, self.c_ball[(dx // 8) % 3])

        # 顶部五角星
        sy = base_y - h - 7
        cv.glow(cx, sy, self.c_star, cv.tint(self.c_star, 0.32))
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 7.0 if i % 2 == 0 else 3.0
            pts.append((cx + int(math.cos(a) * r), sy + int(math.sin(a) * r)))
        for i in range(10):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % 10]
            cv.line(x0, y0, x1, y1, self.c_star)

    def snowman(self, cv, cx, cy):
        """雪人：2 雪球 + 红帽白绒球 + 红围巾飘带 + 胡萝卜鼻 + 树枝手 + 煤块纽扣"""
        w = self.c_snow
        # 身体：下大上小（空心圆）
        cv.circle(cx, cy + 15, 12, w)
        cv.circle(cx, cy - 2, 8, w)
        # 眼睛（煤块，2x2 让缩略图可见）
        for ex in (cx - 3, cx + 2):
            cv.px(ex, cy - 5, self.c_coal)
            cv.px(ex + 1, cy - 5, self.c_coal)
            cv.px(ex, cy - 4, self.c_coal)
            cv.px(ex + 1, cy - 4, self.c_coal)
        # 胡萝卜鼻（向右伸）
        cv.line(cx + 1, cy - 1, cx + 9, cy - 2, self.c_nose)
        cv.line(cx + 1, cy, cx + 9, cy - 1, self.c_nose)
        # 红围巾：脖子一圈 + 右侧飘带
        cv.hline(cx - 7, cy + 5, 15, self.c_red)
        cv.hline(cx - 7, cy + 6, 15, self.c_red)
        cv.line(cx + 7, cy + 6, cx + 14, cy + 9, self.c_red)
        cv.line(cx + 14, cy + 9, cx + 19, cy + 6, self.c_red)
        # 纽扣（3 颗，竖排）
        for by in (cy + 9, cy + 14, cy + 19):
            cv.px(cx, by, self.c_red)
            cv.px(cx + 1, by, self.c_red)
        # 红帽：白帽沿 + 红帽身 + 白绒球
        cv.hline(cx - 8, cy - 9, 17, w)
        cv.hline(cx - 8, cy - 8, 17, w)
        cv.line(cx - 8, cy - 9, cx - 12, cy - 14, self.c_red)
        cv.line(cx - 12, cy - 14, cx - 2, cy - 20, self.c_red)
        cv.line(cx - 2, cy - 20, cx + 6, cy - 17, self.c_red)
        cv.line(cx + 6, cy - 17, cx + 8, cy - 9, self.c_red)
        cv.glow(cx - 2, cy - 20, w, cv.tint(w, 0.4))
        # 树枝手（左右各一，带小分叉）
        cv.line(cx - 9, cy + 2, cx - 21, cy - 2, self.c_wood)
        cv.line(cx - 16, cy, cx - 15, cy - 5, self.c_wood)
        cv.line(cx + 9, cy + 2, cx + 21, cy - 2, self.c_wood)
        cv.line(cx + 16, cy, cx + 15, cy - 5, self.c_wood)

    def santa(self, cv, x, y, mirror=1):
        """圣诞老人雪橇：麋鹿（鹿角/4 腿）+ 缰绳 + 雪橇 + 红帽白胡子 + 袋子

        mirror=-1 时整体水平翻转（向左飞），鹿头始终朝前进方向。
        """
        c = self.c_santa
        r = self.c_red
        m = mirror

        def ln(x0, y0, x1, y1, col):
            cv.line(int(x + x0 * m), int(y + y0), int(x + x1 * m), int(y + y1), col)

        # ---- 麋鹿（在前进方向一侧，即 x 负半轴；镜像后自动到另一侧）----
        dx = -30
        ln(dx - 6, 0, dx + 8, 0, c)              # 腹
        ln(dx - 6, -5, dx + 8, -5, c)            # 背
        ln(dx - 6, 0, dx - 6, -5, c)             # 臀
        ln(dx + 8, 0, dx + 8, -5, c)             # 胸
        ln(dx - 6, -4, dx - 13, -7, c)           # 颈
        ln(dx - 13, -7, dx - 18, -6, c)          # 口鼻
        # 鹿角（分叉）
        ln(dx - 13, -8, dx - 16, -14, c)
        ln(dx - 16, -14, dx - 19, -16, c)
        ln(dx - 16, -14, dx - 13, -17, c)
        ln(dx - 10, -7, dx - 11, -13, c)
        ln(dx - 11, -13, dx - 8, -15, c)
        # 4 腿（跑动错开）
        for lx, ly in ((-4, 6), (2, 6), (-3, 10), (5, 10)):
            ln(dx + lx, 0, dx + lx - 2, ly, c)
        # 缰绳
        ln(dx + 8, -3, -5, -2, self.c_ball[1])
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
        cv.px(int(x - 5 * m), int(y - 14), c)    # 帽尖白球
        ln(-5, -8, 1, -8, c)                     # 胡子
        ln(-5, -6, 1, -6, c)
        # ---- 袋子 ----
        cv.circle(int(x + 8 * m), int(y - 9), 5, c)
        ln(6, -14, 10, -14, c)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "shake":                 # 摇一摇：树颤抖 + 掉雪
            self.shake = 90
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
