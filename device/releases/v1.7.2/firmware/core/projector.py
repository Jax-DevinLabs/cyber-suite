# -*- coding: utf-8 -*-
# core/projector.py —— 精灵投影器（复刻 6xdax 的 projectTexel 思路）
#
# 不做"画圆叠身体"，而是把 15x9 / 22x9 的字符点阵，按
# 位置 + 朝向 + 尺寸 + 深度，透视投影到屏幕坐标。
#
# 关键（照抄 6xdax 的两个聪明做法）：
#   1) 每个精灵像素投影成一个矩形块（scale 大时块变大，不是重复画点）
#   2) 尺寸缩到比源精灵还小时，强制保住眼睛（否则缩没了鱼就"死"了）

class Projection:
    def __init__(self, x, y, w, h, flip):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.flip = flip
        self.sw = 1
        self.sh = 1

    def texel(self, cx, cy, sw, sh):
        """源精灵坐标 (cx,cy) → 屏幕块 (x,y,w,h)"""
        self.sw = sw
        self.sh = sh
        sx = (sw - 1 - cx) if self.flip else cx
        # 用整数定点：避免浮点累积导致像素抖动
        px = self.x + (sx * self.w) // sw
        py = self.y + (cy * self.h) // sh
        x1 = self.x + ((sx + 1) * self.w) // sw
        y1 = self.y + ((cy + 1) * self.h) // sh
        w = x1 - px
        h = y1 - py
        if w < 1: w = 1
        if h < 1: h = 1
        return px, py, w, h


def project(cv, rows, pal, proj, halo=None, glow=None, eye_guard=True):
    """把字符点阵投影到画布。
    rows: list[str]，pal: {字符:色}，halo: 光晕色，glow: 亮边色
    """
    sw = len(rows[0])
    sh = len(rows)
    # --- 主体：每个字符投影成一个块 ---
    for cy in range(sh):
        row = rows[cy]
        for cx in range(sw):
            ch = row[cx]
            if ch == " ":
                continue
            x, y, w, h = proj.texel(cx, cy, sw, sh)
            c = pal[ch]
            if halo is not None:
                # 光晕只在块外围铺，不铺满（省算力 + 不糊细节）
                _halo_block(cv, x, y, w, h, halo)
            cv.rect(x, y, w, h, c)

    # --- 亮边：只描背部和尾端 ---
    if glow is not None:
        for cy in range(sh):
            row = rows[cy]
            for cx in range(sw):
                if row[cx] not in ("d", "f", "l"):
                    continue
                up = cy == 0 or rows[cy - 1][cx] == " "
                left = cx == 0 or row[cx - 1] == " "
                if not (up or left):
                    continue
                x, y, w, h = proj.texel(cx, cy, sw, sh)
                cv.rect(x, y, w, 1 if up else h, glow)

    # --- 眼睛强制保住（6xdax 的做法） ---
    if eye_guard and proj.w < sw:
        for cy in range(sh):
            for cx, ch in enumerate(rows[cy]):
                if ch == "e":
                    x, y, w, h = proj.texel(cx, cy, sw, sh)
                    cv.rect(x, y, 1, 1, pal["e"])
                    hx, hy, hw, hh = proj.texel(cx - 1, cy, sw, sh)
                    if (hx, hy) != (x, y):
                        cv.rect(hx, hy, 1, 1, pal.get("w", pal["e"]))
                    return


def _halo_block(cv, x, y, w, h, c):
    """只在块的上/下/左/右各铺 1px 光晕，且只铺在纯黑上"""
    for xx in range(x - 1, x + w + 1):
        for yy in (y - 1, y + h):
            if 0 <= xx < cv.w and 0 <= yy < cv.h:
                i = (yy * cv.w + xx) << 1
                if cv.buf[i] == 0 and cv.buf[i + 1] == 0:
                    cv.buf[i] = c >> 8; cv.buf[i + 1] = c & 0xFF
    for yy in range(y, y + h):
        for xx in (x - 1, x + w):
            if 0 <= xx < cv.w and 0 <= yy < cv.h:
                i = (yy * cv.w + xx) << 1
                if cv.buf[i] == 0 and cv.buf[i + 1] == 0:
                    cv.buf[i] = c >> 8; cv.buf[i + 1] = c & 0xFF
