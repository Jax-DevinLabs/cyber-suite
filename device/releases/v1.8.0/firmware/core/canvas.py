# -*- coding: utf-8 -*-
# core/canvas.py —— 画布：主题唯一允许的绘制入口
#
# 为什么要这一层：
#   主题不该知道 SPI、不该知道 RGB565、不该知道屏幕型号。
#   主题只调用 px/glow/line/circle，颜色永远用 rgb(r,g,b) 给。
#   以后换屏（240→280、圆屏、双色屏）只改这里和外层 display，主题一行不动。

# ---------- 快速原语：板子上用 viper 原生码，PC 模拟器退回纯 Python ----------
# 注意：@micropython.viper 是编译器识别的装饰器语法，运行时 hasattr(micropython,"viper") 可能为 False，
# 但装饰器本身可用。故直接用 try 定义 viper 函数，失败才回退纯 Python。
try:
    import micropython

    @micropython.viper
    def _fast_clear(buf, n: int, c: int):
        p = ptr16(buf)
        i = 0
        while i < n:
            p[i] = c
            i += 1

    @micropython.viper
    def _fast_line(buf, bw: int, bh: int, x0: int, y0: int, x1: int, y1: int, c: int):
        # buf 是 RGB565 大端字节序（高字节在前）；ESP32 是小端，用 ptr16 写会高低字节颠倒
        # （红色 0xFA08 变 0x08FA → 显示成蓝色）。所以必须 ptr8 按 hi/lo 两字节写。
        p = ptr8(buf)
        hi = (c >> 8) & 0xFF
        lo = c & 0xFF
        if x0 < 0: x0 = 0
        if x1 < 0: x1 = 0
        if x0 >= bw: x0 = bw - 1
        if x1 >= bw: x1 = bw - 1
        if y0 < 0: y0 = 0
        if y1 < 0: y1 = 0
        if y0 >= bh: y0 = bh - 1
        if y1 >= bh: y1 = bh - 1
        dx = x1 - x0
        dy = y1 - y0
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        adx = dx if dx >= 0 else -dx
        ady = dy if dy >= 0 else -dy
        err = adx - ady
        x = x0; y = y0
        while True:
            i = (y * bw + x) << 1
            p[i] = hi
            p[i + 1] = lo
            if x == x1 and y == y1:
                break
            e2 = err * 2
            if e2 > -ady:
                err -= ady
                x += sx
            if e2 < adx:
                err += adx
                y += sy

    @micropython.viper
    def _fast_blit(dst, doff: int, src, soff: int, nb: int):
        pd = ptr8(dst)
        ps = ptr8(src)
        i = 0
        while i < nb:
            pd[doff + i] = ps[soff + i]
            i += 1

    @micropython.viper
    def _fast_blit_alpha(dst, doff: int, src, soff: int, npix: int, key: int):
        # 透明 blit：逐 16bit 像素，值==key 跳过（保留背景），否则写入
        pd = ptr16(dst)
        ps = ptr16(src)
        d = doff >> 1
        s = soff >> 1
        i = 0
        while i < npix:
            v = ps[s + i]
            if v != key:
                pd[d + i] = v
            i += 1

    @micropython.viper
    def _fast_blit_add(dst, doff: int, src, soff: int, npix: int):
        # 霓虹叠加：RGB565 逐通道饱和相加。黑(0)跳过 → 不发黑方块，
        # 两条发光线重叠时变亮（叠加而不是遮挡），暗辉光只轻推底色。
        pd = ptr8(dst)
        ps = ptr8(src)
        d = doff
        o = soff
        i = 0
        while i < npix:
            j = i * 2
            hi = ps[o + j]
            lo = ps[o + j + 1]
            if hi != 0 or lo != 0:
                v = (hi << 8) | lo
                b0 = pd[d + j]
                b1 = pd[d + j + 1]
                cv = (b0 << 8) | b1
                r = ((cv >> 11) & 31) + ((v >> 11) & 31)
                g = ((cv >> 5) & 63) + ((v >> 5) & 63)
                b = (cv & 31) + (v & 31)
                if r > 31: r = 31
                if g > 63: g = 63
                if b > 31: b = 31
                nv = (r << 11) | (g << 5) | b
                pd[d + j] = nv >> 8
                pd[d + j + 1] = nv & 0xFF
            i += 1

    @micropython.viper
    def _fast_extract(dst, src, srow0: int, stride: int, uw: int, uh: int):
        # 从 src 提取 uw×uh 矩形（行间 stride 字节，连续写到 dst）
        pd = ptr8(dst)
        ps = ptr8(src)
        rowb = uw << 1
        r = 0
        while r < uh:
            so = srow0 + r * stride
            do = r * rowb
            c = 0
            while c < rowb:
                pd[do + c] = ps[so + c]
                c += 1
            r += 1

