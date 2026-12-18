# -*- coding: utf-8 -*-
# themes/neon/vecfish.py —— 矢量生物渲染（网页 drawFish 同款曲线，Bresenham 到 scratch）
#
# 核心：每个生物每帧按参数曲线采样成折线，画进"并集矩形"小缓冲（内部 SRAM），
# 再整块推屏。曲线参数随 phase 连续变化 → 摆尾/游动是连续变形（无抽帧感）。

import math


def bresenham(buf, w, x0, y0, x1, y1, c):
    """画线到 buf（RGB565，w 为 buf 的像素宽度）"""
    if x0 == x1 and y0 == y1:
        # 起终点重合：只画一个点（防死循环）
        if 0 <= x0 < w and y0 >= 0:
            i = ((y0 << 1) * w) + (x0 << 1)
            if i + 1 < len(buf):
                buf[i] = c >> 8
                buf[i + 1] = c & 0xFF
        return
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    hi = c >> 8
    lo = c & 0xFF
    w2 = w << 1
    while True:
        if 0 <= x0 < w and y0 >= 0:
            i = (y0 << 1) * w + (x0 << 1)
            if i + 1 < len(buf):
                buf[i] = hi
                buf[i + 1] = lo
        if x0 == x1 and y0 == y1:
            break
        e2 = err << 1
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def quad(pts, p0, p1, p2, n):
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))


def fill_disc(buf, w, cx, cy, r, c):
    rr = int(r) + 1
    for yy in range(-rr, rr + 1):
        span = int(math.sqrt(max(0.0, r * r - yy * yy)))
        for xx in range(-span, span + 1):
            x = cx + xx
            y = cy + yy
            if 0 <= x < w and y >= 0:
                i = (y << 1) * w + (x << 1)
                if i + 1 < len(buf):
                    buf[i] = c >> 8
                    buf[i + 1] = c & 0xFF


def draw_fish(buf, w, ox, oy, size, rgb, phase, dirn=1, mouth=0):
    """在 buf 坐标 (ox,oy) 处画一条鱼（网页 drawFish 曲线，单位 1 逻辑 ≈ size 像素）

    buf: RGB565 目标缓冲；w: buf 像素宽；ox,oy: 鱼中心；size: 缩放（1.0≈2px）
    rgb: (r,g,b)；phase: 摆尾相位（弧度）；dirn: 1/-1 朝向；mouth: 张嘴 0-1
    """
    c = ((rgb[0] >> 3) << 11) | ((rgb[1] >> 2) << 5) | (rgb[2] >> 3)
    s = size
    m = dirn
    cx = ox
    cy = oy

    def sx(v):
        return cx + v * s * m

    def sy(v):
        return cy + v * s

    wag = math.sin(phase) * 2.0
    # 身体一笔勾（5 段 quad，逻辑坐标采样后统一变换）
    pts = [(12.0, 2.0)]
    quad(pts, (12, 2), (14, -6), (6, -9), 2)
    quad(pts, (6, -9), (-4, -11), (-11, -6), 2)
    quad(pts, (-11, -6), (-14, -2), (-13, 3), 2)
    quad(pts, (-13, 3), (-8, 9), (2, 9), 2)
    quad(pts, (2, 9), (10, 8), (12, 2), 2)
    pts = [(sx(x), sy(y)) for x, y in pts]
    for i in range(len(pts) - 1):
        bresenham(buf, w, int(pts[i][0]), int(pts[i][1]),
                  int(pts[i + 1][0]), int(pts[i + 1][1]), c)
    # 折角方尾
    tail = [(-12, -5), (-20 + wag, -8 + wag * 0.4), (-18 + wag, 0),
            (-20 + wag, 8 + wag * 0.4), (-12, 5)]
    for i in range(len(tail) - 1):
        bresenham(buf, w, int(sx(tail[i][0])), int(sy(tail[i][1])),
                  int(sx(tail[i + 1][0])), int(sy(tail[i + 1][1])), c)
    # 背鳍
    fin = [(2, -9), (0, -13), (-4, -12.5), (-2, -10.5), (-3, -9)]
    for i in range(len(fin) - 1):
        bresenham(buf, w, int(sx(fin[i][0])), int(sy(fin[i][1])),
                  int(sx(fin[i + 1][0])), int(sy(fin[i + 1][1])), c)
    # 大眼（白块 3x4 + 瞳点，矢量逐点填充太慢）
    ex = int(sx(7))
    ey = int(sy(-3))
    for yy in range(ey - 2, ey + 2):
        for xx in range(ex - 2, ex + 2):
            if 0 <= xx < w and yy >= 0:
                i = (yy << 1) * w + (xx << 1)
                if i + 1 < len(buf):
                    buf[i] = 0xFF
                    buf[i + 1] = 0xFF
    px_ = int(ex + m * 0.7 * s)
    for yy in range(ey - 1, ey + 1):
        for xx in range(px_ - 1, px_ + 1):
            if 0 <= xx < w and yy >= 0:
                i = (yy << 1) * w + (xx << 1)
                if i + 1 < len(buf):
                    buf[i] = c >> 8
                    buf[i + 1] = c & 0xFF
    # 锯齿嘴
    mx = sx(11.3)
    my = sy(2.2)
    for k in range(2):
        x0 = mx + m * k * 0.9 * s
        bresenham(buf, w, int(x0), int(my), int(x0 + m * 0.5 * s), int(my + 0.8 * s), c)
        bresenham(buf, w, int(x0 + m * 0.5 * s), int(my + 0.8 * s), int(x0 + m * 0.8 * s), int(my), c)


