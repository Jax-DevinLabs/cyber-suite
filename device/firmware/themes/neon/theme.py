# -*- coding: utf-8 -*-
# ============================================================
#  霓虹简笔鱼缸 v3 —— 精灵 blit 架构（MicroPython / ESP32-S3）
#  画风：老板提供的实拍截图（海绵宝宝式荧光线条）
#  精灵：bake_neon_sprites.py 预渲染（4 摆尾相位 × 镜像 × 5 色）
#  性能：
#    1. CPU 240MHz
#    2. 造景预烘焙底部 80 行底图，每帧 4 段 blit（viper 原生码）
#    3. 鱼 = 区段化精灵 blit（每鱼 ~19 行 × 区段，viper）
#  运动：目标巡游 / 弧线转向 / 冲刺滑行 / 追食张嘴 / 咀嚼
#  v2.5.0：鳐鱼换侧视素材（头朝左 ray_a/b/c + _m 镜像），改水平来回巡航
#          （x∈[40,200] 往返 ~28px/s，y 基线 4~8s 缓变 + 正弦起伏，到边切镜像
#          + 0.3s 上浮转身姿态），扇翅周期 1.2s→0.9s
# ============================================================
import math
import random
import gc
import sys

W = 240
H = 240
BED_Y = 150   # 水草带起点（含整条弯曲河床；150~228 共 78 行）
BG_H = 78
PHASES = 6

try:
    import machine
    machine.freq(240000000)
except Exception:
    pass

try:
    from core.canvas import _fast_blit, _fast_blit_alpha, _fast_blit_add, _fast_extract
except ImportError:
    def _fast_blit(dst, doff, src, soff, n):
        for i in range(n):
            dst[(doff + i) * 2] = src[(soff + i) * 2]
            dst[(doff + i) * 2 + 1] = src[(soff + i) * 2 + 1]

    def _fast_blit_add(dst, doff, src, soff, npix):
        pd = doff; ps = soff
        for i in range(npix):
            j = i * 2
            vh = src[ps + j]; vl = src[ps + j + 1]
            if vh or vl:
                v = (vh << 8) | vl
                o = (dst[pd + j] << 8) | dst[pd + j + 1]
                r = min(31, ((o >> 11) & 31) + ((v >> 11) & 31))
                g = min(63, ((o >> 5) & 63) + ((v >> 5) & 63))
                b = min(31, (o & 31) + (v & 31))
                nv = (r << 11) | (g << 5) | b
                dst[pd + j] = nv >> 8
                dst[pd + j + 1] = nv & 0xFF

    def _fast_blit_alpha(dst, doff, src, soff, npix, key):
        hi = (key >> 8) & 0xFF; lo = key & 0xFF
        for i in range(npix):
            j = (soff + i) * 2
            if src[j] != hi or src[j + 1] != lo:
                dj = (doff + i) * 2
                dst[dj] = src[j]; dst[dj + 1] = src[j + 1]

    def _fast_extract(dst, src, srow0, stride, uw, uh):
        rowb = uw << 1
        for r in range(uh):
            so = srow0 + r * stride
            dst[r * rowb:(r + 1) * rowb] = src[so:so + rowb]

_SPR = None
try:
    from neon_index import SPRITES, SPR_SIZE

    def _load_sprites():
        global _SPR
        if _SPR is None:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            for cand in (_d + "/neon_sprites.bin", "/themes/neon/neon_sprites.bin",
                         "themes/neon/neon_sprites.bin", "neon_sprites.bin"):
                try:
                    f = open(cand, "rb")
                    b = bytearray(SPR_SIZE)
                    f.readinto(b)
                    f.close()
                    _SPR = b
                    break
                except OSError:
                    continue
        return _SPR
except ImportError:
    SPRITES = {}
    def _load_sprites():
        return None

def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

C_BLUE = rgb(94, 143, 232)
C_PINK = rgb(240, 122, 184)
C_CYAN = rgb(92, 211, 232)
C_YELLOW = rgb(245, 210, 74)
C_GREEN = rgb(95, 217, 122)
C_ORANGE = rgb(249, 160, 63)
C_WHITE = rgb(255, 255, 255)
C_FOOD = rgb(163, 108, 54)      # 咖啡褐色（与青色气泡 rgb(79,216,245) 明显区分）
C_SAND = rgb(249, 160, 63)
C_BUBBLE = rgb(79, 216, 245)
C_PINK2 = rgb(240, 122, 184)

FISH_COLOR_NAMES = ["fish_0", "fish_1", "fish_2", "fish_3", "fish_4"]
PLANT_COLORS = [C_GREEN, C_CYAN, C_PINK2]

T = [0.0]
FOODS = []
BUBBLES = []
_OTHERS = []
_FISH_LIST = []
BLACK6 = bytes(6 * 6 * 2)
BLACK4 = bytes(4 * 4 * 2)

def seabed(x):
    # 缓弯海床：两条低频正弦叠加，幅度 ±5；贴底生物 y 跟着走，不再像贴一条直线
    return int(219.0 + 3.4 * math.sin(x * 0.026) + 1.8 * math.sin(x * 0.061 + 1.1))