except Exception:
    def _fast_clear(buf, n, c):
        hi = (c >> 8) & 0xFF; lo = c & 0xFF
        for i in range(0, n * 2, 2):
            buf[i] = hi; buf[i + 1] = lo

    def _fast_line(buf, bw, bh, x0, y0, x1, y1, c):
        hi = (c >> 8) & 0xFF; lo = c & 0xFF
        if x0 < 0: x0 = 0
        if x1 < 0: x1 = 0
        if x0 >= bw: x0 = bw - 1
        if x1 >= bw: x1 = bw - 1
        if y0 < 0: y0 = 0
        if y1 < 0: y1 = 0
        if y0 >= bh: y0 = bh - 1
        if y1 >= bh: y1 = bh - 1
        dx = x1 - x0; dy = y1 - y0
        sx = 1 if dx >= 0 else -1
        sy = 1 if dy >= 0 else -1
        adx = dx if dx >= 0 else -dx
        ady = dy if dy >= 0 else -dy
        err = adx - ady
        x = x0; y = y0
        while True:
            i = (y * bw + x) << 1
            buf[i] = hi; buf[i + 1] = lo
            if x == x1 and y == y1:
                break
            e2 = err * 2
            if e2 > -ady:
                err -= ady
                x += sx
            if e2 < adx:
                err += adx
                y += sy

    def _fast_blit(dst, doff, src, soff, nb):
        dst[doff:doff + nb] = src[soff:soff + nb]

    def _fast_blit_alpha(dst, doff, src, soff, npix, key):
        # 纯 Python 透明 blit（PC 模拟器路径）
        pd = doff >> 1
        ps = soff >> 1
        hi = (key >> 8) & 0xFF
        lo = key & 0xFF
        for i in range(npix):
            j = (ps + i) << 1
            if src[j] != hi or src[j + 1] != lo:
                dj = (pd + i) << 1
                dst[dj] = src[j]
                dst[dj + 1] = src[j + 1]

    def _fast_blit_add(dst, doff, src, soff, npix):
        # 纯 Python：逐通道饱和相加（PC 模拟器路径）
        pd = doff
        ps = soff
        for i in range(npix):
            j = i * 2
            vh = src[ps + j]
            vl = src[ps + j + 1]
            if vh or vl:
                v = (vh << 8) | vl
                o = (dst[pd + j] << 8) | dst[pd + j + 1]
                r = min(31, ((o >> 11) & 31) + ((v >> 11) & 31))
                g = min(63, ((o >> 5) & 63) + ((v >> 5) & 63))
                b = min(31, (o & 31) + (v & 31))
                nv = (r << 11) | (g << 5) | b
                dst[pd + j] = nv >> 8
                dst[pd + j + 1] = nv & 0xFF

    def _fast_extract(dst, src, srow0, stride, uw, uh):
        # 纯 Python：从 src 提取 uw×uh 矩形（行间 stride 字节）到 dst
        rowb = uw << 1
        for r in range(uh):
            so = srow0 + r * stride
            dst[r * rowb:(r + 1) * rowb] = src[so:so + rowb]

_ZERO_FULL = None
def _mk_zero(n):
    global _ZERO_FULL
    _ZERO_FULL = bytes(n)

