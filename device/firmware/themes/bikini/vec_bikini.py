# -*- coding: utf-8 -*-
# themes/bikini/vec_bikini.py —— 霓虹涂鸦简笔风矢量生物（实时逐帧绘制）
#
# 统一画法：所有主体为空心线稿（二次/三次 Bezier 采样 → Bresenham），
#   每笔先画 4 邻域暗色柔光晕(约 40% 亮度)，再叠 1px 高亮核心线；
#   单生物单一色相，眼睛/瞳孔用实心点；绝不出现 0xFFFF 纯白叠加。
# 接口契约（签名不可改）：draw_xxx(buf, bw, ox, oy, s, phase, dirn=1, c=None)
#   buf: RGB565 大端 bytearray（buf[2i]=hi, buf[2i+1]=lo, i=y*bw+x）
#   bw: buf 像素宽(=240)；ox,oy: 视觉中心（唯 draw_weed 的 oy=根部底端）；
#   s: 1 逻辑单位≈1px；phase: 连续弧度；dirn: 1 右/-1 左镜像；c: 覆盖 RGB565。
#   严格裁剪 0<=x<240, 0<=y<240。
import math

_W = 240
_H = 240
_TAU = 6.283185307179586


# ---------- 颜色 ----------
def _rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _shade(c, f):
    """RGB565 分量按比例缩放（保持同色相）"""
    r = (c >> 11) & 0x1F
    g = (c >> 5) & 0x3F
    b = c & 0x1F
    r = int(r * f); g = int(g * f); b = int(b * f)
    if r > 31: r = 31
    if g > 63: g = 63
    if b > 31: b = 31
    return (r << 11) | (g << 5) | b


C_SB = _rgb(255, 233, 74)     # 海绵宝宝 / 河豚：亮黄 #FFE94A
C_PJ = _rgb(255, 111, 181)    # 派大星：粉 #FF6FB5
C_JE = _rgb(196, 139, 255)    # 水母：薰衣草紫 #C48BFF
C_MA = _rgb(77, 232, 255)     # 蝠鲼：青 #4DE8FF
C_FI = _rgb(143, 224, 255)    # 小鱼：浅青 #8FE0FF
C_WE = _rgb(107, 255, 140)    # 海草：绿 #6BFF8C
_GLOW = 0.40                  # 柔光晕亮度
_DARK = 0.16                  # 瞳孔暗色


# ---------- 曲线采样（圆滑，禁止可见折线） ----------
def _quad(out, p0, p1, p2, n=6):
    for i in range(1, n + 1):
        t = i / n; u = 1.0 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))


def _cubic(out, p0, p1, p2, p3, n=8):
    for i in range(1, n + 1):
        t = i / n; u = 1.0 - t
        a = u * u * u; b = 3 * u * u * t; c = 3 * u * t * t; d = t * t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))


def _ellipse(out, cx, cy, rx, ry, n=20, a0=0.0, a1=_TAU):
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        out.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))


def _wavy_rect(out, x0, y0, x1, y1, amp, waves, n=10):
    """四边带小波浪的方轮廓（简洁干净，正弦偏移）"""
    for i in range(n + 1):
        t = i / n; out.append((x0 + (x1 - x0) * t, y0 + amp * math.sin(t * _TAU * waves)))
    for i in range(1, n + 1):
        t = i / n; out.append((x1 + amp * math.sin(t * _TAU * waves), y0 + (y1 - y0) * t))
    for i in range(1, n + 1):
        t = i / n; out.append((x1 + (x0 - x1) * t, y1 + amp * math.sin(t * _TAU * waves)))
    for i in range(1, n + 1):
        t = i / n; out.append((x0 + amp * math.sin(t * _TAU * waves), y1 + (y0 - y1) * t))
    out.append(out[0])


# ---------- 栅格：柔光晕 + 核心线 ----------
def _segadd(x0, y0, x1, y1, ps):
    dx = abs(x1 - x0); sx = 1 if x1 > x0 else -1
    dy = -abs(y1 - y0); sy = 1 if y1 > y0 else -1
    err = dx + dy
    while True:
        if 0 <= x0 < _W and 0 <= y0 < _H:
            ps.add((y0 << 8) | x0)
        if x0 == x1 and y0 == y1:
            break
        e2 = err << 1
        if e2 >= dy:
            err += dy; x0 += sx
        if e2 <= dx:
            err += dx; y0 += sy