class Fish:
    def __init__(self, kind, x, y, idx):
        self.kind = kind                      # fish_0 / jelly / crab / star / seahorse
        self.idx = idx
        self.x = float(x); self.y = float(y)
        self.motion = 1 if kind.startswith("jelly") else (2 if kind in ("crab", "snail") else (5 if kind == "star" else (3 if kind == "seahorse" else (4 if kind == "ray" else 0))))
        self.phase = random.uniform(0, PHASES)
        self.speed = random.uniform(3.2, 7.2) if self.motion == 0 else random.uniform(1.6, 4)
        self.dir = 1 if random.random() < 0.5 else -1
        self.angle = 0.0
        self.tx = x; self.ty = y
        self.state = "cruise"
        self.wait = random.uniform(0.2, 1.2)
        self.burst = 1.0
        self.bt = random.uniform(0.5, 2)
        self.size = 1 if random.random() < 0.6 else (0 or 1)
        self.mouth = 0
        self.chew = 0.0
        self.turn = 0.0          # 鳐鱼转身计时（>0 时贴收翼转身精灵）
        # v2.4.1 鱼群波浪巡航参数（仅 motion==0 的鱼）：正弦垂直起伏 + 基准 y 缓变
        self.w_amp = random.uniform(6, 12)    # 波动幅度 px（各鱼不同）
        self.w_om = random.uniform(0.7, 1.4)  # 波动角频率 rad/s（各鱼不同）
        self.by = 0.0             # 当前垂直基准偏移
        self.by_t = 0.0           # 目标基准偏移
        self.wt = random.uniform(4, 8)   # 距下次改变垂直基准的秒数

    def update(self, dt):
        global _OTHERS
        _OTHERS = _FISH_LIST
        self.bt -= dt
        if self.bt <= 0:
            self.burst = random.uniform(0.5, 1.5)
            self.bt = random.uniform(1, 3)
        tm = T[0]
        if self.motion == 1:
            # 水母：缓慢巡游（有目标点、飘忽漂移），不再原地正弦晃
            if self.state == "cruise":
                self.wait -= dt
                if self.wait <= 0:
                    self.tx = random.uniform(35, W - 35)
                    self.ty = random.uniform(45, 175)
                    self.state = "swim"
            else:
                dx = self.tx - self.x; dy = self.ty - self.y
                d = math.sqrt(dx * dx + dy * dy)
                if d < 12:
                    self.state = "cruise"; self.wait = random.uniform(0.5, 1.8)
                else:
                    self.x += dx / d * self.speed * 1.2 * dt * 8
                    self.y += dy / d * self.speed * 0.9 * dt * 8
            # 叠加伞盖脉动带来的轻微上下浮沉
            self.y += math.sin(tm * 1.8 + self.phase) * 0.35 * dt * 8
        elif self.motion == 2:
            self.x += self.dir * self.speed * 0.5 * dt * 8
            if self.x < 40:
                self.x = 40; self.dir = 1
            elif self.x > W - 40:
                self.x = W - 40; self.dir = -1
            self.y = seabed(self.x) - 10   # 精灵底边(f.y+10)贴海床线
        elif self.motion == 3:
            # 海马：直立姿态，垂直上下浮动 + 水平漂移（不倾斜、不追食）
            self.y += math.sin(tm * 0.9 + self.phase) * 2.2 * dt * 8
            self.x += math.sin(tm * 0.35 + self.phase * 1.7) * 0.7 * dt * 8
        elif self.motion == 4:
            # 鳐鱼：平滑滑翔 + 到边收翼转身（转身 0.75s 用专门的三帧姿态）
            self.y += math.sin(tm * 0.7 + self.phase) * 1.6 * dt * 8
            if self.turn > 0:
                self.turn -= dt
                self.y -= 0.35 * dt * 8          # 转身时轻轻抬头
                if self.turn <= 0:
                    self.turn = 0.0
                    self.dir = -self.dir
            else:
                self.x += self.dir * self.speed * 0.55 * dt * 8
                if self.x < 40:
                    self.x = 40; self.turn = 0.75
                elif self.x > W - 40:
                    self.x = W - 40; self.turn = 0.75
            if self.y < 46:
                self.y = 46
            elif self.y > 162:
                self.y = 162
        elif self.motion == 5:
            # 海星：悬在水中缓慢漂浮（不再贴底爬），上下呼吸 + 轻微横向漂移
            self.y += math.sin(tm * 0.75 + self.phase) * 1.1 * dt * 8
            self.x += math.cos(tm * 0.42 + self.phase) * 0.55 * dt * 8
            if self.x < 30:
                self.x = 30
            elif self.x > W - 30:
                self.x = W - 30
            if self.y < 62:
                self.y = 62
            elif self.y > 172:
                self.y = 172
        else:
            best = None; bd = 1000.0
            for fd in FOODS:
                d = abs(fd[0] - self.x) + abs(fd[1] - self.y) * 1.4
                if d < bd:
                    bd = d; best = fd
            handled = False
            if self.chew > 0:
                handled = True
                self.chew -= dt
                if self.chew <= 0:
                    self.state = "cruise"; self.wait = random.uniform(.5, 1.5)
            elif best is not None and bd < 100:
                handled = True
                dx = best[0] - self.x; dy = best[1] - self.y
                sx = dx * 0.1 * dt * 8
                sy = dy * 0.09 * dt * 8
                if sx > 2.5: sx = 2.5
                elif sx < -2.5: sx = -2.5
                if sy > 2: sy = 2
                elif sy < -2: sy = -2
                self.x += sx; self.y += sy
                self.dir = 1 if dx > 0 else -1
                if bd < 6:
                    best[2] = 1
                    self.chew = random.uniform(.4, .8)
            else:
                pass
            if not handled and self.state == "cruise":
                self.wait -= dt
                if self.wait <= 0:
                    # 目标点避让：离其他鱼太近的候选点重选
                    for _try in range(4):
                        cx = random.uniform(30, W - 30)
                        cy = random.uniform(40, 202)
                        ok = True
                        for o in _OTHERS:
                            if o is not self and abs(o.x - cx) < 70 and abs(o.y - cy) < 55:
                                ok = False
                                break
                        if ok:
                            break
                    self.tx = cx; self.ty = cy
                    self.state = "swim"
            elif not handled and self.state == "swim":
                dx = self.tx - self.x; dy = self.ty - self.y
                if dx * dx + dy * dy < 64:
                    self.state = "cruise"; self.wait = random.uniform(.8, 3)
                else:
                    want = math.atan2(dy, dx)
                    df = want - self.angle
                    if df > math.pi: df -= 2 * math.pi
                    if df < -math.pi: df += 2 * math.pi
                    self.angle += max(-0.1, min(0.1, df))
                    sp = self.speed * self.burst
                    self.x += math.cos(self.angle) * sp * dt * 8
                    self.y += math.sin(self.angle) * sp * dt * 8
                    self.dir = 1 if math.cos(self.angle) > 0 else -1
                    # 分离行为：离太近的鱼互相推开（防黑底矩形重叠穿帮）
                    for o in _FISH_LIST:
                        if o is not self:
                            dx2 = self.x - o.x; dy2 = self.y - o.y
                            d2 = dx2 * dx2 + dy2 * dy2
                            if 0 < d2 < 3600:
                                d = math.sqrt(d2)
                                push = 2.2 * (1.0 - d / 60.0)
                                self.x += dx2 / d * push
                                self.y += dy2 / d * push
        if self.x < 28: self.x = 28
        elif self.x > W - 28: self.x = W - 28
        if self.y < 28:
            self.y = 28
        elif self.y > 202 and self.motion != 2:   # 贴底生物(motion2)由 seabed 决定,不受此限
            self.y = 202
        if self.motion == 0:
            # v2.4.1 波浪巡航：正弦垂直起伏（速度=余弦导数，轨迹呈波浪而非直线抖动）
            # + 每 4~8s 随机改变垂直基准 y，缓动过渡（观感从"水平直线"变"波浪巡航"）
            self.wt -= dt
            if self.wt <= 0:
                self.wt = random.uniform(4, 8)
                self.by_t = random.uniform(-12, 12)
            step = (self.by_t - self.by) * min(1.0, dt * 0.8)
            self.by += step
            self.y += step + math.cos(tm * self.w_om + self.phase) * self.w_amp * self.w_om * dt

    def sprite_key(self):
        if self.motion == 4 and self.turn > 0:
            ti = int((0.75 - self.turn) / 0.125)
            if ti > 5: ti = 5
            return "ray_T_%d_%d" % (self.dir, ti)
        if self.mouth > 0.05:
            return "%s_%d_M" % (self.kind, self.dir)   # 抢食张嘴帧
        if self.kind.startswith("fish"):
            # 网页 withFish：tilt = clamp(atan2(vy, |vx|*1.5), ±0.4)——取"竖直相对水平"的倾角
            vx = math.cos(self.angle)
            vy = math.sin(self.angle)
            tilt = math.atan2(vy, abs(vx) * 1.5)
            ai = 0 if tilt < -0.12 else (2 if tilt > 0.12 else 1)
            ph = int(self.phase + T[0] * 10) % 2
            return "%s_%d_%d_a%d" % (self.kind, self.dir, ph, ai)
        ph = int(self.phase + T[0] * 6) % PHASES
        return "%s_%d_%d" % (self.kind, self.dir, ph)


