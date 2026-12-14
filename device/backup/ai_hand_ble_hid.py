# -*- coding: utf-8 -*-
"""BLE HID（HID over GATT）驱动：绝对定位鼠标 + 标准键盘（复合报告）。

背景（2026-08-19）：vivo V2131A OTG 供电失败（严格 CC 检测，普通
Type-C 线不切 host，num_connects=0）。老板拍板试 B 方案：开发板外部
供电 + 蓝牙连接。本模块让 ESP32-S3 广播为 BLE HID 设备，手机蓝牙
配对后识别为"鼠标+键盘"。

接口对齐（Agent 端零改动）：
    CmdProto(touch=BLEHID, keyboard=BLEHID)
    鼠标：tap / longpress / swipe / set_res
    键盘：type_text / type_char / press_combo

报告布局（复合设备，一个 HID 服务两个 Report 特征）：
    Report ID 1 = 键盘（8 字节：ReportID, Modifier, 0, Key[6]）
    Report ID 2 = 鼠标（6 字节：ReportID, Buttons, X(16LE), Y(16LE)）
    X/Y 为绝对定位 [0, 32767]（与 USB hid_mouse 一致，Android 映射 ABS）

注意（MicroPython 限制）：
    - 不支持字典字面量 ** 展开（_KEYS 沿用 hid_keyboard 显式写法）
    - bluetooth 模块需官方固件（GENERIC_S3 v1.28 已含，已验证）
"""
import bluetooth

import ai_hand.config as cfg

# ---- BLE IRQ 事件号（MicroPython 固定常量）----
_IRQ_CENTRAL_CONNECT = const(1)
_IRQ_CENTRAL_DISCONNECT = const(2)
_IRQ_GATTS_WRITE = const(3)
_IRQ_GATTS_READ_REQUEST = const(4)
_IRQ_GATTS_INDICATE_DONE = const(17)
_IRQ_MTU_EXCHANGED = const(18)
_IRQ_ENCRYPTION_UPDATE = const(24)
_IRQ_PAIRING_STATUS = const(25)

# ---- HID Service (0x1812) ----
# 特征顺序固定：Info / ReportMap / ProtocolMode / Report(键盘) / Report(鼠标) / ControlPoint
# 2026-08-19 说明：曾尝试加 Report Reference 描述符(0x2908)，但本固件
# (MicroPython v1.28) 不支持带 value 的 3 元组描述符(ValueError)；且
# MicroPython 官方 BLE HID 示例无该描述符亦可在 Android 配对，故回退。
_HID_UUID = bluetooth.UUID(0x1812)
_HID_INFO_UUID = bluetooth.UUID(0x2A4A)
_REPORT_MAP_UUID = bluetooth.UUID(0x2A4B)
_PROTOCOL_MODE_UUID = bluetooth.UUID(0x2A4C)
_REPORT_UUID = bluetooth.UUID(0x2A4D)
_CONTROL_POINT_UUID = bluetooth.UUID(0x2A4E)

_HID_SERVICE = (
    _HID_UUID,
    (
        (_HID_INFO_UUID, bluetooth.FLAG_READ),
        (_REPORT_MAP_UUID, bluetooth.FLAG_READ),
        (_PROTOCOL_MODE_UUID, bluetooth.FLAG_READ | bluetooth.FLAG_WRITE),
        (_REPORT_UUID, bluetooth.FLAG_READ | bluetooth.FLAG_NOTIFY),   # 键盘
        (_REPORT_UUID, bluetooth.FLAG_READ | bluetooth.FLAG_NOTIFY),   # 鼠标
        (_CONTROL_POINT_UUID, bluetooth.FLAG_WRITE | bluetooth.FLAG_WRITE_NO_RESPONSE),
    ),
)

# 特征在服务中的索引（gatts_register_services 返回 handle 顺序一致）
_IDX_INFO = 0
_IDX_REPORT_MAP = 1
_IDX_PROTOCOL_MODE = 2
_IDX_REPORT_KB = 3
_IDX_REPORT_MOUSE = 4
_IDX_CONTROL_POINT = 5