def _disc(buf, bw, cx, cy, r, col):
    cx = int(cx); cy = int(cy)
    ch = col >> 8; cl = col & 0xFF
    rr = int(r) + 1
    r2 = r * r
    for yy in range(-rr, rr + 1):
        d = r2 - yy * yy
        if d < 0: continue
        span = int(math.sqrt(d))
        y = cy + yy
        if not (0 <= y < _H): continue
        row = y * bw
        for xx in range(-span, span + 1):
            x = cx + xx
            if 0 <= x < bw:
                j = (row + x) << 1
                buf[j] = ch; buf[j + 1] = cl


def _render(buf, bw, segs, core, glow, dark, dots=()):
    """segs: [[(x,y),...],...] 屏幕浮点点折线；dots: [(cx,cy,r,col),...]"""
    ps = set()
    for poly in segs:
        prev = None
        for p in poly:
            cur = (int(p[0]), int(p[1]))
            if prev is None:
                if 0 <= cur[0] < bw and 0 <= cur[1] < _H:
                    ps.add((cur[1] << 8) | cur[0])
            else:
                _segadd(prev[0], prev[1], cur[0], cur[1], ps)
            prev = cur
    gh = glow >> 8; gl = glow & 0xFF
    ch = core >> 8; cl = core & 0xFF
    # 柔光晕：核心点 + 4 邻域（暗色同色相）
    for key in ps:
        x = key & 0xFF; y = key >> 8
        j = (y * bw + x) << 1
        buf[j] = gh; buf[j + 1] = gl
        if x > 0:
            j -= 2; buf[j] = gh; buf[j + 1] = gl
        if x < bw - 1:
            j = (y * bw + x + 1) << 1; buf[j] = gh; buf[j + 1] = gl
        if y > 0:
            j = ((y - 1) * bw + x) << 1; buf[j] = gh; buf[j + 1] = gl
        if y < _H - 1:
            j = ((y + 1) * bw + x) << 1; buf[j] = gh; buf[j + 1] = gl
    # 高亮核心线（1px）
    for key in ps:
        x = key & 0xFF; y = key >> 8
        j = (y * bw + x) << 1
        buf[j] = ch; buf[j + 1] = cl
    for d in dots:
        _disc(buf, bw, d[0], d[1], d[2], d[3])