# ---- v2.5.2 美工贴片鳐鱼（gen_ray.py 烘焙：3 扇翅 × 5 俯仰 × 镜像 = 30 bin）----
# 加色叠加：黑=0x0000 天然透明，重叠处变亮，贴合 neon 画风。
# 基础三帧缺失 → RAY_FRAMES 为空 → 鳐鱼整体跳过；俯仰档缺失自动降级平游档。
RAY_FRAMES = {}      # "ray_b" / "ray_b_u2" / "ray_b_u2_m" ... -> (w, h, buf)
RAY_W = 0
RAY_H = 0
RAY_ROW_AMP = []     # 每行波幅系数 AMP·|u|^1.6（setup 预计算，翼尖最大）
RAY_ROW_PH = []      # 每行相位滞后 -LAG·|u|（波从体轴推向翼尖）
RAY_ROW_CY = 0       # 体轴行号（贴片内）
SIN_TAB = [math.sin(6.28318 * i / 64.0) for i in range(64)]   # 行波查表正弦


class Ray:
    """v2.5.4 鳐鱼：翼展行波（调研定稿，案例公式移植）。
    老板反馈 3 帧离散切换"僵硬不柔"——案例归因：整片翼同步平移=木板感。
    全部现成案例（abyssal-garden 蝠鲼 / Maya 表达式翼链 / Godot 官方鱼群）
    的共同手法 = 相位延迟 + 振幅梯度，移植到 2D 贴片：
      - draw 逐行加水平偏移 dx = AMP·|u|^1.6·sin(2πt/T − 1.2|u|)：
        u 为翼展归一化坐标（体轴行=0，上下翼尖=±1）→ 翼根钉死、
        翼尖摆幅最大、相位逐行滞后 → 波从体轴推向翼尖，每帧连续形变；
      - 节奏 WAVE_T=2.6s（缓扇滑翔），身体浮沉与波相位锁定（-cos，±1.5px，
        对齐 Maya 案例"翼下压身微仰"）；
      - 路径不变：随机目标 + TURN 缓动 + 蜿蜒；±17° 侧倾档=转弯压翼（bank）；
      - 只加载滑翔基帧 ray_b 系 10 bin（a/c 发力帧弃用，省 252KB）；
      - 行系数（波幅/相位）setup 预计算查表，板端每帧零 pow 调用。
    素材画布 RAY_W/RAY_H 从 sizes.json 读；缺档自动降级平游档。"""
    WAVE_T = 2.6        # 行波周期 s（缓扇滑翔节奏）
    WAVE_AMP = 5.0      # 翼尖波幅 px（|u|=1 处；半翼展 ~13%，柔而不夸）
    WAVE_LAG = 1.2      # 相位滞后 rad（abyssal-garden 取值：波从体轴传向翼尖）
    SPEED = 24.0        # 巡航速度 px/s
    TURN = 2.6          # 转向速率 rad/s（缓动）
    X0, X1 = 44, 196    # 画布 84 宽（半宽 42）→ 留 2px 边距
    Y0, Y1 = 44, 160    # 画布 75 高（半高 37）→ 底缘最深 197，避开河床(y>200)

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.angle = random.uniform(0, 6.28)      # 当前速度方向
        self.tx = self.x; self.ty = self.y
        self._pick()
        self.vx = math.cos(self.angle) * self.SPEED   # 平滑速度分量（选姿态用）
        self.vy = math.sin(self.angle) * self.SPEED
        self.dir = -1 if self.vx < 0 else 1
        self.ph0 = random.uniform(0, self.WAVE_T)     # 行波相位基准
        self.seed = random.uniform(0, 6.28)           # 蜿蜒相位（各鳐错开）

    def _pick(self):
        # 采 4 个安全区内候选点，取离当前位置最远的 → 换目标时偏向远离
        best = None; bd = -1.0
        for _ in range(4):
            px = random.uniform(self.X0, self.X1)
            py = random.uniform(self.Y0, self.Y1)
            d = (px - self.x) * (px - self.x) + (py - self.y) * (py - self.y)
            if d > bd:
                bd = d; best = (px, py)
        self.tx, self.ty = best

    def update(self, dt, tm):
        dx = self.tx - self.x; dy = self.ty - self.y
        if dx * dx + dy * dy < 64:                # 到达目标（<8px）→ 下一个
            self._pick()
            dx = self.tx - self.x; dy = self.ty - self.y
        want = math.atan2(dy, dx)
        df = want - self.angle
        if df > math.pi: df -= 2 * math.pi
        if df < -math.pi: df += 2 * math.pi
        self.angle += max(-self.TURN * dt, min(self.TURN * dt, df))
        # 轻微正弦蜿蜒：只加在瞬时方向上，大方向仍由缓动转向控制
        a = self.angle + math.sin(tm * 0.9 + self.seed) * 0.25
        # 速度分量平滑（姿态选择用，防瞬变抖动），再积分位移
        k = min(1.0, dt * 6.0)
        self.vx += (math.cos(a) * self.SPEED - self.vx) * k
        self.vy += (math.sin(a) * self.SPEED - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        # 出界保护：位置钳位在安全区
        if self.x < self.X0: self.x = self.X0
        elif self.x > self.X1: self.x = self.X1
        if self.y < self.Y0: self.y = self.Y0
        elif self.y > self.Y1: self.y = self.Y1
        # 朝向迟滞：|vx|>4px/s 才换向，防止竖直游时镜像抖动
        if self.vx > 4.0:
            self.dir = 1
        elif self.vx < -4.0:
            self.dir = -1

    def draw(self, fb):
        if not RAY_FRAMES:
            return
        fu = (T[0] - self.ph0) / self.WAVE_T
        # 身体浮沉与波相位锁定（-cos ±1.5px，翼下压身微仰——Maya 案例手法）
        bob = -math.cos(fu * 6.28318) * 1.5
        # 侧倾档（转弯 bank）：tilt = atan2(vy, |vx|*1.5)，限 ±0.30 rad
        tilt = math.atan2(self.vy, abs(self.vx) * 1.5 + 0.01)
        if tilt > 0.30: tilt = 0.30
        elif tilt < -0.30: tilt = -0.30
        at = abs(tilt)
        if at < 0.085:
            ts = ""            # 平游档
        else:
            ts = ("_u" if tilt < 0 else "_d") + ("1" if at < 0.21 else "2")
        key = "ray_b" + ts + ("_m" if self.dir > 0 else "")
        fr = RAY_FRAMES.get(key)
        if fr is None:         # 缺侧倾档 → 降级平游档
            fr = RAY_FRAMES.get("ray_b")
            if fr is None:
                return
        w, h, buf = fr
        px = int(self.x) - w // 2
        py = int(self.y) - h // 2 + int(bob)
        sy0 = 0
        if py < 0: sy0 = -py; py = 0
        h2 = min(h - sy0, H - py)
        if h2 <= 0:
            return
        row = W * 2
        wt = 6.28318 * fu
        for r in range(h2):
            yy = sy0 + r                     # 贴片内行号
            # 翼展行波：dx = AMP·|u|^1.6·sin(2πfu − LAG·|u|)，体轴行钉死
            off = int(RAY_ROW_AMP[yy] *
                      SIN_TAB[int((wt + RAY_ROW_PH[yy]) * 10.1859) & 63])
            x0 = px + off
            sx = 0
            if x0 < 0:
                sx = -x0; x0 = 0
            w2 = min(w - sx, W - x0)
            if w2 <= 0:
                continue
            _fast_blit_add(fb, (py + r) * row + x0 * 2,
                           buf, (yy * w + sx) * 2, w2)


def _bubble_patch(cv, x, y):
    """6x6 区域：cv.buf 上已画好的气泡（气泡区在纯黑带，背景即黑）"""
    x -= 2; y -= 2
    if x < 0: x = 0
    if y < 0: y = 0
    row = W * 2
    out = bytearray(6 * 6 * 2)
    for r in range(6):
        yy = y + r
        if yy >= H:
            break
        out[r * 12:(r + 1) * 12] = cv.buf[yy * row + x * 2: yy * row + x * 2 + 12]
    return bytes(out)

def _food_patch(cv, x, y):
    x -= 1; y -= 1
    if x < 0: x = 0
    if y < 0: y = 0
    row = W * 2
    out = bytearray(4 * 4 * 2)
    for r in range(4):
        yy = y + r
        if yy >= H: break
        out[r * 8:(r + 1) * 8] = cv.buf[yy * row + x * 2: yy * row + x * 2 + 8]
    return bytes(out)


def _px_fb(fb, x, y, c):
    """直接在 fb 上写一个像素（越界/透明色跳过）"""
    if x < 0 or x >= W or y < 0 or y >= H or c == 0:
        return
    i = (y * W + x) << 1
    fb[i] = c >> 8; fb[i + 1] = c & 0xFF


def _circle_fb(fb, cx, cy, r, c):
    """空心圆（中点画圆），直接写 fb"""
    x = r; y = 0; err = 0
    while x >= y:
        _px_fb(fb, cx + x, cy + y, c); _px_fb(fb, cx + y, cy + x, c)
        _px_fb(fb, cx - y, cy + x, c); _px_fb(fb, cx - x, cy + y, c)
        _px_fb(fb, cx - x, cy - y, c); _px_fb(fb, cx - y, cy - x, c)
        _px_fb(fb, cx + y, cy - x, c); _px_fb(fb, cx + x, cy - y, c)
        y += 1
        if err <= 0:
            err += 2 * y + 1
        if err > 0:
            x -= 1
            err -= 2 * x + 1


def _glow_fb(fb, x, y, c, h):
    """亮芯 + 四邻域暗光晕（只在纯黑上铺光晕），直接写 fb"""
    if x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) << 1
    if h:
        hi = h >> 8; lo = h & 0xFF
        if y > 0:
            j = i - (W << 1)
            if fb[j] == 0 and fb[j + 1] == 0:
                fb[j] = hi; fb[j + 1] = lo
        if y < H - 1:
            j = i + (W << 1)
            if fb[j] == 0 and fb[j + 1] == 0:
                fb[j] = hi; fb[j + 1] = lo
        if x > 0:
            j = i - 2
            if fb[j] == 0 and fb[j + 1] == 0:
                fb[j] = hi; fb[j + 1] = lo
        if x < W - 1:
            j = i + 2
            if fb[j] == 0 and fb[j + 1] == 0:
                fb[j] = hi; fb[j + 1] = lo
    fb[i] = c >> 8; fb[i + 1] = c & 0xFF


