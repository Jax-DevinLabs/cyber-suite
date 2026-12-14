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

TREE_X, TREE_Y, TREE_W, TREE_H = 6, 86, 112, 140   # 树缓存块（含星/树干/根须）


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
        self.sled_y = 52.0
        self.next_sled = 160
        self._tc = None          # 树绘制缓存（静态，免每帧重画 200+ 条线）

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

        if self.santa_on:
            self.sled_x -= (1.1 + self.wind * 0.2) * k
            if self.sled_x < -70:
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

        # 圣诞树（左侧；摇一摇时整体颤抖）
        # 静态树缓存成块直接 blit（省掉每帧 200+ 条线的 Python→viper 开销）
        wob = 0
        if self.shake > 0:
            wob = int(math.sin(self.t * 26.0) * 2.2)
        if wob == 0 and self._tc is not None:
            # 逐行贴回（矩形区域每行有 stride 间隔，不能整块 memcpy）
            b = cv.buf
            rowb = TREE_W << 1
            stride = cv.w << 1
            for r in range(TREE_H):
                do = (TREE_Y + r) * stride + (TREE_X << 1)
                b[do:do + rowb] = self._tc[r * rowb:(r + 1) * rowb]
        else:
            self.tree(cv, 62 + wob, 214, 112)
            if wob == 0:
                if self._tc is None or len(self._tc) != TREE_W * TREE_H * 2:
                    self._tc = bytearray(TREE_W * TREE_H * 2)
                b = cv.buf
                rowb = TREE_W << 1
                stride = cv.w << 1
                for r in range(TREE_H):
                    so = (TREE_Y + r) * stride + (TREE_X << 1)
                    self._tc[r * rowb:(r + 1) * rowb] = b[so:so + rowb]

        # 雪人（右下）
        self.snowman(cv, 194, 202)

        # 圣诞老人雪橇（掠过天空）
        if self.santa_on and -70 < self.sled_x < w + 70:
            self.santa(cv, int(self.sled_x), int(self.sled_y))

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

        # 彩球（空心圆，分布在层间）
        spots = ((-20, 34), (16, 34), (-30, 60), (26, 60), (-12, 84), (14, 84), (0, 106))
        for i, (dx, dy) in enumerate(spots):
            cv.circle(cx + dx, base_y - dy, 3, self.c_ball[i % 3])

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
        # 眼睛（煤块）
        cv.px(cx - 3, cy - 4, self.c_coal)
        cv.px(cx + 3, cy - 4, self.c_coal)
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

    def santa(self, cv, x, y):
        """圣诞老人雪橇：麋鹿（鹿角/4 腿）+ 缰绳 + 雪橇 + 红帽白胡子 + 袋子"""
        c = self.c_santa
        r = self.c_red
        # ---- 麋鹿（在左前方，朝左前进）----
        dx = x - 30
        # 身体
        cv.line(dx - 6, y, dx + 8, y, c)
        cv.line(dx - 6, y - 5, dx + 8, y - 5, c)
        cv.line(dx - 6, y, dx - 6, y - 5, c)
        cv.line(dx + 8, y, dx + 8, y - 5, c)
        # 头（向左前伸）+ 口鼻
        cv.line(dx - 6, y - 4, dx - 13, y - 7, c)
        cv.line(dx - 13, y - 7, dx - 18, y - 6, c)
        # 鹿角（分叉）
        cv.line(dx - 13, y - 8, dx - 16, y - 14, c)
        cv.line(dx - 16, y - 14, dx - 19, y - 16, c)
        cv.line(dx - 16, y - 14, dx - 13, y - 17, c)
        cv.line(dx - 10, y - 7, dx - 11, y - 13, c)
        cv.line(dx - 11, y - 13, dx - 8, y - 15, c)
        # 4 条腿（跑动姿态：前后错开）
        for lx, ly in ((-4, 6), (2, 6), (-3, 10), (5, 10)):
            cv.line(dx + lx, y, dx + lx - 2, y + ly, c)
        # ---- 缰绳 ----
        cv.line(dx + 8, y - 3, x - 5, y - 2, self.c_ball[1])
        # ---- 雪橇（滑板 + 车身）----
        cv.line(x - 9, y + 9, x + 14, y + 9, c)
        cv.line(x - 9, y + 9, x - 12, y + 5, c)
        cv.line(x + 14, y + 9, x + 18, y + 6, c)
        cv.line(x - 7, y + 3, x + 12, y + 3, c)
        cv.line(x - 7, y + 3, x - 7, y - 3, c)
        cv.line(x + 12, y + 3, x + 12, y - 7, c)
        cv.line(x - 7, y - 3, x - 1, y - 5, c)
        # ---- 圣诞老人（坐在雪橇里：红帽 + 白胡子）----
        cv.line(x - 4, y - 4, x - 4, y - 10, r)
        cv.line(x - 4, y - 10, x + 1, y - 13, r)
        cv.line(x + 1, y - 13, x + 3, y - 9, r)
        cv.px(x - 5, y - 14, c)
        cv.line(x - 5, y - 8, x + 1, y - 8, c)
        cv.line(x - 5, y - 6, x + 1, y - 6, c)
        # ---- 袋子（车后）----
        cv.circle(x + 8, y - 9, 5, c)
        cv.line(x + 6, y - 14, x + 10, y - 14, c)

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
