# -*- coding: utf-8 -*-
# ============================================================
#  比奇堡霓虹缸 bikini v1.0.0 —— 精灵 blit 架构（MicroPython / ESP32-S3）
#  以 themes/neon/theme.py 为骨架：blit_sprite/精灵加载/气泡/投喂框架全部沿用
#  画风：霓虹灯管线稿（纯黑底 + 单色相亮线 + 柔光晕），暗底强辉光
#
#  精灵格式（与 neon 逐字节兼容，资产方按此交付 bikini_sprites.bin + bikini_index.py）：
#    bin = 各帧包围盒裁剪后的 RGB565 整块矩形连写（黑=0 透明）
#    index: "<key>_<dir>_<frame>" -> (w, h, offset, bx, by)
#    bx/by = 包围盒在 240x240 烘焙画布内的左上角；画布中心 (120,120) = blit 锚点
#    key 契约：sb_1_0/1, pj_1_0/1, jelly_±1_0..3, whale_±1_0..3,
#              fish_a_±1_0..3, fish_b_±1_0..3, weed_1_0..2
#
#  内容（SPEC 第四节）：
#    - 纯黑底 + 程序化浮游光点（静态暗点烘底图 + 少量动态闪烁点）
#    - 远中近三层纵深：远层 fish 0.7 缩放+调暗 0.55 / 中层 jelly+whale 1.0 /
#      近层 fish_b 1.2 大个体；恒速巡航 + 缓转弯 + 到边调头镜像切换
#      （压缩→翻转→展开 的 2 帧过渡，水平压缩两档 0.65/0.30）
#    - weed 摆动（3 帧循环）+ sb/pj 站底部中央两侧 idle（2 帧）
#    - 气泡程序化上升（复用 neon 圆圈画法）
#    - 投喂追食/敲击彩蛋（全员加速+气泡爆发）沿用 neon 框架
#
#  性能：
#    1. CPU 240MHz；blit 区段化直写——运行期扫描每帧非零区段（span）并缓存，
#       每帧只对区段做行 memcpy（copy 层）/ 饱和加色（add 层），
#       绝不逐像素循环画大图
#    2. 缩放/调暗在首次使用时烘焙为缓存精灵（伴随 span 重扫），绘制零逐像素开销
#    3. 整帧 fb 重建后一次推屏（与 neon 相同路径）
#  降级：bin/index 缺失或 key 缺帧时少画对应精灵，绝不崩
# ============================================================
import math
import random
import gc
import sys

W = 240
H = 240
BK = 120          # 烘焙画布中心（240x240）——blit 锚点契约
ROW = W * 2
TURN_T = 0.48     # 调头镜像过渡时长（s）：压缩→翻转→展开 ≈ 2 帧中间态
FAR_K = 0.7       # 远层缩放
FAR_DIM = 0.55    # 远层调暗系数
NEAR_K = 1.2      # 近层缩放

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
# 形成刺眼白斑。给合成的 r/g/b 各设上限（27/58/24），任何叠加组合都不可
# 能三通道同时打满 → 白斑从根上消除；单精灵颜色只损失顶格 1~2 级，不可感。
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
        pd = ptr8(dst)
        ps = ptr8(src)
        d = doff
        o = soff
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
        pd = ptr8(fb)
        ps = ptr8(mv)
        pf = ptr16(flat)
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

C_SB = rgb(250, 214, 60)        # 海绵宝宝亮黄（光点/备用）
C_PJ = rgb(245, 130, 190)       # 派大星亮粉
C_JELLY = rgb(90, 210, 235)     # 水母青蓝
C_WHALE = rgb(140, 220, 240)    # 鲸鲨浅青
C_FISH_A = rgb(110, 225, 130)   # 小鱼亮绿
C_FISH_B = rgb(250, 165, 70)    # 圆鱼橙
C_WEED = rgb(90, 210, 120)      # 水草绿
C_FOOD = rgb(163, 108, 54)      # 食物咖啡褐（与青色气泡明显区分）
C_BUBBLE = rgb(79, 216, 245)    # 气泡青

T = [0.0]
FOODS = []
BUBBLES = []
FISH_SPEED_K = 1.0
PLANT_SPEED_K = 1.0
_swim_scale = lambda s: s.scale   # sort key（每帧现造 lambda 会分配）