# ---- HID Information 属性值 ----
# bcdHID=0x0111, bCountryCode=0, Flags=0x01(RemoteWake)
_HID_INFO_VALUE = bytes([0x11, 0x01, 0x00, 0x01])

# ---- 报告描述符（复合：键盘 ReportID=1 + 鼠标绝对定位 ReportID=2）----
REPORT_MAP = bytes([
    # ===== 键盘 Report ID 1 =====
    0x05, 0x01,                       # Usage Page (Generic Desktop)
    0x09, 0x06,                       # Usage (Keyboard)
    0xA1, 0x01,                       # Collection (Application)
    0x85, 0x01,                       #   Report ID (1)
    0x05, 0x07,                       #   Usage Page (Key Codes)
    0x19, 0xE0,                       #   Usage Minimum (Left Control)
    0x29, 0xE7,                       #   Usage Maximum (Right GUI)
    0x15, 0x00, 0x25, 0x01,           #   Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x08,           #   Report Size 1, Count 8 (Modifier)
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    0x75, 0x08, 0x95, 0x01,           #   Report Size 8, Count 1
    0x81, 0x01,                       #   Input (Const) — Reserved
    0x95, 0x06, 0x75, 0x08,           #   Report Count 6, Size 8 (Key[6])
    0x15, 0x00, 0x25, 0x65,           #   Logical Min 0, Max 101
    0x05, 0x07,                       #   Usage Page (Key Codes)
    0x19, 0x00, 0x29, 0x65,           #   Usage Min 0, Max 101
    0x81, 0x00,                       #   Input (Data,Array)
    0xC0,                             # End Collection (Application)

    # ===== Touch Screen Report ID 2（绝对定位 → 真触摸屏）=====
    # 2026-08-19 修复链：
    # 1) 必须加 Digitizer Tip Switch (0x0D:0x30) 让内核注册 BTN_TOUCH，
    #    否则 Android 只归类为 KEYBOARD → tap 无效
    # 2) 必须把 Collection 改 Usage: Touch Screen (0x0D:0x04)，否则
    #    InputReader 选 TouchInputMapper mode=POINTER（设备类型=鼠标），
    #    显示鼠标光标、点击不触发窗口（adb input tap 同坐标能开便签，
    #    BLE 不能，铁证）→ 必须选 mode=TOUCHSCREEN 才产生真触摸事件
    # 3) X/Y 必须 0..32767（InputReader 自动按 XScale=0.033 缩放到 1080），
    #    _scale() 用 MAX_ABS 缩放
    0x05, 0x0D,                       # Usage Page (Digitizer)
    0x09, 0x04,                       # Usage (Touch Screen) ← 关键！
    0xA1, 0x01,                       # Collection (Application)
    0x85, 0x02,                       #   Report ID (2)
    0x05, 0x0D,                       #   Usage Page (Digitizer)
    0x09, 0x30,                       #   Usage (Tip Switch) → BTN_TOUCH
    0x15, 0x00, 0x25, 0x01,           #   Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x01,           #   Report Size 1, Count 1
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    0x75, 0x07, 0x95, 0x01,           #   Report Size 7, Count 1 (pad)
    0x81, 0x03,                       #   Input (Const,Var,Abs)
    0x05, 0x01,                       #   Usage Page (Generic Desktop)
    0x09, 0x30,                       #   Usage (X)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #   Logical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #   Report Size 16, Count 1
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    0x09, 0x31,                       #   Usage (Y)
    0x15, 0x00, 0x26, 0xFF, 0x7F,     #   Logical Min 0, Max 32767
    0x75, 0x10, 0x95, 0x01,           #   Report Size 16, Count 1
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    0xC0,                             # End Collection (Application)
])

MAX_ABS = 32767


