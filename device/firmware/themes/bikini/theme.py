# -*- coding: utf-8 -*-
# ============================================================
#  比奇堡霓虹缸 bikini v3.0.0 —— 精灵 blit 架构 + AI 3D 翻滚序列帧
#  （MicroPython / ESP32-S3；板端 ~38ms/帧）
#
#  架构：v1 高性能精灵 blit 骨架（viper span blit / ptr32 底图拷贝 / 加色封顶 /
#        setup 自检 / 缩放调暗烘焙缓存）+ AI 序列帧播放（每帧只做「相位→帧号」
#        选择 + 一次 span blit 调用，无逐像素实时绘制）。
#
#  精灵 key 契约（baker 交付 bikini_sprites.bin + bikini_index.py，111 key）：
#    AI 序列（黑底透明，24 帧循环，素材已按 0.62/0.55/0.45 预缩放）：
#      ai_whale_0..23   鲸鲨完整 360° 3D 翻滚（侧视→侧翻→俯冲→头朝下→翻转→回正）
#      ai_jelly_0..23   两只紫色水母脉动
#      ai_puffer_0..23  黄色河豚旋转
#    静态/原有：sb_1_0/1, pj_1_0/1, fish_±1_0..3, weed_1_0..2
#    phase→frame: index = int(phase / (2π) * N) % N；AI 组 N=24，fish=4。
#    AI 帧朝向已烘进素材，不做水平镜像；用 bbox 中心对齐避免每帧跳位。
#
#  场景布局（对齐 doc/ref/bikini/ai_seq_tank_sim.png）：
#    底：海床线 y≈228；海绵宝宝 x=62 / 派大星 x=110 / 海草 x=185,218；
#    上：AI 鲸鲨 y50~84 x84~196 缓巡游播放 3D 翻滚；河豚 y85~115 x104~152；
#    小鱼×3 分车道；AI 水母×2 y130~165 缓慢漂浮；气泡 8 颗常驻；暗星 + 黄青动态光点。
#
#  互动：feed 8 颗食物认领追食（仅小鱼追，AI 生物不追）；tap 全员加速 1.4s
#        + 12 气泡爆发；add fish≤5 / jelly≤3 / whale≤2；reset 重建。
#
#  性能设施（详见 _add_perpix / _spans_blit / _bg_copy 注释）：
#    1) span 压成 6 字节/条扁平表，板端一条 viper 调遍所有 span；
#    2) 加色逐通道封顶 r≤27/g≤58/b≤24，重叠不凑出纯白 0xFFFF；
#    3) 缩放/调暗在首次使用时烘焙缓存（setup 预热本缸全部变体）；
#    4) 整帧底图 ptr32 字拷贝；setup 做 viper vs Python 逐字节自检。
#  降级：bin/index 缺失或 key 缺帧时少画对应精灵，绝不崩。
# ============================================================
import math
import random
import gc
import sys

W = 240
H = 240
BK = 120          # 烘焙画布中心（240x240）——blit 锚点契约
ROW = W * 2
FULL = W * H * 2
TAU = 6.283185307179586
BASE_BUB = 8      # 常驻气泡数（循环补充）
MAX_BUB = 28      # 含彩蛋爆发的气泡上限
MAX_FOOD = 24

try:
    import machine
    machine.freq(240000000)
except Exception:
    pass

try:
    from core.canvas import _fast_blit, _fast_blit_alpha, _fast_blit_add, _fast_extract
except ImportError:
    def _fast_blit(dst, doff, src, soff, n):
        dst[doff:doff + n] = src[soff:soff + n]

    def _fast_blit_add(dst, doff, src, soff, npix):
        pd = doff; ps = soff
        for i in range(npix):
            j = i * 2
            vh = src[ps + j]; vl = src[ps + j + 1]
            if vh or vl:
                v = (vh << 8) | vl
                o = (dst[pd + j] << 8) | dst[pd + j + 1]
                q = o + v
                if q > 0xFFFF:
                    q = 0xFFFF
                dst[pd + j] = q >> 8
                dst[pd + j + 1] = q & 0xFF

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

# ---- 带通道上限的饱和加色 + 区段化绘制（游泳层专用）----
# 多只发光生物的密集线稿重叠时，逐通道饱和相加会凑满 RGB565 纯白（0xFFFF）
# 形成刺眼白斑。给合成的 r/g/b 各设上限（27/58/24），任何叠加组合都不可能
# 三通道同时打满 → 白斑从根上消除；单精灵颜色只损失顶格 1~2 级，不可感。
#
# 绘制路径（setup() 里 _pick_add() 自检定版并打印一次）：
#   _spans_blit —— 烘焙期把 span 压成 6 字节/条 (row,xs,xl) 的扁平表，
#                  板端一条 viper 原生码调遍全部 span（copy 段 memcpy /
#                  add 段逐像素封顶），Python 每只生物只剩 1 次调用。
#                  必须用 ptr8 拆 hi/lo：fb 是大端字节流，ptr16 在小端
#                  ESP32 上字节序颠倒（旧版 ptr16 加色通道拆位是错的，已修）。
#   _spans_blit_py —— PC 仿真 / viper 不可用时的逐 span Python 兜底。
#   _bg_copy —— 整帧底图 32bit 字拷贝（实测 115KB：切片赋值 25ms /
#               ptr8 循环 21ms / ptr32 循环 ~7ms，用 ptr32）。
# 注意 viper 块里 W/H/ROW 用字面量 240/240/480（模块常量，改分辨率需同步改）。

def _add_perpix(dst, doff, src, soff, npix):
    # 逐像素封顶加色：语义基准（自检参照 + PC 兜底）
    pd = doff; ps = soff
    for i in range(npix):
        j = i + i
        sh = src[ps + j]; sl = src[ps + j + 1]
        if sh or sl:
            q = ((dst[pd + j] << 8) | dst[pd + j + 1]) + ((sh << 8) | sl)
            r = (q >> 11) & 31
            if r > 27:
                r = 27
            g = (q >> 5) & 63
            if g > 58:
                g = 58
            b = q & 31
            if b > 24:
                b = 24
            q = (r << 11) | (g << 5) | b
            dst[pd + j] = q >> 8
            dst[pd + j + 1] = q & 0xFF