# ============================================================
# 1. 海绵宝宝  宽≈42 高≈60
# ============================================================
def draw_spongebob(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_SB
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    bob = math.sin(phase) * 1.0                     # idle 上下弹 ±1px
    arm_sw = math.sin(phase + 0.4) * 2.0            # 手臂微摆

    def tf(x, y):
        return (ox + x * s * m, oy + (y + bob) * s)

    segs = []
    # 波浪边方海绵体 (-18,-28)~(18,2)
    body = []; _wavy_rect(body, -18, -28, 18, 2, 1.6, 3, 10)
    segs.append([tf(x, y) for x, y in body])
    # 2~3 个小海绵孔圈（严禁密排线）
    for hx, hy, hr in ((-13, -22, 2.0), (14, -21, 1.6), (-13, -3, 1.6)):
        h = []; _ellipse(h, hx, hy, hr, hr, 12); h.append(h[0])
        segs.append([tf(x, y) for x, y in h])
    # 大圆眼 ×2（亮圈 + 暗瞳 + 睫毛）
    dots = []
    for ex in (-7.0, 7.0):
        eye = []; _ellipse(eye, ex, -15, 6.2, 6.2, 18); eye.append(eye[0])
        segs.append([tf(x, y) for x, y in eye])
        dots.append((ox + (ex + 1.4) * s * m, oy + (-15 + bob) * s, 2.2, dark))
        for k in (-1, 0, 1):
            ax = ex + k * 3.2
            ay = -15 - math.sqrt(max(0.0, 6.2 * 6.2 - (k * 3.2) ** 2)) + 0.4
            segs.append([tf(ax, ay), tf(ax + k * 0.9, ay - 2.6)])
    # 小鼻子
    nose = []; _quad(nose, (-1, -9), (3, -8.5), (1, -5.5), 5)
    segs.append([tf(x, y) for x, y in nose])
    # 弯笑 + 两颗门牙
    smile = []; _quad(smile, (-11, -7), (0, 5), (11, -7), 14)
    segs.append([tf(x, y) for x, y in smile])
    for tx in (-2.6, 2.6):
        t = [(tx - 1.5, -3.6), (tx + 1.5, -3.6), (tx + 1.5, -0.6),
             (tx - 1.5, -0.6), (tx - 1.5, -3.6)]
        segs.append([tf(x, y) for x, y in t])
    # 领口（横线 + V 字）
    segs.append([tf(-11, 2), tf(11, 2)])
    segs.append([tf(-7, 2), tf(0, 6)])
    segs.append([tf(7, 2), tf(0, 6)])
    # 领带（菱形结 + 下垂尖角）
    segs.append([tf(0, 6), tf(-2.3, 8.4), tf(0, 10.8), tf(2.3, 8.4), tf(0, 6)])
    segs.append([tf(-1.5, 10), tf(0, 13), tf(1.5, 10)])
    # 方短裤（腰带 + 2 短线）
    segs.append([tf(-13, 13), tf(13, 13), tf(13, 19), tf(-13, 19), tf(-13, 13)])
    segs.append([tf(-13, 14.5), tf(13, 14.5)])
    segs.append([tf(-6, 15), tf(-6, 19)])
    segs.append([tf(6, 15), tf(6, 19)])
    # 两条细腿 + 鞋
    for lx in (-7.0, 7.0):
        segs.append([tf(lx, 19), tf(lx, 27)])
        shoe = []
        _quad(shoe, (lx - 3.4, 29.5), (lx, 26.5), (lx + 3.4, 29.5), 6)
        segs.append([tf(x, y) for x, y in shoe])
        segs.append([tf(lx - 3.4, 29.5), tf(lx + 3.4, 29.5)])
    # 两臂下垂 + 小手（随 phase 微摆）
    for side in (-1, 1):
        arm = []
        _quad(arm, (side * 18, -5), (side * 21, 3 + arm_sw * 0.4),
              (side * 20, 9 + arm_sw), 8)
        segs.append([tf(x, y) for x, y in arm])
        hx = side * 20; hy = 9 + arm_sw
        h = []; _ellipse(h, hx, hy, 1.9, 1.9, 10); h.append(h[0])
        segs.append([tf(x, y) for x, y in h])
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 2. 派大星  宽≈42 高≈58
# ============================================================
def draw_patrick(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_PJ
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    sway = math.sin(phase) * 1.2                    # idle 轻晃

    def tf(x, y):
        return (ox + (x + sway) * s * m, oy + y * s)

    segs = []; dots = []
    # 尖圆锥头
    head = [(0, -28)]
    _cubic(head, (0, -28), (-3, -21), (-9, -14), (-9, -7), 9)
    head.append((9, -7))
    _cubic(head, (9, -7), (9, -14), (3, -21), (0, -28), 9)
    segs.append([tf(x, y) for x, y in head])
    # 胖椭圆身
    body = []; _ellipse(body, 0, -3, 16, 12, 24); body.append(body[0])
    segs.append([tf(x, y) for x, y in body])
    # 两臂垂摆（细锥轮廓 + 手）
    for side in (-1, 1):
        arm = []
        _cubic(arm, (side * 14, -3), (side * 19, -1), (side * 21, 5),
               (side * 19, 9), 8)
        _cubic(arm, (side * 19, 9), (side * 17, 10), (side * 14, 4),
               (side * 12, 1), 7)
        segs.append([tf(x, y) for x, y in arm])
    # 方短裤 ×2（腰带 + 2~3 朵小花圈）
    for bx in (-7.0, 7.0):
        segs.append([tf(bx - 6, 10), tf(bx + 6, 10), tf(bx + 6, 17),
                     tf(bx - 6, 17), tf(bx - 6, 10)])
        segs.append([tf(bx - 6, 11.5), tf(bx + 6, 11.5)])
    for fx, fy in ((-9, 14), (-4, 14), (8, 14)):
        fl = []; _ellipse(fl, fx, fy, 2.0, 2.0, 10); fl.append(fl[0])
        segs.append([tf(x, y) for x, y in fl])
        dots.append((ox + (fx + sway) * s * m, oy + fy * s, 0.8, dark))
    # 短腿 + 脚
    for lx in (-7.0, 7.0):
        segs.append([tf(lx, 17), tf(lx, 26)])
        ft = []
        _quad(ft, (lx - 3, 28), (lx, 25.5), (lx + 3, 28), 6)
        segs.append([tf(x, y) for x, y in ft])
    # 脸：两椭圆眼 + 眉 + 微笑
    for ex in (-5.0, 5.0):
        e = []; _ellipse(e, ex, -8, 3.0, 4.0, 14); e.append(e[0])
        segs.append([tf(x, y) for x, y in e])
        dots.append((ox + (ex + 0.8) * s * m, oy + (-8) * s, 1.5, dark))
        br = []
        _quad(br, (ex - 2.6, -14), (ex, -16), (ex + 2.6, -14), 6)
        segs.append([tf(x, y) for x, y in br])
    sm = []; _quad(sm, (-7, 0), (0, 5), (7, 0), 12)
    segs.append([tf(x, y) for x, y in sm])
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 3. 河豚  直径≈30
# ============================================================
def draw_puffer(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_SB
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    pulse = 1.0 + 0.06 * math.sin(phase)            # 轻微鼓胀
    bob = math.sin(phase * 0.8) * 2.0                # 上下浮

    def tf(x, y):
        return (ox + x * pulse * s * m, oy + y * pulse * s + bob * s)

    segs = []; dots = []
    body = []; _ellipse(body, 0, 0, 10, 10, 26); body.append(body[0])
    segs.append([tf(x, y) for x, y in body])
    # 周圈 12 个小尖刺
    for k in range(12):
        a = k * _TAU / 12
        sp = []
        for da, rr in ((-0.13, 9.5), (0.0, 13.5), (0.13, 9.5)):
            sp.append((rr * math.cos(a + da), rr * math.sin(a + da)))
        segs.append([tf(x, y) for x, y in sp])
    # 两侧小鳍
    for side in (-1, 1):
        segs.append([tf(side * 9.5, 0), tf(side * 13.5, 2.5), tf(side * 9.5, 4)])
    # 两眼 + 小嘴
    for ex in (-4.0, 4.0):
        e = []; _ellipse(e, ex, -2.5, 1.9, 1.9, 10); e.append(e[0])
        segs.append([tf(x, y) for x, y in e])
        dots.append((tf(ex + 0.6, -2.5)[0], tf(ex + 0.6, -2.5)[1], 0.9, dark))
    mo = []; _ellipse(mo, 0, 3.5, 1.7, 1.7, 10); mo.append(mo[0])
    segs.append([tf(x, y) for x, y in mo])
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 4. 水母  宽≈36 高≈40
# ============================================================
def draw_jelly(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_JE
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    sq = 1.0 + 0.07 * math.sin(phase)               # 伞脉动 y 缩放

    def tf(x, y):
        return (ox + x * s * m, oy + y * sq * s)

    segs = []
    # 钟形伞：半圆拱 + 下缘波浪裙边
    bell = []
    _ellipse(bell, 0, 0, 16, 15, 20, math.pi, _TAU)
    for i in range(1, 25):
        t = i / 24
        bell.append((16 - 32 * t, 0.5 + 2.0 * math.sin(t * _TAU * 4)))
    bell.append(bell[0])
    segs.append([tf(x, y) for x, y in bell])
    # 伞内一条浅弧（简洁，不堆线）
    inner = []
    _ellipse(inner, 0, 0, 11, 10, 14, math.pi, _TAU)
    segs.append([tf(x, y) for x, y in inner])
    # 6 条细长波浪触须（行波 sin(phase-u*3)，越往下越灵）
    for i, bx in enumerate((-12, -7.2, -2.4, 2.4, 7.2, 12)):
        ten = []
        for j in range(17):
            u = j / 16
            y = 2 + 24 * u
            x = bx + math.sin(phase - u * 3 + i * 0.55) * 4.2 * (u ** 1.2) \
                + (i - 2.5) * 0.9 * u
            ten.append((x, y))
        segs.append([tf(x, y) for x, y in ten])
    _render(buf, bw, segs, core, glow, dark)


# ============================================================
# 5. 蝠鲼  宽≈92 高≈48（顶视滑翔魔鬼鱼：双翼沿 ±x 展宽，头在 -y 前，尾 +y）
# ============================================================
def draw_manta(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_MA
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = 1 if dirn > 0 else -1
    wing_amp = 5.0; tail_amp = 3.5

    def warp(x, y):
        # 扇翼：沿翼展(|x|) 行波，翼尖(|x|=46)振幅最大，身体(|x|<9)钉死
        ax = abs(x)
        if ax > 9.0:
            u = min(1.0, (ax - 9.0) / 37.0)
            y += math.sin(phase - u * 2.5) * wing_amp * (u ** 1.4)
        # 细尾行波：根(y=11)→尖(y=25) 振幅渐增+相位滞后
        if y > 10.0:
            t = min(1.0, (y - 10.0) / 14.0)
            x += math.sin(phase * 1.1 + 1.0 - t * 3.0) * tail_amp * (t ** 1.4)
        return x, y

    def tf(x, y):
        x, y = warp(x, y)
        return (ox + x * s * m, oy + y * s)

    segs = []; dots = []
    # 右半轮廓：前缘中央 → 头鳍 → 翼前缘 → 翼尖 → 凹后缘 → 尾根
    right = [(0, -19)]
    _cubic(right, (0, -19), (4, -19), (6, -24), (8, -19), 5)   # 右头鳍
    right.append((11, -16))
    _cubic(right, (11, -16), (27, -15), (39, -9), (46, -3), 12)  # 翼前缘
    _cubic(right, (46, -3), (47, -1), (46, 1), (44, 1), 3)      # 翼尖圆角
    _cubic(right, (44, 1), (31, 2), (18, 8), (11, 9), 11)        # 凹形后缘
    right.append((3, 11)); right.append((0, 11))
    # 闭合：右半 + 左半镜像逆序（尾根 → 前缘中央）
    outline = list(right)
    for x, y in reversed(right[1:-1]):
        outline.append((-x, y))
    outline.append(right[0])
    segs.append([tf(x, y) for x, y in outline])
    # 细尾（行波在 warp 中）
    tail = [(0, 11 + 14 * i / 9) for i in range(10)]
    segs.append([tf(x, y) for x, y in tail])
    # 双眼（头两侧）
    for ex in (-6, 6):
        dots.append((tf(ex, -13)[0], tf(ex, -13)[1], 1.2, dark))
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 6. 小鱼 / 小鲸  宽≈40 高≈16（行波从尾向头）
# ============================================================
def draw_fish(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_FI
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    amp = 3.2

    def tf(x, y):
        # u: 尾(0)→头(1)，尾摆幅大；波从尾向头传播
        u = (x + 16) / 32.0
        if u < 0: u = 0.0
        if u > 1: u = 1.0
        dy = math.sin(phase - u * 3.0) * amp * ((1 - u) ** 1.1)
        return (ox + x * s * m, oy + (y + dy) * s)

    segs = []; dots = []
    # 流线椭圆身
    body = []; _ellipse(body, 0, 0, 16, 6, 24); body.append(body[0])
    segs.append([tf(x, y) for x, y in body])
    # 分叉尾鳍
    tail = [(-16, -2), (-22, -6), (-19, 0), (-22, 6), (-16, 2)]
    segs.append([tf(x, y) for x, y in tail])
    # 小背鳍
    fin = [(-3, -5.6), (-1, -9), (4, -8), (3, -5.2)]
    segs.append([tf(x, y) for x, y in fin])
    # 眼点
    dots.append((tf(10, -2)[0], tf(10, -2)[1], 1.6, dark))
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 7. 海草  宽≈16 高≈68（oy=根部底端，向上生长）
# ============================================================
def draw_weed(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_WE
    glow = _shade(core, _GLOW); dark = _shade(core, _DARK)
    m = dirn
    segs = []
    blades = ((-3.5, 62.0, 0.0), (0.5, 68.0, 1.4), (4.0, 58.0, 2.8))
    for i, (bx, h, off) in enumerate(blades):
        blade = []
        for j in range(19):
            u = j / 18                              # 0 根 → 1 顶
            y = -h * u
            sway = math.sin(phase + off - u * 2.4) * 3.6 * (u ** 1.5)
            lean = (bx * 0.15) * u
            x = bx + lean + sway
            blade.append((x, y))
        segs.append([(ox + x * s * m, oy + y * s) for x, y in blade])
    _render(buf, bw, segs, core, glow, dark)
