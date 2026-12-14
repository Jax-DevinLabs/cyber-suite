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
