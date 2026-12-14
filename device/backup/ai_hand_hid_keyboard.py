# -*- coding: utf-8 -*-
"""USB HID 标准键盘驱动（复合设备第二接口，Report ID=0x02）。

与 hid_mouse.py 组合成复合设备：
    usb.device.get().init(mouse_itf, kb_itf, ...)
    接口0 = 绝对定位鼠标（点击/滑动，Report ID 1）
    接口1 = 标准键盘（文本输入，Report ID 2）

背景（2026-08-19）：V8.9 之前 HID 键盘被移除（type 让位给 adb input text）。
现重新启用：手机换 vivo（无外设白名单），且回私信需输入文本，
复合设备"鼠标点界面 + 键盘输文本"一条 OTG 线全搞定。

上报报文（8 字节，标准 Boot Keyboard 布局）：
    [0] ReportID  = 0x02
    [1] Modifier  = bit0..7: LCtrl/LShift/LAlt/LGui/RCtrl/RShift/RAlt/RGui
    [2] Reserved  = 0x00
    [3..7] Keycode[6]  = HID Usage ID（键盘页 0x07），最多同时 6 键
"""
import time

import usb.device
from usb.device.hid import HIDInterface

# ---- 报告描述符（标准 Boot Keyboard，Report ID=0x02）----
KEYBOARD_REPORT_DESC = bytes([
    0x05, 0x01,                       # Usage Page (Generic Desktop)
    0x09, 0x06,                       # Usage (Keyboard)
    0xA1, 0x01,                       # Collection (Application)
    0x85, 0x02,                       #   Report ID (2)
    # Modifier 字节（8 个 bit）
    0x05, 0x07,                       #   Usage Page (Key Codes)
    0x19, 0xE0,                       #   Usage Minimum (Left Control)
    0x29, 0xE7,                       #   Usage Maximum (Right GUI)
    0x15, 0x00, 0x25, 0x01,           #   Logical Min 0, Max 1
    0x75, 0x01, 0x95, 0x08,           #   Report Size 1, Count 8
    0x81, 0x02,                       #   Input (Data,Var,Abs)
    # Reserved 字节
    0x75, 0x08, 0x95, 0x01,           #   Report Size 8, Count 1
    0x81, 0x03,                       #   Input (Const,Var,Abs)
    # LED 输出（标准键盘必备，避免 Android 枚举时 SET_REPORT 卡住）
    0x95, 0x05, 0x75, 0x01,           #   Report Count 5, Size 1
    0x05, 0x08,                       #   Usage Page (LEDs)
    0x19, 0x01, 0x29, 0x05,           #   Usage Min 1, Max 5
    0x91, 0x02,                       #   Output (Data,Var,Abs)
    0x95, 0x01, 0x75, 0x03,           #   Report Count 1, Size 3
    0x91, 0x03,                       #   Output (Const,Var,Abs)
    # 6 个按键码
    0x95, 0x06, 0x75, 0x08,           #   Report Count 6, Size 8
    0x15, 0x00, 0x25, 0x65,           #   Logical Min 0, Max 101
    0x05, 0x07,                       #   Usage Page (Key Codes)
    0x19, 0x00, 0x29, 0x65,           #   Usage Min 0, Max 101
    0x81, 0x00,                       #   Input (Data,Array)
    0xC0,                             # End Collection (Application)
])

# ---- HID 修饰键 bit（Report[1]）----
_MOD_LCTRL = 0x01
_MOD_LSHIFT = 0x02
_MOD_LALT = 0x04
_MOD_LGUI = 0x08

