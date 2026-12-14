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
# ============================================================
import math
import random
import gc
import sys

W = 240
H = 240
BED_Y = 153   # 水草带起点（海床上方的水草区，海床线 210 - 水草带高 57）
BG_H = 57
PHASES = 6

try:
    import machine
    machine.freq(240000000)
except Exception:
    pass

try:
    from core.canvas import _fast_blit, _fast_blit_alpha, _fast_extract
except ImportError:
    def _fast_blit(dst, doff, src, soff, n):
        for i in range(n):
            dst[(doff + i) * 2] = src[(soff + i) * 2]
            dst[(doff + i) * 2 + 1] = src[(soff + i) * 2 + 1]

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
C_FOOD = rgb(255, 224, 102)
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
    return int(210 + math.sin(x * 0.05) * 4)

class Fish:
    def __init__(self, kind, x, y, idx):
        self.kind = kind                      # fish_0 / jelly / crab / star / seahorse
        self.idx = idx
        self.x = float(x); self.y = float(y)
        self.motion = 1 if kind == "jelly" else (2 if kind in ("crab", "star", "snail") else (3 if kind == "seahorse" else 0))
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

    def update(self, dt):
        global _OTHERS
        _OTHERS = _FISH_LIST
        self.bt -= dt
        if self.bt <= 0:
            self.burst = random.uniform(0.5, 1.5)
            self.bt = random.uniform(1, 3)
        tm = T[0]
        if self.motion == 1:
            self.y += math.sin(tm * 1.4 + self.phase) * 0.3 * dt * 8
            self.x += math.cos(tm * 0.6 + self.phase) * 0.2 * dt * 8
        elif self.motion == 2:
            self.x += self.dir * self.speed * 0.5 * dt * 8
            if self.x < 40:
                self.x = 40; self.dir = 1
            elif self.x > W - 40:
                self.x = W - 40; self.dir = -1
            self.y = seabed(self.x) - 18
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
                        cy = random.uniform(40, 190)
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
        elif self.y > 190 and self.motion != 2:   # 贴底生物(motion2)由 seabed 决定,不受此限
            self.y = 190

    def sprite_key(self):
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
        ph = int(self.phase + T[0] * 10) % PHASES
        return "%s_%d_%d" % (self.kind, self.dir, ph)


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
        self.plants = []
        for i in range(6):
            self.plants.append({
                "x": 15 + (i * 38 + random.randint(0, 14)) % (W - 30),
                "h": 30 + random.randint(0, 42),
                "seed": random.uniform(0, 6),
                "c": PLANT_COLORS[i % 3],
            })
        self.corals = [{"x": 70, "type": 0}, {"x": 205, "type": 1}]
        self.fish = []
        global _FISH_LIST
        # 与网页 conf 完全一致（480x360 逻辑 → 240x240 屏幕）
        kinds = ["fish_0", "fish_1", "fish_2", "jelly", "seahorse", "star", "crab", "fish_3"]
        conf = [(55, 55), (150, 45), (120, 110), (165, 95),
                (75, 150), (190, 178), (115, 196), (210, 70)]
        for i, k in enumerate(kinds):
            self.fish.append(Fish(k, conf[i][0], conf[i][1], i))
        _FISH_LIST = self.fish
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
            pb = bytearray(3 * 57 * 240 * 2)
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
        for x in range(0, w, 3):
            y = seabed(x)
            sh = 26 + (x * 13) % 9
            put(x, int(y), rgb(sh, sh + 6, sh + 4))
        prev = None
        for x in range(0, w, 3):
            y = int(seabed(x))
            if prev is not None:
                ln(prev[0], prev[1], x, y, C_SAND)
            prev = (x, y)
        for cr in self.corals:
            cx = cr["x"]; cy = int(seabed(cx))
            if cr["type"] == 0:
                for a in (-0.7, -0.35, 0, 0.35, 0.7):
                    ex = cx + a * 12; ey = cy - 20
                    ln(int(cx), int(cy), int(cx + a * 5), int(cy - 12), C_PINK2)
                    ln(int(cx + a * 5), int(cy - 12), int(ex), int(ey), C_PINK2)
                    ln(int(ex), int(ey), int(ex + a * 4), int(ey - 4), C_PINK2)
            else:
                for dx in range(-13, 14):
                    dy = int((1 - (dx * dx) / (13.0 * 13.0)) * 9)
                    ln(cx + dx, cy - dy, cx + dx, cy, C_PINK2)
                for i in (-2, -1, 0, 1, 2):
                    ln(cx, cy, cx + i * 5, cy - 7 + abs(i) * 2, rgb(255, 182, 213))

    def update(self, dt):
        dt = dt / 1000.0   # 框架传毫秒 → 全部内部逻辑用秒
        T[0] += dt
        self.phase = T[0]
        for f in self.fish:
            f.update(dt)
        alive = []
        for fd in FOODS:
            fd[1] += 0.28 * dt * 8
            if fd[1] < seabed(fd[0]) - 3 and not fd[2]:
                alive.append(fd)
        FOODS[:] = alive
        if random.random() < 0.03:
            BUBBLES.append([15 + random.randint(0, W - 60), H - 12, random.randint(1, 2), random.uniform(8, 16)])
        for b in BUBBLES:
            b[1] -= b[3] * dt
        BUBBLES[:] = [b for b in BUBBLES if b[1] > 6]

    def draw(self, cv):
        disp = self.disp
        if disp is None:
            cv.buf[:] = self.bg
            mv = memoryview(self.spr) if self.spr else None
            if mv:
                self.fish.sort(key=lambda f: f.y)
                for f in self.fish:
                    blit_sprite(cv, self.spr, f.sprite_key(), f.x, f.y, mv)
            for b in BUBBLES:
                cv.circle(int(b[0]), int(b[1]), int(b[2]), C_BUBBLE)
            for fd in FOODS:
                cv.glow(int(fd[0]), int(fd[1]), C_FOOD, 0x7A5E)
            return
        bg = self.bg
        row = W * 2
        self.fc = getattr(self, "fc", 0) + 1
        # ---- 动态层整帧重建 fb（CPU 快，PSRAM）----
        fb = self.fb
        fb[:] = bg
        # 水草带（当前相位）叠加（海床线上方的水草，鱼在其前面游过）
        if self.plant_bands:
            ph = (self.fc // 3) % 3
            _fast_blit(fb, BED_Y * row, self.plant_bands, ph * BG_H * row, BG_H * row)
        # 鱼：按 y 深度排序，透明 blit 到 fb（透明像素跳过 → 线叠线不切块）
        if self.spr:
            mv = memoryview(self.spr)
            self.fish.sort(key=lambda f: f.y)
            # 计算 dirty 并集（旧 ∪ 新 矩形）
            dx0 = W; dy0 = H; dx1 = 0; dy1 = 0
            any_fish = False
            for f in self.fish:
                info = SPRITES.get(f.sprite_key())
                if info is None:
                    continue
                w2, h2, off2, bx2, by2 = info
                px = int(f.x) - 24 + bx2
                py = int(f.y) - 22 + by2
                if px < 0 or py < 0 or px + w2 > W or py + h2 > H:
                    continue
                any_fish = True
                # 透明 blit 到 fb
                frow = w2 * 2
                for r in range(h2):
                    d = (py + r) * row + px * 2
                    ss = off2 + r * frow
                    _fast_blit_alpha(fb, d, mv, ss, w2, 0)
                # 扩展 dirty：旧矩形 ∪ 新矩形
                oldr = self.old.get(f.idx)
                x0 = px; y0 = py; x1 = px + w2; y1 = py + h2
                if oldr is not None:
                    x0 = min(oldr[0], x0); y0 = min(oldr[1], y0)
                    x1 = max(oldr[2], x1); y1 = max(oldr[3], y1)
                if x0 < dx0: dx0 = x0
                if y0 < dy0: dy0 = y0
                if x1 > dx1: dx1 = x1
                if y1 > dy1: dy1 = y1
                self.old[f.idx] = (px, py, px + w2, py + h2)
        # 气泡 / 食物画到 fb，并纳入 dirty（含旧位置，避免残影）
        new_b = []
        for b in BUBBLES:
            bx = int(b[0]); by = int(b[1])
            if 2 <= bx <= W - 4 and 2 <= by <= H - 4:
                _circle_fb(fb, bx, by, int(b[2]), C_BUBBLE)
                new_b.append((bx - 2, by - 2, bx + 4, by + 4))
        for ob in getattr(self, "old_b", []):
            if ob[0] < dx0: dx0 = ob[0]
            if ob[1] < dy0: dy0 = ob[1]
            if ob[2] > dx1: dx1 = ob[2]
            if ob[3] > dy1: dy1 = ob[3]
        for nb_ in new_b:
            if nb_[0] < dx0: dx0 = nb_[0]
            if nb_[1] < dy0: dy0 = nb_[1]
            if nb_[2] > dx1: dx1 = nb_[2]
            if nb_[3] > dy1: dy1 = nb_[3]
        self.old_b = new_b
        new_f = []
        for fd in FOODS:
            fx = int(fd[0]); fy = int(fd[1])
            if 2 <= fx <= W - 4 and 2 <= fy <= H - 4:
                _glow_fb(fb, fx, fy, C_FOOD, 0x7A5E)
                new_f.append((fx - 2, fy - 2, fx + 4, fy + 4))
        for of in getattr(self, "old_f", []):
            if of[0] < dx0: dx0 = of[0]
            if of[1] < dy0: dy0 = of[1]
            if of[2] > dx1: dx1 = of[2]
            if of[3] > dy1: dy1 = of[3]
        for nf_ in new_f:
            if nf_[0] < dx0: dx0 = nf_[0]
            if nf_[1] < dy0: dy0 = nf_[1]
            if nf_[2] > dx1: dx1 = nf_[2]
            if nf_[3] > dy1: dy1 = nf_[3]
        self.old_f = new_f
        # push：有鱼则推 dirty 并集；dirty 过大时整帧 push 反而更快
        if any_fish and dx0 < dx1 and dy0 < dy1:
            if dx0 < 0: dx0 = 0
            if dy0 < 0: dy0 = 0
            if dx1 > W: dx1 = W
            if dy1 > H: dy1 = H
            uw = dx1 - dx0; uh = dy1 - dy0
            if uw > 0 and uh > 0 and uw * uh < W * H * 3 // 4:
                # 从 fb 提取 dirty 区域推屏（viper stride 提取，快）
                sc = self.scratch
                nb = uw * uh * 2
                if nb > len(sc):
                    sc = bytearray(nb)
                    self.scratch = sc
                _fast_extract(sc, fb, dy0 * row + dx0 * 2, row, uw, uh)
                disp.push_rect(dx0, dy0, uw, uh, memoryview(sc)[:nb])
            else:
                disp.show(fb)
        else:
            disp.show(fb)

    def command(self, cmd):
        global _FISH_LIST
        t = cmd.get("t")
        if t == "feed":
            for _ in range(8):
                FOODS.append([15 + random.randint(0, W - 60), random.randint(20, 50), 0])
        elif t == "add":
            kind = cmd.get("kind") or "fish"
            if kind == "fish":
                kind = "fish_%d" % random.randint(0, 4)
            elif kind not in ("jelly", "crab", "star", "seahorse", "snail"):
                return
            if len(self.fish) >= 16:
                return
            x = random.uniform(40, W - 40)
            y = random.uniform(50, 190) if kind != "crab" and kind != "star" else 200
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
            self.old = {}
            FOODS.clear()
            BUBBLES.clear()

    def state(self):
        return {"count": len(self.fish), "food": len(FOODS)}