def _spans_blit_py(fb, mv, off, w, flat, nspan, px0, py0, add):
    # 扁平 span 表逐条绘制（Python 兜底）。flat = 每 span 3 个 uint16 (r,xs,xl)
    # 小端（与 viper ptr16 在 ESP32 上的读序一致）
    for i in range(nspan):
        k = i * 6
        r = flat[k] | (flat[k + 1] << 8)
        xs = flat[k + 2] | (flat[k + 3] << 8)
        xl = flat[k + 4] | (flat[k + 5] << 8)
        sy = py0 + r
        if sy < 0 or sy >= 240:
            continue
        sx = px0 + xs
        ex = sx + xl
        cs = 0
        if sx < 0:
            cs = -sx; sx = 0
        if ex > 240:
            ex = 240
        if ex <= sx:
            continue
        s = off + (r * w + xs + cs) * 2
        d = sy * 480 + sx * 2
        n = ex - sx
        if add:
            _add_perpix(fb, d, mv, s, n)
        else:
            fb[d:d + n + n] = mv[s:s + n + n]


_spans_blit = _spans_blit_py
_bg_copy = None
_add_viper = None

try:
    import micropython

    @micropython.viper
    def _bg_copy(dst, src, nw: int):
        # 整帧底图 32bit 字拷贝（bytearray 基址 GC 对齐到 4 字节）
        pd = ptr32(dst)
        ps = ptr32(src)
        i = 0
        while i < nw:
            pd[i] = ps[i]
            i += 1

    @micropython.viper
    def _add_viper(dst, doff: int, src, soff: int, npix: int):
        # 32-bit 安全：doff/soff 均为 viper int（ESP32 上 32 位有符号，机器字运算）。
        # 调用方约定 src 已是「精灵独立缓冲」或 soff 为精灵内小偏移（<65535）。
        pd = ptr8(dst)
        ps = ptr8(src)
        d = int(doff)
        o = int(soff)
        i = 0
        while i < npix:
            j = i + i
            sh = ps[o + j]
            sl = ps[o + j + 1]
            if sh != 0 or sl != 0:
                q = ((pd[d + j] << 8) | pd[d + j + 1]) + ((sh << 8) | sl)
                r = (q >> 11) & 31
                if r > 27:
                    r = 27
                g = (q >> 5) & 63
                if g > 58:
                    g = 58
                b = q & 31
                if b > 24:
                    b = 24
                q = (r << 11) | (g << 5) | b
                pd[d + j] = q >> 8
                pd[d + j + 1] = q & 0xFF
            i += 1

    @micropython.viper
    def _spans_blit(fb, mv, off: int, w: int, flat, nspan: int, px0: int, py0: int, add: int):
        # 32-bit 安全契约：mv 必须是「单个精灵的独立缓冲」，off 为精灵内偏移。
        # _get_render 已把 bin 大区段切成独立 bytearray、off 恒为 0，故下面
        #   s = off + (r*w+xs+cs)*2
        # 的最大值为 143*147*2≈42042，远小于 65535，不依赖 32 位整数不被截断的假设。
        # 若把整块 1.5MB bin 连同 off>65535 直接传进来，真机原生码会按低 16 位截断 → 撕裂。
        pd = ptr8(fb)
        ps = ptr8(mv)
        pf = ptr16(flat)
        off = int(off)
        i = 0
        while i < nspan:
            k = i + i + i
            r = pf[k]
            xs = pf[k + 1]
            xl = pf[k + 2]
            sy = py0 + r
            if sy >= 0 and sy < 240:
                sx = px0 + xs
                ex = sx + xl
                cs = 0
                if sx < 0:
                    cs = -sx
                    sx = 0
                if ex > 240:
                    ex = 240
                if ex > sx:
                    s = off + (r * w + xs + cs) * 2
                    d = sy * 480 + sx * 2
                    j = 0
                    if add == 0:
                        n = (ex - sx) + (ex - sx)
                        while j < n:
                            pd[d + j] = ps[s + j]
                            j += 1
                    else:
                        while j < ex - sx:
                            jj = j + j
                            sh = ps[s + jj]
                            sl = ps[s + jj + 1]
                            if sh != 0 or sl != 0:
                                q = ((pd[d + jj] << 8) | pd[d + jj + 1]) + ((sh << 8) | sl)
                                rr = (q >> 11) & 31
                                if rr > 27:
                                    rr = 27
                                gg = (q >> 5) & 63
                                if gg > 58:
                                    gg = 58
                                bb = q & 31
                                if bb > 24:
                                    bb = 24
                                q = (rr << 11) | (gg << 5) | bb
                                pd[d + jj] = q >> 8
                                pd[d + jj + 1] = q & 0xFF
                            j += 1
            i += 1
except Exception:
    _spans_blit = _spans_blit_py
    _bg_copy = None
    _add_viper = None


_ADD_MODE = "py"

def _pick_add():
    # 自检：viper 输出必须与 Python 参考逐字节一致才启用，否则回退；
    # 同时确认 viper 在板端真的编译可用（setup 打印一次）
    global _ADD_MODE, _spans_blit
    n = 137
    src = bytearray(n * 2); dst = bytearray(n * 2)
    for i in range(n):
        v = (i * 313) % 65536
        src[i + i] = v >> 8; src[i + i + 1] = v & 0xFF
        v = (i * 733 + 9) % 65536
        dst[i + i] = v >> 8; dst[i + i + 1] = v & 0xFF
    src[0] = 0xFF; src[1] = 0xFF          # 顶格值踩边界
    src[10] = 0x1F; src[11] = 0xFF        # r=0 g=63 b=31
    ref = bytearray(dst); _add_perpix(ref, 0, src, 0, n)
    zref = bytearray(n * 2); _add_perpix(zref, 0, src, 0, n)
    ok = True
    if _add_viper is not None:
        try:
            t1 = bytearray(dst); _add_viper(t1, 0, src, 0, n)
            t2 = bytearray(n * 2); _add_viper(t2, 0, src, 0, n)
            if t1 != ref or t2 != zref:
                ok = False
        except Exception:
            ok = False
    else:
        ok = False
    # spans_blit 原生码 vs Python 参考整帧比对（含屏幕边缘裁剪）
    if _spans_blit is not _spans_blit_py:
        try:
            f1 = bytearray(240 * 20 * 2); f2 = bytearray(240 * 20 * 2)
            mv2 = bytearray(240 * 20 * 2)
            for i in range(0, len(f1), 2):
                v = (i * 37) % 65536
                f1[i] = v >> 8; f1[i + 1] = v & 0xFF
                v = (i * 131 + 7) % 65536
                mv2[i] = v >> 8; mv2[i + 1] = v & 0xFF
            f2[:] = f1
            sp = []
            rnd = 12345
            for _ in range(120):
                rnd = (rnd * 1103515245 + 12345) % 2147483648
                r = (rnd >> 16) % 20
                rnd = (rnd * 1103515245 + 12345) % 2147483648
                xs = (rnd >> 16) % 245 - 4
                rnd = (rnd * 1103515245 + 12345) % 2147483648
                xl = 1 + (rnd >> 16) % 30
                sp.append((r, xs, xl))
            flat = bytearray(len(sp) * 6)
            j = 0
            for r, xs, xl in sp:
                flat[j] = r & 0xFF; flat[j + 1] = r >> 8
                flat[j + 2] = xs & 0xFF; flat[j + 3] = xs >> 8
                flat[j + 4] = xl & 0xFF; flat[j + 5] = xl >> 8
                j += 6
            _spans_blit(f1, mv2, 0, 240, flat, len(sp), -3, 0, 1)
            _spans_blit_py(f2, mv2, 0, 240, flat, len(sp), -3, 0, 1)
            if f1 != f2:
                ok = False
                _spans_blit = _spans_blit_py
        except Exception:
            ok = False
            _spans_blit = _spans_blit_py
    _ADD_MODE = "viper" if ok else "py"


