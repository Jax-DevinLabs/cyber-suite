# -*- coding: utf-8 -*-
# themes/winter/theme.py —— 冬季主题：飘雪 + 圣诞树 + 雪人 + 圣诞老人雪橇
#
# 画法参考 device/out/refs_winter/（AI 生成的霓虹线条参考图）：
#   圣诞树：单一锥形轮廓 + 3 道锯齿枝层 + 棕色树干（带根须）+ 彩球 + 树尖一颗星
#   雪人：2 雪球 + 红帽白绒球 + 红围巾飘带 + 胡萝卜鼻 + 树枝手 + 煤块纽扣
#   圣诞老人：麋鹿（鹿角/4 腿）在前拉雪橇，沿螺旋轨迹斜着盘旋上升，
#             左右会冲出屏幕再从另一侧绕回来，升到屏幕上方外侧后从底部重新入场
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
        self.c_wood_hi = cv.rgb(198, 140, 78)     # 树干中间那道亮棕（否则树干糊成一根黑柱）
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
        self.sled_x = cv.w * 0.5
        self.sled_y = cv.h + 60.0
        self.u = 0.0              # 这一趟的进度 0(屏下)→1(屏上)，两端都在屏外
        self.ang0 = 0.0           # 螺旋起始相位
        self.sled_spd = 0.0036    # 每帧进度（≈9 秒一趟）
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

        # 圣诞老人：麋鹿在前拉着雪橇，斜着盘旋（螺旋）上升
        #   轨迹参数 u：0 = 屏幕下沿外侧，1 = 屏幕上沿外侧（两端都在屏外，
        #   所以一圈跑完复位时看不见"跳回底部"，另外还会从左右两侧飞出去再回来）
        #   x = 螺旋（半径随高度收小，像漏斗）+ 一条随高度右移的轴 → 整体是"斜着"的
        #   幅度取 0.62*屏宽 > 半屏 → 圆心在中间时左右都会越界出屏
        if self.santa_on:
            w = cv.w
            h = cv.h
            spd = self.sled_spd * (1.0 + self.wind * 0.10)
            self.u += spd * k
            if self.u >= 1.0:
                self.u -= 1.0
                self.trail = []                     # 新的一趟清尾迹，避免跨屏长线
            u = self.u
            # y：从下沿外侧升到上沿外侧
            y0 = h + 46.0
            y1 = -46.0
            self.sled_y = y0 - u * (y0 - y1)
            # x：螺旋 + 轴倾斜
            theta = self.ang0 + u * 6.2832 * 2.2     # 一趟绕 2.2 圈
            amp = (w * 0.72) * (1.0 - 0.30 * u)
            nx = w * 0.5 + (u - 0.5) * 34.0 + math.cos(theta) * amp
            # 朝向：按 x 轴速度定，只有屏内才更新（屏外那一帧的速度是复位跳变，会抖）
            if -20.0 < nx < w + 20.0:
                dx = nx - self.sled_x
                if dx > 0.4:
                    self.sled_dir = 1
                elif dx < -0.4:
                    self.sled_dir = -1
            self.sled_x = nx
            # 尾迹只记屏内的点
            if -30.0 < nx < w + 30.0 and -10.0 < self.sled_y < h + 10.0:
                self.trail.append([nx - 26 * self.sled_dir, self.sled_y + 2, 14])
            if len(self.trail) > 34:
                del self.trail[:len(self.trail) - 34]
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
        # base_y 从 214 抬到 196：下面要留出 22px 给树干（原来树干被树冠底边压住看不见）
        wob = 0
        if self.shake > 0:
            wob = int(math.sin(self.t * 26.0) * 2.2)
        self.tree(cv, 62 + wob, 196, 112)

        # 雪人（右下）
        self.snowman(cv, 194, 202)

        # 圣诞老人雪橇（螺旋上升 + 尾迹星尘）
        if self.trail:
            for tr in self.trail:
                f = tr[2] / 14.0
                cv.glow(int(tr[0]), int(tr[1]), cv.tint(self.c_star, 0.35 + f * 0.6),
                        cv.tint(self.c_star, 0.18))
        if self.santa_on and -70 < self.sled_x < cv.w + 70 and -60 < self.sled_y < cv.h + 60:
            # 传 -sled_dir：santa() 的原型是"鹿在左、朝左飞"，
            # 向右飞必须镜像，否则小鹿跑到雪橇后面拖着走（老板要"小鹿开头主导"）
            self.santa(cv, int(self.sled_x), int(self.sled_y), -self.sled_dir)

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

    def _zig(self, cv, x0, x1, y, depth, teeth, c):
        """锯齿横线（针叶边 / 树枝层裙）：左右来回一格深一格浅"""
        if teeth < 1:
            return
        prevx = x0
        prevy = y
        for i in range(1, teeth + 1):
            nx = x0 + (x1 - x0) * i // teeth
            ny = y + (depth if (i & 1) else 0)
            cv.line(int(prevx), int(prevy), int(nx), int(ny), c)
            prevx = nx
            prevy = ny

    def tree(self, cv, cx, base_y, h):
        """圣诞树：树干 + 单一锥形轮廓 + 3 道树枝层裙 + 彩球/灯串 + 树尖一颗星

        老板反馈的两处都在这修：
          · "没有树干" → 树干加宽到 7px、加高到 22px，中间一道亮棕；
            原来最底层树冠底边画了一条满宽横线正压在树干上方，树干被吃掉了。
          · "一个梯形星星和树重影" → 原来是 4 个三角从中心轴一层层往外叠，
            每层底边都是满宽横线，叠起来就是一排"梯形横杠"，而星星只离树尖 7px
            直接压在顶层上，看着像两颗星。现在改成"一个锥体 + 3 道锯齿层裙"，
            星星单独抬到树尖上方 14px、中间留空隙，只有一颗。
        """
        wood = self.c_wood
        tw = 7
        tht = 22
        ty = base_y + 2
        # 树干（实心）+ 中间亮棕 + 左右根须
        cv.rect(cx - tw // 2, ty, tw, tht, wood)
        cv.vline(cx, ty + 1, tht - 2, self.c_wood_hi)
        cv.line(cx - 3, ty + tht - 2, cx - 11, ty + tht + 2, wood)
        cv.line(cx + 3, ty + tht - 2, cx + 11, ty + tht + 2, wood)

        g = self.c_tree
        half = 52
        top0 = base_y - h
        # 左右斜边（锯齿松针，针尖朝外）
        self._saw(cv, cx, top0, cx - half, base_y, g, 14)
        self._saw(cv, cx, top0, cx + half, base_y, g, 14)
        # 底部针叶边
        self._zig(cv, cx - half, cx + half, base_y, 4, 10, g)
        # 3 道树枝层裙：让"一个三角"有层次，不是光溜溜一片
        for f in (0.34, 0.56, 0.76):
            yy = top0 + int(h * f)
            hh = int(half * f * 1.08)
            self._zig(cv, cx - hh, cx + hh, yy + 4, 4, 8, g)

        # 彩球：按锥体在这一高度的实际宽度摆在轮廓内侧
        # （原来用固定坐标，有球飘在树轮廓外，看着像"树里混进了别的东西"）
        for i, f in enumerate((0.22, 0.40, 0.50, 0.62, 0.72, 0.84)):
            yy = top0 + int(h * f)
            ww = int(half * f * 0.52)
            if ww < 3:
                continue
            cv.circle(cx - ww, yy, 2, self.c_ball[i % 3])
            cv.circle(cx + ww, yy, 2, self.c_ball[(i + 1) % 3])
            if f > 0.5:
                cv.circle(cx, yy + 6, 2, self.c_ball[(i + 2) % 3])
        # 层裙上的小灯串（细碎亮点，让树不空）
        for f in (0.34, 0.56, 0.76):
            yy = top0 + int(h * f) + 1
            hh = int(half * f * 0.86)
            for k, dx in enumerate(range(-hh, hh + 1, 9)):
                if dx:
                    cv.px(cx + dx, yy, self.c_ball[k % 3])

        # 树尖一颗星（抬到树尖上方 14px，和树留出空隙）
        sy = top0 - 14
        cv.glow(cx, sy, self.c_star, cv.tint(self.c_star, 0.32))
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 8.0 if (i % 2) == 0 else 3.4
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
        elif t == "santa":               # 立刻召唤圣诞老人：从屏幕下沿重新起飞
            self.u = 0.14                # 0 = 屏下外侧，0.14 刚好冒头
            self.trail = []
            self.sled_dir = 1
        elif t == "add_snow":
            self.count = min(90, self.count + 10)
            self.setup({"snow": self.count, "wind": self.wind, "santa": self.santa_on})

    def state(self):
        return {"snow": len(self.flakes)}

    def teardown(self):
        self.flakes = []
