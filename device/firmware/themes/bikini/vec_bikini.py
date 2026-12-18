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
# 1. 海绵宝宝  宽≈42 高≈60（实心发光体：亮黄填充 + 高光 + 亮边）
# ============================================================
def draw_spongebob(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_SB
    glow = _shade(core, _GLOW); dark = _rgb(12, 45, 80)
    m = 1 if dirn > 0 else -1
    sc = 1.0 + 0.035 * math.sin(phase)               # 呼吸缩放
    bob = math.sin(phase) * 1.0
    arm_sw = math.sin(phase + 0.4) * 2.0

    def tf(x, y):
        return (ox + x * s * sc * m, oy + (y + bob) * s * sc)

    def put(x, y, col):
        x = int(x); y = int(y)
        if 0 <= x < bw and 0 <= y < _H and x < 240:
            j = (y * bw + x) << 1
            buf[j] = col >> 8; buf[j + 1] = col & 0xFF

    def fill_poly(pts, col):
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys))))
        yb = min(_H - 1, int(math.ceil(max(ys))))
        if ya > yb: return
        n = len(pts)
        for y in range(ya, yb + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            if len(xs) < 2: continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(bw - 1, 239, int(math.floor(xs[k + 1])))
                for x in range(xa, xb + 1): put(x, y, col)

    segs = []
    # 波浪边方海绵体：实心亮黄 + 左上高光
    body = []; _wavy_rect(body, -18, -28, 18, 2, 1.6, 3, 10)
    body = [tf(x, y) for x, y in body]
    fill_poly(body, _rgb(255, 214, 58))
    fill_poly([tf(-16, -25), tf(4, -27), tf(-1, -19), tf(-17, -17)],
              _rgb(255, 240, 108))
    segs.append(body)
    # 海绵孔
    for hx, hy, hr in ((-13, -22, 2.0), (14, -21, 1.6), (-13, -3, 1.6)):
        h = []; _ellipse(h, hx, hy, hr, hr, 12); h.append(h[0])
        segs.append([tf(x, y) for x, y in h])
    # 眼睛：亮白青实心 + 暗瞳 + 睫毛
    dots = []
    for ex in (-7.0, 7.0):
        eye = []; _ellipse(eye, ex, -15, 6.2, 6.2, 18); eye.append(eye[0])
        eye_s = [tf(x, y) for x, y in eye]
        fill_poly(eye_s, _rgb(205, 250, 255))
        segs.append(eye_s)
        dots.append((ox + (ex + 1.4) * s * sc * m,
                     oy + (-15 + bob) * s * sc, 2.2, dark))
        for k in (-1, 0, 1):
            ax = ex + k * 3.2
            ay = -15 - math.sqrt(max(0.0, 6.2 * 6.2 - (k * 3.2) ** 2)) + 0.4
            segs.append([tf(ax, ay), tf(ax + k * 0.9, ay - 2.6)])
    # 鼻子 / 笑 / 两颗门牙
    nose = []; _quad(nose, (-1, -9), (3, -8.5), (1, -5.5), 5)
    segs.append([tf(x, y) for x, y in nose])
    smile = []; _quad(smile, (-11, -7), (0, 5), (11, -7), 14)
    segs.append([tf(x, y) for x, y in smile])
    for tx in (-2.6, 2.6):
        t = [(tx - 1.5, -3.6), (tx + 1.5, -3.6), (tx + 1.5, -0.6),
             (tx - 1.5, -0.6), (tx - 1.5, -3.6)]
        t_s = [tf(x, y) for x, y in t]
        fill_poly(t_s, _rgb(225, 252, 255)); segs.append(t_s)
    # 领口 / 红领带
    segs.append([tf(-11, 2), tf(11, 2)])
    segs.append([tf(-7, 2), tf(0, 6)])
    segs.append([tf(7, 2), tf(0, 6)])
    tie = [tf(0, 6), tf(-2.3, 8.4), tf(0, 10.8), tf(2.3, 8.4), tf(0, 6)]
    fill_poly(tie, _rgb(235, 70, 55)); segs.append(tie)
    segs.append([tf(-1.5, 10), tf(0, 13), tf(1.5, 10)])
    # 方短裤：实心棕色
    shorts = [tf(-13, 13), tf(13, 13), tf(13, 19), tf(-13, 19), tf(-13, 13)]
    fill_poly(shorts, _rgb(145, 92, 45)); segs.append(shorts)
    segs.append([tf(-13, 14.5), tf(13, 14.5)])
    segs.append([tf(-6, 15), tf(-6, 19)])
    segs.append([tf(6, 15), tf(6, 19)])
    # 腿 / 鞋 / 手臂
    for lx in (-7.0, 7.0):
        segs.append([tf(lx, 19), tf(lx, 27)])
        shoe = []; _quad(shoe, (lx - 3.4, 29.5), (lx, 26.5), (lx + 3.4, 29.5), 6)
        s_s = [tf(x, y) for x, y in shoe]
        fill_poly(s_s, _rgb(40, 48, 62)); segs.append(s_s)
        segs.append([tf(lx - 3.4, 29.5), tf(lx + 3.4, 29.5)])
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
# 2. 派大星  宽≈42 高≈58（实心发光体：粉色五角星 + 亮边 + 呼吸）
# ============================================================
def draw_patrick(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_PJ
    glow = _shade(core, _GLOW); dark = _rgb(35, 60, 95)
    m = 1 if dirn > 0 else -1
    sc = 1.0 + 0.03 * math.sin(phase)
    sway = math.sin(phase) * 1.2

    def tf(x, y):
        return (ox + (x + sway) * s * sc * m, oy + y * s * sc)

    def put(x, y, col):
        x = int(x); y = int(y)
        if 0 <= x < bw and 0 <= y < _H and x < 240:
            j = (y * bw + x) << 1
            buf[j] = col >> 8; buf[j + 1] = col & 0xFF

    def fill_poly(pts, col):
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys))))
        yb = min(_H - 1, int(math.ceil(max(ys))))
        if ya > yb: return
        n = len(pts)
        for y in range(ya, yb + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            if len(xs) < 2: continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(bw - 1, 239, int(math.floor(xs[k + 1])))
                for x in range(xa, xb + 1): put(x, y, col)

    # 拉长的五角星：顶尖 + 两侧手臂 + 两条腿
    star_local = [(0, -27), (5, -11), (20, -5), (9, 2), (9, 26),
                  (0, 11), (-9, 26), (-9, 2), (-20, -5), (-5, -11)]
    star = [tf(x, y) for x, y in star_local]
    fill_poly(star, _rgb(255, 105, 175))
    fill_poly([tf(0, -24), tf(3, -12), tf(-2, -12)], _rgb(255, 165, 205))
    segs = [star]
    # 绿短裤（实心）+ 小花
    shorts = [tf(-11, 8), tf(11, 8), tf(11, 17), tf(-11, 17), tf(-11, 8)]
    fill_poly(shorts, _rgb(105, 225, 135)); segs.append(shorts)
    segs.append([tf(-11, 9.5), tf(11, 9.5)])
    dots = []
    for fx, fy in ((-7, 13), (0, 13), (7, 13)):
        fl = []; _ellipse(fl, fx, fy, 2.0, 2.0, 10); fl.append(fl[0])
        f_s = [tf(x, y) for x, y in fl]
        fill_poly(f_s, _rgb(255, 235, 130)); segs.append(f_s)
        dots.append((ox + (fx + sway) * s * sc * m, oy + fy * s * sc, 0.8, dark))
    # 眼睛 + 眉 + 笑
    for ex in (-5.0, 5.0):
        e = []; _ellipse(e, ex, -8, 3.2, 4.0, 14); e.append(e[0])
        e_s = [tf(x, y) for x, y in e]
        fill_poly(e_s, _rgb(230, 250, 255)); segs.append(e_s)
        dots.append((ox + (ex + 0.8 + sway) * s * sc * m,
                     oy + (-8) * s * sc, 1.5, dark))
        br = []; _quad(br, (ex - 2.6, -14), (ex, -16), (ex + 2.6, -14), 6)
        segs.append([tf(x, y) for x, y in br])
    sm = []; _quad(sm, (-7, -1), (0, 4), (7, -1), 12)
    segs.append([tf(x, y) for x, y in sm])
    _render(buf, bw, segs, core, glow, dark, dots)


# ============================================================
# 3. 河豚  直径≈30（3D 球体滚动：明暗球面 + 随旋转变化的刺）
# ============================================================
def draw_puffer(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_SB
    dark = _rgb(118, 80, 22) if c is None else _shade(core, 0.42)
    hi = _rgb(255, 245, 140) if c is None else _shade(core, 1.12)
    m = 1 if dirn > 0 else -1
    pulse = 1.0 + 0.055 * math.sin(phase)
    bob = math.sin(phase * 0.8) * 1.8
    R = 17.0 * pulse
    ay = phase                                     # 自转一整圈
    ax = 0.38 * math.sin(phase * 0.8)               # 倾斜摆动
    cy, sy = math.cos(ay), math.sin(ay)
    cx, sx = math.cos(ax), math.sin(ax)

    def put(x, y, col):
        x = int(x); y = int(y)
        if 0 <= x < bw and 0 <= y < _H and x < 240:
            j = (y * bw + x) << 1
            buf[j] = col >> 8; buf[j + 1] = col & 0xFF

    def rot(p):
        x, y, z = p
        x, z = x * cy + z * sy, -x * sy + z * cy
        y, z = y * cx - z * sx, y * sx + z * cx
        return x, y, z

    def proj(p):
        x, y, z = rot(p)
        f = 92.0 / (132.0 + z)
        return (ox + x * f * s * m, oy + y * f * s + bob * s, z)

    def mix(a, b, t):
        if t < 0.0: t = 0.0
        elif t > 1.0: t = 1.0
        ar = (a >> 11) & 31; ag = (a >> 5) & 63; ab = a & 31
        br = (b >> 11) & 31; bg = (b >> 5) & 63; bb = b & 31
        return ((int(ar + (br - ar) * t) << 11) |
                (int(ag + (bg - ag) * t) << 5) |
                int(ab + (bb - ab) * t))

    def disc(px, py, r, col):
        r = float(r); ri = int(r + 0.999)
        for yy in range(-ri, ri + 1):
            if abs(yy) > r: continue
            span = int(math.sqrt(max(0.0, r * r - yy * yy)))
            for xx in range(-span, span + 1): put(int(px) + xx, int(py) + yy, col)

    def fill_poly(pts, col):
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys))))
        yb = min(_H - 1, int(math.ceil(max(ys))))
        if ya > yb: return
        n = len(pts)
        for y in range(ya, yb + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            if len(xs) < 2: continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(bw - 1, 239, int(math.floor(xs[k + 1])))
                for x in range(xa, xb + 1): put(x, y, col)

    L = (0.38, -0.55, -0.74)
    ln = math.sqrt(sum(v * v for v in L)); L = tuple(v / ln for v in L)

    # 球面网格：纬度 6 带 × 经度 12，按深度排序绘制，暗底亮面
    NL, NW = 6, 12
    mesh = []
    for i in range(NL + 1):
        phi = math.pi * i / NL
        row = []
        for j in range(NW):
            th = _TAU * j / NW
            n = (math.sin(phi) * math.cos(th), math.sin(phi) * math.sin(th),
                 math.cos(phi))
            p = proj(tuple(R * v for v in n))
            nr = rot(n)
            d = nr[0] * L[0] + nr[1] * L[1] + nr[2] * L[2]
            row.append((p, nr, mix(dark, core, 0.28 + 0.72 * max(0.0, d))))
        mesh.append(row)
    quads = []
    for i in range(NL):
        for j in range(NW):
            j2 = (j + 1) % NW
            a = mesh[i][j]; b = mesh[i][j2]
            c = mesh[i + 1][j2]; d = mesh[i + 1][j]
            quads.append(((a[0][2] + b[0][2] + c[0][2] + d[0][2]) * 0.25,
                          [(a[0][0], a[0][1]), (b[0][0], b[0][1]),
                           (c[0][0], c[0][1]), (d[0][0], d[0][1])],
                          a[2]))
    quads.sort(key=lambda q: -q[0])
    for dep, pts, col in quads: fill_poly(pts, col)

    # 刺：球面均布方向随球一起转，近侧才画（背面刺不穿帮）
    for k in range(18):
        z = 1.0 - 2.0 * (k + 0.5) / 18.0
        rr = math.sqrt(max(0.0, 1.0 - z * z))
        a = k * 2.399963229728653
        n = (rr * math.cos(a), rr * math.sin(a), z)
        nr = rot(n)
        if nr[2] > 0.25: continue
        base = proj(tuple(R * 0.94 * v for v in n))
        tip = proj(tuple(R * 1.34 * v for v in n))
        dx = tip[0] - base[0]; dy = tip[1] - base[1]
        ll = math.hypot(dx, dy)
        if ll < 0.01: continue
        px, py = -dy / ll * 1.1, dx / ll * 1.1
        tri = [(base[0] + px, base[1] + py), (tip[0], tip[1]),
               (base[0] - px, base[1] - py)]
        fill_poly(tri, hi)
    # 眼睛随球转动：转到背面就自然消失
    for ex in (-0.38, 0.38):
        n0 = (ex, -0.10, math.sqrt(max(0.05, 1.0 - ex * ex - 0.01)))
        nr = rot(n0)
        if nr[2] < -0.05:
            e = proj(tuple(R * 1.01 * v for v in n0))
            disc(e[0], e[1], 2.0, _rgb(235, 252, 255))
            disc(e[0], e[1], 0.9, _rgb(20, 45, 75))
    mo = proj((0.0, -0.42 * R, 0.91 * R))
    if rot((0.0, -0.42, 0.91))[2] < -0.05:
        disc(mo[0], mo[1], 1.5, _rgb(210, 110, 50))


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
# 4. 立体鲸鲨翻滚  宽≈92 高≈48（3D 管状骨架 + 绕长轴滚转 + 俯冲）
# ============================================================
def draw_manta(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    core = c if c is not None else C_MA
    bright = core
    dark = _rgb(16, 84, 112) if c is None else _shade(core, 0.38)
    hi = _rgb(150, 250, 255) if c is None else _shade(core, 1.15)
    m = 1 if dirn > 0 else -1

    # ---------- 光栅工具 ----------
    def put(x, y, col):
        x = int(x); y = int(y)
        if 0 <= x < bw and 0 <= y < _H and x < 240:
            j = (y * bw + x) << 1
            buf[j] = col >> 8; buf[j + 1] = col & 0xFF

    def mix(a, b, t):
        if t < 0.0: t = 0.0
        elif t > 1.0: t = 1.0
        ar = (a >> 11) & 31; ag = (a >> 5) & 63; ab = a & 31
        br = (b >> 11) & 31; bg = (b >> 5) & 63; bb = b & 31
        return ((int(ar + (br - ar) * t) << 11) |
                (int(ag + (bg - ag) * t) << 5) |
                int(ab + (bb - ab) * t))

    def disc(px, py, r, col):
        r = float(r)
        if r < 0.0: return
        ri = int(r + 0.999)
        for yy in range(-ri, ri + 1):
            if abs(yy) > r: continue
            span = int(math.sqrt(max(0.0, r * r - yy * yy)))
            for xx in range(-span, span + 1):
                put(int(px) + xx, int(py) + yy, col)

    def thin_line(x0, y0, x1, y1, col, w=1):
        steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0))) + 1)
        rr = w * 0.5
        for k in range(steps + 1):
            t = k / steps
            disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, rr, col)

    def poly_line(pts, col, w=1):
        for i in range(len(pts) - 1):
            thin_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], col, w)

    def fill_poly(pts, col):
        ys = [p[1] for p in pts]
        ya = max(0, int(math.floor(min(ys))))
        yb = min(_H - 1, int(math.ceil(max(ys))))
        if ya > yb: return
        n = len(pts)
        for y in range(ya, yb + 1):
            xs = []
            for i in range(n):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            if len(xs) < 2: continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(bw - 1, 239, int(math.floor(xs[k + 1])))
                if xa > xb: continue
                for x in range(xa, xb + 1): put(x, y, col)

    # ---------- 3D 变换：滚转 phase 一整圈 + 俯仰 sin + 轻微偏航 ----------
    a = phase
    pitch = 1.10 * math.sin(phase - 0.55)            # 大幅俯冲/平展
    yaw = 0.22 * math.sin(phase * 2.0)
    cyaw, syaw = math.cos(yaw), math.sin(yaw)
    cay, say = math.cos(a), math.sin(a)
    cp, sp = math.cos(pitch), math.sin(pitch)

    def rot(p):
        x, y, z = p
        x, z = x * cyaw + z * syaw, -x * syaw + z * cyaw
        x, y = x * cp - y * sp, x * sp + y * cp
        y, z = y * cay - z * say, y * say + z * cay
        return x, y, z

    def proj(p):
        x, y, z = rot(p)
        f = 92.0 / (132.0 + z)
        if f < 0.5: f = 0.5
        return (ox + x * f * s * m * 1.34, oy + y * f * s, z, f)

    L = (0.32, -0.52, -0.79)
    ln = math.sqrt(sum(v * v for v in L)); L = tuple(v / ln for v in L)

    def lit(n):
        d = n[0] * L[0] + n[1] * L[1] + n[2] * L[2]
        return mix(dark, bright, 0.18 + 0.82 * max(0.0, d))

    # ---------- 管状骨架：头在 +x，S 弯，半径 8~9 的纺锤 ----------
    N, K = 26, 10
    spine = []
    for i in range(N):
        u = i / (N - 1)
        x = 40.0 - 82.0 * u
        y = math.sin(u * math.pi * 1.8) * 4.0
        z = math.sin(u * math.pi) * 1.8
        r = (10.0 * (0.56 + 0.44 * math.sin(math.pi * u)) *
             (1.0 - 0.84 * u ** 3) + 0.8)
        spine.append((x, y, z, r))

    rings = []
    for x, y, z, r in spine:
        ring = []
        for j in range(K):
            th = _TAU * j / K
            ny, nz = math.cos(th), math.sin(th)
            ring.append((proj((x, y + r * ny, z + r * nz)), rot((0.0, ny, nz))))
        rings.append(ring)

    # 所有面片连同鳍一起按深度排序：远面先画，近面覆盖
    shapes = []; fin_outlines = []
    for i in range(N - 1):
        for j in range(K):
            j2 = (j + 1) % K
            q = [rings[i][j][0], rings[i][j2][0],
                 rings[i + 1][j2][0], rings[i + 1][j][0]]
            dep = sum(v[2] for v in q) * 0.25
            shapes.append((dep, [(v[0], v[1]) for v in q], lit(rings[i][j][1])))

    def add_fin(verts, n):
        p = [proj(v) for v in verts]
        dep = sum(v[2] for v in p) / len(p)
        pts = [(v[0], v[1]) for v in p]
        shapes.append((dep, pts, lit(rot(n))))
        fin_outlines.append(pts + [pts[0]])

    # 背鳍 ×2、左右胸鳍、大尾鳍
    add_fin([(18, 0, 8), (2, 0, 8), (6, 0, 27), (13, 0, 17)], (0.0, 0.0, 1.0))
    add_fin([(2, 0, 7), (-11, 0, 7), (-5, 0, 16), (-2, 0, 10)], (0.0, 0.0, 1.0))
    add_fin([(19, -6, 1), (-2, -31, -6), (9, -11, -2), (18, -5, -2)], (0.0, -1.0, 0.0))
    add_fin([(19, 6, 1), (-2, 31, 6), (9, 11, 2), (18, 5, 2)], (0.0, 1.0, 0.0))
    add_fin([(-40, 0, -1), (-55, 0, 22), (-47, 0, 5), (-52, 0, -16),
             (-40, 0, -1)], (0.0, 0.0, 1.0))

    shapes.sort(key=lambda q: -q[0])
    for dep, pts, col in shapes: fill_poly(pts, col)
    for pts in fin_outlines: poly_line(pts, bright, 1)

    # 长尾飘带：随 phase 摆动，形成参考视频里的 S 形回环
    tail_fil = []
    for k in range(13):
        t = k / 12
        v = proj((-42.0 - 26.0 * t,
                  math.sin(phase * 1.3 - t * 4.2) * 7.0 * t,
                  math.cos(phase * 0.9 - t * 3.0) * 3.0 * t))
        tail_fil.append((v[0], v[1]))
    poly_line(tail_fil, _shade(bright, 0.45), 2)
    poly_line(tail_fil, bright, 1)

    # 侧影亮边 + 背部亮芯 + 腹部暗线：角度连续，帧间不跳
    def ridge(theta, width, col):
        pts = []
        for x, y, z, r in spine:
            ny, nz = math.cos(theta), math.sin(theta)
            v = proj((x, y + r * ny, z + r * nz))
            pts.append((v[0], v[1]))
        poly_line(pts, col, width)

    sil = -a
    ridge(sil, 3, _shade(bright, 0.55))
    ridge(sil, 1, bright)
    ridge(sil + math.pi, 3, _shade(bright, 0.55))
    ridge(sil + math.pi, 1, bright)
    th_hi = math.atan2(L[2], L[1]) - a
    ridge(th_hi, 1, hi)
    ridge(th_hi + math.pi, 5, dark)

    # 鲸鲨背部斑点：随滚转一起转到侧面/腹面
    for i in range(3, N - 3, 2):
        x, y, z, r = spine[i]
        for off in (-0.34, 0.34):
            ny = math.cos(th_hi + off); nz = math.sin(th_hi + off)
            spot = proj((x, y + r * 0.72 * ny, z + r * 0.72 * nz))
            if spot[2] < 6: disc(spot[0], spot[1], 0.9, dark)

    # 眼 / 嘴
    for sy in (-1, 1):
        e = proj((30.0, 5.6 * sy, 4.5))
        if e[2] < 14:
            disc(e[0], e[1], 1.8, _rgb(190, 250, 255))
            disc(e[0], e[1], 0.9, _rgb(12, 40, 70))
    mouth = []
    for k in range(9):
        t = k / 8
        v = proj((35.0 - 5.0 * t, -5.0 + 10.0 * t, -4.5))
        mouth.append((v[0], v[1]))
    poly_line(mouth, _shade(bright, 0.80), 1)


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