# ---- 精灵索引 + bin 加载（缺文件优雅降级：SPRITES={} / _SPR=None）----
_SPR = None
try:
    from bikini_index import SPRITES, SPR_SIZE

    def _load_sprites():
        global _SPR
        if _SPR is None:
            cands = []
            try:
                import bikini_index as _bi
                _bd = _bi.__file__.replace("\\", "/").rsplit("/", 1)[0]
                if _bd:
                    cands.append(_bd + "/bikini_sprites.bin")
            except Exception:
                pass
            _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
            cands += [_d + "/bikini_sprites.bin", "/themes/bikini/bikini_sprites.bin",
                      "themes/bikini/bikini_sprites.bin", "bikini_sprites.bin"]
            for cand in cands:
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
    SPR_SIZE = 0

    def _load_sprites():
        return None


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


C_BUBBLE = rgb(79, 216, 245)      # 气泡青
C_FOOD = rgb(250, 160, 60)        # 食物橙（暖色，与青色气泡/生物区分）
C_FOOD_D = rgb(120, 70, 24)
C_DOT_Y = rgb(250, 225, 80)       # 动态亮点：黄
C_DOT_Y_D = rgb(120, 100, 34)
C_DOT_C = rgb(90, 225, 250)       # 动态亮点：青
C_DOT_C_D = rgb(38, 86, 98)
C_SEABED = rgb(42, 28, 14)        # 极暗海床线（只作底边参照，不抢画面）

# ---- 场景布局常量（对齐矢量版；blob 底边/中心贴海床线）----
GROUND_Y = 228.0                  # 海床线基准（脚底/水草根部贴此线）
SB_X, PJ_X = 62, 110              # 海绵宝宝 / 派大星 x
SB_S, PJ_S = 1.0, 1.0
WEED_X0, WEED_X1 = 185, 218       # 两丛海草 x（根部贴海床）
WEED_S = 1.0
DIR_EPS = 1.2                     # |vx| 超过此值才更新朝向（迟滞，防抖）

# 生物 → (帧数, 有无镜像)；frame = int(phase / TAU * N) % N
# AI 序列帧朝向已烘进素材（鲸鲨翻滚是固定右朝向的 3D 动画），不做镜像，
# 否则会破坏翻滚观感；只用巡游位置表现 motion。fish 仍是老镜像素材。
FRAMES = {"manta": 24, "puffer": 24, "fish": 4, "jelly": 24}
MIRROR = {"manta": False, "fish": True, "puffer": False, "jelly": False}
# 站位角色（海绵宝宝/派大星）：AI 序列帧帧数（bin key = ai_sb_<0..11> / ai_pj_<0..11>）
STAND_FRAMES = {"sb": 12, "pj": 12}
# kind → AI 序列帧 key 前缀；不在表内则走老的 "<kind>_<dir>_<frame>" 契约
AI_PREFIX = {"manta": "ai_whale", "jelly": "ai_jelly", "puffer": "ai_puffer"}
AI_KINDS = ("manta", "jelly", "puffer")

T = [0.0]
FOODS = []        # [x, y, eaten, claim_idx]
BUBBLES = []      # [x0, y, r, vy, ph, amp, wf, extra, xcur]
FISH_SPEED_K = 1.0
PLANT_SPEED_K = 1.0

# ---- 板端一次性性能诊断（PC 无 ticks_us 自动跳过）----
try:
    from time import ticks_us as _tku, ticks_diff as _tkd
except Exception:
    _tku = None
_DIAG_N = 120
_DIAG = [0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]   # [帧数, update, bgcopy, static, swim, fx, show] ms
_ZEROS = bytes(FULL)


def seabed(x):
    # 缓弯海床线（y≈226~230）
    return int(GROUND_Y + 1.2 * math.sin(x * 0.031) + 0.8 * math.sin(x * 0.073 + 1.1))


# ---------- 底层像素原语（直接写 fb，RGB565 大端） ----------
def _px_fb(fb, x, y, c):
    if x < 0 or x >= W or y < 0 or y >= H or c == 0:
        return
    i = (y * W + x) << 1
    fb[i] = c >> 8
    fb[i + 1] = c & 0xFF


def _circle_fb(fb, cx, cy, r, c):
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


def _food_fb(fb, x, y):
    # 菱形小光点（亮芯 + 暗边）
    _px_fb(fb, x, y, C_FOOD); _px_fb(fb, x + 1, y, C_FOOD); _px_fb(fb, x - 1, y, C_FOOD)
    _px_fb(fb, x, y + 1, C_FOOD); _px_fb(fb, x, y - 1, C_FOOD)
    _px_fb(fb, x + 2, y, C_FOOD_D); _px_fb(fb, x - 2, y, C_FOOD_D)
    _px_fb(fb, x, y + 2, C_FOOD_D); _px_fb(fb, x, y - 2, C_FOOD_D)


# ---------- 区段化渲染：span 扫描 + 缓存（缩放/调暗烘焙） ----------
# 区段 = 每行连续非零像素段。绘制时只对区段做行 memcpy / 饱和加色，
# 线稿精灵的非零占比低（~15%），比整块逐像素快一个量级。
# 小于 gap 的空隙并入区段（copy 层多写几个黑像素无碍；add 层黑=0 无效）。

def _scan_spans(src, off, w, h, gap=4):
    spans = []
    mv = src if isinstance(src, memoryview) else memoryview(src)
    for r in range(h):
        base = off + r * w * 2
        x = 0
        while x < w:
            j = base + x * 2
            if not (mv[j] or mv[j + 1]):
                x += 1
                continue
            xs = x
            last = x
            x += 1
            while x < w:
                j = base + x * 2
                if mv[j] or mv[j + 1]:
                    last = x
                    x += 1
                elif x - last <= gap:
                    x += 1
                else:
                    break
            spans.append((r, xs, last - xs + 1))
    return spans