class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.buf = bytearray(w * h * 2)
        # 行级全黑缓冲（480B）：clear 按行 memcpy，省 115KB 堆
        self._zero = bytearray(w * 2)

    # ---------- 颜色 ----------
    def rgb(self, r, g, b):
        """RGB888 → 屏内部 16bit 色。主题只写 rgb 值，不碰底层格式。"""
        return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)

    def tint(self, c, f):
        """把颜色按比例调暗（f: 0.0–1.0），用于粒子衰减、远处物体。"""
        if f <= 0: return 0
        if f >= 1: return c
        r = (c >> 11) & 0x1F
        g = (c >> 5) & 0x3F
        b = c & 0x1F
        return ((int(r * f) << 11) | (int(g * f) << 5) | int(b * f))

    # ---------- 基本绘制 ----------
    def clear(self, c=0):
        if c == 0:
            # 整帧切片 = memcpy C 速度（实测 8ms），远快于逐字节
            if _ZERO_FULL is None or len(_ZERO_FULL) != self.w * self.h * 2:
                _mk_zero(self.w * self.h * 2)
            self.buf[:] = _ZERO_FULL
        else:
            _fast_clear(self.buf, self.w * self.h, c)

    def px(self, x, y, c):
        if x < 0 or x >= self.w or y < 0 or y >= self.h or c == 0:
            return
        i = (y * self.w + x) << 1
        self.buf[i] = c >> 8
        self.buf[i + 1] = c & 0xFF

    def glow(self, x, y, c, h):
        """霓虹核心：写亮芯 + 四邻域暗光晕。光晕只铺在纯黑上，绝不擦掉已有笔画。"""
        if x < 0 or x >= self.w or y < 0 or y >= self.h:
            return
        W = self.w
        buf = self.buf
        i = (y * W + x) << 1
        if h:
            hi = h >> 8; lo = h & 0xFF
            if y > 0:
                j = i - (W << 1)
                if buf[j] == 0 and buf[j + 1] == 0:
                    buf[j] = hi; buf[j + 1] = lo
            if y < self.h - 1:
                j = i + (W << 1)
                if buf[j] == 0 and buf[j + 1] == 0:
                    buf[j] = hi; buf[j + 1] = lo
            if x > 0:
                j = i - 2
                if buf[j] == 0 and buf[j + 1] == 0:
                    buf[j] = hi; buf[j + 1] = lo
            if x < W - 1:
                j = i + 2
                if buf[j] == 0 and buf[j + 1] == 0:
                    buf[j] = hi; buf[j + 1] = lo
        buf[i] = c >> 8
        buf[i + 1] = c & 0xFF

    def hline(self, x, y, n, c):
        if c == 0 or y < 0 or y >= self.h:
            return
        x0 = x if x > 0 else 0
        x1 = x + n
        if x1 > self.w: x1 = self.w
        if x1 <= x0: return
        off = y * self.w * 2
        hi = c >> 8; lo = c & 0xFF
        buf = self.buf
        for xx in range(x0, x1):
            i = off + (xx << 1)
            buf[i] = hi; buf[i + 1] = lo

    def vline(self, x, y, n, c):
        for yy in range(y, y + n):
            self.px(x, yy, c)

    def rect(self, x, y, w, h, c):
        """填充矩形（投影器用：一个精灵像素放大成一个块）"""
        if c == 0:
            return
        for yy in range(y, y + h):
            self.hline(x, yy, w, c)

    def line(self, x0, y0, x1, y1, c):
        """Bresenham 直线（viper 原生码）"""
        _fast_line(self.buf, self.w, self.h, x0, y0, x1, y1, c)

    def circle(self, cx, cy, r, c):
        """空心圆（中点画圆）"""
        x = r; y = 0; err = 0
        while x >= y:
            self.px(cx + x, cy + y, c); self.px(cx + y, cy + x, c)
            self.px(cx - y, cy + x, c); self.px(cx - x, cy + y, c)
            self.px(cx - x, cy - y, c); self.px(cx - y, cy - x, c)
            self.px(cx + y, cy - x, c); self.px(cx + x, cy - y, c)
            y += 1
            if err <= 0:
                err += 2 * y + 1
            if err > 0:
                x -= 1
                err -= 2 * x + 1

    def blit_key(self, dx, dy, src, sw, sh, key=0):
        """把 sw×sh 的 RGB565 小图（如主题在 setup 里预渲染的造型精灵）贴到 (dx,dy)。

        逐行调用 viper 透明 blit（像素 == key 跳过，保留底图）——key 固定用 0（黑=透明）。
        越界自动裁剪。主题用它把不逐帧变化的复杂造型（狮头/人脸）一次画好、每帧只贴图。
        """
        x0 = dx
        y0 = dy
        sx0 = 0
        sy0 = 0
        if x0 < 0:
            sx0 = -x0
            x0 = 0
        if y0 < 0:
            sy0 = -y0
            y0 = 0
        w2 = sw - sx0
        if w2 > self.w - x0:
            w2 = self.w - x0
        h2 = sh - sy0
        if h2 > self.h - y0:
            h2 = self.h - y0
        if w2 <= 0 or h2 <= 0:
            return
        row = self.w * 2
        srow = sw * 2
        d0 = y0 * row + x0 * 2
        s0 = sy0 * srow + sx0 * 2
        for r in range(h2):
            _fast_blit_alpha(self.buf, d0 + r * row, src, s0 + r * srow, w2, key)

    def blit_add(self, dx, dy, src, sw, sh):
        """把 sw×sh 的 RGB565 小图逐通道饱和叠加到 (dx,dy)；黑=透明。

        霓虹/发光类主题用它做"线叠线"合成：重叠处更亮，不会切出黑底方块。
        """
        x0 = dx; y0 = dy; sx0 = 0; sy0 = 0
        if x0 < 0:
            sx0 = -x0; x0 = 0
        if y0 < 0:
            sy0 = -y0; y0 = 0
        w2 = sw - sx0
        if w2 > self.w - x0:
            w2 = self.w - x0
        h2 = sh - sy0
        if h2 > self.h - y0:
            h2 = self.h - y0
        if w2 <= 0 or h2 <= 0:
            return
        row = self.w * 2
        srow = sw * 2
        d0 = y0 * row + x0 * 2
        s0 = sy0 * srow + sx0 * 2
        for r in range(h2):
            _fast_blit_add(self.buf, d0 + r * row, src, s0 + r * srow, w2)

    def disc(self, cx, cy, r, c):
        """实心圆"""
        for dy in range(-r, r + 1):
            q = r * r - dy * dy
            if q < 0: continue
            dx = int(q ** 0.5)
            self.hline(cx - dx, cy + dy, dx * 2 + 1, c)
