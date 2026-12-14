# -*- coding: utf-8 -*-
"""USB HID 绝对定位鼠标驱动（Android 触摸替代方案）。

基于 MicroPython v1.23+ class-based USB API：
    usb.device.get().init(HIDInterface, ...)   # 底层走 TinyUSB

背景（2026-08-18 实测）：荣耀平板 MTK 内核未编译 CONFIG_HID_MULTITOUCH，
MT 多点触摸协议的 X/Y 用法（0x35/0x36）无法被内核映射为
ABS_MT_POSITION_X/Y，触摸屏方案在 Android 上无解（getevent 只有
BTN_TOUCH/BTN_DIGI，无坐标轴，无 INPUT_PROP_DIRECT）。

本模块改用 **HID 鼠标（Generic Desktop / Mouse）绝对坐标**：
    X/Y 用 Absolute（Logical 0~32767）
    → Linux generic hid-input 无条件映射为 ABS_X/ABS_Y
    → Android 把它分类为 Pointer（鼠标/触摸板），点击/拖拽原生支持

动作语义与触摸屏完全一致（接口兼容 HidTouch，Agent 端零改动）：
    tap       = 移动到坐标 + 左键按下/抬起
    longpress = 移动到坐标 + 左键按下停留
    swipe     = 左键按下 + 绝对坐标插值移动 + 抬起

上报报文（6 字节）：
    [0] ReportID  = 0x01
    [1] bit0=BTN_LEFT（按下=0x01，抬起=0x00），其余位 0
    [2..3] X (16bit LE)，[0, 32767]
    [4..5] Y (16bit LE)
"""
import time

import usb.device
from usb.device.hid import HIDInterface

# ---- 报告描述符（绝对定位鼠标，Report ID=0x01）----
# Usage Page Generic Desktop / Usage Mouse / App Collection
#   Report ID 1
#   Pointer / Physical Collection
#     Button 1         :1  Logical[0,1]
#     pad              :7
#     X (absolute)     :16 Logical[0,32767]
#     Y (absolute)     :16 Logical[0,32767]
MOUSE_REPORT_DESC = bytes([
    0x05, 0x01,                       # Usage Page (Generic Desktop)
    0x09, 0x02,                       # Usage (Mouse)
    0xA1, 0x01,                       # Collection (Application)
    0x85, 0x01,                       #   Report ID (1)
    0x09, 0x01,                       #   Usage (Pointer)
    0xA1, 0x00,                       #   Collection (Physical)
    0x05, 0x09,                       #     Usage Page (Button)
    0x19, 0x01,                       #     Usage Minimum (Button 1)
    0x29, 0x01,                       #     Usage Maximum (Button 1)
    0x15, 0x00, 0x25, 0x01,           #     Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x01,           #     Report Size 1, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0x75, 0x07, 0x95, 0x01,           #     Report Size 7, Count 1 (pad)
    0x81, 0x03,                       #     Input (Const,Var,Abs)
    0x05, 0x01,                       #     Usage Page (Generic Desktop)
    0x09, 0x30,                       #     Usage (X)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #     Logical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #     Report Size 16, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0x09, 0x31,                       #     Usage (Y)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #     Logical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #     Report Size 16, Count 1
    0x81, 0x02,                       #     Input (Data,Var,Abs)
    0xC0,                             #   End Collection (Physical)
    0xC0,                             # End Collection (Application)
])

MAX_ABS = 32767


class HidMouse:
    """HID 绝对定位鼠标驱动：tapping / swiping 等动作原语（兼容 HidTouch 接口）。"""

    def __init__(self, w, h, vid=0x046D, pid=0xC077, interval_ms=8,
                 manufacturer="Logitech", product="USB Optical Mouse",
                 serial="20260818A"):
        self.w = w            # 手机屏幕逻辑宽
        self.h = h            # 手机屏幕逻辑高
        self._hid = None
        self._vid = vid
        self._pid = pid
        self._manufacturer = manufacturer
        self._product = product
        self._serial = serial
        self._interval_ms = interval_ms

    # ---- 初始化 ----
    def get_interface(self):
        """构造并返回 HIDInterface（供复合设备注册，见 boot.py）。"""
        self._hid = HIDInterface(
            report_descriptor=MOUSE_REPORT_DESC,
            interval_ms=self._interval_ms,
            interface_str="AI Hand Mouse",
        )
        return self._hid

    def init(self):
        """独立注册 HID 鼠标接口并启动 USB 设备（单设备模式）。"""
        self.get_interface()
        usb.device.get().init(
            self._hid,
            manufacturer_str=self._manufacturer,
            product_str=self._product,
            serial_str=self._serial,
            id_vendor=self._vid,
            id_product=self._pid,
            bcd_device=0x0100,
        )
        # 等待枚举完成
        time.sleep_ms(50)

    # ---- 坐标换算 ----
    def _scale(self, x, y):
        """手机像素坐标 -> HID 绝对坐标 [0,32767]。"""
        sx = min(max(0, x), self.w) * MAX_ABS // self.w
        sy = min(max(0, y), self.h) * MAX_ABS // self.h
        return sx, sy

    # ---- 报文 ----
    def _report(self, down, x, y):
        """组装并发送 6 字节绝对鼠标报文。"""
        sx, sy = self._scale(x, y)
        self._hid.send_report(bytes([
            0x01,                  # Report ID
            0x01 if down else 0x00, # bit0=BTN_LEFT
            sx & 0xFF, sx >> 8,    # X 低高字节
            sy & 0xFF, sy >> 8,    # Y 低高字节
        ]), timeout_ms=50)

    # ---- 动作原语（与 HidTouch 完全一致）----
    def tap(self, x, y, hold_ms=60):
        """点击：按下 hold_ms 后抬起。"""
        self._report(True, x, y)
        time.sleep_ms(hold_ms)
        self._report(False, x, y)

    def longpress(self, x, y, ms=1500):
        """长按：按下 ms 后抬起。"""
        self._report(True, x, y)
        time.sleep_ms(ms)
        self._report(False, x, y)

    def swipe(self, x0, y0, x1, y1, dur_ms=400, steps=20):
        """滑动：按下后在 dur_ms 内线性插值到终点，再抬起。"""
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