# ---- 鳐鱼 v6：从老板认可的老素材 ray_a.png 精确提取的轮廓（OpenCV 凸包简化）----
# 老素材头朝上→旋转90°头朝左→镜像成头朝右(+x)，翼展沿 ±y，尾(-x)。
# 39 点闭合轮廓 = 弯刀翼 + 双头鳍 + 菱形盘，100% 复刻原图形状（v5 手描被否）。
_RAY_BODY = (
    (20.2, -30.0), (21.8, -29.2), (21.7, -28.4), (17.9, -26.9),
    (16.4, -25.4), (15.2, -22.6), (15.1, -19.2), (17.0, -14.3),
    (20.2, -9.4), (22.6, -7.0), (25.1, -5.9), (28.2, -3.3),
    (28.5, -2.5), (28.3, -1.6), (26.8, -0.9), (26.3, -0.0),
    (26.8, 0.9), (28.0, 1.1), (28.4, 1.6), (28.6, 2.5),
    (27.9, 3.6), (25.5, 5.6), (22.7, 6.7), (18.3, 12.1),
    (16.3, 16.2), (15.4, 20.8), (16.1, 24.2), (17.1, 25.9),
    (18.3, 27.1), (21.7, 28.2), (21.6, 29.0), (20.9, 29.5),
    (18.4, 30.0), (14.7, 28.1), (11.5, 25.1), (8.7, 20.9),
    (6.2, 15.0), (3.6, 9.9), (1.5, 7.3), (-0.5, 5.5),
    (-3.5, 4.5), (-3.5, -4.0), (-0.7, -5.0), (3.4, -9.5),
    (5.5, -13.4), (8.7, -21.3), (11.5, -25.4), (13.7, -27.5),
    (16.3, -29.2), (17.9, -29.8),
)
# 尾巴从尾根(-5,0)向左伸出（运行时行波）
_RAY_TAIL = ((-5, 0), (-12, 0.8), (-19, 1.8), (-26, 3.0), (-33, 4.2))
# 翼带：老素材轮廓本身已含弯刀内凹弧，不再叠加内部线（避免扇动时交错凌乱）
_RAY_BANDS = ()
_RAY_EYES = ((22, -1.6), (22, 1.6))