_RENDER_CACHE = {}

def _get_render(key, kx, ky, dimf):
    """取可绘制精灵 (mv, off, w, h, ddx, ddy, spans)；缺 key/bin 返回 None（优雅降级）。
    kx/ky=1 且不调暗时直接引用 bin 区段（零拷贝）；否则烘焙缩放/调暗副本并缓存。
    ddx/ddy = 烘焙画布中心(120,120)到包围盒左上角的有符号偏移（缩放后按 k 缩放），
    屏幕定位: px0 = x - ddx ; py0 = y - ddy。"""
    ck = (key, round(kx, 2), round(ky, 2), round(dimf, 2))
    e = _RENDER_CACHE.get(ck)
    if e is not None:
        return e
    info = SPRITES.get(key)
    if info is None or _SPR is None:
        return None
    w, h, off, bx, by = info
    if kx == 1.0 and ky == 1.0 and dimf >= 1.0:
        # ---- 32-bit 安全修复 ----
        # 板端 viper 的 span blit 里源地址是 `off + (r*w+xs+cs)*2`。当 _SPR 是一整块
        # 1.5MB bin、off 高达 1,529,252 时，这条 32 位表达式在真机原生码上被按低 16 位
        # 截断（PC 走 Python 兜底不受影响），于是鲸鲨/派大星读到了别的精灵区段 → 横条撕裂。
        # 旧 213KB bin 的 off 虽也 >65535 但恰好落在被截断后仍是有效区段的位置，未暴露。
        # 根治：把本精灵区段切成独立 bytearray，令传入 viper 的 off2 恒为 0，
        # 源地址只剩 (r*w+xs+cs)*2（单精灵最大 143*147*2≈42042 < 65535），彻底消除截断面。
        # 该分支精灵数少（静态造景 + 72 帧 AI 中的鲸鲨/河豚），setup 预热一次性拷贝，开销可忽略。
        data = bytearray(memoryview(_SPR)[off:off + w * h * 2])
        off2 = 0
        dw = w; dh = h
        ddx = BK - bx
        ddy = BK - by
        capped = False   # bin 原始区段（颜色可能超上限，加色时不能走 memcpy 快路）
    else:
        dw = max(1, int(w * kx + 0.5))
        dh = max(1, int(h * ky + 0.5))
        data = bytearray(dw * dh * 2)
        mv = memoryview(_SPR)
        s = dimf
        for j in range(dh):
            sr = off + int(j / ky) * w * 2
            dj = j * dw * 2
            for i in range(dw):
                si = sr + int(i / kx) * 2
                vh = mv[si]; vl = mv[si + 1]
                if vh or vl:
                    v = (vh << 8) | vl
                    if s < 1.0:
                        v = (int(((v >> 11) & 31) * s) << 11) | \
                            (int(((v >> 5) & 63) * s) << 5) | int((v & 31) * s)
                    # 烘焙期预封顶：数学上与运行期"加到黑底再封顶"完全等价，
                    # 换来 dst 全零 span 的 memcpy 直写快路（≈2/3 的加色 span）
                    r = (v >> 11) & 31
                    if r > 27:
                        r = 27
                    g = (v >> 5) & 63
                    if g > 58:
                        g = 58
                    b = v & 31
                    if b > 24:
                        b = 24
                    v = (r << 11) | (g << 5) | b
                    data[dj + i * 2] = v >> 8
                    data[dj + i * 2 + 1] = v & 0xFF
        off2 = 0
        ddx = int((BK - bx) * kx + 0.5)
        ddy = int((BK - by) * ky + 0.5)
        capped = True
    mv2 = memoryview(data)
    spans = _scan_spans(mv2, off2, dw, dh)
    # span 压扁成 6 字节/条 (row,xs,xl)，供 _spans_blit 一次遍历
    flat = bytearray(len(spans) * 6)
    j = 0
    for r, xs, xl in spans:
        # uint16 小端（viper ptr16 在 ESP32 上按小端读）
        flat[j] = r & 0xFF; flat[j + 1] = r >> 8
        flat[j + 2] = xs & 0xFF; flat[j + 3] = xs >> 8
        flat[j + 4] = xl & 0xFF; flat[j + 5] = xl >> 8
        j += 6
    e = (mv2, off2, dw, dh, ddx, ddy, flat, len(spans), capped)
    _RENDER_CACHE[ck] = e
    return e


def _draw_render(fb, rend, x, y, add):
    """把精灵画到 fb：烘焙画布中心 (120,120) 对齐 (x,y)。add=True 封顶加色（黑=透明）。
    Python 侧只做包围盒裁剪 + 一次 _spans_blit 调用，全部 span 在原生码里遍历。"""
    mv, off, w, h, ddx, ddy, flat, nspan, capped = rend
    px0 = int(x) - ddx
    py0 = int(y) - ddy
    if px0 >= W or py0 >= H or px0 + w <= 0 or py0 + h <= 0:
        return
    _spans_blit(fb, mv, off, w, flat, nspan, px0, py0, 1 if add else 0)


def _draw_ai(fb, rend, x, y):
    """AI 序列帧专用：把 bbox 中心对齐 (x,y) 后封顶加色。
    AI 素材逐帧 bbox 不同（鲸鲨 frame23 中心 cx=88，frame1 cx=126.5），
    若沿用画布中心锚点会每帧左右跳几十像素，翻滚观感被破坏。
    这里用 ddx/ddy 反推：_draw_render 内部 px0=X-ddx，令 px0+w//2=x
    → 传入 X = x + ddx - w//2。仍是 1 次 _spans_blit 调用，无逐像素开销。"""
    mv, off, w, h, ddx, ddy, flat, nspan, capped = rend
    _draw_render(fb, rend, x + ddx - (w >> 1), y + ddy - (h >> 1), False)


def _draw_static(fb, rend, x, foot_y, add=False):
    """底部造景（weed/sb/pj）：blob 底边贴 foot_y（海床），copy 段直写"""
    mv, off, w, h, ddx, ddy, flat, nspan, capped = rend
    y = foot_y + ddy - h
    _draw_render(fb, rend, x, y, add)


