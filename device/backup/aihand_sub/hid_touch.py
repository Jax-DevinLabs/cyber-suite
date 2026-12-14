# -*- coding: utf-8 -*-
"""USB HID 触摸屏（Digitizer）驱动。

基于 MicroPython v1.23+ class-based USB API：
    usb.device.get().init(HIDInterface, ...)   # 底层走 TinyUSB

报告描述符使用 **MT 多点触摸协议**（HID Usage Tables 1.4 第 16 章 Digitizer）：
坐标轴用 0x35/0x36（X/Y，内核映射为 ABS_MT_POSITION_X/Y）而不是单点的
0x30/0x31（Tip X/Y）——Android 输入框架只消费 MT 坐标轴，单点 Digitizer
在 Android 上只注册设备不上报坐标（getevent 实测只有 BTN_TOUCH、无坐标）。

只保留触摸屏接口，键盘接口让位（打字走 adb 兜底）。

上报报文（7 字节）：
    [0] ReportID  = 0x01
    [1] bit0=TipSwitch，bit1=In Range（按下=0x03，抬起=0x00）
    [2..3] X (16bit LE)，映射到 [0, 32767]（ABS_MT_POSITION_X）
    [4..5] Y (16bit LE)（ABS_MT_POSITION_Y）
    [6] Contact Count（按下=1，抬起=0）
"""
import time

import usb.device
from usb.device.hid import HIDInterface

# ---- 报告描述符（MT 多点触摸协议，Report ID=0x01，单触点）----
# Usage Page Digitizer / Usage Touch Screen / App Collection
#   Report ID 1
#   Finger / Phys Collection
#     Tip Switch      :1
#     In Range        :1
#     pad             :6
#     X (MT)          :16  Logical[0,32767] Physical[0,32767]
#     Y (MT)          :16  Logical[0,32767] Physical[0,32767]
#   Contact Count     :8   Logical[0,1]
TOUCH_REPORT_DESC = bytes([
    0x05, 0x0D,                       # Usage Page (Digitizer)
    0x09, 0x04,                       # Usage (Touch Screen)
    0xA1, 0x01,                       # Collection (Application)
    0x85, 0x01,                       #   Report ID (1)
    0x09, 0x20,                       #   Usage (Finger)
    0xA1, 0x00,                       #   Collection (Physical)
    0x09, 0x42,                       #     Usage (Tip Switch)
    0x15, 0x00, 0x25, 0x01,           #     Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x01,           #     Report Size 1, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0x09, 0x32,                       #     Usage (In Range)
    0x15, 0x00, 0x25, 0x01,           #     Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x01,           #     Report Size 1, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0x75, 0x06, 0x95, 0x01,           #     Report Size 6, Count 1
    0x81, 0x03,                       #     Input (Const,Var,Abs)   padding
    0x09, 0x35,                       #     Usage (X / ABS_MT_POSITION_X)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #     Logical Min 0, Max 32767
    0x35, 0x00, 0x46, 0xFF, 0x7F,     #     Physical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #     Report Size 16, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0x09, 0x36,                       #     Usage (Y / ABS_MT_POSITION_Y)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #     Logical Min 0, Max 32767
    0x35, 0x00, 0x46, 0xFF, 0x7F,     #     Physical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #     Report Size 16, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0xC0,                             #   End Collection (Physical)
    0x09, 0x54,                       #   Usage (Contact Count)
    0x15, 0x00, 0x25, 0x01,           #   Logical Min 0, Max 1
    0x75, 0x08, 0x95, 0x01,           #   Report Size 8, Count 1
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    0xC0,                             # End Collection (Application)
])

MAX_ABS = 32767


class HidTouch:
    """HID 触摸屏驱动：tapping / swiping 等动作原语。"""

    def __init__(self, w, h, vid=0x303A, pid=0x4002, interval_ms=8):
        self.w = w            # 手机屏幕逻辑宽
        self.h = h            # 手机屏幕逻辑高
        self._hid = None
        self._vid = vid
        self._pid = pid
        self._interval_ms = interval_ms

    # ---- 初始化 ----
    def init(self):
        """注册 HID 触摸屏接口并启动 USB 设备。"""
        self._hid = HIDInterface(
            report_descriptor=TOUCH_REPORT_DESC,
            interval_ms=self._interval_ms,
        )
        usb.device.get().init(
            self._hid,
            manufacturer_str="Espressif",
            product_str="AI Phone Hand",
            serial_str="20260818",
            id_vendor=self._vid,
            id_product=self._pid,
            bcd_device=0x0100,
        )
        # 等待枚举完成
        time.sleep_ms(50)

    # ---- 坐标换算 ----
    def _scale(self, x, y):
        """手机像素坐标 -> HID 绝对值坐标 [0,32767]。"""
        sx = min(max(0, x), self.w) * MAX_ABS // self.w
        sy = min(max(0, y), self.h) * MAX_ABS // self.h
        return sx, sy

    # ---- 报文 ----
    def _report(self, tip, x, y):
        """组装并发送 7 字节 MT 触摸报文。"""
        sx, sy = self._scale(x, y)
        self._hid.send_report(bytes([
            0x01,                  # Report ID
            0x03 if tip else 0x00, # bit0=Tip Switch, bit1=In Range
            sx & 0xFF, sx >> 8,    # X 低高字节
            sy & 0xFF, sy >> 8,    # Y 低高字节
            0x01 if tip else 0x00, # Contact Count
        ]), timeout_ms=50)

    # ---- 动作原语 ----
    def tap(self, x, y, hold_ms=60):
        """点击：按下 hold_ms 后抬起。hold_ms 默认 60（C 固件同值）。"""
        self._report(True, x, y)
        time.sleep_ms(hold_ms)
        self._report(False, x, y)

    def longpress(self, x, y, ms=1500):
        """长按：按下 ms 后抬起。"""
        self._report(True, x, y)
        time.sleep_ms(ms)
        self._report(False, x, y)

    def swipe(self, x0, y0, x1, y1, dur_ms=400, steps=20):
        """滑动：按下后在 dur_ms 内线性插值到终点，再抬起。

        默认 20 步插值；Android 对过于"瞬移"的滑动可能识别为点击，
        若实测不识别滑动，增大 steps（如 40）或加长 dur_ms。
        """
        self._report(True, x0, y0)
        time.sleep_ms(10)
        for i in range(1, steps + 1):
            t = i / steps
            xi = round(x0 + (x1 - x0) * t)
            yi = round(y0 + (y1 - y0) * t)
            self._report(True, xi, yi)
            time.sleep_ms(dur_ms // steps)
        self._report(False, x1, y1)

    def set_res(self, w, h):
        """切换屏幕分辨率（对应协议 set_res）。"""
        self.w, self.h = int(w), int(h)