# ---- ASCII -> (modifier, usage_id) 映射表 ----
# 按键码见 HID Usage Tables 1.12 键盘页（0x07）
# 注意：MicroPython 不支持字典字面量 ** 展开，全部用显式键值对
_KEYS = {
    # 字母（小写无 shift；大写 shift）
    "a": (0, 0x04), "b": (0, 0x05), "c": (0, 0x06), "d": (0, 0x07),
    "e": (0, 0x08), "f": (0, 0x09), "g": (0, 0x0A), "h": (0, 0x0B),
    "i": (0, 0x0C), "j": (0, 0x0D), "k": (0, 0x0E), "l": (0, 0x0F),
    "m": (0, 0x10), "n": (0, 0x11), "o": (0, 0x12), "p": (0, 0x13),
    "q": (0, 0x14), "r": (0, 0x15), "s": (0, 0x16), "t": (0, 0x17),
    "u": (0, 0x18), "v": (0, 0x19), "w": (0, 0x1A), "x": (0, 0x1B),
    "y": (0, 0x1C), "z": (0, 0x1D),
    "A": (_MOD_LSHIFT, 0x04), "B": (_MOD_LSHIFT, 0x05), "C": (_MOD_LSHIFT, 0x06),
    "D": (_MOD_LSHIFT, 0x07), "E": (_MOD_LSHIFT, 0x08), "F": (_MOD_LSHIFT, 0x09),
    "G": (_MOD_LSHIFT, 0x0A), "H": (_MOD_LSHIFT, 0x0B), "I": (_MOD_LSHIFT, 0x0C),
    "J": (_MOD_LSHIFT, 0x0D), "K": (_MOD_LSHIFT, 0x0E), "L": (_MOD_LSHIFT, 0x0F),
    "M": (_MOD_LSHIFT, 0x10), "N": (_MOD_LSHIFT, 0x11), "O": (_MOD_LSHIFT, 0x12),
    "P": (_MOD_LSHIFT, 0x13), "Q": (_MOD_LSHIFT, 0x14), "R": (_MOD_LSHIFT, 0x15),
    "S": (_MOD_LSHIFT, 0x16), "T": (_MOD_LSHIFT, 0x17), "U": (_MOD_LSHIFT, 0x18),
    "V": (_MOD_LSHIFT, 0x19), "W": (_MOD_LSHIFT, 0x1A), "X": (_MOD_LSHIFT, 0x1B),
    "Y": (_MOD_LSHIFT, 0x1C), "Z": (_MOD_LSHIFT, 0x1D),
    # 数字（裸键：HID 数字键顶层就是数字，Shift+数字才是符号）
    # 2026-08-19 修复：原写成 (_MOD_LSHIFT, usage) 导致 BLE 键盘
    # 打 "9" 实际输出 "("（Shift+9），USB 键盘同样受影响。
    "1": (0, 0x1E), "2": (0, 0x1F),
    "3": (0, 0x20), "4": (0, 0x21),
    "5": (0, 0x22), "6": (0, 0x23),
    "7": (0, 0x24), "8": (0, 0x25),
    "9": (0, 0x26), "0": (0, 0x27),
    # 常用符号
    " ": (0, 0x2C),       # Space
    "-": (0, 0x2D),       # -
    "=": (0, 0x2E),       # =
    "[": (0, 0x2F),       # [
    "]": (0, 0x30),       # ]
    "\\": (0, 0x31),      # \
    ";": (0, 0x33),       # ;
    "'": (0, 0x34),       # '
    "`": (0, 0x35),       # `
    ",": (0, 0x36),       # ,
    ".": (0, 0x37),       # .
    "/": (0, 0x38),       # /
    "!": (_MOD_LSHIFT, 0x1E),  # !
    "@": (_MOD_LSHIFT, 0x1F),  # @
    "#": (_MOD_LSHIFT, 0x20),  # #
    "$": (_MOD_LSHIFT, 0x21),  # $
    "%": (_MOD_LSHIFT, 0x22),  # %
    "^": (_MOD_LSHIFT, 0x23),  # ^
    "&": (_MOD_LSHIFT, 0x24),  # &
    "*": (_MOD_LSHIFT, 0x25),  # *
    "(": (_MOD_LSHIFT, 0x26),  # (
    ")": (_MOD_LSHIFT, 0x27),  # )
    "_": (_MOD_LSHIFT, 0x2D),  # _
    "+": (_MOD_LSHIFT, 0x2E),  # +
    "{": (_MOD_LSHIFT, 0x2F),  # {
    "}": (_MOD_LSHIFT, 0x30),  # }
    "|": (_MOD_LSHIFT, 0x31),  # |
    ":": (_MOD_LSHIFT, 0x33),  # :
    '"': (_MOD_LSHIFT, 0x34),  # "
    "~": (_MOD_LSHIFT, 0x35),  # ~
    "<": (_MOD_LSHIFT, 0x36),  # <
    ">": (_MOD_LSHIFT, 0x37),  # >
    "?": (_MOD_LSHIFT, 0x38),  # ?
    "\n": (0, 0x28),    # Enter
    "\r": (0, 0x28),    # Enter (CR)
    "\t": (0, 0x2B),    # Tab
    "\x08": (0, 0x2A),  # Backspace
    "\x1b": (0, 0x29),  # Escape
}

# 组合键使用码（供 press_key 直接调用）
KEY_ENTER = 0x28
KEY_BACKSPACE = 0x2A
KEY_TAB = 0x2B
KEY_SPACE = 0x2C
KEY_ESCAPE = 0x29


class HidKeyboard:
    """USB HID 标准键盘：文本输入原语。"""

    def __init__(self, interval_ms=8, repeat_ms=15):
        self._hid = None
        self._interval_ms = interval_ms
        self._repeat_ms = repeat_ms    # 连发间隔（同键按下/抬起间的最小间隔）

    def get_interface(self):
        """构造并返回 HIDInterface（供复合设备注册）。"""
        self._hid = HIDInterface(
            report_descriptor=KEYBOARD_REPORT_DESC,
            set_report_buf=bytearray(1),   # LED Output 缓冲
            protocol=0x01,                  # Boot Keyboard protocol
            interval_ms=self._interval_ms,
            interface_str="AI Hand Keyboard",
        )
        return self._hid

    # ---- 低级原语 ----
    def _send(self, modifier, codes):
        """发送一帧 8 字节键盘报告。codes: list[int]（≤6）。"""
        if not self._hid or not self._hid.is_open():
            return False
        buf = bytearray(8)
        buf[0] = 0x02        # Report ID
        buf[1] = modifier
        for i, c in enumerate(codes[:6]):
            buf[3 + i] = c
        return self._hid.send_report(bytes(buf), timeout_ms=50)

    def press(self, modifier, usage):
        """按下组合：modifier 保持 + 单键 usage。"""
        self._send(modifier, [usage])
        time.sleep_ms(self._repeat_ms)

    def release(self, modifier=0):
        """松开全部按键。"""
        self._send(modifier, [])
        time.sleep_ms(self._repeat_ms)

    def press_key(self, usage):
        """普通键一键：按下+抬起。"""
        self.press(0, usage)
        self.release()

    def type_char(self, ch):
        """输入单个字符（支持 ASCII 可打印字符 + 常用控制键）。返回是否已输入。"""
        m = _KEYS.get(ch)
        if m is None:
            return False                      # 不支持的字符（如中文）
        mod, usage = m
        self.press(mod, usage)
        self.release()
        return True

    def type_text(self, text):
        """输入一段 ASCII 文本；遇不支持字符跳过。返回已输入的字符数。"""
        n = 0
        for ch in text:
            if self.type_char(ch):
                n += 1
        return n

    def press_combo(self, modifier, usage):
        """组合键：如 Ctrl+A = press_combo(0x01, 0x04)。"""
        self.press(modifier, usage)
        self.release()