def blit_sprite(cv, spr, key, x, y, mv=None):
    """整块矩形精灵 blit（黑底覆盖，单次 memcpy）——带边界裁剪"""
    info = SPRITES.get(key)
    if info is None:
        return
    w, h, off, bx, by = info
    x = int(x) - 24 + bx        # 24/22 = 烘焙画布中心（CX/CY）
    y = int(y) - 22 + by
    # 裁剪：只 blit 屏内部分（不再整帧丢弃）
    sx0 = 0; sy0 = 0
    if x < 0: sx0 = -x; x = 0
    if y < 0: sy0 = -y; y = 0
    w2 = min(w - sx0, W - x)
    h2 = min(h - sy0, H - y)
    if w2 <= 0 or h2 <= 0:
        return
    # 逐行 blit：精灵每行写到屏幕对应行（连续写会把行铺过屏幕宽度）
    row = W * 2
    drow0 = y * row + x * 2
    srow0 = off + sy0 * w * 2 + sx0 * 2
    for r in range(h2):
        d = drow0 + r * row
        src = srow0 + r * w * 2
        cv.buf[d:d + w2 * 2] = mv[src:src + w2 * 2]


class Theme:
    custom_show = True   # 本主题自管推屏（窗口 blit，不走 cv.buf/show）

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.disp = getattr(api, "disp", None)
        self.fish = []
        self.t = 0.0

    def setup(self, cfg):
        # 惰性加载精灵索引（PC 模拟器路径不同，运行时补 sys.path）
        global SPRITES, SPR_SIZE, _SPR
        if not SPRITES or _SPR is None:
            try:
                _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
                if _d and not _d.startswith("/") and ":" not in _d[:3]:
                    _d = "/" + _d      # 板上相对路径补 /，PC 盘符路径不动
                if _d not in sys.path:
                    sys.path.insert(0, _d)
                from neon_index import SPRITES as _SI, SPR_SIZE as _SS
                SPRITES = _SI; SPR_SIZE = _SS
                _f = open(_d + "/neon_sprites.bin", "rb")
                _SPR = bytearray(_SS)
                _f.readinto(_SPR)
                _f.close()
            except Exception:
                pass
        random.seed(42)
        # 评审：原 6 株等间距像"栅栏"→ 改 4 丛、固定错落位置、高低差拉开
        self.plants = []
        plant_spots = ((28, 66), (84, 40), (156, 78), (214, 52))
        for i, (px, ph) in enumerate(plant_spots):
            self.plants.append({
                "x": px,
                "h": ph,
                "seed": random.uniform(0, 6),
                "c": PLANT_COLORS[i % 3],
            })
        self.corals = [{"x": 70, "type": 0}, {"x": 205, "type": 1}]
        self.fish = []
        global _FISH_LIST
        # 初始生物（按已批准的 neon_tank 设定图）：2 鱼 + 2 水母 + 海马/海星/螃蟹，去掉鳐鱼
        kinds = ["fish_0", "fish_1", "jelly_0", "jelly_1", "seahorse", "star", "crab"]
        conf = [(70, 52), (168, 60), (118, 92), (192, 118),
                (150, 158), (88, 186), (172, 200)]
        for i, k in enumerate(kinds):
            self.fish.append(Fish(k, conf[i][0], conf[i][1], i))
        _FISH_LIST = self.fish
        # v2.5.4：只加载滑翔基帧 ray_b 系（5 侧倾 × 镜像 = 10 bin），
        # 拍动由 draw 的翼展行波连续形变实现（a/c 离散帧弃用）。
        global RAY_FRAMES, RAY_W, RAY_H, RAY_ROW_AMP, RAY_ROW_PH, RAY_ROW_CY
        self.rays = []
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            import json
            _sz = json.load(open(_d + "/sizes.json"))
            _w, _h = int(_sz["w"]), int(_sz["h"])
            _fr = {}
            for _s in ("_u2", "_u1", "", "_d1", "_d2"):
                for _m in ("", "_m"):
                    _k = "ray_b" + _s + _m
                    try:
                        _f = open(_d + "/" + _k + ".bin", "rb")
                    except OSError:
                        continue     # 缺档降级，不炸主题
                    _buf = bytearray(_w * _h * 2)
                    _f.readinto(_buf)
                    _f.close()
                    _fr[_k] = (_w, _h, _buf)
            if "ray_b" not in _fr:
                raise OSError            # 滑翔基帧缺失 → 整体跳过
            RAY_FRAMES = _fr; RAY_W = _w; RAY_H = _h
            # 翼展行波行系数（预计算，板端每帧零 pow）：
            # 体轴行 cy 钉死（|u|=0），上下翼尖 |u|=1 摆幅最大、相位滞后 LAG
            global Ray
            RAY_ROW_CY = _h // 2
            RAY_ROW_AMP = []
            RAY_ROW_PH = []
            for _yy in range(_h):
                _au = abs(_yy - RAY_ROW_CY) / float(RAY_ROW_CY)
                RAY_ROW_AMP.append(Ray.WAVE_AMP * _au ** 1.6)
                RAY_ROW_PH.append(-Ray.WAVE_LAG * _au)
            self.rays.append(Ray(random.uniform(90, 160), random.uniform(70, 120)))
        except Exception:
            self.rays = []
            RAY_FRAMES = {}
        FOODS.clear()
        BUBBLES.clear()
        self.spr = _SPR
        self.bg = bytearray(W * H * 2)   # 整帧底图
        self.bake_bottom()
        # 水草 3 相位带（底部 80 行）
        self.plant_bands = None
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            pf = open(_d + "/plant_phases.bin", "rb")
            pb = bytearray(12 * 78 * 240 * 2)   # 12 相位连续摆动 + 78 行河床带
            pf.readinto(pb)
            pf.close()
            self.plant_bands = pb
        except Exception:
            pass
        self.first = True
        self.old = {}
        self.scratch = bytearray(48 * 32 * 2)   # 4KB 合成缓冲（内部 SRAM）
        self.fb = bytearray(W * H * 2)          # 全帧缓冲（PSRAM）：记录屏幕完整状态，供透明叠加
        self.old_b = []
        self.old_f = []
        self.spr = _SPR

    def bake_bottom(self):
        w = W
        buf = self.bg
        mv_bg = memoryview(self.spr) if self.spr else None
        def put(x, y, c):
            if y < 0 or y >= H or x < 0 or x >= w or c == 0:
                return
            i = (y * w + x) << 1
            buf[i] = c >> 8; buf[i + 1] = c & 0xFF
        def ln(x0, y0, x1, y1, c):
            dx = abs(x1 - x0); dy = -abs(y1 - y0)
            sx = 1 if x0 < x1 else -1
            sy = 1 if y0 < y1 else -1
            err = dx + dy
            while True:
                put(x0, y0, c)
                if x0 == x1 and y0 == y1:
                    break
                e2 = err << 1
                if e2 >= dy:
                    err += dy; x0 += sx
                if e2 <= dx:
                    err += dx; y0 += sy
        prev = None
        for x in range(0, w, 3):
            y = int(seabed(x))
            if prev is not None:
                ln(prev[0], prev[1], x, y, C_SAND)
            prev = (x, y)
        # 珊瑚不烘焙进 bg：改由 coral_0/1 精灵在 draw 时 blit（支持动态增删）

    def update(self, dt):
        dt = dt / 1000.0   # 框架传毫秒 → 全部内部逻辑用秒
        T[0] += dt
        self.phase = T[0]
        for f in self.fish:
            f.update(dt)
        for r in self.rays:
            r.update(dt, T[0])
        alive = []
        for fd in FOODS:
            fd[1] += 3.0 * dt * 8     # 下落约 0.79px/帧 ≈ 9 秒落底（原 0.074px/帧要 100 秒，会堆积压制帧率）
            if fd[1] < seabed(fd[0]) - 3 and not fd[2]:
                alive.append(fd)
        FOODS[:] = alive
        if len(FOODS) > 20:          # 上限 20：每颗食物每帧都要画 glow，过多会压帧率
            FOODS[:] = FOODS[-40:]
        if random.random() < 0.03:
            BUBBLES.append([15 + random.randint(0, W - 60), H - 12, random.randint(1, 2), random.uniform(8, 16)])
        for b in BUBBLES:
            b[1] -= b[3] * dt
        BUBBLES[:] = [b for b in BUBBLES if b[1] > 6]

    def draw(self, cv):
        disp = self.disp
        bg = self.bg
        row = W * 2
        self.fc = getattr(self, "fc", 0) + 1
        # ---- 动态层整帧重建 fb（预览台与真机同一条路径，避免两边效果不一致）----
        fb = self.fb
        fb[:] = bg
        # 水草带（当前相位）叠加（海床线上方的水草，鱼在其前面游过）
        if self.plant_bands:
            ph = (self.fc // 7) % 12          # 每 7 帧换一档，12 档≈84 帧周期（v2 连续摆动）
            _fast_blit(fb, BED_Y * row, self.plant_bands, ph * BG_H * row, BG_H * row)
        # 珊瑚：精灵 blit 到海床（水草带之后画，避免被水草带黑底覆盖；支持动态增删）
        if self.spr and self.corals:
            mv2 = memoryview(self.spr)
            for cr in self.corals:
                info = SPRITES.get("coral_%d" % cr["type"])
                if info is None:
                    continue
                w2, h2, off2, bx2, by2 = info
                px = int(cr["x"]) - w2 // 2
                py = seabed(0) - h2          # 精灵底边贴海床线
                if px < 0 or py < 0 or px + w2 > W or py + h2 > H:
                    continue
                for r in range(h2):
                    d = (py + r) * row + px * 2
                    ss = off2 + r * (w2 * 2)
                    _fast_blit_add(fb, d, mv2, ss, w2)
        # 鱼：按 y 深度排序，饱和叠加到 fb（黑=透明，重叠处更亮，不切黑方块）
        if self.spr:
            mv = memoryview(self.spr)
            self.fish.sort(key=lambda f: f.y)
            for f in self.fish:
                info = SPRITES.get(f.sprite_key())
                if info is None:
                    continue
                w2, h2, off2, bx2, by2 = info
                px = int(f.x) - 24 + bx2
                if f.motion == 2:               # 螃蟹/蜗牛：底边精确贴弯曲河床
                    py = int(seabed(f.x)) - h2 + 1
                else:
                    py = int(f.y) - 22 + by2
                if px < 0 or py < 0 or px + w2 > W or py + h2 > H:
                    continue
                frow = w2 * 2
                for r in range(h2):
                    d = (py + r) * row + px * 2
                    ss = off2 + r * frow
                    _fast_blit_add(fb, d, mv, ss, w2)
        # 鳐鱼贴片（加色叠加，水平来回巡航于安全区 y 42~165，画在鱼之后不挡河床生物）
        for r in self.rays:
            r.draw(fb)
        # 气泡 / 食物画到 fb（整帧重建，无需记录旧位置）
        for b in BUBBLES:
            bx = int(b[0]); by = int(b[1])
            if 2 <= bx <= W - 4 and 2 <= by <= H - 4:
                _circle_fb(fb, bx, by, int(b[2]), C_BUBBLE)
        for fd in FOODS:
            fx = int(fd[0]); fy = int(fd[1])
            if 2 <= fx <= W - 4 and 2 <= fy <= H - 4:
                _glow_fb(fb, fx, fy, C_FOOD, 0x3922)
        # 整帧推送（80MHz 下比 dirty push_rect 更快，且省掉 dirty 计算的内存分配）
        if disp is not None:
            disp.show_fast(fb)
        else:
            cv.buf[:] = fb

    def command(self, cmd):
        global _FISH_LIST
        t = cmd.get("t")
        if t == "feed":
            for _ in range(8):
                FOODS.append([15 + random.randint(0, W - 60), random.randint(20, 50), 0])
        elif t == "add":
            kind = cmd.get("kind") or "fish"
            if kind == "coral":
                # 珊瑚贴海床（静态装饰，加入底图后重烘一次；常态零成本）
                if len(self.corals) >= 12:
                    return
                self.corals.append({"x": W // 2, "type": random.randint(0, 1)})
                # 重新均匀铺开所有珊瑚（避免挤成一坨）
                cnt = len(self.corals)
                if cnt > 1:
                    for i, cr in enumerate(self.corals):
                        cr["x"] = 20 + i * (W - 40) // (cnt - 1)
                self.bg = bytearray(W * H * 2)
                self.bake_bottom()
                return
            if kind == "fish":
                # 鱼最多 3 条，且颜色互不相同（从 5 色里挑未用的）
                used = []
                for f in self.fish:
                    if f.kind.startswith("fish_"):
                        used.append(int(f.kind[5:]))
                if len(used) >= 3:
                    return
                avail = [i for i in range(5) if i not in used]
                if not avail:
                    return
                kind = "fish_%d" % random.choice(avail)
            elif kind == "jelly":
                # 水母最多 3 只，颜色互不相同
                used = []
                for f in self.fish:
                    if f.kind.startswith("jelly_"):
                        used.append(int(f.kind[6:]))
                if len(used) >= 3:
                    return
                avail = [i for i in range(3) if i not in used]
                if not avail:
                    return
                kind = "jelly_%d" % random.choice(avail)
            elif kind == "ray":
                # v2.5.0：鳐鱼用美工侧视贴片（Ray 类），水平来回巡航，最多 3 条
                if len(self.rays) >= 3:
                    return
                self.rays.append(Ray(random.uniform(60, 180),
                                     random.uniform(50, 150)))
                return
            elif kind not in ("crab", "star", "seahorse", "snail"):
                return
            if len(self.fish) >= 16:
                return
            x = random.uniform(40, W - 40)
            y = random.uniform(50, 202) if kind != "crab" and kind != "star" else 212
            self.fish.append(Fish(kind, x, y, len(self.fish)))
            _FISH_LIST = self.fish
        elif t == "reset":
            kinds = ["fish_0", "fish_1", "fish_2", "fish_3", "crab", "star", "seahorse"]
            conf = [(60, 60), (175, 50), (110, 110), (195, 95),
                    (100, 196), (185, 198), (45, 150)]
            self.fish = []
            for i, k in enumerate(kinds):
                self.fish.append(Fish(k, conf[i][0], conf[i][1], i))
            _FISH_LIST = self.fish
            # 鳐鱼回到初始一条（安全区内自由巡航，与 setup 一致）
            self.rays = []
            if RAY_FRAMES:
                self.rays.append(Ray(random.uniform(90, 160),
                                     random.uniform(70, 120)))
            self.old = {}
            FOODS.clear()
            BUBBLES.clear()

    def state(self):
        return {"count": len(self.fish), "coral": len(self.corals),
                "food": len(FOODS), "ray": len(self.rays)}