class BLEHID:
    """BLE HID 复合设备：鼠标(绝对定位) + 键盘，单对象同时服务 CmdProto 两参数。

    用法：
        hand = BLEHID(1080, 2408)
        hand.start()          # 注册服务并开始广播
        hand.tap(540, 1200)   # 点击（需手机已配对连接）
        hand.type_text("OK")
    """

    def __init__(self, w, h, name=None, interval_ms=15):
        self.w = int(w)
        self.h = int(h)
        self.name = name or cfg.BLE_NAME
        self._interval_ms = interval_ms
        self._ble = None
        self._handles = None
        self._conn_handle = None
        self._connected = False

    # ---- 生命周期 ----
    def start(self):
        """初始化 BLE、注册 HID 服务、写入初始值、开始广播。"""
        ble = bluetooth.BLE()
        self._ble = ble
        ble.irq(self._irq)
        ble.active(True)

        # 配对安全：Just Works（无 PIN）+ 长期密钥。Android 对 BLE 键盘
        # 通常要求加密连接，le_secure/bond 保证配对后链路加密。
        try:
            ble.config(io=bluetooth.ble.IO_CAPABILITY_NO_INPUT_OUTPUT,
                       le_secure=True, bond=True)
        except Exception:
            pass    # 个别固件不支持这些参数时用默认（仍可 Just Works 配对）

        # 注册服务
        self._handles = ble.gatts_register_services((_HID_SERVICE,))[0]
        # 写入 HID 初始值
        ble.gatts_write(self._handles[_IDX_INFO], _HID_INFO_VALUE)
        ble.gatts_write(self._handles[_IDX_REPORT_MAP], REPORT_MAP)
        ble.gatts_write(self._handles[_IDX_PROTOCOL_MODE], b"\x01")  # Report Protocol
        # Report 特征初值（0 帧）
        ble.gatts_write(self._handles[_IDX_REPORT_KB], bytes(8))
        ble.gatts_write(self._handles[_IDX_REPORT_MOUSE], bytes(6))

        self._advertise()
        print("[ble_hid] BLE HID advertising as '%s'" % self.name)

    def _advertise(self):
        """可连接广播：HID 服务 UUID + 设备名。

        2026-08-19 修复：设备名原放 resp_data（扫描响应），vivo 等国产 ROM
        蓝牙列表只解析广播包本体（adv）内的名字、不发 scan request，导致
        手机搜不到 'AI Phone Hand'。现把名字直接并入 adv（7+2+14=23B < 31B）。
        """
        name_b = self.name.encode("utf-8")
        # AD 结构长度字段 = 1(type) + len(payload)。之前写成 0x02+len(多1)，
        # 导致 adv 包长度声明越界→整包被解析器判无效→手机不显示名字。
        adv = bytes([
            0x02, 0x01, 0x06,             # Flags: LE General Discoverable, not BR/EDR
            0x03, 0x03, 0x12, 0x18,       # Complete List of 16-bit Service UUIDs: 0x1812
            len(name_b) + 1, 0x09,        # Complete Local Name（放 adv 本体，兼容国产 ROM）
        ]) + name_b
        self._ble.gap_advertise(100_000, adv)

    # ---- IRQ ----
    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            self._conn_handle = data[0]
            self._connected = True
            print("[ble_hid] connected, conn=%d" % self._conn_handle)
        elif event == _IRQ_CENTRAL_DISCONNECT:
            print("[ble_hid] disconnected")
            self._connected = False
            self._conn_handle = None
            self._advertise()             # 断线后重新可被发现
        elif event == _IRQ_ENCRYPTION_UPDATE:
            conn, enc, auth = data
            print("[ble_hid] encryption updated: enc=%d auth=%d" % (enc, auth))
        elif event == _IRQ_PAIRING_STATUS:
            conn, status = data
            print("[ble_hid] pairing status=%d" % status)
        elif event == _IRQ_GATTS_WRITE:
            pass                            # Android 可能写 Protocol Mode / Control Point，忽略
        elif event == _IRQ_GATTS_READ_REQUEST:
            pass

    def is_connected(self):
        return self._connected

    def _notify(self, idx, payload):
        """发送报告；未连接时静默丢弃。"""
        if not self._connected or self._handles is None:
            return False
        try:
            self._ble.gatts_notify(self._conn_handle,
                                   self._handles[idx], payload)
        except Exception:
            return False
        return True

    # ================= 鼠标（绝对定位，对齐 HidMouse 接口）=================
    def _scale(self, x, y):
        # 2026-08-19 验证：TouchInputMapper 已按 XScale=0.033 自动缩放
        # 0..32767 → 0..1080（dumpsys input 实测），所以必须保持 MAX_ABS 缩放。
        sx = min(max(0, x), self.w) * MAX_ABS // self.w
        sy = min(max(0, y), self.h) * MAX_ABS // self.h
        return sx, sy

    def _mouse_report(self, down, x, y):
        sx, sy = self._scale(x, y)
        # 2026-08-19 修复后报告结构（6 字节）：
        # ID(1) + TipSwitch(1) + X(2) + Y(2)
        # Tip Switch → BTN_TOUCH（Android 触摸事件源）；无 BTN_LEFT。
        # Report Map 的 Usage 改为 Touch Screen(Digitizer 0x04) 后，
        # InputReader 选 TouchInputMapper mode=TOUCHSCREEN，真触摸点击。
        self._notify(_IDX_REPORT_MOUSE, bytes([
            0x02,                       # Report ID 2
            0x01 if down else 0x00,     # Tip Switch → BTN_TOUCH
            sx & 0xFF, sx >> 8,
            sy & 0xFF, sy >> 8,
        ]))

    def tap(self, x, y, hold_ms=60):
        self._mouse_report(True, x, y)
        import time
        time.sleep_ms(hold_ms)
        self._mouse_report(False, x, y)

    def longpress(self, x, y, ms=1500):
        self._mouse_report(True, x, y)
        import time
        time.sleep_ms(ms)
        self._mouse_report(False, x, y)

    def swipe(self, x0, y0, x1, y1, dur_ms=400, steps=20):
        import time
        self._mouse_report(True, x0, y0)
        time.sleep_ms(10)
        for i in range(1, steps + 1):
            t = i / steps
            self._mouse_report(True,
                               round(x0 + (x1 - x0) * t),
                               round(y0 + (y1 - y0) * t))
            time.sleep_ms(dur_ms // steps)
        self._mouse_report(False, x1, y1)

    def set_res(self, w, h):
        self.w, self.h = int(w), int(h)

    # ================= 键盘（对齐 HidKeyboard 接口）=================
    def _kb_report(self, modifier, codes):
        buf = bytearray(8)
        buf[0] = 0x01                    # Report ID 1
        buf[1] = modifier
        for i, c in enumerate(codes[:6]):
            buf[3 + i] = c
        self._notify(_IDX_REPORT_KB, bytes(buf))

    def press(self, modifier, usage):
        import time
        self._kb_report(modifier, [usage])
        time.sleep_ms(self._interval_ms)

    def release(self, modifier=0):
        import time
        self._kb_report(modifier, [])
        time.sleep_ms(self._interval_ms)

    def press_key(self, usage):
        self.press(0, usage)
        self.release()

    def type_char(self, ch):
        # 延迟导入：hid_keyboard 顶层 import 了 usb.device，本机测试/仅用 BLE 时
        # 不需要 USB 栈；且映射表 _KEYS 为显式字面量，可安全复用
        from ai_hand.hid_keyboard import _KEYS
        m = _KEYS.get(ch)
        if m is None:
            return False
        mod, usage = m
        self.press(mod, usage)
        self.release()
        return True

    def type_text(self, text):
        n = 0
        for ch in text:
            if self.type_char(ch):
                n += 1
        return n

    def press_combo(self, modifier, usage):
        self.press(modifier, usage)
        self.release()
