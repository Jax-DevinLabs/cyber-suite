# -*- coding: utf-8 -*-
# core/display.py —— 屏幕驱动（唯一知道引脚和 ST7789 命令的地方）
#
# 换屏方案时只改这个文件。主题和画布完全不知道屏幕长什么样。

from machine import Pin, SPI
import time

# viper 散播：连续 data → MIRROR 的 stride 矩形（诊断镜像累积，逐行 Python 太慢）
try:
    import micropython

    @micropython.viper
    def _scatter(dst, dx0: int, dy0: int, stride: int, src, uw: int, uh: int):
        pd = ptr8(dst)
        ps = ptr8(src)
        rowb = uw << 1
        r = 0
        while r < uh:
            do = (dy0 + r) * stride + (dx0 << 1)
            so = r * rowb
            c = 0
            while c < rowb:
                pd[do + c] = ps[so + c]
                c += 1
            r += 1
except Exception:
    def _scatter(dst, dx0, dy0, stride, src, uw, uh):
        rowb = uw << 1
        for r in range(uh):
            do = (dy0 + r) * stride + (dx0 << 1)
            dst[do:do + rowb] = src[r * rowb:(r + 1) * rowb]

# ---------------- 屏幕与接线（改这里）----------------
# 全部落在开发板左排连续 6 孔（RST 按钮下方）：
# 屏脚顺序 → 板子孔位：SCL→4  SDA→5  RST→6  DC→7  CS→15  BL→16
PIN_SCK  = 4
PIN_MOSI = 5
PIN_RST  = 6       # 没接复位线改 -1
PIN_DC   = 7
PIN_CS   = 15
PIN_BL   = 16
SPI_BAUD = 80000000   # 实测 80MHz 稳定，整帧传输 24ms→12.5ms（40/60MHz 因分频取整无提升）

MADCTL = 0x00      # 发紫/镜像时试 0x70 / 0xC0 / 0x08
MIRROR = None      # 诊断用：屏幕内容镜像（抓快照用）
MIRROR_ENABLED = False   # 默认关闭：实测开 MIRROR 每帧泄漏 ~320B→周期性 GC 尖峰 174ms；抓快照前临时打开
INVERT = True
# ------------------------------------------------------


class Display:
    def __init__(self, w, h, xstart=0, ystart=0):
        self.w = w; self.h = h
        self.xstart = xstart; self.ystart = ystart
        self.spi = SPI(1, baudrate=SPI_BAUD, sck=Pin(PIN_SCK), mosi=Pin(PIN_MOSI))
        self.cs = Pin(PIN_CS, Pin.OUT, value=1)
        self.dc = Pin(PIN_DC, Pin.OUT, value=0)
        self.rst = Pin(PIN_RST, Pin.OUT, value=1) if PIN_RST >= 0 else None
        # 背光先关：ST7789 复位/初始化期间显存是随机的，开着背光就是"开机雪花屏"。
        # 由 main.py 在第一帧完整推屏后调用 backlight(True) 点亮。
        self.bl = Pin(PIN_BL, Pin.OUT, value=0)
        self.reset()
        self.init()

    def reset(self):
        if self.rst:
            self.rst.value(0); time.sleep_ms(20)
            self.rst.value(1); time.sleep_ms(120)

    def cmd(self, c, data=None):
        self.cs.value(0); self.dc.value(0)
        self.spi.write(bytes([c]))
        if data is not None:
            self.dc.value(1); self.spi.write(bytes(data))
        self.cs.value(1)

    def init(self):
        self.cmd(0x01); time.sleep_ms(120)
        self.cmd(0x11); time.sleep_ms(120)
        self.cmd(0x3A, [0x55])                      # RGB565
        self.cmd(0x36, [MADCTL])
        self.cmd(0x2A, [0, self.xstart, 0, self.xstart + self.w - 1])
        self.cmd(0x2B, [0, self.ystart, 0, self.ystart + self.h - 1])
        if INVERT: self.cmd(0x21)
        self.cmd(0x13); time.sleep_ms(10)
        self.cmd(0x29); time.sleep_ms(120)

    def push_rect(self, x, y, w, h, data):
        """窗口 blit：设窗口 + 推数据（C 级 SPI，绕过帧缓冲）
        data = w*h*2 字节 RGB565 连续数据"""
        xs = self.xstart + x
        ys = self.ystart + y
        xe = xs + w - 1
        ye = ys + h - 1
        self.cmd(0x2A, [xs >> 8, xs & 0xFF, xe >> 8, xe & 0xFF])
        self.cmd(0x2B, [ys >> 8, ys & 0xFF, ye >> 8, ye & 0xFF])
        self.cs.value(0); self.dc.value(0)
        self.spi.write(bytes([0x2C]))
        self.dc.value(1)
        self.spi.write(data)
        self.cs.value(1)
        global MIRROR
        if MIRROR_ENABLED:
            if MIRROR is None:
                MIRROR = bytearray(self.w * self.h * 2)
            _scatter(MIRROR, x, y, self.w * 2, data, w, h)

    def _set_win(self):
        """把显存窗口设成整屏。任何一次非整屏写入之后都必须重设，否则整帧数据
        会被塞进旧的小窗口里 → 就是老板看到的"花屏"（半张图/斜纹）。"""
        self.cmd(0x2A, [0, self.xstart >> 8, 0, (self.xstart + self.w - 1) & 0xFF])
        self.cmd(0x2B, [0, self.ystart >> 8, 0, (self.ystart + self.h - 1) & 0xFF])
        self._win_ready = True

    def show(self, buf):
        # 每次都重设全屏窗口（push_rect / show_fast 都会改窗口，
        # 不重设则整帧推进旧的小窗口 = 花屏）
        self._set_win()
        self.cs.value(0); self.dc.value(0)
        self.spi.write(bytes([0x2C]))
        self.dc.value(1); self.spi.write(buf)
        self.cs.value(1)
        global MIRROR
        if MIRROR_ENABLED:
            if MIRROR is None:
                MIRROR = bytearray(self.w * self.h * 2)
            MIRROR[:] = buf

    _win_ready = False

    def show_fast(self, buf):
        """快速整帧推送：全屏窗口只在首帧设一次，之后只发 0x2C + 数据。
        实测比每帧重设窗口(push_rect)省 ~8ms（小包SPI write固定开销大）。"""
        if not self._win_ready:
            self._set_win()
        self.cs.value(0); self.dc.value(0)
        self.spi.write(b'\x2c')
        self.dc.value(1); self.spi.write(buf)
        self.cs.value(1)
        global MIRROR
        if MIRROR_ENABLED:
            if MIRROR is None:
                MIRROR = bytearray(self.w * self.h * 2)
            MIRROR[:] = buf

    def backlight(self, on=True):
        try:
            self.bl.value(1 if on else 0)
        except Exception:
            pass
