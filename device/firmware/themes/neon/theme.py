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
#  v3.0.0：鳐鱼重做（老板反馈飞毯挥翅"平板没立体感"、尾巴"画成静态波浪没意义"）——
#          ①翅膀回老素材 ray_a/b/c（上扬弧立体，裁尾+旋转90°头朝左）——真正的
#            上扬/平展/下压三帧扇翅；②尾巴不烘进素材，运行时行波方程实时画
#            （y=A·|u|^1.6·sin(2πt/T−LAG·|u|)，波从尾根传尾尖，游动才甩成波浪）；
#          ③素材 12→6 bin、62x111、无俯仰无尾相，省 PSRAM
#  v2.5.9：鳐鱼删滑翔-扇翅状态机（老板拍板"滑翔段去掉，保持匀速挥翅"）——
#          翅膀恒速循环、速度恒定（转弯减速保留），bob 浮沉恒锁相
#  v2.5.8：扇翅回源图三帧（老板否 wing_tuck 程序化收翼帧："扁平状不像挥翅，
#          恢复之前翅膀挥动的状态"）；FLAP_T 1.4→1.0s 增强挥动感；尾摆/慢摆
#          滑翔/平游（无俯仰）保留
#  v2.5.7：鳐鱼灵动性三改（老板 2026-12-17）：
#          ①尾鞭持续摆——素材换尾波浪版（12 bin：3 扇翅 × 2 尾相 × 镜像，
#            70×63 ~106KB PSRAM，ray_a 改程序化收翼帧修复源图残影翼丢失），
#            FLAP 翅膀 a→b→c→b、尾相隔帧交替；
#          ②滑翔段不停格——同序列 ×0.45 慢摆，速度/转向缓变保留；
#          ③删 5 档俯仰——老板不要前后翘，永远平游
#  v2.5.6：滑翔-扇翅交替节奏（扇翅段 2.4~3.4s 真扇+回全速 / 滑翔段 2.6~4.0s
#          定格平展翼减速到 55%+转向放缓，各鳐时长随机错开）
#  v2.5.5：鳐鱼外观回第一版正面素材（30 bin，80×59），姿态三招柔化：
#          扇翅回三帧离散切换 0.9→1.4s / 身体浮沉与扇翅相位锁定 ±1.5px /
#          转弯减速+蜿蜒 0.25→0.35rad（背视飞毯+翼展行波路线废弃）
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
# v2.6.0 控制台可调：鱼游速倍率 / 水草摆动速度倍率（setup 从 cfg 读，实时生效）
FISH_SPEED_K = 1.0
PLANT_SPEED_K = 1.0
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
        self.chew = 0.0          # 咬到食物后的张合计时（倒计时）
        self.chew_total = 0.5    # 本次张合总时长（用于算相位：张-合-张-合）
        self.seeking = False     # 是否在追食（分离判断用，和张嘴解耦）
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
                    self.x += dx / d * self.speed * 1.2 * dt * 8 * FISH_SPEED_K
                    self.y += dy / d * self.speed * 0.9 * dt * 8 * FISH_SPEED_K
            # 叠加伞盖脉动带来的轻微上下浮沉
            self.y += math.sin(tm * 1.8 + self.phase) * 0.35 * dt * 8
        elif self.motion == 2:
            self.x += self.dir * self.speed * 0.5 * dt * 8 * FISH_SPEED_K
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
                self.x += self.dir * self.speed * 0.55 * dt * 8 * FISH_SPEED_K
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
            # 食物认领：每条鱼只追"自己认领的"或"无人认领的"食物，避免全群挤同一颗
            # fd[3] = 认领鱼的 idx（-1=无人）；鱼死了/食物被吃会释放
            best = None; bd = 1000.0
            for fd in FOODS:
                if fd[2]:
                    continue
                claimer = fd[3] if len(fd) > 3 else -1
                if claimer != -1 and claimer != self.idx:
                    continue
                d = abs(fd[0] - self.x) + abs(fd[1] - self.y) * 1.4
                if d < bd:
                    bd = d; best = fd
            handled = False
            self.seeking = False
            if self.chew > 0:
                # 咬到食物后的张合动画：用相位在"张嘴帧/游动帧"间交替 = 张-合-张-合
                handled = True
                self.chew -= dt
                elapsed = self.chew_total - self.chew
                phase = int(elapsed / 0.12) % 2   # 每 0.12s 切换一次张/合
                self.mouth = 1 if phase == 0 else 0
                if self.chew <= 0:
                    self.mouth = 0
                    self.state = "cruise"; self.wait = random.uniform(.5, 1.5)
            elif best is not None and bd < 130:
                handled = True
                self.seeking = True
                if len(best) > 3:
                    best[3] = self.idx            # 认领，别的鱼不再抢这颗
                self.mouth = 0                    # 追食途中闭嘴游动，只有咬到才张嘴
                dx = best[0] - self.x; dy = best[1] - self.y
                sx = dx * 0.14 * dt * 8           # 提速：第一时间冲向食物
                sy = dy * 0.13 * dt * 8
                if sx > 4: sx = 4
                elif sx < -4: sx = -4
                if sy > 3.2: sy = 3.2
                elif sy < -3.2: sy = -3.2
                self.x += sx; self.y += sy
                self.dir = 1 if dx > 0 else -1
                # 追食分离：靠太近的鱼互相推开，避免挤成一坨抢食（用 seeking 判断，与张嘴解耦）
                for o in _FISH_LIST:
                    if o is not self and getattr(o, "seeking", False):
                        ox = self.x - o.x; oy = self.y - o.y
                        od2 = ox * ox + oy * oy
                        if 0 < od2 < 1764:         # 42px 内
                            od = math.sqrt(od2)
                            push = 2.0 * (1.0 - od / 42.0)
                            self.x += ox / od * push
                            self.y += oy / od * push
                if bd < 7:
                    best[2] = 1
                    if len(best) > 3:
                        best[3] = -1             # 释放认领（食物已被吃）
                    self.chew_total = random.uniform(.48, .72)  # 2~3 次张合
                    self.chew = self.chew_total
            else:
                self.mouth = 0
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
                    sp = self.speed * self.burst * FISH_SPEED_K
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