# ---- 板端一次性性能诊断：前 90 帧分段计时，结束打一行 breakdown（PC 无 ticks 跳过）----
try:
    from time import ticks_us as _tku, ticks_diff as _tkd
except Exception:
    _tku = None
_DIAG_N = 120
_DIAG = [0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]   # [帧数, update, bgcopy, static, swim, fx, show] ms

def seabed(x):
    # 缓弯海床（与 neon 同式）：贴底生物/造景 y 跟着走
    return int(219.0 + 3.4 * math.sin(x * 0.026) + 1.8 * math.sin(x * 0.061 + 1.1))


# ---------- 底层像素原语（直接写 fb，抄自 neon） ----------
def _px_fb(fb, x, y, c):
    if x < 0 or x >= W or y < 0 or y >= H or c == 0:
        return
    i = (y * W + x) << 1
    fb[i] = c >> 8; fb[i + 1] = c & 0xFF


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


def _glow_fb(fb, x, y, c, h):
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
        data = _SPR; off2 = off; dw = w; dh = h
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


def _draw_static(fb, rend, x):
    """底部造景（weed/sb/pj）：底边贴海床线，copy 段直写"""
    mv, off, w, h, ddx, ddy, flat, nspan, capped = rend
    y = seabed(x) + 3 + ddy - h
    _draw_render(fb, rend, x, y, False)


# ---------- 游泳生物 ----------
class Swimmer:
    def __init__(self, kind, x, y, scale, dim, speed, band, bob_a, bob_o, xa, xb, idx):
        self.kind = kind          # fish_a / fish_b / jelly / whale
        self.x = float(x); self.y = float(y)
        self.scale = scale
        self.dim = dim
        self.speed = speed        # px/s 恒速巡航
        self.y0, self.y1 = band   # 该层纵深带（避开站立区 sb/pj 与水草丛）
        self.xa, self.xb = xa, xb # 水平巡逻边界
        self.bob_a = bob_a        # 垂直正弦起伏幅度
        self.bob_o = bob_o        # 垂直正弦角频率
        self.idx = idx
        self.dir = 1 if random.random() < 0.5 else -1
        self.phase = random.uniform(0, 4)
        self.by = 0.0             # 垂直基准缓变
        self.by_t = 0.0
        self.wt = random.uniform(3, 7)
        self.turn = 0.0           # >0：调头镜像过渡中
        self.flip = False         # 过渡中点已翻转 dir
        self.new_dir = 1
        self.burst = 1.0
        self.bt = random.uniform(1.5, 3.5)
        self.boost = 0.0          # 敲击彩蛋加速计时
        self.chew = 0.0           # 咬到食物后的停顿
        self._ck = None           # 上次渲染缓存键（免每帧 dict 查找）
        self._rend = None

    def _start_turn(self, nd):
        if self.turn > 0:
            return
        if self.kind == "jelly":
            # 水母是正面素材，无镜像帧（bikini_index 只有 jelly_1_*）：
            # 到边直接反向漂移，不做压缩调头过渡
            self.dir = nd
            return
        self.turn = TURN_T
        self.flip = False
        self.new_dir = nd

    def update(self, dt):
        tm = T[0]
        self.bt -= dt
        if self.bt <= 0:
            self.burst = random.uniform(0.75, 1.3)
            self.bt = random.uniform(1.5, 3.5)
        if self.boost > 0:
            self.boost -= dt
        if self.chew > 0:
            self.chew -= dt
            return
        if self.turn > 0:
            # 调头过渡：压缩→中点翻转→展开，位置缓移
            self.turn -= dt
            p = 1.0 - self.turn / TURN_T
            if p >= 0.5 and not self.flip:
                self.flip = True
                self.dir = self.new_dir
            if self.turn <= 0:
                self.turn = 0.0
            self.x += self.dir * self.speed * 0.3 * dt * FISH_SPEED_K
        else:
            sp = self.speed * self.burst * FISH_SPEED_K * (2.2 if self.boost > 0 else 1.0)
            tgt = None
            # 追食（投喂框架沿用 neon：认领制防挤堆）
            best = None; bd = 1e9
            for fd in FOODS:
                if fd[2]:
                    continue
                cl = fd[3]
                if cl != -1 and cl != self.idx:
                    continue
                d = abs(fd[0] - self.x) + abs(fd[1] - self.y) * 1.3
                if d < bd:
                    bd = d; best = fd
            if best is not None and bd < 150:
                tgt = best
                if len(best) > 3:
                    best[3] = self.idx
                dx = best[0] - self.x
                nd = 1 if dx > 0 else -1
                if nd != self.dir and abs(dx) > 14:
                    self._start_turn(nd)
                self.x += (1 if self.dir > 0 else -1) * sp * 1.6 * dt
                self.y += (best[1] - self.y) * min(1.0, dt * 2.0)
                if bd < 10:
                    best[2] = 1
                    if len(best) > 3:
                        best[3] = -1
                    self.chew = random.uniform(0.4, 0.7)
            if tgt is None:
                self.x += self.dir * sp * dt
                if self.dir > 0 and self.x > self.xb:
                    self._start_turn(-1)
                elif self.dir < 0 and self.x < self.xa:
                    self._start_turn(1)
                # 垂直：基线缓变 + 正弦波浪（缓转弯观感）
                self.wt -= dt
                if self.wt <= 0:
                    self.wt = random.uniform(3, 7)
                    self.by_t = random.uniform(-10, 10)
                step = (self.by_t - self.by) * min(1.0, dt * 0.7)
                self.by += step
                self.y += step + math.cos(tm * self.bob_o + self.phase) * self.bob_a * self.bob_o * dt
        if self.x < self.xa:
            self.x = self.xa
        elif self.x > self.xb:
            self.x = self.xb
        if self.y < self.y0:
            self.y = self.y0
        elif self.y > self.y1:
            self.y = self.y1

    def render_key(self):
        # 水母为正面素材，恒用 dir=1 帧（运动方向照翻，画面不镜像）
        d = self.dir if self.kind != "jelly" else 1
        if self.turn > 0:
            return "%s_%d_0" % (self.kind, d)   # 过渡期帧冻结相位 0
        ph = int(T[0] * 2.6 + self.phase) % 4
        return "%s_%d_%d" % (self.kind, d, ph)

    def kx(self):
        # 调头压缩两档（≈2 帧中间态）
        if self.turn > 0:
            p = 1.0 - self.turn / TURN_T
            if p < 0.25 or p >= 0.75:
                return 0.65
            return 0.3
        return 1.0