def draw_ray(buf, bw, ox, oy, s, phase, dirn=1, c=None, tail_amp=4.0,
             wing_amp=9.0):
    """矢量鳐鱼 v5：v3.2 菱形盘外形 + v1.x 连续扇翼。
    翅膀 sin 波沿翼展从体轴(|y|=0)传向翼尖(|y|=30)，翼尖振幅最大；
    双翼同步扇（同相，像 v3.2 a上扬/b平展/c下压），各帧连续形变不翻页。
    尾巴行波（根→尖振幅渐增+相位滞后）。

    buf: RGB565 缓冲(bw 像素宽)；ox,oy: 中心；s: 缩放(1≈1px/逻辑单位)
    phase: 连续扇翅相位(弧度)；dirn: 1 头朝右 / -1 头朝左；c: RGB565；
    tail_amp: 尾尖振幅；wing_amp: 翼尖扇动幅度(逻辑单位)。
    """
    if c is None:
        c = ((120 >> 3) << 11) | ((220 >> 2) << 5) | (255 >> 3)  # 青蓝 0x4ADCFF
    m = dirn
    # 翼扇动：双翼同步"收展"——翼尖(|y|=30)x 前后移动（收窄/展宽菱形盘），
    # 翼根(|y|=0)钉死；相位滞后随 |y| 增大 → 波从体轴传向翼尖（v1.x 灵动感）。
    # wx=翼尖 x 位移，wy=轻微 y 起伏（增加立体感）。
    def wing_shift(x, y):
        u = abs(y) / 30.0
        if u > 1.0: u = 1.0
        ph = phase - u * 1.2
        return (math.sin(ph) * wing_amp * (u ** 1.2),      # x：收展主位移
                math.cos(ph) * 2.0 * (u ** 1.5))           # y：轻微起伏

    def put(pts, col, close=False, follow=True):
        n = len(pts)
        for i in range(n - 1):
            x0, y0 = pts[i]; x1, y1 = pts[i + 1]
            if follow:
                dx0, dy0 = wing_shift(x0, y0); dx1, dy1 = wing_shift(x1, y1)
            else:
                dx0 = dy0 = dx1 = dy1 = 0.0
            X0 = ox + (x0 + dx0) * s * m; Y0 = oy + (y0 + dy0) * s
            X1 = ox + (x1 + dx1) * s * m; Y1 = oy + (y1 + dy1) * s
            bresenham(buf, bw, int(X0), int(Y0), int(X1), int(Y1), col)
        if close and n > 2:
            x0, y0 = pts[-1]; x1, y1 = pts[0]
            dx0, dy0 = wing_shift(x0, y0); dx1, dy1 = wing_shift(x1, y1)
            X0 = ox + (x0 + dx0) * s * m; Y0 = oy + (y0 + dy0) * s
            X1 = ox + (x1 + dx1) * s * m; Y1 = oy + (y1 + dy1) * s
            bresenham(buf, bw, int(X0), int(Y0), int(X1), int(Y1), col)

    # 身体轮廓（老素材精确提取的弯刀翼菱形盘，双翼同步收展扇）
    put(_RAY_BODY, c, close=True)
    # 翼带（体积感）
    for band in _RAY_BANDS:
        put(band, c)
    # 眼睛（头部不随翼动）
    for ex, ey in _RAY_EYES:
        fill_disc(buf, bw, int(ox + ex * s * m), int(oy + ey * s),
                  max(1, int(1.1 * s)), 0xFFFF)
    # 尾巴行波：相位沿尾长滞后，振幅从根0→尖tail_amp
    tw = []
    for i, (x, y) in enumerate(_RAY_TAIL):
        u = i / (len(_RAY_TAIL) - 1)
        tw.append((x, y + math.sin(phase + 1.0 + i * 0.5) * tail_amp * (u ** 1.4)))
    put(tw, c, follow=False)


# ---- 鳐鱼 v7：侧视轮廓（从 ray_side_a/b/c.png 精确提取，老板要侧面波浪扇动）----
_SIDE_A = (
    (33.2, 2.5), (31.3, 0.3), (32.2, -2.2), (29.7, -3.6),
    (26.8, -4.2), (23.9, -5.0), (20.9, -5.9), (18.1, -7.1),
    (15.7, -8.9), (13.8, -11.3), (12.2, -13.9), (9.8, -15.9),
    (7.3, -14.4), (5.5, -12.0), (3.1, -13.6), (0.8, -15.7),
    (-1.8, -17.3), (-4.7, -18.0), (-6.4, -15.8), (-6.0, -12.7),
    (-6.2, -9.7), (-7.2, -6.8), (-8.9, -4.2), (-11.0, -2.3),
    (-13.3, -0.4), (-16.3, 0.0), (-19.3, 0.6), (-22.4, 0.6),
    (-25.4, 0.2), (-28.5, -0.2), (-31.6, -0.1), (-33.2, 1.7),
    (-30.3, 1.5), (-27.2, 1.7), (-24.2, 2.2), (-21.1, 2.4),
    (-18.0, 2.2), (-15.0, 1.9), (-11.9, 1.6), (-9.5, 3.4),
    (-6.6, 3.8), (-4.3, 5.8), (-2.5, 8.2), (-0.9, 10.8),
    (0.9, 13.3), (3.6, 14.7), (6.6, 14.8), (9.6, 14.2),
    (12.5, 13.2), (15.0, 11.6), (17.6, 10.1), (20.0, 8.2),
    (22.3, 6.4), (24.9, 4.9), (27.9, 4.8), (30.8, 4.1),
)
_SIDE_B = (
    (33.1, 2.4), (31.0, 0.5), (32.1, -1.8), (29.8, -3.5),
    (27.1, -4.4), (24.3, -4.8), (21.5, -5.6), (18.8, -6.6),
    (16.3, -8.1), (14.2, -10.0), (12.1, -11.9), (9.9, -13.7),
    (7.5, -15.3), (4.8, -16.4), (2.1, -17.2), (-0.8, -17.2),
    (-3.3, -15.7), (-4.7, -13.1), (-5.6, -10.3), (-6.8, -7.6),
    (-8.2, -5.1), (-10.4, -3.5), (-12.0, -1.0), (-14.8, -0.2),
    (-17.7, 0.3), (-20.6, 0.5), (-23.5, 0.5), (-26.3, -0.1),
    (-29.2, -0.4), (-32.1, 0.1), (-32.6, 2.1), (-29.7, 1.6),
    (-26.8, 1.8), (-24.0, 2.3), (-21.1, 2.6), (-18.2, 2.4),
    (-15.3, 2.0), (-12.4, 1.7), (-10.0, 3.1), (-7.3, 3.7),
    (-4.8, 5.2), (-2.9, 7.5), (-1.6, 10.0), (0.1, 12.3),
    (2.2, 14.3), (5.0, 14.9), (7.9, 14.5), (10.7, 13.9),
    (13.2, 12.6), (15.8, 11.3), (18.1, 9.6), (20.4, 7.8),
    (22.7, 6.2), (25.2, 4.9), (28.1, 4.8), (30.9, 4.0),
)
_SIDE_C = (
    (33.2, 2.5), (31.2, 0.5), (32.2, -2.0), (29.8, -3.6),
    (26.9, -4.3), (24.0, -5.0), (21.1, -5.9), (18.3, -6.9),
    (15.8, -8.7), (13.6, -10.7), (11.5, -12.8), (9.1, -14.6),
    (6.4, -16.0), (3.6, -16.9), (0.6, -17.4), (-2.2, -16.6),
    (-4.1, -14.3), (-5.2, -11.5), (-6.3, -8.6), (-7.6, -5.9),
    (-9.8, -4.1), (-11.6, -1.6), (-14.2, -0.3), (-17.2, 0.3),
    (-20.2, 0.6), (-23.2, 0.5), (-26.2, 0.1), (-29.2, -0.4),
    (-32.2, 0.1), (-32.8, 2.0), (-29.9, 1.5), (-26.9, 1.8),
    (-23.8, 2.3), (-20.8, 2.3), (-17.7, 2.2), (-14.7, 1.8),
    (-11.7, 1.6), (-9.4, 3.4), (-6.6, 3.9), (-4.3, 5.8),
    (-2.6, 8.2), (-1.0, 10.8), (0.1, 13.6), (-0.6, 16.5),
    (1.8, 18.0), (4.8, 17.6), (7.7, 16.6), (10.4, 15.3),
    (12.8, 13.5), (15.0, 11.4), (17.2, 9.3), (19.4, 7.2),
    (22.3, 6.2), (25.0, 5.0), (28.0, 4.7), (30.8, 4.1),
)


