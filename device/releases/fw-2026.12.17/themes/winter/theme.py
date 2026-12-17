# -*- coding: utf-8 -*-
# themes/winter/theme.py —— 冬季圣诞「圣诞夜小镇广场」
#
# v2.5.0 树摆连续化（还原老板认可的"果冻式"连续晃动手感）：
#   v2.4.0 用美工三帧贴片 a→b→c→b 四拍硬切（±2°）又生硬又弱。v2.5.0 运行时
#   不再用三帧，改为 setup 里以 tree_a.bin 单帧为基预合成 12 帧水平剪切变体：
#     dx(y) = A * ((ay-y)/ay)^1.7 * sin(2π i/N)，ay=树干锚点行，根部行（y≥ay-2）
#     偏移恒 0（房子/地面纹丝不动——硬要求）；键控拷贝跳过 0x0000。
#   播放：预合成两套（幅度烘在帧里，播放时不可缩放）——常态用 A=4px 套全周期
#     连续播放（顶部 ±4px，周期 2.4s 沿用被认可节奏，帧间 ≤2px 平滑无跳变）；
#     boost>0（点「大雪」/shake）时切 A=12px 套全周期（±12px）且相位速度 ×2.2
#     （更强更急的晃动）。
#   树顶金星位置按当前帧的剪切偏移同步横移（按星行高度处的行偏移公式算）。
#   预合成失败（内存不足/文件缺失）→ 回退 v2.4.0 三帧离散方案，不让主题崩。
#
# v2.4.0 修复"树晃房子跟着掰开晃动"：废除 v2.3.0 三帧旋转背景轮播（该方案把
# 与树矩形重叠的房檐也带转了），改为——
#   背景：bg.bin 单帧（bg_winter_v2：教堂房群原位/月/雪堆线/右 1/4 雪人空地，
#         无树零雪花），全程零位移
#   树：tree_a/b/c.bin 独立贴片三帧（美工 ±2° 摆动帧，树干基部锚点在贴片内
#         同一像素位），blit_key 钉在雪堆线上（x=96，锚点 y=211，实测雪堆线），
#         a→b→c→b 四拍各 0.6s（周期 2.4s，沿用被认可节奏，ts 真秒时基）——
#         树摆动时房子/背景纹丝不动
#   星闪：树顶金星位置随摆动帧微移（烘焙时记入 sizes.json tree_star）
#   雪人：snowman.bin 贴右侧 C 位（x≈180，脚踩雪堆线 y≈218）
#   雪橇：sleigh_a/b.bin 两帧（鹿腿换相）自右向左横穿天空 x 300→-110 循环，
#         y≈34±6 正弦起伏，飞行高度与右下雪人 bbox 不相交
#   雪/暴雪：矢量逻辑原样保留，叠画在最上层
# 任一 bin 缺失 → 整体回退 v2.0.0 纯矢量画法（老代码全部保留不删）。
#
# v2.0.0 矢量版说明（回退分支沿用）：
#   远景：弯月 + 星星（会闪）+ 两道远山雪脊 + 薄薄近丘
#   中景：积雪小屋（斜顶积雪/烟囱冒烟/窗内烛光闪/门廊花环/门口礼物盒）
#         教堂钟楼（尖顶十字架/钟窗/拱窗/侧厅/拱门）
#   地面：起伏雪地线 + 两段木栅栏（桩顶积雪）+ 暖光路灯（光晕呼吸）+ 雪地脚印
#   树木：左侧松树/中间主圣诞树（彩球+灯串+树尖星）/右侧两棵松树
#   前景：前景雪坡线（= 墙）+ 雪人（红帽红围巾）
#   角色：圣诞老人+麋鹿雪橇（从雪线后自然走出，四腿奔跑，绕屏换边无痕）
#   雪：默认零星小雪（约 v2.3 密度 1/3）；「大雪」按钮触发 4s 大雪
#      （生成率 ×8、片更大、带横向飘），结束后自然衰减回零星
#
# 内存账：bg 115KB + 树三帧 3×78×124×2≈58KB + 雪人/雪橇 ≈30KB + canvas ≈115KB
# 任一 bin 缺失 → 整体回退 v2.0.0 纯矢量画法（老代码全部保留不删）。

import math
import random

GROUND = 224              # 前景雪线（"墙"）：这条线以下圣诞老人一律被挡住
TREE_X = 96               # 树干基部锚点 x（与旧树位置一致）
TREE_Y = 211              # 树干基部锚点 y：实测 bg 单帧雪堆线在 x=96 处 y≈210
                          # （任务给的 y≈218 下方是空黑会悬空，故压在线上取 211）
TWO_PI = 6.28318
SIN64 = [math.sin(TWO_PI * i / 64.0) for i in range(64)]


def s64(a):
    return SIN64[int(a * 10.1859) & 63]


def poly(cv, pts, c, closed=False):
    prev = pts[0]
    for i in range(1, len(pts)):
        p = pts[i]
        cv.line(int(prev[0]), int(prev[1]), int(p[0]), int(p[1]), c)
        prev = p
    if closed:
        cv.line(int(prev[0]), int(prev[1]), int(pts[0][0]), int(pts[0][1]), c)


def fill_disc(cv, cx, cy, r, c):
    """实心圆：逐行 cv.line（比 cv.disc 的逐像素快一个量级）"""
    rr = r * r
    for dy in range(-r + 1, r):
        half = int(math.sqrt(rr - dy * dy))
        cv.line(cx - half, cy + dy, cx + half, cy + dy, c)


def curve(cv, fn, c, step=10, x0=0, x1=240):
    px_ = x0
    py_ = int(fn(x0))
    x = x0 + step
    while x <= x1:
        y = int(fn(x))
        cv.line(px_, py_, x, y, c)
        px_, py_ = x, y
        x += step


def g_mid(x):
    """中景雪地线（房屋/树根落在这条线上）"""
    return 188 + 3.0 * math.sin(x * 0.025 + 0.5) + 2.0 * math.sin(x * 0.07)


def g_fg(x):
    """前景雪坡线（= 墙）"""
    return 224.0 + 1.6 * math.sin(x * 0.045 + 0.3)