class Theme:
    custom_show = True   # 本主题自管推屏（与 neon 相同）

    def __init__(self, api):
        self.api = api
        self.cv = api.cv
        self.disp = getattr(api, "disp", None)
        self.swimmers = []
        self.t = 0.0

    def setup(self, cfg):
        global SPRITES, SPR_SIZE, _SPR, FISH_SPEED_K, PLANT_SPEED_K
        # 惰性加载精灵索引（PC 模拟器路径不同，运行时补 sys.path）
        if not SPRITES or _SPR is None:
            try:
                _d = __file__.replace("\\", "/").rsplit("/", 1)[0]
                if _d and not _d.startswith("/") and ":" not in _d[:3]:
                    _d = "/" + _d
                if _d not in sys.path:
                    sys.path.insert(0, _d)
                from bikini_index import SPRITES as _SI, SPR_SIZE as _SS
                SPRITES = _SI; SPR_SIZE = _SS
                _load_sprites()
            except Exception:
                pass
        FISH_SPEED_K = max(0.2, min(3.0, float(cfg.get("fishSpeed", 100)) / 100.0))
        PLANT_SPEED_K = max(0.1, min(3.0, float(cfg.get("plantSpeed", 100)) / 100.0))
        random.seed(42)
        self.bg = bytearray(W * H * 2)   # 整帧底图（PSRAM）
        self.fb = bytearray(W * H * 2)   # 全帧缓冲
        self._bake_bottom()
        self.weed_ph = 0.0
        self.weeds = ({"x": 26, "o": 0.0}, {"x": 214, "o": 1.3})
        FOODS.clear()
        BUBBLES.clear()
        _RENDER_CACHE.clear()
        self.swimmers = []
        self._spawn_default()
        self._prewarm()
        _pick_add()
        print("[bikini] add-blit=%s viper_def=%d" % (_ADD_MODE, 1 if _add_viper is not None else 0))
        _DIAG[0] = 0
        _DIAG[1] = _DIAG[2] = _DIAG[3] = _DIAG[4] = _DIAG[5] = _DIAG[6] = 0.0
        gc.collect()

    def _spawn_default(self):
        # 纵深带按真素材几何推算：站立区 sb 顶≈154 / pj 顶≈149，水草丛顶≈135
        # 远层鱼底 y+13≤121 ✓；水母底 y+31≤133 ✓；鲸鲨底 y+29≤133 ✓；
        # 近层鱼底 y+23≤147 < pj 顶 ✓（上下都不压站立区）
        def sw(kind, x, y, k, dim, speed, band, ba, bo, xa=24, xb=216):
            self.swimmers.append(Swimmer(kind, x, y, k, dim, speed, band, ba, bo,
                                         xa, xb, len(self.swimmers)))
        # 远层：小鱼 0.7 缩放 + 调暗
        sw("fish_a", 60, 62, FAR_K, FAR_DIM, 11, (36, 108), 5, 0.8)
        sw("fish_b", 170, 88, FAR_K, FAR_DIM, 9, (36, 108), 5, 0.7)
        sw("fish_a", 120, 46, FAR_K, FAR_DIM, 13, (36, 108), 4, 0.9)
        # 中层：水母 ×2 + 鲸鲨（dim 0.85 轻度调暗：配合 _blit_add_cap 通道上限，双层/三层加色
        # 叠加都凑不齐 RGB565 纯白（0xFFFF），消除过饱和白斑；
        # 近层保持全亮 → 远<中<近 的亮度纵深更清晰）
        sw("jelly", 90, 92, 1.0, 0.85, 6, (44, 102), 8, 0.5)
        sw("jelly", 160, 70, 1.0, 0.85, 7, (44, 102), 9, 0.6)
        sw("whale", 120, 100, 1.0, 0.85, 16, (56, 104), 6, 0.4, xa=30, xb=210)
        # 近层：1.2 大个体（底沿 y+23≤133，全部水层都在水草丛顶(~134)与站立区顶(~148)之上）
        sw("fish_b", 110, 100, NEAR_K, 1.0, 20, (90, 110), 4, 0.5)

    def _prewarm(self):
        # 预烘焙常用缩放/调暗/调头过渡精灵（setup 一次性，绘制期零逐像素开销）
        if _SPR is None:
            return
        try:
            for kind, k, dim in (("fish_a", FAR_K, FAR_DIM), ("fish_b", FAR_K, FAR_DIM),
                                 ("fish_b", NEAR_K, 1.0)):
                for d in (1, -1):
                    for ph in range(4):
                        _get_render("%s_%d_%d" % (kind, d, ph), k, k, dim)
            # 调头压缩（帧冻结相位 0）：远层两种鱼 + 近层 fish_b
            for kind in ("fish_a", "fish_b"):
                for d in (1, -1):
                    for s in (0.65, 0.3):
                        _get_render("%s_%d_0" % (kind, d), FAR_K * s, FAR_K, FAR_DIM)
            for d in (1, -1):
                for s in (0.65, 0.3):
                    _get_render("fish_b_%d_0" % d, NEAR_K * s, NEAR_K, 1.0)
            # 静态造景全帧预热（含 span 扫描，首帧不卡）+ 中层生物运行帧全预热
            # （whale/jelly 默认 dim 0.85，不预热会在头几帧逐帧烘焙 → 尖峰 + GC 压力）
            for key in ("sb_1_0", "sb_1_1", "pj_1_0", "pj_1_1",
                        "weed_1_0", "weed_1_1", "weed_1_2"):
                _get_render(key, 1.0, 1.0, 1.0)
            for key in ("jelly_1_0", "jelly_1_1", "jelly_1_2", "jelly_1_3",
                        "whale_1_0", "whale_1_1", "whale_1_2", "whale_1_3",
                        "whale_-1_0", "whale_-1_1", "whale_-1_2", "whale_-1_3"):
                _get_render(key, 1.0, 1.0, 0.85)
        except Exception:
            pass

    def _bake_bottom(self):
        # 纯黑底 + 弯曲海床线 + 静态浮游暗点（一次性烘进底图）
        buf = self.bg
        w = W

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
                ln(prev[0], prev[1], x, y, C_FISH_B)   # 海床暗橙线（同 neon C_SAND）
            prev = (x, y)
        # 静态浮游暗点（调暗三色轮换）
        dot_cols = (rgb(60, 90, 70), rgb(50, 70, 95), rgb(80, 65, 60))
        random.seed(7)
        for i in range(36):
            dx = 8 + (i * 37 + random.randint(0, 18)) % (w - 16)
            dy = 18 + (i * 53 + random.randint(0, 40)) % 180
            if dy > seabed(dx) - 6:
                continue
            put(dx, dy, dot_cols[i % 3])
        random.seed(42)

    def update(self, dt):
        if _tku is None or _DIAG[0] >= _DIAG_N:
            self._update(dt)
            return
        t0 = _tku()
        self._update(dt)
        _DIAG[1] += _tkd(_tku(), t0) / 1000.0

    def _update(self, dt):
        dt = dt / 1000.0   # 框架传毫秒 → 内部逻辑用秒
        T[0] += dt
        self.weed_ph += dt * 1.6 * PLANT_SPEED_K
        for s in self.swimmers:
            s.update(dt)
        alive = []
        for fd in FOODS:
            fd[1] += 24.0 * dt
            if fd[1] < seabed(fd[0]) - 3 and not fd[2]:
                alive.append(fd)
        FOODS[:] = alive
        if len(FOODS) > 20:
            FOODS[:] = FOODS[-20:]
        if random.random() < 0.035:
            BUBBLES.append([15 + random.randint(0, W - 60), H - 12,
                            random.randint(1, 2), random.uniform(8, 16)])
        for b in BUBBLES:
            b[1] -= b[3] * dt
        BUBBLES[:] = [b for b in BUBBLES if b[1] > 6]

    def draw(self, cv):
        disp = self.disp
        fb = self.fb
        dg = _tku is not None and _DIAG[0] < _DIAG_N
        t0 = _tku() if dg else 0
        if _bg_copy is not None:
            _bg_copy(fb, self.bg, W * H // 2)   # viper 32bit 字拷贝（实测 ~7ms）
        else:
            fb[:] = self.bg                     # PC / viper 不可用时切片赋值
        tm = T[0]
        t1 = t0
        t2 = t0
        t3 = t0
        if _SPR is not None:
            # 静态造景：水草（3 帧摆动）→ 海绵宝宝/派大星（2 帧 idle，底边贴海床）
            wp = self.weed_ph
            for i, wd in enumerate(self.weeds):
                rend = _get_render("weed_1_%d" % (int(wp + wd["o"]) % 3), 1.0, 1.0, 1.0)
                if rend:
                    _draw_static(fb, rend, wd["x"])
            ph2 = int(tm * 1.6) % 2
            r = _get_render("sb_1_%d" % ph2, 1.0, 1.0, 1.0)
            if r:
                _draw_static(fb, r, 92)
            r = _get_render("pj_1_%d" % ((int(tm * 1.6) + 1) % 2), 1.0, 1.0, 1.0)
            if r:
                _draw_static(fb, r, 150)
            if dg:
                t1 = _tku()
            # 浮游光点动态闪烁（上层水域）
            for i in range(14):
                dx = 20 + ((i * 61) % 200)
                dy = 22 + ((i * 97) % 90)
                b = math.sin(tm * (0.8 + (i % 5) * 0.17) + i * 1.9)
                _px_fb(fb, dx, dy, C_JELLY if b > 0.45 else (C_WEED if b > -0.2 else 0))
            if dg:
                t2 = _tku()
            # 游泳层：按 scale 升序 = 远→中→近，全部饱和加色（黑=透明，重叠更亮）
            self.swimmers.sort(key=_swim_scale)
            for s in self.swimmers:
                key = s.render_key()
                kx = s.scale * s.kx()
                ck = (key, kx, s.scale, s.dim)
                if s._ck != ck:
                    s._rend = _get_render(key, kx, s.scale, s.dim)
                    s._ck = ck
                if s._rend:
                    _draw_render(fb, s._rend, s.x, s.y, True)
            if dg:
                t3 = _tku()
        # 食物 / 气泡
        for fd in FOODS:
            fx = int(fd[0]); fy = int(fd[1])
            if 2 <= fx <= W - 4 and 2 <= fy <= H - 4:
                _glow_fb(fb, fx, fy, C_FOOD, 0x3922)
        for b in BUBBLES:
            bx = int(b[0]); by = int(b[1])
            if 2 <= bx <= W - 4 and 2 <= by <= H - 4:
                _circle_fb(fb, bx, by, int(b[2]), C_BUBBLE)
        if dg:
            t4 = _tku()
        if disp is not None:
            disp.show_fast(fb)
        else:
            cv.buf[:] = fb
        if dg:
            _DIAG[2] += _tkd(t1, t0) / 1000.0
            _DIAG[3] += _tkd(t2, t1) / 1000.0
            _DIAG[4] += _tkd(t3, t2) / 1000.0
            _DIAG[5] += _tkd(t4, t3) / 1000.0
            _DIAG[6] += _tkd(_tku(), t4) / 1000.0
            _DIAG[0] += 1
            if _DIAG[0] == 30:
                print("[bikini] warm 30f ms/f: upd=%.1f bg=%.1f stat=%.1f swim=%.1f fx=%.1f show=%.1f | add=%s"
                      % (_DIAG[1], _DIAG[2], _DIAG[3], _DIAG[4], _DIAG[5],
                         _DIAG[6], _ADD_MODE))
                _DIAG[1] = _DIAG[2] = _DIAG[3] = _DIAG[4] = _DIAG[5] = _DIAG[6] = 0.0
            elif _DIAG[0] == _DIAG_N:
                n = 90.0
                print("[bikini] steady 90f ms/f: upd=%.1f bg=%.1f stat=%.1f swim=%.1f fx=%.1f show=%.1f"
                      % (_DIAG[1] / n, _DIAG[2] / n, _DIAG[3] / n,
                         _DIAG[4] / n, _DIAG[5] / n, _DIAG[6] / n))

    def command(self, cmd):
        t = cmd.get("t")
        if t == "feed":
            n_new = 8
            for i in range(n_new):
                fx = 22 + (W - 44) * (i + 0.5) / n_new + random.randint(-8, 8)
                if fx < 15:
                    fx = 15
                elif fx > W - 30:
                    fx = W - 30
                FOODS.append([fx, random.randint(20, 46), 0, -1])
        elif t == "add":
            kind = cmd.get("kind") or "fish"
            n_far = sum(1 for s in self.swimmers if s.scale == FAR_K)
            n_jelly = sum(1 for s in self.swimmers if s.kind == "jelly")
            n_whale = sum(1 for s in self.swimmers if s.kind == "whale")
            if kind == "fish":
                if n_far >= 6 or len(self.swimmers) >= 12:
                    return
                kind = random.choice(("fish_a", "fish_b"))
                self.swimmers.append(Swimmer(kind, random.uniform(50, W - 50),
                                             random.uniform(40, 100), FAR_K, FAR_DIM,
                                             random.uniform(8, 13), (36, 108),
                                             random.uniform(4, 6), random.uniform(0.6, 1.0),
                                             24, 216, len(self.swimmers)))
            elif kind == "jelly":
                if n_jelly >= 3 or len(self.swimmers) >= 12:
                    return
                self.swimmers.append(Swimmer("jelly", random.uniform(50, W - 50),
                                             random.uniform(50, 95), 1.0, 0.85,
                                             random.uniform(5, 8), (44, 102),
                                             random.uniform(7, 10), random.uniform(0.4, 0.7),
                                             24, 216, len(self.swimmers)))
            elif kind == "whale":
                if n_whale >= 2 or len(self.swimmers) >= 12:
                    return
                self.swimmers.append(Swimmer("whale", random.uniform(70, W - 70),
                                             random.uniform(65, 100), 1.0, 0.85,
                                             random.uniform(14, 18), (56, 104),
                                             6, 0.4, 30, 210, len(self.swimmers)))
        elif t == "tap":
            # 敲击彩蛋：全员惊吓加速 + 底部气泡爆发
            for s in self.swimmers:
                s.boost = 1.4
            bx0 = random.uniform(60, 180)
            for i in range(14):
                BUBBLES.append([bx0 + random.uniform(-24, 24), H - 20 - random.uniform(0, 30),
                                random.randint(1, 2), random.uniform(14, 26)])
        elif t == "reset":
            FOODS.clear()
            BUBBLES.clear()
            _RENDER_CACHE.clear()
            self.swimmers = []
            self._spawn_default()

    def state(self):
        return {"count": len(self.swimmers), "food": len(FOODS),
                "theme": "bikini",
                "fishSpeed": int(FISH_SPEED_K * 100),
                "plantSpeed": int(PLANT_SPEED_K * 100)}