# ---------- 游动生物（矢量版运动参数 + 相位帧选择） ----------
class Critter:
    def __init__(self, kind, x, s, speed, xa, xb, ybase, amp, yw, ymin, ymax,
                 freq, ph0, idx, dir0=1, chase=True, rate=2.4,
                 chase_box=(22.0, W - 22.0, 40.0, 150.0)):
        self.kind = kind          # manta / fish / puffer / jelly（manta=AI 鲸鲨）
        self.ai = kind in AI_KINDS  # AI 序列帧生物：bbox 中心对齐 + 不镜像
        self.x = float(x)
        self.y = float(ybase)
        self.s = s
        self.speed = speed        # 巡航速度 px/s
        self.xa, self.xb = xa, xb # 水平巡游边界（中心坐标）
        self.cx0, self.cx1, self.cy0, self.cy1 = chase_box   # 追食活动框（不越区叠画）
        self.ybase = ybase        # 垂直基准
        self.amp = amp            # 垂直正弦幅度
        self.yw = yw              # 垂直正弦角频率
        self.ymin, self.ymax = ymin, ymax   # 垂直巡游范围（中心坐标）
        self.freq = freq          # 绘制相位推进角速度（rad/s）
        self.ph0 = ph0            # 各自偏移（垂直起伏相位 + 初始绘制相位）
        self.ph = ph0
        self.idx = idx            # 食物认领 id
        self.dir = dir0           # 巡游目标方向 ±1
        self.vx = 0.0
        self.vy = 0.0
        self.dirn = dir0          # 绘制镜像（带迟滞）
        self.boost = 0.0          # 敲击彩蛋加速剩余时间
        self.chew = 0.0           # 咬到食物后停顿
        self.chase = chase
        self.rate = rate          # 速度矢量滞后系数（越大转向越急）
        self._ck = None           # 上次渲染缓存键（免每帧 dict 查找）
        self._rend = None

    def update(self, dt, tm):
        if self.boost > 0.0:
            self.boost -= dt
        if self.chew > 0.0:
            self.chew -= dt
        sp_k = FISH_SPEED_K
        boosting = self.boost > 0.0
        # 相位连续累加（加速时摆动更快）→ 帧号 int(ph/TAU*N)%N
        self.ph += dt * self.freq * sp_k * (2.0 if boosting else 1.0)
        if self.ph > 6283.0:
            self.ph -= 6283.0
        sp = self.speed * sp_k * (2.2 if boosting else 1.0)
        dvx = 0.0
        dvy = 0.0
        chasing = False
        rate = self.rate
        if self.chase and self.chew <= 0.0 and len(FOODS) > 0:
            # 认领制追食：每条鱼只追最近且未被别人认领的食物
            best = None
            bd = 1e9
            for fd in FOODS:
                if fd[2]:
                    continue
                cl = fd[3]
                if cl != -1 and cl != self.idx:
                    continue
                d = abs(fd[0] - self.x) + abs(fd[1] - self.y) * 1.4
                if d < bd:
                    bd = d
                    best = fd
            if best is not None and bd < 170.0:
                chasing = True
                if best[3] == -1:
                    best[3] = self.idx
                dx = best[0] - self.x
                dy = best[1] - self.y
                lim = sp * 2.0
                dvx = dx * 3.0
                dvy = dy * 3.0
                if dvx > lim:
                    dvx = lim
                elif dvx < -lim:
                    dvx = -lim
                if dvy > lim:
                    dvy = lim
                elif dvy < -lim:
                    dvy = -lim
                if dx * dx + dy * dy < 100.0:      # 距食物 <10px：吃掉
                    best[2] = 1
                    best[3] = -1
                    self.chew = 0.45
                    dvx = 0.0
                    dvy = 0.0
                rate = 3.4
        if not chasing:
            if self.chew > 0.0:
                dvx = 0.0
                dvy = 0.0
                rate = 6.0
            else:
                if self.dir > 0 and self.x >= self.xb:
                    self.dir = -1
                elif self.dir < 0 and self.x <= self.xa:
                    self.dir = 1
                dvx = self.dir * sp
                yc = self.ybase + self.amp * math.sin(tm * self.yw + self.ph0)
                if yc < self.ymin:
                    yc = self.ymin
                elif yc > self.ymax:
                    yc = self.ymax
                dvy = (yc - self.y) * 1.6
                if dvy > 26.0:
                    dvy = 26.0
                elif dvy < -26.0:
                    dvy = -26.0
        k = dt * rate
        if k > 1.0:
            k = 1.0
        self.vx += (dvx - self.vx) * k
        self.vy += (dvy - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        # 边界：巡游锁定车道；追食限制在各生物活动框内（不冲到缸底压住站立角色）
        if not chasing:
            if self.x < self.xa:
                self.x = self.xa
            elif self.x > self.xb:
                self.x = self.xb
            if self.y < self.ymin - 8.0:
                self.y = self.ymin - 8.0
            elif self.y > self.ymax + 8.0:
                self.y = self.ymax + 8.0
        else:
            if self.x < self.cx0:
                self.x = self.cx0
                if self.vx < 0.0:
                    self.vx = 0.0
            elif self.x > self.cx1:
                self.x = self.cx1
                if self.vx > 0.0:
                    self.vx = 0.0
            if self.y < self.cy0:
                self.y = self.cy0
                if self.vy < 0.0:
                    self.vy = 0.0
            elif self.y > self.cy1:
                self.y = self.cy1
                if self.vy > 0.0:
                    self.vy = 0.0
        if self.x < 12.0:
            self.x = 12.0
            if self.vx < 0.0:
                self.vx = 0.0
        elif self.x > W - 12.0:
            self.x = W - 12.0
            if self.vx > 0.0:
                self.vx = 0.0
        if self.y < 14.0:
            self.y = 14.0
            if self.vy < 0.0:
                self.vy = 0.0
        elif self.y > 214.0:
            self.y = 214.0
            if self.vy > 0.0:
                self.vy = 0.0
        # 朝向镜像：带迟滞，转向时先减速停住再翻，不抖
        if self.vx > DIR_EPS:
            self.dirn = 1
        elif self.vx < -DIR_EPS:
            self.dirn = -1

    def render_key(self):
        # phase → frame；AI 序列帧朝向烘进素材，不做镜像
        n = FRAMES.get(self.kind, 4)
        fi = int(self.ph / TAU * n) % n
        pre = AI_PREFIX.get(self.kind)
        if pre is not None:
            return "%s_%d" % (pre, fi)
        d = self.dirn if MIRROR.get(self.kind, False) else 1
        return "%s_%d_%d" % (self.kind, d, fi)


class Theme:
    custom_show = True   # 本主题自管推屏（整帧推 fb，不走 cv.show）

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.disp = getattr(api, "disp", None)
        self.swimmers = []
        self.weeds = ((WEED_X0, 0.0), (WEED_X1, 1.9))   # (x, 相位偏移)
        self.t = 0.0
        self.fb = None
        self.bg = None

    # ---------- 生命周期 ----------
    def setup(self, cfg):
        global FISH_SPEED_K, PLANT_SPEED_K
        # 惰性加载精灵索引（PC 模拟器路径不同，运行时补 sys.path）
        if not SPRITES or _SPR is None:
            try:
                _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
                if _d and not _d.startswith("/") and ":" not in _d[:3]:
                    _d = "/" + _d
                if _d not in sys.path:
                    sys.path.insert(0, _d)
                from bikini_index import SPRITES as _SI, SPR_SIZE as _SS
                globals()["SPRITES"] = _SI
                globals()["SPR_SIZE"] = _SS
                _load_sprites()
            except Exception:
                pass
        try:
            FISH_SPEED_K = max(0.2, min(3.0, float(cfg.get("fishSpeed", 100)) / 100.0))
        except Exception:
            FISH_SPEED_K = 1.0
        try:
            PLANT_SPEED_K = max(0.1, min(3.0, float(cfg.get("plantSpeed", 100)) / 100.0))
        except Exception:
            PLANT_SPEED_K = 1.0
        if self.fb is None:
            self.fb = bytearray(FULL)
            self.bg = bytearray(FULL)
            self._bake_bg()
        random.seed(42)
        self._init_scene()
        _RENDER_CACHE.clear()
        self._prewarm()
        _pick_add()
        print("[bikini] add-blit=%s viper_bg=%d swimmers=%d" %
              (_ADD_MODE, 1 if _bg_copy is not None else 0, len(self.swimmers)))
        for i in range(1, 7):
            _DIAG[i] = 0.0
        _DIAG[0] = 0
        gc.collect()

    def teardown(self):
        FOODS.clear()
        BUBBLES.clear()
        self.swimmers = []

    def _init_scene(self):
        FOODS.clear()
        BUBBLES.clear()
        self.swimmers = []
        self._nid = 0
        self.weed_ph = 0.0
        self.ph_sb = 0.0
        self.ph_pj = 0.0
        self._spawn_default()
        # 初始气泡：均匀散布在上升路径上，入场即有连续气泡流
        for i in range(BASE_BUB):
            b = self._new_bubble(False)
            b[1] = 14.0 + i * (208.0 / BASE_BUB) + random.uniform(0.0, 14.0)
            b[8] = b[0]
            BUBBLES.append(b)

    def _bake_bg(self):
        # 纯黑底 + 极暗海床线 + 稀疏静态暗星（一次性烘进底图）
        buf = self.bg
        buf[:] = _ZEROS

        def put(x, y, c):
            if x < 0 or x >= W or y < 0 or y >= H or c == 0:
                return
            i = (y * W + x) << 1
            buf[i] = c >> 8
            buf[i + 1] = c & 0xFF

        def ln(x0, y0, x1, y1, c):
            dx = abs(x1 - x0)
            dy = -abs(y1 - y0)
            sx = 1 if x0 < x1 else -1
            sy = 1 if y0 < y1 else -1
            err = dx + dy
            while True:
                put(x0, y0, c)
                if x0 == x1 and y0 == y1:
                    break
                e2 = err << 1
                if e2 >= dy:
                    err += dy
                    x0 += sx
                if e2 <= dx:
                    err += dx
                    y0 += sy

        prev = None
        for x in range(0, W + 1, 3):
            if x > W - 1:
                x = W - 1
            y = seabed(x)
            if prev is not None and prev[0] != x:
                ln(prev[0], prev[1], x, y, C_SEABED)
            prev = (x, y)
            if x >= W - 1:
                break
        # 稀疏静态暗星（三种暗色轮换）
        dot_cols = (rgb(44, 62, 78), rgb(58, 56, 34), rgb(30, 50, 54))
        random.seed(7)
        for i in range(34):
            dx = 6 + (i * 43 + random.randint(0, 24)) % (W - 12)
            dy = 10 + (i * 59 + random.randint(0, 46)) % 205
            if dy > seabed(dx) - 10:
                continue
            put(dx, dy, dot_cols[i % 3])
        random.seed(42)

    # ---------- 场景装配 ----------
    def _add(self, kind, x, s, speed, xa, xb, ybase, amp, yw, ymin, ymax,
             freq, ph0, dir0=1, chase=True, rate=2.4, chase_box=None):
        if chase_box is None:
            if kind == "manta":
                chase_box = (62.0, 208.0, 40.0, 98.0)
            elif kind == "puffer":
                chase_box = (96.0, 160.0, 74.0, 124.0)
            elif kind == "fish":
                cy0 = ymin - 18.0
                if cy0 < 84.0:
                    cy0 = 84.0
                chase_box = (22.0, W - 22.0, cy0, 150.0)
            else:
                chase_box = (xa, xb, ymin - 6.0, ymax + 6.0)
        c = Critter(kind, x, s, speed, xa, xb, ybase, amp, yw, ymin, ymax,
                    freq, ph0, self._nid, dir0, chase, rate, chase_box)
        self._nid += 1
        self.swimmers.append(c)
        return c

    def _spawn_default(self):
        # 上层：AI 鲸鲨 3D 翻滚（24 帧，x84~196 y50~84 缓巡游；不镜像/不追食）
        # freq=1.0 → 6.28s 一轮完整翻滚，5s 抓帧间隔取到不同姿态
        self._add("manta", 150.0, 1.0, 13.0, 84.0, 196.0, 68.0, 8.0, 0.33,
                  50.0, 84.0, 1.0, 0.4, -1, False, 1.5)
        # 中层：AI 河豚旋转（24 帧，x104~152 y85~115）
        self._add("puffer", 128.0, 1.0, 8.5, 104.0, 152.0, 100.0, 8.0, 0.50,
                  85.0, 115.0, 2.0, 1.1, 1, False, 2.6)
        # 青色小鱼 ×3（中层/下层穿梭；各自车道错开；唯一保留 feed 追食的生物）
        self._add("fish", 60.0, 0.90, 22.0, 24.0, 170.0, 112.0, 5.0, 0.80,
                  104.0, 124.0, 7.5, 0.3, 1, True, 3.0)
        self._add("fish", 62.0, 0.85, 17.0, 20.0, 96.0, 130.0, 4.0, 0.70,
                  123.0, 136.0, 8.2, 2.4, -1, True, 3.0)
        self._add("fish", 186.0, 0.80, 19.0, 165.0, 212.0, 110.0, 4.0, 0.90,
                  103.0, 117.0, 7.0, 4.1, -1, True, 3.0)
        # 中下层：AI 紫色水母 ×2（24 帧脉动，y130~165 缓慢漂浮，不镜像/不追食）
        # 素材原始实心紫色块 130×110 会盖住小鱼/河豚，按现有缓存机制缩到 0.55
        # （≈70×60，接近矢量版观感），setup 已预热该变体。
        self._add("jelly", 74.0, 0.55, 4.0, 56.0, 100.0, 142.0, 6.0, 0.55,
                  132.0, 154.0, 2.0, 0.0, 1, False, 1.2)
        self._add("jelly", 182.0, 0.55, 3.4, 152.0, 208.0, 158.0, 6.0, 0.45,
                  146.0, 165.0, 1.8, 1.7, -1, False, 1.2)

    def _prewarm(self):
        # 预烘焙本缸全部缩放/调暗/镜像/相位变体（setup 一次性，绘制期零逐像素开销）
        if _SPR is None:
            return
        try:
            # 静态造景（含 span 扫描，首帧不卡）；sb/pj 已换 AI 序列帧
            # （无缩放分支 = 独立 bytearray 拷贝，预热后绘制期零开销）
            for pre, n in STAND_FRAMES.items():
                for ph in range(n):
                    _get_render("ai_%s_%d" % (pre, ph), 1.0, 1.0, 1.0)
            for key in ("weed_1_0", "weed_1_1", "weed_1_2"):
                _get_render(key, 1.0, 1.0, 1.0)
            # AI 序列帧全部 72 帧（鲸鲨/河豚 s=1.0 直接引用 bin 区段，只做 span
            # 扫描；水母 s=0.55 走烘焙缓存预缩，避免绘制期尖峰）
            for ph in range(24):
                _get_render("ai_whale_%d" % ph, 1.0, 1.0, 1.0)
                _get_render("ai_puffer_%d" % ph, 1.0, 1.0, 1.0)
                _get_render("ai_jelly_%d" % ph, 0.55, 0.55, 1.0)
            # 小鱼：默认 0.80/0.85/0.90 ± 与 add 的离散档位（老镜像素材）
            for k in (0.80, 0.81, 0.82, 0.83, 0.84, 0.85,
                      0.86, 0.87, 0.88, 0.89, 0.90):
                for d in (1, -1):
                    for ph in range(4):
                        _get_render("fish_%d_%d" % (d, ph), k, k, 1.0)
        except Exception:
            pass

    # ---------- 气泡 ----------
    def _new_bubble(self, extra, x0=None):
        if x0 is None:
            x0 = random.uniform(14.0, W - 14.0)
        if extra:
            r = random.choice((1, 2, 2, 3))
            vy = random.uniform(34.0, 56.0)
            amp = random.uniform(2.0, 6.0)
            y = seabed(x0) - 2.0 - random.uniform(0.0, 30.0)
            ex = 1
        else:
            r = random.choice((2, 2, 3, 3, 4))
            vy = random.uniform(14.0, 24.0)
            amp = random.uniform(3.0, 9.0)
            y = seabed(x0) - 2.0 - random.uniform(0.0, 6.0)
            ex = 0
        return [x0, y, r, vy, random.uniform(0.0, 6.28), amp,
                random.uniform(1.0, 2.4), ex, x0]

    # ---------- 每帧逻辑 ----------
    def update(self, dt):
        if _tku is None or _DIAG[0] >= _DIAG_N:
            self._update(dt)
            return
        t0 = _tku()
        self._update(dt)
        _DIAG[1] += _tkd(_tku(), t0) / 1000.0

    def _update(self, dt):
        dt = dt * 0.001
        if dt <= 0.0:
            return
        if dt > 0.2:
            dt = 0.2
        T[0] += dt
        tm = T[0]
        self.weed_ph += dt * 1.6 * PLANT_SPEED_K
        self.ph_sb += dt * 2.2 * (0.5 + 0.5 * PLANT_SPEED_K)
        self.ph_pj += dt * 1.9 * (0.5 + 0.5 * PLANT_SPEED_K)
        for s in self.swimmers:
            s.update(dt, tm)
        # 食物：下落，落底/被吃后移除
        if len(FOODS) > 0:
            alive = []
            for fd in FOODS:
                fd[1] += 26.0 * dt
                if fd[2] == 0 and fd[1] < seabed(int(fd[0])) - 3:
                    alive.append(fd)
            FOODS[:] = alive
        # 气泡：上升 + 左右微摆（x 由 draw 按 x0+amp*sin 计算），到顶消散后循环补充
        if len(BUBBLES) > 0:
            alive = []
            for b in BUBBLES:
                b[1] -= b[3] * dt
                if b[1] > 4.0:
                    b[8] = b[0] + b[5] * math.sin(tm * b[6] + b[4])
                    alive.append(b)
            BUBBLES[:] = alive
        nbase = 0
        for b in BUBBLES:
            if b[7] == 0:
                nbase += 1
        while nbase < BASE_BUB:
            BUBBLES.append(self._new_bubble(False))
            nbase += 1

    # ---------- 每帧绘制 ----------
    def draw(self, cv):
        dg = _tku is not None and _DIAG[0] < _DIAG_N
        t0 = _tku() if dg else 0
        fb = self.fb
        if _bg_copy is not None:
            _bg_copy(fb, self.bg, W * H // 2)   # viper 32bit 字拷贝（实测 ~7ms）
        else:
            fb[:] = self.bg                     # PC / viper 不可用时切片赋值
        tm = T[0]
        t1 = t0
        t2 = t0
        t3 = t0

        if _SPR is not None:
            # 动态游动光点（黄/青小亮点，上层与中层）
            for i in range(12):
                dx = 18 + (i * 67) % 204
                dy = 12 + (i * 89) % 132
                b = math.sin(tm * (0.7 + (i % 4) * 0.23) + i * 1.7)
                if b > 0.50:
                    cy = (i % 3) == 0
                    c = C_DOT_C if cy else C_DOT_Y
                    _px_fb(fb, dx, dy, c)
                    if b > 0.92:
                        d = C_DOT_C_D if cy else C_DOT_Y_D
                        _px_fb(fb, dx + 1, dy, d)
                        _px_fb(fb, dx - 1, dy, d)
                        _px_fb(fb, dx, dy + 1, d)
                        _px_fb(fb, dx, dy - 1, d)

            # 底部造景：水草（3 帧摆动）→ 海绵宝宝/派大星（2 帧 idle，底边贴海床）
            wp = self.weed_ph
            for wx, wo in self.weeds:
                rend = _get_render("weed_1_%d" % (int((wp + wo) / TAU * 3) % 3), 1.0, 1.0, 1.0)
                if rend:
                    _draw_static(fb, rend, wx, seabed(wx) + 1, False)
            # 海绵宝宝/派大星：AI 序列帧（ax 已烘成水平居中，复用 _draw_static
            # 的居中/贴海床语义，只换 key）
            r = _get_render("ai_sb_%d" % (int(self.ph_sb / TAU * STAND_FRAMES["sb"]) % STAND_FRAMES["sb"]), 1.0, 1.0, 1.0)
            if r:
                _draw_static(fb, r, SB_X, seabed(SB_X) + 1, False)
            r = _get_render("ai_pj_%d" % (int(self.ph_pj / TAU * STAND_FRAMES["pj"]) % STAND_FRAMES["pj"]), 1.0, 1.0, 1.0)
            if r:
                _draw_static(fb, r, PJ_X, seabed(PJ_X) + 1, False)
            if dg:
                t1 = _tku()

            # 游泳层：饱和加色（黑=透明，重叠更亮但逐通道封顶 → 无纯白斑）
            for s in self.swimmers:
                key = s.render_key()
                ck = (key, round(s.s, 2), round(s.s, 2), 1.0)
                if s._ck != ck:
                    s._rend = _get_render(key, s.s, s.s, 1.0)
                    s._ck = ck
                if s._rend:
                    ix = int(s.x + 0.5)
                    iy = int(s.y + 0.5)
                    if s.ai:
                        _draw_ai(fb, s._rend, ix, iy)   # AI 帧按 bbox 中心对齐
                    else:
                        _draw_render(fb, s._rend, ix, iy, True)
            if dg:
                t2 = _tku()

        # 食物 / 气泡（画在最上层）
        for fd in FOODS:
            _food_fb(fb, int(fd[0] + 0.5), int(fd[1] + 0.5))
        for b in BUBBLES:
            bx = int(b[8] + 0.5)
            by = int(b[1] + 0.5)
            if 3 <= bx <= W - 4 and 3 <= by <= H - 4:
                _circle_fb(fb, bx, by, b[2], C_BUBBLE)
        if dg:
            t3 = _tku()

        disp = self.disp
        if disp is not None:
            disp.show_fast(fb)
        else:
            cv.buf[:] = fb
        if dg:
            _DIAG[2] += _tkd(t1, t0) / 1000.0
            _DIAG[3] += _tkd(t2, t1) / 1000.0
            _DIAG[4] += _tkd(t3, t2) / 1000.0
            _DIAG[5] += _tkd(_tku(), t3) / 1000.0
            _DIAG[0] += 1
            if _DIAG[0] == 30:
                print("[bikini] warm 30f ms/f: upd=%.1f bg=%.1f stat=%.1f swim=%.1f fx+show=%.1f | add=%s"
                      % (_DIAG[1], _DIAG[2], _DIAG[3], _DIAG[4], _DIAG[5], _ADD_MODE))
                _DIAG[1] = _DIAG[2] = _DIAG[3] = _DIAG[4] = _DIAG[5] = 0.0
            elif _DIAG[0] == _DIAG_N:
                n = 90.0
                print("[bikini] steady 90f ms/f: upd=%.1f bg=%.1f stat=%.1f swim=%.1f fx+show=%.1f"
                      % (_DIAG[1] / n, _DIAG[2] / n, _DIAG[3] / n, _DIAG[4] / n, _DIAG[5] / n))

    # ---------- 指令 ----------
    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            n_new = 8
            for i in range(n_new):
                fx = 22.0 + (W - 44) * (i + 0.5) / n_new + random.randint(-8, 8)
                if fx < 16.0:
                    fx = 16.0
                elif fx > W - 16.0:
                    fx = W - 16.0
                if len(FOODS) < MAX_FOOD:
                    FOODS.append([fx, float(random.randint(20, 46)), 0, -1])
        elif t == "add":
            kind = cmd.get("kind") or "fish"
            if len(self.swimmers) >= 12:
                return
            if kind == "fish":
                n = 0
                for s in self.swimmers:
                    if s.kind == "fish":
                        n += 1
                if n >= 5:
                    return
                yb = random.uniform(100.0, 128.0)
                self._add("fish", random.uniform(40.0, W - 60.0),
                          random.choice((0.80, 0.85, 0.90)), random.uniform(17.0, 23.0),
                          22.0, random.uniform(150.0, 190.0), yb, 5.0,
                          random.uniform(0.65, 0.9), yb - 9.0, yb + 9.0,
                          random.uniform(7.0, 8.5), random.uniform(0.0, 6.28),
                          1 if random.random() < 0.5 else -1, True, 3.0)
            elif kind == "jelly":
                n = 0
                for s in self.swimmers:
                    if s.kind == "jelly":
                        n += 1
                if n >= 3:
                    return
                xa = random.uniform(56.0, 150.0)
                xb = min(xa + 40.0, 208.0)
                yb = random.uniform(134.0, 156.0)
                self._add("jelly", random.uniform(xa, xb), 0.55,
                          random.uniform(3.2, 4.4), xa, xb,
                          yb, random.uniform(5.0, 7.0),
                          random.uniform(0.45, 0.6), yb - 8.0, min(yb + 8.0, 165.0),
                          2.0, random.uniform(0.0, 6.28),
                          1 if random.random() < 0.5 else -1, False, 1.2)
            elif kind == "whale":
                n = 0
                for s in self.swimmers:
                    if s.kind == "manta":
                        n += 1
                if n >= 2:
                    return
                self._add("manta", random.uniform(110.0, 170.0),
                          1.0, random.uniform(11.0, 14.0),
                          84.0, 196.0, random.uniform(64.0, 72.0), 8.0, 0.33,
                          50.0, 84.0, 1.0, random.uniform(0.0, 6.28),
                          1 if random.random() < 0.5 else -1, False, 1.5)
        elif t == "tap":
            # 敲击彩蛋：全员惊吓加速 + 底部气泡爆发
            for s in self.swimmers:
                s.boost = 1.4
                if s.kind != "jelly":
                    s.dir = 1 if random.random() < 0.5 else -1
            bx0 = random.uniform(70.0, 170.0)
            n_add = 12
            if len(BUBBLES) + n_add > MAX_BUB:
                n_add = MAX_BUB - len(BUBBLES)
            for i in range(n_add):
                x = bx0 + random.uniform(-26.0, 26.0)
                if x < 8.0:
                    x = 8.0
                elif x > W - 8.0:
                    x = W - 8.0
                b = self._new_bubble(True, x)
                BUBBLES.append(b)
        elif t == "reset":
            self._init_scene()

    def state(self):
        return {"count": len(self.swimmers), "food": len(FOODS),
                "theme": "bikini",
                "fishSpeed": int(FISH_SPEED_K * 100),
                "plantSpeed": int(PLANT_SPEED_K * 100)}