def draw_ray_side(buf, bw, ox, oy, s, phase, dirn=1, c=None):
    """侧视鳐鱼 v8：a→b→c 三帧轮廓顶点插值，连续扇动（老板指定）。
    三帧按弧长对齐（56点），B/C 差异人工放大 boost 倍让扇动明显。
    phase: 连续相位(弧度)，一个周期走 a→b→c→b→a。
    dirn: 1 头朝右 / -1 头朝左（轮廓头在 x≈-33 侧，dirn>0 镜像）。
    """
    if c is None:
        c = ((120 >> 3) << 11) | ((220 >> 2) << 5) | (255 >> 3)
    mm = -1 if dirn > 0 else 1
    # B 帧用 A/C 的中点（原 B 与 C 太接近），让 a→b→c 扇动幅度均匀
    b_mid = tuple(((a[0] + cc[0]) / 2.0, (a[1] + cc[1]) / 2.0)
                  for a, cc in zip(_SIDE_A, _SIDE_C))
    # 相位 → 4 段 a→b→c→b
    t = (phase / 6.28318) % 1.0
    seg = int(t * 4) & 3
    f = t * 4 - int(t * 4)
    pairs = ((_SIDE_A, b_mid), (b_mid, _SIDE_C),
             (_SIDE_C, b_mid), (b_mid, _SIDE_A))
    p0, p1 = pairs[seg]
    n = len(p0)
    # 逐点写线（效率低但点数少）
    def putpt(X, Y):
        if 0 <= X < bw and 0 <= Y < 240:
            j = (Y * bw + X) << 1
            buf[j] = c >> 8; buf[j + 1] = c & 0xFF
    def line(x0, y0, x1, y1):
        dx = abs(x1 - x0); sx = 1 if x1 > x0 else -1
        dy = -abs(y1 - y0); sy = 1 if y1 > y0 else -1
        err = dx + dy
        while True:
            putpt(x0, y0)
            if x0 == x1 and y0 == y1:
                break
            e2 = err << 1
            if e2 >= dy:
                err += dy; x0 += sx
            if e2 <= dx:
                err += dx; y0 += sy
    pts = []
    for i in range(n):
        x = p0[i][0] * (1 - f) + p1[i][0] * f
        y = p0[i][1] * (1 - f) + p1[i][1] * f
        pts.append((int(ox + x * s * mm), int(oy + y * s)))
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        line(x0, y0, x1, y1)
    # 眼睛（头部 x≈-30 侧）
    for ey in (-2.2, 2.2):
        ex = int(ox + 29 * s * mm); yy = int(oy + ey * s)
        putpt(ex, yy)