# ---- 鳐鱼 v3（gen_ray_v3.py 烘焙：老素材立体翅膀裁尾旋转90° × 镜像 = 6 bin）----
# 加色叠加：黑=0x0000 天然透明，重叠处变亮，贴合 neon 画风。
# 尾巴不在素材里——运行时 Ray.draw 用行波方程实时画（波从尾根传向尾尖）。
# sizes.json 额外带 tail_x/tail_y（尾根在素材内的坐标）。
RAY_FRAMES = {}      # "ray_a" / "ray_c_m" ... -> (w, h, buf)
RAY_W = 0
RAY_H = 0
RAY_TAIL_X = 0       # 尾根在素材内 x（身体右端）
RAY_TAIL_Y = 0       # 尾根在素材内 y（中线）
SIN_TAB = [math.sin(6.28318 * i / 64.0) for i in range(64)]  # 查表正弦
_FLANK = []          # 每行扇翅权重 |u|^1.3（翼根0→翼尖1），setup 预计算
_FL_SIDE = []        # 每行所属翼：+1 上翼 / -1 下翼 / 0 身体中线


class Ray:
    """鳐鱼 v3：老素材立体扇翅（a/b/c/b 循环）+ 运行时行波尾巴。
    老板 2026-12-17 拍板：
      - 翅膀换回老素材（ray_a/b/c.png 上扬弧、有立体透视，裁尾+旋转90°头朝左），
        a=上扬 / b=平展 / c=下压，恢复真扇翅；
      - 尾巴不烘进素材（静态波浪没意义）——运行时按行波方程实时画：
        y = A·|u|^1.6·sin(2πt/T − LAG·|u|)，u=尾根→尾尖归一化，
        振幅梯度递增 + 相位滞后 → 波从尾根传向尾尖，游动时自然甩成波浪。
    保留 v2.5.9：匀速挥翅、恒速巡航（转弯减速）、蜿蜒、±4px/s 镜像迟滞。
    缺帧降级：RAY_FRAMES 空 → 整体跳过。"""
    FLAP = ("a", "b", "c", "b")
    FLAP_T = 1.2        # 交替扇周期 s（半周期单侧抬起）
    FLAP_AMP = 7.0      # 翼尖抬升幅度 px
    SPEED = 24.0        # 巡航速度 px/s
    TURN = 2.6          # 转向速率 rad/s
    # 尾巴行波参数
    TAIL_N = 18         # 尾巴采样点数
    TAIL_STEP = 2.0     # 每点水平间距 px → 尾长 ~36px
    TAIL_AMP = 10.0     # 尾尖振幅 px（够大才看得出甩动）
    TAIL_T = 1.1        # 尾波周期 s（与扇翅 1.0s 接近，协调）
    TAIL_LAG = 4.2      # 相位滞后 rad（波从根传向尖，>π 才出完整波形）
    X0, X1 = 54, 186    # 素材 62 宽（半宽 31）+ 尾长 32 → 留边
    Y0, Y1 = 62, 150    # 素材 111 高（半高 56）→ 翼尖不撞河床

    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.angle = random.uniform(0, 6.28)
        self.tx = self.x; self.ty = self.y
        self._pick()
        self.vx = math.cos(self.angle) * self.SPEED
        self.vy = math.sin(self.angle) * self.SPEED
        self.dir = -1 if self.vx < 0 else 1
        self.fp = random.uniform(0, self.FLAP_T)
        self.bob = 0.0
        self.seed = random.uniform(0, 6.28)

    def _pick(self):
        best = None; bd = -1.0
        for _ in range(4):
            px = random.uniform(self.X0, self.X1)
            py = random.uniform(self.Y0, self.Y1)
            d = (px - self.x) * (px - self.x) + (py - self.y) * (py - self.y)
            if d > bd:
                bd = d; best = (px, py)
        self.tx, self.ty = best

    def update(self, dt, tm):
        self.fp += dt
        dx = self.tx - self.x; dy = self.ty - self.y
        if dx * dx + dy * dy < 64:
            self._pick()
            dx = self.tx - self.x; dy = self.ty - self.y
        want = math.atan2(dy, dx)
        df = want - self.angle
        if df > math.pi: df -= 2 * math.pi
        if df < -math.pi: df += 2 * math.pi
        self.angle += max(-self.TURN * dt, min(self.TURN * dt, df))
        v_eff = self.SPEED * (1.0 - 0.45 * min(1.0, abs(df) / 1.2))
        a = self.angle + math.sin(tm * 0.9 + self.seed) * 0.35
        k = min(1.0, dt * 6.0)
        self.vx += (math.cos(a) * v_eff - self.vx) * k
        self.vy += (math.sin(a) * v_eff - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < self.X0: self.x = self.X0
        elif self.x > self.X1: self.x = self.X1
        if self.y < self.Y0: self.y = self.Y0
        elif self.y > self.Y1: self.y = self.Y1
        tgt = math.cos(self.fp / self.FLAP_T * 6.28318) * 1.5
        self.bob += (tgt - self.bob) * min(1.0, dt * 5.0)
        if self.vx > 4.0:
            self.dir = 1
        elif self.vx < -4.0:
            self.dir = -1

    def _draw_tail(self, fb, rx, ry):
        """运行时行波尾巴：从尾根 (rx,ry) 向游动反方向伸出，逐点画波浪。
        dir>0（头朝左，素材镜像）→ 尾巴向右伸；dir<0 → 向左伸。"""
        out = -self.dir            # 尾巴朝向与头相反：dir=1 头朝右→尾朝左(-1)
        wt = 6.28318 / self.TAIL_T
        tphase = T[0] * wt
        lx = rx; ly = ry
        for i in range(1, self.TAIL_N + 1):
            u = i / self.TAIL_N
            amp = self.TAIL_AMP * (u ** 1.6)     # 振幅从尾根0→尾尖最大
            dy = amp * math.sin(tphase - self.TAIL_LAG * u)
            nx = int(rx + out * i * self.TAIL_STEP)
            ny = int(ry + dy)
            # bresenham 连 (lx,ly)→(nx,ny)（首尾两根也画上）
            dx = abs(nx - lx); sx = 1 if nx > lx else -1
            ddy = -abs(ny - ly); sy = 1 if ny > ly else -1
            err = dx + ddy
            while True:
                _px_fb(fb, lx, ly, 0xFFFF)
                if lx == nx and ly == ny:
                    break
                e2 = err << 1
                if e2 >= ddy:
                    err += ddy; lx += sx
                if e2 <= dx:
                    err += dx; ly += sy
            lx = nx; ly = ny

    def draw(self, fb):
        if not RAY_FRAMES:
            return
        # 固定平展基准帧 ray_b（扇动靠逐行垂直偏移连续实现，不切 a/c 帧）
        key = "ray_b" + ("_m" if self.dir > 0 else "")
        fr = RAY_FRAMES.get(key)
        if fr is None:
            fr = RAY_FRAMES.get("ray_b")
            if fr is None:
                return
        w, h, buf = fr
        px = int(self.x) - w // 2
        py = int(self.y) - h // 2 + int(self.bob)
        # 交替扇：sin>0 只有上翼抬、下翼平；sin<0 只有下翼抬、上翼平
        ph = self.fp / self.FLAP_T * 6.28318
        si = int(ph * 10.1859) & 63
        sv = SIN_TAB[si]                  # -1..1
        up = sv if sv > 0 else 0.0        # 上翼抬起量
        dn = -sv if sv < 0 else 0.0       # 下翼抬起量
        row = W * 2
        frow = w * 2
        # lazy 预计算每行翼展权重（翼根0→翼尖1）与所属翼（+上/-下）
        if len(_FLANK) != h:
            cy = RAY_TAIL_Y
            del _FLANK[:]; del _FL_SIDE[:]
            for yy in range(h):
                u = (cy - yy) / float(cy) if cy else 0.0   # 上翼 u>0，下翼 u<0
                au = abs(u)
                if au > 1.0: au = 1.0
                _FLANK.append(int(self.FLAP_AMP * (au ** 1.3) + 0.5))
                _FL_SIDE.append(1 if u > 0 else (-1 if u < 0 else 0))
        for r in range(h):
            yy = sy = r
            side = _FL_SIDE[yy]
            # 上翼扇出=上移(dy<0)，下翼扇出=下移(dy>0)，另一侧保持平
            if side > 0:
                dy = -int(_FLANK[yy] * up)
            elif side < 0:
                dy = int(_FLANK[yy] * dn)
            else:
                dy = 0
            dx0 = px
            dx1 = px + w
            if dx0 < 0 or dx1 > W:
                continue
            dyy = py + r + dy
            if dyy < 0 or dyy >= H:
                continue
            _fast_blit_add(fb, dyy * row + dx0 * 2, buf, (yy * w) * 2, w)
        # 尾巴接在身体后端（素材内 tail_x/tail_y → 屏幕坐标，随 dir 镜像）
        # dir>0=头朝左(用_m镜像素材)→尾根在素材左侧；dir<0=头朝右(原素材)→尾根在右侧
        root_sx = (w - 1 - RAY_TAIL_X) if self.dir > 0 else RAY_TAIL_X
        rx = int(self.x) - w // 2 + root_sx
        ry = int(self.y) - h // 2 + int(self.bob) + RAY_TAIL_Y
        self._draw_tail(fb, rx, ry)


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
        # v2.6.0 控制台参数：鱼游速 / 水草摆速（倍率，实时生效无需重建精灵）
        global FISH_SPEED_K, PLANT_SPEED_K
        FISH_SPEED_K = max(0.2, min(3.0, float(cfg.get("fishSpeed", 100)) / 100.0))
        PLANT_SPEED_K = max(0.1, min(3.0, float(cfg.get("plantSpeed", 100)) / 100.0))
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
        # v2.5.7：外观换尾鞭波浪素材（12 bin：3 扇翅 × 2 尾相 × 镜像，70×63
        # 共 ~106KB PSRAM，比 v2.5.5 的 30bin 277KB 省一半以上）。
        global RAY_FRAMES, RAY_W, RAY_H
        self.rays = []
        try:
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            if _d and not _d.startswith("/") and ":" not in _d[:3]:
                _d = "/" + _d
            import json
            _sz = json.load(open(_d + "/sizes.json"))
            _w, _h = int(_sz["w"]), int(_sz["h"])
            _tx = int(_sz.get("tail_x", _w - 3))   # 尾根坐标（v3 运行时尾巴）
            _ty = int(_sz.get("tail_y", _h // 2))
            _fr = {}
            for _f3 in ("a", "b", "c"):
                for _m in ("", "_m"):
                    _k = "ray_" + _f3 + _m
                    try:
                        _f = open(_d + "/" + _k + ".bin", "rb")
                    except OSError:
                        continue     # 缺档降级，不炸主题
                    _buf = bytearray(_w * _h * 2)
                    _f.readinto(_buf)
                    _f.close()
                    _fr[_k] = (_w, _h, _buf)
            if "ray_a" not in _fr or "ray_b" not in _fr:
                raise OSError            # 基础扇翅帧缺失 → 整体跳过
            global RAY_TAIL_X, RAY_TAIL_Y
            RAY_FRAMES = _fr; RAY_W = _w; RAY_H = _h
            RAY_TAIL_X = _tx; RAY_TAIL_Y = _ty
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
            # 每 7/PLANT_SPEED_K 帧换一档（控制台实时调摆动速度，根部钉死）
            self._plant_ph = getattr(self, '_plant_ph', 0.0) + PLANT_SPEED_K / 7.0
            ph = int(self._plant_ph) % 12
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
            # 8 颗食物沿水面分散撒开（不再纯随机挤成一堆），第4位=认领者idx(-1无人)
            n_new = 8
            for i in range(n_new):
                fx = 22 + (W - 44) * (i + 0.5) / n_new + random.randint(-8, 8)
                if fx < 15: fx = 15
                elif fx > W - 30: fx = W - 30
                FOODS.append([fx, random.randint(20, 46), 0, -1])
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
                "food": len(FOODS), "ray": len(self.rays),
                "theme": "neon",
                "fishSpeed": int(FISH_SPEED_K * 100),
                "plantSpeed": int(PLANT_SPEED_K * 100)}