class Theme:
    no_clear = True       # draw() 自己整帧还原背景，主循环免清屏

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.t = 0.0
        self.ts = 0.0         # 位图分支真秒时基（1 t单位=40ms，不能把 t 当秒用）

    # ---------------- 初始化 ----------------
    def setup(self, cfg):
        cv = self.cv
        self.count = int(cfg.get("snow", 18) or 18)
        self.ts = 0.0         # 位图分支真秒时基（秒制节奏统一走 self.ts）
        self.wind = cfg.get("wind", 1)
        self.snow_t = 0.0     # 「大雪」剩余秒数
        self.boost = 0.0
        # ---- 两级雪：常态零星（约用户密度 1/3，小片）；大雪按钮另触发 ----
        self.flake_n = max(6, self.count // 3)

        # ---- 配色：冰蓝/雪白/暖金/圣诞红/松绿 ----
        self.c_snow = cv.rgb(232, 244, 255)       # 雪白（雪人/雪坡/高光）
        self.c_snow_d = cv.rgb(132, 166, 206)     # 雪地线/围栏/烟
        self.c_snow_d2 = cv.rgb(170, 200, 232)    # 雪脊高光
        self.c_mtn = cv.rgb(96, 130, 174)         # 远山
        self.c_ice = cv.rgb(112, 206, 255)        # 冰蓝（树梢/装饰）
        self.c_ice_d = cv.rgb(58, 112, 156)       # 近丘/暗冰蓝
        self.c_wood = cv.rgb(150, 100, 58)        # 树干/树枝手/门
        self.c_wood_hi = cv.rgb(198, 144, 84)
        self.c_green = cv.rgb(64, 226, 130)       # 松树
        self.c_green_d = cv.rgb(34, 140, 96)      # 远松树
        self.c_gold = cv.rgb(255, 210, 110)       # 暖金：灯/星/窗框
        self.c_star = cv.rgb(255, 232, 150)
        self.c_amber = cv.rgb(255, 170, 70)       # 窗内烛光
        self.c_amber_hi = cv.rgb(255, 216, 136)
        self.c_win_dim = cv.rgb(122, 74, 26)      # 窗玻璃暗底光（烘焙）
        self.c_red = cv.rgb(255, 72, 76)          # 圣诞红：帽子/围巾/彩带/礼物
        self.c_coal = cv.rgb(66, 70, 80)          # 煤块眼/纽扣
        self.c_nose = cv.rgb(255, 150, 44)        # 胡萝卜鼻
        self.c_santa = cv.rgb(240, 248, 255)
        self.c_ball = [self.c_red, self.c_ice, self.c_gold]
        self.light_b = [self.c_red, self.c_ice, self.c_gold]
        self.light_d = [cv.tint(self.c_red, 0.38), cv.tint(self.c_ice, 0.38),
                        cv.tint(self.c_gold, 0.38)]

        # ---- 会闪的星 [x, y, 相位, 是否十字星] ----
        random.seed(11)
        self.stars = []
        tries = 0
        while len(self.stars) < 9 and tries < 200:
            tries += 1
            x = random.uniform(5, 235)
            y = random.uniform(5, 50)
            if 34 < x < 72 and 10 < y < 44:        # 别压住月亮
                continue
            if 150 < x < 172 and y < 40:           # 别压住教堂尖顶
                continue
            self.stars.append([int(x), int(y), random.uniform(0, 6.28),
                               1 if len(self.stars) % 5 == 0 else 0])

        # ---- 会发光的窗（框+窗棂每帧叠画做烛光闪）----
        self.wins = [(46, 160, 12, 16, 0), (82, 158, 14, 16, 1)]
        self.rwin = (69, 136, 4, 2)

        # ---- 松树（线段表在 setup 展开，draw 只做高度剪切平移）----
        # 简约版：只留两棵小树 + 一棵主树（index 1 固定给主树，星/灯 referencing 它）
        self.trees = [
            self._mk_tree(18, 192, 62, 15, 2, 2, 0.0, 0),    # 左小树（暗绿）
            self._mk_tree(122, 189, 92, 23, 4, 3, 0.7, 1),   # 主树（亮绿，挂灯/球/星）
            self._mk_tree(222, 188, 58, 14, 2, 2, 1.5, 0),   # 右小树
        ]
        # 主树树尖的星（10 个顶点相对偏移）
        self.star_off = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 7.5 if (i % 2) == 0 else 3.2
            self.star_off.append((int(math.cos(a) * r), int(math.sin(a) * r)))

        # ---- 炊烟 / 雪 / 圣诞老人 ----
        self.smoke = []
        self.smoke_t = 0.0
        self.flakes = []
        for i in range(self.flake_n):
            self.flakes.append([random.uniform(0, 240), random.uniform(0, 240),
                                random.uniform(0.18, 0.5), random.uniform(0, 6.28),
                                1 if random.random() < 0.72 else 0])
        self.santa_on = 0
        self.u = 0.0
        self.sled_x = 124.0
        self.sled_y = GROUND + 20.0
        self.sled_spd = 0.0040
        self.sled_dir = 1
        self.trail = []
        self.gait = 0.0

        # v2.4.0：加载单帧背景 + 树贴片三帧 + 角色贴片（RGB565，纯黑底=键色）。
        # 任一文件缺失 → 全部回退 v2.0.0 纯矢量画法，不让主题崩。
        self.bmp = 0          # 位图分支开关（bg.bin + 树/雪人/雪橇贴片齐备才置 1）
        self.bg = None
        self.trees_bm = []    # [(w, h, buf)] ×3，相位表 0→1→2→1
        self.tree_anchor = (39, 116)   # 树干基部锚点在贴片内坐标（烘焙写入）
        self.tree_star = [(39, 14), (39, 14), (39, 14)]  # 三帧星位（贴片内）
        self.spr = {}
        try:
            import json
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            _sz = json.load(open(_d + "/sizes.json"))
            _w, _h = _sz["bg"]
            _b = bytearray(_w * _h * 2)
            _f = open(_d + "/bg.bin", "rb")
            _f.readinto(_b)
            _f.close()
            self.bg = _b
            _trees = []
            for _k in ("tree_a", "tree_b", "tree_c"):
                _w, _h = _sz[_k]
                _b = bytearray(_w * _h * 2)
                _f = open(_d + "/" + _k + ".bin", "rb")
                _f.readinto(_b)
                _f.close()
                _trees.append((_w, _h, _b))
            self.trees_bm = _trees
            self.tree_anchor = tuple(_sz["tree_anchor"])
            self.tree_star = [tuple(p) for p in _sz["tree_star"]]
            _spr = {}
            for _k in ("snowman", "sleigh_a", "sleigh_b"):
                _w, _h = _sz[_k]
                _b = bytearray(_w * _h * 2)
                _f = open(_d + "/" + _k + ".bin", "rb")
                _f.readinto(_b)
                _f.close()
                _spr[_k] = (_w, _h, _b)
            self.spr = _spr
            self.bmp = 1
            # 雪橇（位图分支）：x -110→300 循环，y 天空航道起伏
            self.sleigh_on = 1
            self.sleigh_x = 300.0
            self.sleigh_y = 34.0
        except Exception:
            self.bmp = 0      # 素材不齐 → v2.0.0 纯矢量
            self.bg = None
            self.trees_bm = []
            self.spr = {}
            self._build_bg()

        # ---- v2.5.0 树摆：预合成水平剪切帧序列（果冻式连续摆动）----
        # 以 tree_a.bin 单帧为基，各合成 N=12 帧（覆盖完整正弦周期 0°~330°）：
        #   dx = round(A * f(y) * sin(2π i/N))，f(y) = ((ay-y)/ay)^1.7
        # ay = 树干锚点行（tree_anchor[1]），根部行（y≥ay-2）偏移恒 0。
        # 预合成两套（幅度烘在帧里，播放时不可缩放）：
        #   tseq_lo：A=4px  常态全周期播放（顶部 ±4px，帧间步进 ≤2px，平滑微摆，
        #            比旧矢量版常态 amp 1.4 略活泼）
        #   tseq_hi：A=12px boost 播放（顶部 ±12px）+ 相位速度 ×2.2 —— 大雪/shake
        #            时更强更急的晃动（旧矢量版 boost amp 6.8 的加强版）
        # 每帧 w*h*2 ≈ 19KB，两套 24 帧 ≈ 464KB（PSRAM 放得下）；合成用行切片拷贝，
        # 一次性 setup 开销 <2s。任一步失败（含 MemoryError）→ 回退三帧离散。
        self.tseq_lo = None
        self.tseq_hi = None
        self.tseq_lo_sdx = []   # 每帧星行处的水平偏移（金星同步横移用）
        self.tseq_hi_sdx = []
        if self.bmp and self.trees_bm:
            def _compose(_A):
                _tw, _th, _tb = self.trees_bm[0]
                _ax, _ay = self.tree_anchor
                _N = 12
                _sx0, _sy0 = self.tree_star[0]      # 星基位（tree_a 原位）
                _fs = ((_ay - _sy0) / float(_ay)) ** 1.7
                _frames = []
                _sdx = []
                for _i in range(_N):
                    _sn = math.sin(TWO_PI * _i / _N)
                    _b = bytearray(len(_tb))
                    for _y in range(_th):
                        _ro = _y * _tw * 2
                        if _y >= _ay - 2:
                            _b[_ro:_ro + _tw * 2] = _tb[_ro:_ro + _tw * 2]
                            continue                # 根部行零位移（硬要求）
                        _f = ((_ay - _y) / float(_ay)) ** 1.7
                        _dx = int(_A * _f * _sn + (0.5 if _sn >= 0 else -0.5))
                        if _dx == 0:
                            _b[_ro:_ro + _tw * 2] = _tb[_ro:_ro + _tw * 2]
                        elif _dx > 0:
                            # 行内容整体右移 dx：src[0 : tw-dx] → dst[dx : tw]
                            _nb = (_tw - _dx) * 2
                            _b[_ro + _dx * 2:_ro + _tw * 2] = _tb[_ro:_ro + _nb]
                        else:
                            # 左移：src[-dx : tw] → dst[0 : tw+dx]
                            _nb = (_tw + _dx) * 2
                            _b[_ro:_ro + _nb] = _tb[_ro - _dx * 2:_ro + _tw * 2]
                    _frames.append((_tw, _th, _b))
                    _sdx.append(int(_A * _fs * _sn + (0.5 if _sn >= 0 else -0.5)))
                return _frames, _sdx
            try:
                self.tseq_lo, self.tseq_lo_sdx = _compose(4.0)
                self.tseq_hi, self.tseq_hi_sdx = _compose(12.0)
                self.trees_bm = []   # 剪切帧就位后释放三帧贴片（省 ~58KB）
            except Exception:
                self.tseq_lo = None
                self.tseq_hi = None  # 内存不足/合成失败 → 回退三帧离散
                self.trees_bm = []
                # 重新加载三帧贴片（前面可能已被上面分支释放或未释放，统一重建）
                try:
                    _trees = []
                    for _k in ("tree_a", "tree_b", "tree_c"):
                        _w, _h = _sz[_k]
                        _b = bytearray(_w * _h * 2)
                        _f = open(_d + "/" + _k + ".bin", "rb")
                        _f.readinto(_b)
                        _f.close()
                        _trees.append((_w, _h, _b))
                    self.trees_bm = _trees
                except Exception:
                    self.bmp = 0     # 连三帧都没了 → 纯矢量
                    self.bg = None
                    self.spr = {}
                    self._build_bg()

    def _mk_tree(self, cx, base_y, h, half, tiers, lpt, phase, bright):
        """展开一棵分层松树：每层三角形 + 锯齿底边，底边挂灯/彩球"""
        segs = []
        lights = []
        tier_h = h / float(tiers)
        for i in range(tiers):
            y_bot = base_y - i * tier_h
            y_top = y_bot - tier_h * 1.26
            if y_top < base_y - h:
                y_top = base_y - h
            w = half * (1.0 - i * 0.21)
            segs.append((cx, int(y_top), int(cx - w), int(y_bot)))
            segs.append((cx, int(y_top), int(cx + w), int(y_bot)))
            teeth = max(3, int(w / 4.5))
            x0 = cx - w
            px_ = x0
            py_ = y_bot
            for k in range(1, teeth + 1):
                nx = x0 + (2.0 * w) * k / teeth
                ny = y_bot + (3 if (k & 1) else 0)
                segs.append((int(px_), int(py_), int(nx), int(ny)))
                px_, py_ = nx, ny
            for k in range(lpt):
                f = (k + 0.5) / lpt
                lx = cx - w * 0.74 + (2.0 * w * 0.74) * f
                ly = y_bot - 3 + (2 if (k & 1) else 0)
                lights.append((int(lx), int(ly), (i + k) % 3, phase + k * 0.9 + i * 1.3,
                               1 if (k % 3 == 0) else 0))
        segs.append((cx, int(base_y - h), cx, int(base_y - h - 5)))
        return (cx, base_y, h, segs, lights, phase, bright)

    # ---------------- 静态景预渲染 ----------------
    def _build_bg(self):
        from core.canvas import Canvas
        bg = Canvas(self.cv.w, self.cv.h)
        bg.clear(0)
        self._moon_static(bg)
        curve(bg, g_mid, self.c_snow_d, 10)
        curve(bg, lambda xx: g_mid(xx) + 1.3, self.c_ice_d, 24)
        self._house_static(bg)
        self._church_static(bg)
        for tr in self.trees:
            self._trunk(bg, tr)
        self._foreground(bg)
        self.bg = bg.buf

    def _moon_static(self, bg):
        """弯月：外圆上"不被内圆盖住"的弧 + 内圆上"在外圆里"的弧拼成月牙"""
        x1, y1, r1 = 52.0, 28.0, 11.0
        x2, y2, r2 = 57.5, 25.5, 9.6
        outer = []
        for i in range(40):
            a = TWO_PI * i / 40.0
            x = x1 + math.cos(a) * r1
            y = y1 + math.sin(a) * r1
            if math.sqrt((x - x2) * (x - x2) + (y - y2) * (y - y2)) >= r2 - 0.4:
                outer.append((int(x), int(y)))
        inner = []
        for i in range(40):
            a = TWO_PI * i / 40.0
            x = x2 + math.cos(a) * r2
            y = y2 + math.sin(a) * r2
            if math.sqrt((x - x1) * (x - x1) + (y - y1) * (y - y1)) <= r1 + 0.4:
                inner.append((int(x), int(y)))
        # 把连续的弧各自连起来（圆上任一连续段，按角度排序即可）
        if outer:
            poly(bg, outer, self.c_gold)
        if inner:
            poly(bg, inner, self.c_gold)
        bg.glow(45, 20, self.c_star, bg.tint(self.c_gold, 0.35))

    def _mountains(self, bg):
        pts = [(0, 76), (12, 58), (26, 72), (42, 52), (58, 70), (74, 60),
               (90, 74), (106, 64), (122, 76), (140, 66), (156, 78),
               (172, 68), (190, 78), (206, 62), (222, 74), (238, 68), (240, 72)]
        poly(bg, pts, self.c_mtn)
        hpts = [(0, 96), (20, 88), (44, 96), (68, 86), (92, 96), (118, 88),
                (144, 98), (170, 88), (198, 98), (224, 88), (240, 94)]
        poly(bg, hpts, self.c_ice_d)
        # 雪脊高光
        for (x0, y0, x1, y1) in ((42, 52, 48, 61), (42, 52, 36, 62),
                                 (206, 62, 212, 70), (74, 60, 79, 67),
                                 (12, 58, 17, 65)):
            bg.line(x0, y0, x1, y1, self.c_snow_d2)

    def _arch_fill(self, bg, cx, y_top, w, h, c):
        r = w // 2
        cy = y_top + r
        rr = r * r
        for y in range(y_top, y_top + h):
            if y < cy:
                dy = y - cy
                half = int(math.sqrt(max(0, rr - dy * dy)))
            else:
                half = r
            bg.line(cx - half, y, cx + half, y, c)

    def _arch_frame(self, bg, cx, y_top, w, h, c):
        r = w // 2
        cy = y_top + r
        pts = []
        for i in range(7):
            a = math.pi + i * math.pi / 6
            pts.append((int(cx + math.cos(a) * r), int(cy + math.sin(a) * r)))
        poly(bg, pts, c)
        bg.line(cx - r, cy, cx - r, y_top + h, c)
        bg.line(cx + r, cy, cx + r, y_top + h, c)
        bg.line(cx - r, y_top + h, cx + r, y_top + h, c)

    def _house_static(self, bg):
        v = self.c_snow
        vd = self.c_snow_d
        # 屋身
        bx0, bx1, by0 = 40, 98, 152
        bg.line(bx0, by0, bx0, int(g_mid(bx0)), v)
        bg.line(bx1, by0, bx1, int(g_mid(bx1)), v)
        # 屋顶（山墙）
        poly(bg, [(32, 152), (69, 114), (106, 152)], v)
        bg.line(32, 152, 106, 152, v)
        # 屋顶积雪：沿两坡的亮白覆盖 + 檐口雪珠
        bg.line(35, 148, 69, 111, self.c_ice)
        bg.line(69, 111, 103, 148, self.c_ice)
        for sx in (38, 50, 62, 74, 86, 98):
            bg.px(sx, 150, self.c_snow)
            bg.px(sx + 1, 151, self.c_snow)
        # 烟囱（右坡上）
        bg.line(84, 104, 84, 131, v)
        bg.line(92, 104, 92, 139, v)
        bg.line(82, 104, 94, 104, v)
        bg.line(82, 108, 94, 108, v)
        bg.line(82, 103, 82, 106, self.c_snow)
        bg.line(94, 103, 94, 106, self.c_snow)
        # 屋顶木纹
        bg.line(56, 136, 60, 142, self.c_ice_d)
        bg.line(80, 138, 84, 132, self.c_ice_d)
        # 门（拱形）
        d_top_fill = 172
        self._arch_fill(bg, 62, 170, 12, int(g_mid(62)) - 170 + 1, self.c_wood)
        self._arch_frame(bg, 62, 170, 12, int(g_mid(62)) - 170 + 1, v)
        bg.line(56, int(g_mid(62)), 68, int(g_mid(62)), v)
        bg.px(65, 180, self.c_gold)
        bg.px(65, 181, self.c_gold)
        # 门上的花环（绿环 + 红蝴蝶结）
        wr = []
        for i in range(10):
            a = TWO_PI * i / 10.0
            wr.append((62 + math.cos(a) * 4, 181 + math.sin(a) * 4))
        poly(bg, wr, self.c_green, closed=True)
        bg.line(60, 178, 62, 180, self.c_red)
        bg.line(64, 178, 62, 180, self.c_red)
        bg.px(62, 181, self.c_red)
        # 窗内暗底光（亮框/窗棂每帧叠画）
        for (x, y, ww, hh, idx) in self.wins:
            for yy in range(y, y + hh + 1):
                bg.line(x, yy, x + ww, yy, self.c_win_dim)
        rcx, rcy, rr, _ = self.rwin
        fill_disc(bg, rcx, rcy, rr - 1, self.c_win_dim)
        # 檐下短彩灯（简约：只留中间一小段）
        for i in range(7):
            xx = 48 + i * 7
            f = (xx - 69) / 21.0
            yy = 155 + int((1.0 - f * f) * 4)
            bg.px(xx, yy + 1, self.c_ball[i % 3])
        bg.line(48, 155, 69, 159, self.c_ice_d)
        bg.line(69, 159, 90, 155, self.c_ice_d)

    def _gift(self, bg, x, y, w, h, c_box, c_rib):
        bg.line(x, y, x + w, y, c_box)
        bg.line(x, y + h, x + w, y + h, c_box)
        bg.line(x, y, x, y + h, c_box)
        bg.line(x + w, y, x + w, y + h, c_box)
        bg.line(x + w // 2, y, x + w // 2, y + h, c_rib)
        bg.line(x, y + h // 3, x + w, y + h // 3, c_rib)
        bg.px(x + w // 2 - 1, y - 2, c_rib)
        bg.px(x + w // 2 + 1, y - 2, c_rib)

    def _church_static(self, bg):
        v = self.c_snow
        vd = self.c_snow_d
        glass = self.c_win_dim
        # 先擦掉塔身/侧厅内部（背景里的远山线、地面线不该穿到建筑里）
        for yy in range(80, int(g_mid(148)) + 1):
            bg.line(149, yy, 169, yy, 0)
        for yy in range(157, int(g_mid(198)) + 1):
            bg.line(173, yy, 197, yy, 0)
        for yy in range(131, 156):
            hh = int((yy - 131) * 0.78)
            bg.line(185 - hh, yy, 185 + hh, yy, 0)
        # 侧厅（塔右）：小山墙 + 拱窗 + 墙
        bg.line(172, 156, 172, int(g_mid(172)), v)
        bg.line(198, 156, 198, int(g_mid(198)), v)
        poly(bg, [(162, 156), (185, 130), (202, 156)], v)
        bg.line(162, 156, 202, 156, v)
        bg.line(164, 152, 185, 127, self.c_ice)
        bg.line(185, 127, 200, 152, self.c_ice)
        self._arch_fill(bg, 187, 164, 9, 17, glass)
        self._arch_frame(bg, 187, 164, 9, 17, self.c_gold)
        bg.line(187, 168, 187, 181, bg.tint(self.c_gold, 0.6))
        bg.line(183, 174, 191, 174, bg.tint(self.c_gold, 0.6))
        # 塔身
        bg.line(148, 78, 148, int(g_mid(148)), v)
        bg.line(170, 78, 170, int(g_mid(170)), v)
        # 塔腰线 + 檐口雪
        bg.line(146, 78, 172, 78, v)
        bg.line(146, 98, 172, 98, v)
        bg.line(150, 102, 168, 102, self.c_ice_d)
        bg.line(150, 140, 168, 140, self.c_ice_d)
        # 尖顶（三边闭合）+ 十字架
        poly(bg, [(159, 34), (145, 78), (173, 78)], v, closed=True)
        bg.line(159, 22, 159, 33, self.c_gold)
        bg.line(154, 27, 164, 27, self.c_gold)
        # 钟窗（拱形玻璃 + 钟）
        self._arch_fill(bg, 159, 82, 10, 13, glass)
        self._arch_frame(bg, 159, 82, 10, 13, self.c_gold)
        poly(bg, [(158, 87), (156, 93), (162, 93), (160, 87)], self.c_gold, closed=True)
        bg.px(159, 94, self.c_gold)
        # 钟盘
        bg.circle(159, 110, 5, self.c_gold)
        bg.line(159, 110, 159, 107, self.c_gold)
        bg.line(159, 110, 162, 111, self.c_gold)
        bg.px(159, 110, self.c_amber_hi)
        # 下层拱窗（带窗棂）
        self._arch_fill(bg, 159, 120, 10, 15, glass)
        self._arch_frame(bg, 159, 120, 10, 15, self.c_gold)
        bg.line(159, 124, 159, 135, bg.tint(self.c_gold, 0.6))
        bg.line(155, 129, 163, 129, bg.tint(self.c_gold, 0.6))
        # 塔门（拱门）
        gy = int(g_mid(153))
        self._arch_fill(bg, 154, 172, 10, gy - 172 + 1, self.c_wood)
        self._arch_frame(bg, 154, 172, 10, gy - 172 + 1, v)
        bg.line(152, 182, 152, gy, self.c_wood_hi)
        bg.line(157, 182, 157, gy, self.c_wood_hi)

    def _trunk(self, bg, tr):
        cx, base_y = tr[0], tr[1]
        w = 5
        bg.rect(cx - w // 2, base_y - 4, w, 10, self.c_wood)
        bg.line(cx, base_y - 3, cx, base_y + 4, self.c_wood_hi)
        bg.line(cx - 8, base_y + 8, cx + 8, base_y + 8, self.c_snow_d2)

    def _draw_fence(self, bg, x0, x1):
        n = max(2, int((x1 - x0) / 9))
        step = (x1 - x0) / float(n)
        tops = []
        for i in range(n + 1):
            px_ = int(x0 + i * step)
            base = g_mid(px_) + 1
            hh = 12 + (i % 2) * 2
            bg.line(px_, int(base), px_, int(base - hh), self.c_snow_d)
            bg.line(px_ + 2, int(base), px_ + 2, int(base - hh), self.c_snow_d)
            bg.line(px_ - 1, int(base - hh), px_ + 3, int(base - hh), self.c_snow)
            tops.append((px_, base, hh))
        for f in (0.45, 0.8):
            prev = None
            for px_, base, hh in tops:
                q = (px_ + 1, base - hh * f)
                if prev:
                    bg.line(int(prev[0]), int(prev[1]), int(q[0]), int(q[1]), self.c_snow_d)
                prev = q

    def _fences(self, bg):
        self._draw_fence(bg, 2, 28)
        self._draw_fence(bg, 198, 238)

    def _lamp(self, bg):
        # 只烘焙灯杆/灯臂；灯罩和光晕每帧画在最上层（前景路灯，不被树挡住）
        x, base = 166, 221
        bg.line(x, base, x, 174, self.c_snow_d)
        bg.line(x + 2, base, x + 2, 174, self.c_snow_d)
        bg.line(x, 174, x + 2, 170, self.c_snow_d)
        bg.line(x + 2, 170, x + 8, 170, self.c_snow_d)
        bg.line(164, 221, 170, 221, self.c_snow_d)
        bg.line(x + 1, 174, x + 1, 220, self.c_ice_d)

    def _footprints(self, bg):
        # 从门口往右下蜿蜒的一串小脚印（贝塞尔采样）
        p0, p1, p2 = (70, 196), (102, 214), (138, 226)
        for i in range(1, 11):
            t = i / 10.0
            u = 1.0 - t
            x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
            y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
            off = 2 if (i & 1) else -2
            bg.px(int(x) + off, int(y), self.c_snow_d2)
            bg.px(int(x) + off + 1, int(y), self.c_snow_d2)

    def _foreground(self, bg):
        # 前景雪坡（= 墙）
        x = 0
        while x < 240:
            y = int(g_fg(x))
            bg.hline(x, y, 2, self.c_snow)
            bg.hline(x, y + 6, 2, self.c_ice_d)
            x += 2
        # 雪坡上的小雪堆
        for (ax, ay, r) in ((70, 228, 12), (150, 230, 16), (214, 226, 10)):
            pts = []
            for i in range(7):
                a = math.pi + i * math.pi / 6
                pts.append((ax + math.cos(a) * r, ay + math.sin(a) * r * 0.5))
            poly(bg, pts, self.c_snow_d)
        # 雪人（站在前景雪坡上）
        self._snowman(bg, 26, 203)

    def _snowman(self, bg, cx, cy):
        w = self.c_snow
        bg.circle(cx, cy + 15, 12, w)
        bg.circle(cx, cy - 2, 8, w)
        for ex in (cx - 4, cx + 1):
            bg.px(ex, cy - 5, self.c_coal)
            bg.px(ex + 1, cy - 5, self.c_coal)
            bg.px(ex, cy - 4, self.c_coal)
            bg.px(ex + 1, cy - 4, self.c_coal)
        bg.line(cx + 1, cy - 1, cx + 9, cy - 2, self.c_nose)
        bg.line(cx + 1, cy, cx + 9, cy - 1, self.c_nose)
        bg.hline(cx - 7, cy + 5, 15, self.c_red)
        bg.hline(cx - 7, cy + 6, 15, self.c_red)
        bg.line(cx + 7, cy + 6, cx + 14, cy + 9, self.c_red)
        bg.line(cx + 14, cy + 9, cx + 19, cy + 6, self.c_red)
        for by in (cy + 10, cy + 15, cy + 20):
            bg.px(cx, by, self.c_red)
            bg.px(cx + 1, by, self.c_red)
        bg.hline(cx - 8, cy - 9, 17, w)
        bg.hline(cx - 8, cy - 8, 17, w)
        bg.line(cx - 8, cy - 9, cx - 12, cy - 14, self.c_red)
        bg.line(cx - 12, cy - 14, cx - 2, cy - 20, self.c_red)
        bg.line(cx - 2, cy - 20, cx + 6, cy - 17, self.c_red)
        bg.line(cx + 6, cy - 17, cx + 8, cy - 9, self.c_red)
        bg.glow(cx - 2, cy - 20, w, bg.tint(w, 0.4))
        bg.line(cx - 9, cy + 2, cx - 21, cy - 2, self.c_wood)
        bg.line(cx - 16, cy, cx - 15, cy - 5, self.c_wood)
        bg.line(cx + 9, cy + 2, cx + 21, cy - 2, self.c_wood)
        bg.line(cx + 16, cy, cx + 15, cy - 5, self.c_wood)

    # ---------------- 逻辑 ----------------
    def update(self, dt):
        k = dt / 40.0
        if k <= 0: k = 1.0
        if k > 3: k = 3.0
        self.t += k
        w = self.cv.w
        h = self.cv.h

        # ---- 两级雪：「大雪」4s（生成率 ×8、片更大、横向飘），结束自然衰减 ----
        if self.snow_t > 0:
            self.snow_t -= dt * 0.001
            self.boost = min(1.0, self.boost + 0.2 * k)   # ~0.2s 拉满
        else:
            self.boost -= 0.02 * k                        # ~2s 衰减回零星
            if self.boost < 0: self.boost = 0.0

        if self.boost > 0.12:
            nsp = 1 + int(self.boost * 7.0)               # 满量 ×8 生成率
            for _ in range(nsp):
                self.flakes.append([random.uniform(-8, w + 8), -2.0,
                                    random.uniform(0.5, 1.05),
                                    random.uniform(0, 6.28),
                                    2 if random.random() < 0.45 else 1])
            if random.random() < 0.5 * self.boost:
                # 树冠抖雪（新树贴片范围）
                self.flakes.append([random.uniform(98, 140), random.uniform(108, 190),
                                    random.uniform(0.7, 1.2), random.uniform(0, 6.28), 2])
        else:
            # 零星常态：维持 flake_n 片小雪
            while len(self.flakes) < self.flake_n:
                self.flakes.append([random.uniform(0, w), random.uniform(0, h),
                                    random.uniform(0.18, 0.5), random.uniform(0, 6.28),
                                    1 if random.random() < 0.72 else 0])

        speed = 1.15 + (self.wind * 0.55) + (self.boost * 3.4)
        drift = 0.16 + self.wind * 0.24 + self.boost * 0.9
        sw = 0.45 + self.boost * 0.5
        tt = self.t * 0.14
        for f in self.flakes:
            f[1] += f[2] * speed * k
            f[0] += drift * k + s64(f[3] + tt) * sw * k
            f[3] += 0.05 * k
            if f[1] > h + 2 or f[0] > w + 10:
                f[0] = random.uniform(-12, w)
                f[1] = -2.0
        cap = self.flake_n + 8
        if self.boost > 0.06:
            cap = 150
        n = len(self.flakes)
        if n > cap:
            del self.flakes[:n - cap]

        # ---- 位图分支：雪橇队横穿天空（y 航道在雪人 bbox 上方，不相交）----
        if self.bmp:
            self.ts += dt * 0.001   # 真秒时基（1 t单位=40ms，秒制节奏用 ts）
            if self.sleigh_on:
                self.sleigh_x -= 80.0 * (dt * 0.001)   # 80px/s 自右向左飞（贴片构图鹿在左朝左），全程约 5.1s
                if self.sleigh_x < -110.0:
                    self.sleigh_x = 300.0
                self.sleigh_y = 34.0 + s64(self.ts * 2.62) * 6.0  # ±6，周期 ~2.4s
            # ---- 雪花逻辑之后共用的部分已在上面跑完，这里直接返回 ----
        else:
            # ---- 炊烟（v2.0.0 矢量景才有烟囱）----
            self.smoke_t += k
            if self.smoke_t > 9.0:
                self.smoke_t = 0.0
                self.smoke.append([88.0, 100.0, 1.2, 1.0])
            sm = []
            for s in self.smoke:
                s[1] -= 0.40 * k
                s[0] += 0.15 * k + s64(s[1] * 0.09) * 0.22 * k
                s[2] += 0.065 * k
                s[3] -= 0.011 * k
                if s[3] > 0 and s[1] > 44:
                    sm.append(s)
            self.smoke = sm

            # ---- 圣诞老人雪橇（矢量版：从雪线后走出）----
            if self.santa_on:
                spd = self.sled_spd * (1.0 + self.wind * 0.10)
                self.u += spd * k
                if self.u >= 1.0:
                    self.u -= 1.0
                    self.trail = []
                u = self.u
                y0 = GROUND + 16.0
                y1 = -52.0
                self.sled_y = y0 - u * (y0 - y1)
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
                    self.trail = []
                if -20.0 < nx < w + 20.0:
                    dx = nx - self.sled_x
                    if 0.4 < dx < 40.0:
                        self.sled_dir = 1
                    elif -40.0 < dx < -0.4:
                        self.sled_dir = -1
                self.sled_x = nx
                self.gait += 0.46 * k
                if -24.0 < nx < w + 24.0 and -12.0 < self.sled_y < GROUND - 10:
                    self.trail.append([nx - 22 * self.sled_dir, self.sled_y + 2, 9.0])
                if len(self.trail) > 16:
                    del self.trail[:len(self.trail) - 16]
            for tr in self.trail:
                tr[2] -= k
            self.trail[:] = [tr for tr in self.trail if tr[2] > 0]

    def _flick(self, i):
        f = 0.72 + 0.28 * s64(self.t * 0.11 + i * 1.9)
        if s64(self.t * 0.53 + i * 3.1) > 0.93:
            f *= 0.6
        return f

    # ---------------- 绘制（每帧） ----------------
    def draw(self, cv):
        w = cv.w
        t = self.t

        # ---- v2.4.0 位图分支：单帧背景 + 树独立贴片摆动 + 贴片动画 ----
        if self.bmp:
            ts = self.ts             # 真秒（秒制节奏统一用 ts，勿用 t：1 t单位=40ms）
            # 树摆相位（v2.5.0：预合成剪切帧序列全周期连续播放；合成失败回退
            # v2.4.0 三帧离散 a→b→c→b 四拍各 0.6s）。房子/背景全程零位移不变。
            if self.tseq_lo is not None:
                if self.boost > 0.05:
                    # boost（大雪/shake）：A=12px 套全序列，相位速度 ×2.2
                    # （步长 0.2/2.2≈0.09s，全周期约 1.1s，强且急的晃动）
                    fi = int(ts / (0.2 / 2.2)) % 12
                    tw, thh, tbuf = self.tseq_hi[fi]
                    sdx = self.tseq_hi_sdx[fi]
                else:
                    # 常态：A=4px 套全序列，每步 0.2s，全周期 2.4s 沿用被认可节奏
                    fi = int(ts / 0.2) % 12
                    tw, thh, tbuf = self.tseq_lo[fi]
                    sdx = self.tseq_lo_sdx[fi]
            else:
                ph = int(ts / 0.6) & 3
                fi = (0, 1, 2, 1)[ph]
                tw, thh, tbuf = self.trees_bm[fi]
                sdx = 0
            cv.buf[:] = self.bg
            # 树贴片：树干基部锚点钉死在雪堆线 (TREE_X, TREE_Y)
            ax, ay = self.tree_anchor
            cv.blit_key(TREE_X - ax, TREE_Y - ay, tbuf, tw, thh)
            # 树顶金星：随当前帧剪切偏移同步横移（星行行偏移烘在 *_sdx）
            if self.tseq_lo is not None:
                sx, sy = self.tree_star[0]
                sx += sdx
            else:
                sx, sy = self.tree_star[fi]
            sx += TREE_X - ax
            sy += TREE_Y - ay
            f = 0.5 + 0.5 * s64(ts * 2.62 + 1.0)
            fill_disc(cv, sx, sy, 3, cv.tint(self.c_star, 0.45 + 0.55 * f))
            if f > 0.6:
                fill_disc(cv, sx, sy, 1, self.c_snow)
            # 雪人：右侧 C 位，脚踩雪堆线 y≈218
            if "snowman" in self.spr:
                sw, sh, buf = self.spr["snowman"]
                cv.blit_key(180 - sw // 2, 218 - sh, buf, sw, sh)
            # 雪橇队：a/b 帧按鹿腿节奏（约 0.42s/步）交替
            if self.sleigh_on and "sleigh_a" in self.spr:
                k = "sleigh_a" if (int(ts * 2.4) & 1) == 0 else "sleigh_b"
                fw, fh, fbuf = self.spr[k]
                cv.blit_key(int(self.sleigh_x), int(self.sleigh_y), fbuf, fw, fh)
            # 飘雪（大雪时 type2 大片：光晕 + 2×2 实心，比零星小点大）
            for fl in self.flakes:
                x = int(fl[0]); y = int(fl[1])
                if fl[4] == 2:
                    cv.glow(x, y, self.c_snow, self.c_snow_d)
                    fill_disc(cv, x, y, 1, self.c_snow)
                elif fl[4] == 1:
                    cv.px(x, y, self.c_snow)
                else:
                    cv.px(x, y, self.c_snow_d2)
            return

        t = self.t
        cv.buf[:] = self.bg

        # ---- 1. 星星（查表闪）----
        for st in self.stars:
            idx = int((1.0 + s64(t * 0.10 + st[2])) * 3.5)
            if idx < 0: idx = 0
            if idx > 7: idx = 7
            if st[3]:
                c = self.c_star if idx > 3 else self.c_gold
                x, y = st[0], st[1]
                cv.px(x, y, c)
                cv.line(x - 2, y, x + 2, y, c)
                cv.line(x, y - 2, x, y + 2, c)
            else:
                cv.px(st[0], st[1], self.c_snow if idx > 2 else self.c_snow_d2)

        # ---- 2. 炊烟 ----
        for s in self.smoke:
            r = int(s[2])
            if r < 1:
                continue
            cv.circle(int(s[0]), int(s[1]), r,
                      cv.tint(self.c_snow_d, 0.45 + 0.55 * s[3]))

        # ---- 3. 屋里的烛光（框 + 窗棂 + 烛火点）----
        for (x, y, ww, hh, idx) in self.wins:
            f = self._flick(idx)
            hi = cv.tint(self.c_amber_hi, f)
            cv.line(x, y, x + ww, y, hi)
            cv.line(x, y, x, y + hh, hi)
            cv.line(x + ww, y, x + ww, y + hh, hi)
            cv.line(x, y + hh, x + ww, y + hh, hi)
            mid = cv.tint(self.c_amber, f * 0.8)
            cv.line(x + ww // 2, y + 1, x + ww // 2, y + hh - 1, mid)
            cv.line(x + 1, y + hh // 2, x + ww - 1, y + hh // 2, mid)
            cx0 = x + ww // 2 - 2
            cy0 = y + hh - 4
            cv.px(cx0, cy0, self.c_amber_hi)
            cv.px(cx0 + 1, cy0, self.c_amber_hi)
        rcx, rcy, rr, ridx = self.rwin
        f = self._flick(ridx)
        cv.circle(rcx, rcy, rr, cv.tint(self.c_amber_hi, f))
        m2 = cv.tint(self.c_amber, f * 0.85)
        cv.line(rcx - rr + 1, rcy, rcx + rr - 1, rcy, m2)
        cv.line(rcx, rcy - rr + 1, rcx, rcy + rr - 1, m2)

        # ---- 4. 松树（树冠随高度剪切摆动 + 灯串闪 + 树尖星）----
        self._draw_trees(cv)

        # ---- 5. 尾迹 ----
        for tr in self.trail:
            ty = tr[1]
            if ty >= GROUND - 3:
                continue
            ff = tr[2] / 9.0
            if ff < 0: continue
            cv.glow(int(tr[0]), int(ty),
                    cv.tint(self.c_snow, 0.22 + ff * 0.5),
                    cv.tint(self.c_snow_d, 0.25))

        # ---- 7. 圣诞老人雪橇（雪线以下一律不画）----
        if self.santa_on and -70 < self.sled_x < w + 70 and self.sled_y < GROUND + 22:
            self.santa(cv, int(self.sled_x), int(self.sled_y),
                       -self.sled_dir, self.gait, GROUND)

        # ---- 8. 飘雪 ----
        for f in self.flakes:
            x = int(f[0]); y = int(f[1])
            if f[4] == 2:
                cv.glow(x, y, self.c_snow, self.c_snow_d)
            elif f[4] == 1:
                cv.px(x, y, self.c_snow)
            else:
                cv.px(x, y, self.c_snow_d2)

    def _draw_trees(self, cv):
        amp = 1.4 + self.boost * 5.4
        phase = self.t * (0.06 + self.boost * 1.0)
        t = self.t
        for (cx, base_y, h, segs, lights, lph, bright) in self.trees:
            n4 = (h >> 2) + 4
            inv = 1.0 / h
            off = []
            for i in range(n4):
                f = i * 4 * inv
                off.append(int(amp * f * s64(phase - f * 2.2)))
            col = self.c_green if bright else self.c_green_d
            for (x0, y0, x1, y1) in segs:
                i0 = (base_y - y0) >> 2
                if i0 < 0: i0 = 0
                elif i0 >= n4: i0 = n4 - 1
                i1 = (base_y - y1) >> 2
                if i1 < 0: i1 = 0
                elif i1 >= n4: i1 = n4 - 1
                cv.line(x0 + off[i0], y0, x1 + off[i1], y1, col)
            # 灯 / 彩球
            lb = self.light_b
            ld = self.light_d
            for (lx, ly, ci, lp, big) in lights:
                i0 = (base_y - ly) >> 2
                if i0 < 0: i0 = 0
                elif i0 >= n4: i0 = n4 - 1
                x = lx + off[i0]
                c = lb[ci] if s64(t * 0.13 + lp) > -0.25 else ld[ci]
                if big:
                    cv.px(x, ly, c)
                    cv.px(x + 1, ly, c)
                    cv.px(x, ly + 1, c)
                    cv.px(x + 1, ly + 1, c)
                else:
                    cv.px(x, ly, c)
        # 主树树尖星（亮/金交替闪）
        tr = self.trees[1]
        scx, sby, sh = tr[0], tr[1], tr[2]
        sx0 = scx
        sy0 = sby - sh - 12
        c = self.c_star if s64(t * 0.18) > -0.3 else self.c_gold
        offs = self.star_off
        ox0, oy0 = offs[0]
        px_ = sx0 + ox0
        py_ = sy0 + oy0
        for i in range(1, 10):
            ox1, oy1 = offs[i]
            nx = sx0 + ox1
            ny = sy0 + oy1
            cv.line(px_, py_, nx, ny, c)
            px_, py_ = nx, ny
        ox1, oy1 = offs[0]
        cv.line(px_, py_, sx0 + ox1, sy0 + oy1, c)

    # ---------------- 圣诞老人雪橇（从雪线后走出 / 鹿四腿奔跑）----------------
    def santa(self, cv, x, y, mirror=1, gait=0.0, clip_y=GROUND):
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

        def pt(px_, py_, col):
            if y + py_ < clip_y:
                cv.px(int(x + px_ * m), int(y + py_), col)

        # ---- 麋鹿 ----
        dx = -30
        g = gait
        bob = s64(g * 2.0) * 0.9
        nod = s64(g + 0.7) * 0.8
        ln(dx - 6, 0 + bob, dx + 8, 0 + bob, c)
        ln(dx - 6, -5 + bob, dx + 8, -5 + bob, c)
        ln(dx - 6, 0 + bob, dx - 6, -5 + bob, c)
        ln(dx + 8, 0 + bob, dx + 8, -5 + bob, c)
        ln(dx - 6, -4 + bob, dx - 13, -7 + nod, c)
        ln(dx - 13, -7 + nod, dx - 18, -6 + nod, c)
        # 鹿角
        ln(dx - 13, -8 + nod, dx - 16, -14 + nod, c)
        ln(dx - 16, -14 + nod, dx - 19, -16 + nod, c)
        ln(dx - 16, -14 + nod, dx - 13, -17 + nod, c)
        ln(dx - 10, -7 + nod, dx - 11, -13 + nod, c)
        ln(dx - 11, -13 + nod, dx - 8, -15 + nod, c)
        # 4 条腿（两段式奔跑）
        for lx, ph, lg in ((-5.0, 3.14159, 1.0), (-2.6, 3.14159 + 0.45, 0.85),
                           (4.6, 0.0, 1.0), (6.4, 0.45, 0.85)):
            a = s64(g + ph)
            a2 = s64(g + ph + 1.5708)
            hipx = dx + lx
            hipy = bob
            kx = hipx + a * 3.2
            ky = hipy + 2.6 - abs(a2) * 0.5
            hx = kx + a * 2.4 + a2 * 0.8
            hy = ky + 3.4 * lg - max(0.0, -a) * 1.6
            ln(hipx, hipy - 0.5, kx, ky, c)
            ln(kx, ky, hx, hy, c)
        ln(dx + 8, -3 + bob, -5, -2 + s64(g) * 0.6, self.c_ball[1])
        # ---- 雪橇 ----
        ln(-9, 9, 14, 9, c)
        ln(-9, 9, -12, 5, c)
        ln(14, 9, 18, 6, c)
        ln(-7, 3, 12, 3, c)
        ln(-7, 3, -7, -3, c)
        ln(12, 3, 12, -7, c)
        ln(-7, -3, -1, -5, c)
        # ---- 圣诞老人 ----
        ln(-4, -4, -4, -10, r)
        ln(-4, -10, 1, -13, r)
        ln(1, -13, 3, -9, r)
        pt(-5, -14, c)
        ln(-5, -8, 1, -8, c)
        ln(-5, -6, 1, -6, c)
        # ---- 礼物袋 ----
        bx0, by0 = 8.0, -9.0
        px0 = bx0 + 5.0
        py0 = by0
        for i in range(1, 9):
            a = i * 0.7854
            px1 = bx0 + s64(a + 1.5708) * 5.0
            py1 = by0 + s64(a) * 5.0
            ln(px0, py0, px1, py1, c)
            px0, py0 = px1, py1
        ln(6, -14, 10, -14, c)

    # ---------------- 交互 ----------------
    def command(self, cmd):
        t = cmd.get("t")
        if t in ("snow", "shake"):    # shake 为旧按钮兼容别名
            self.snow_t = 4.0         # 大雪 4s，结束自然衰减回零星
        elif t in ("santa", "summon", "sleigh"):
            if self.bmp:
                # 位图分支：雪橇队从左侧重新起飞
                self.sleigh_on = 1
                self.sleigh_x = 300.0
            else:
                self.santa_on = 1
                self.u = 0.0
                self.trail = []
                self.sled_dir = 1
                self.gait = 0.0
                self.sled_x = 124.0
                self.sled_y = GROUND + 16.0
        elif t == "dismiss":
            if self.bmp:
                self.sleigh_on = 0
            else:
                self.santa_on = 0
                self.trail = []
        elif t == "add_snow":
            self.count = min(60, self.count + 8)
            self.setup({"snow": self.count, "wind": self.wind})
        elif t == "reset":
            self.setup({"snow": self.count, "wind": self.wind})

    def actions(self):
        if self.bmp:
            acts = [{"k": "snow", "label": "大雪", "icon": "snow"}]
            if self.sleigh_on:
                acts.append({"k": "dismiss", "label": "送走雪橇队", "icon": "santa"})
            else:
                acts.append({"k": "sleigh", "label": "雪橇起飞", "icon": "santa"})
            acts.append({"k": "reset", "label": "重置", "style": "danger"})
            return acts
        if self.santa_on:
            return [
                {"k": "snow", "label": "大雪", "icon": "snow"},
                {"k": "dismiss", "label": "送走圣诞老人", "icon": "santa"},
            ]
        return [
            {"k": "snow", "label": "大雪", "icon": "snow"},
            {"k": "summon", "label": "召唤圣诞老人", "icon": "santa"},
        ]

    def state(self):
        return {"snow": len(self.flakes)}

    def teardown(self):
        self.flakes = []
        self.trail = []
        self.smoke = []
        self.bg = None
        self.bmp = 0            # 退出位图分支
        self.tseq_lo = None     # 释放两套剪切帧序列（24×~19KB ≈ 464KB）
        self.tseq_hi = None
        self.tseq_lo_sdx = []
        self.tseq_hi_sdx = []
        self.trees_bm = []      # 释放 3×~19KB 树贴片（bg 115KB 已随 self.bg 释放）
        self.spr = {}           # 释放 ~30KB 贴片
