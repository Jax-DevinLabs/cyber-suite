# -*- coding: utf-8 -*-
"""配置：WiFi / TCP 端口 / 手机屏幕分辨率。

部署提示：
    1. 先把 WIFI_SSID / WIFI_PASS 改成你家路由器的，再拷到开发板；
    2. SCREEN_W / SCREEN_H 是手机屏幕分辨率，接上手机后用
       `adb shell wm size` 查，或先用本默认值跑 POC，不匹配再改。
"""

# ---- WiFi ----
WIFI_SSID = "zjh"              # 家庭路由器（用户提供）
WIFI_PASS = "1994zjh..1110"    # 家庭路由器密码（用户提供）

# SoftAP 兜底（路由器连不上时开发板自开热点，名字固定）
AP_SSID = "AI-Phone-Hand"
AP_PASS = "12345678"
STA_TIMEOUT_S = 15             # 连路由器超时（秒），超时转 SoftAP

# ---- TCP ----
TCP_PORT = 9000                # Agent 端协议端口，勿改（与 C 固件一致）

# ---- 手机屏幕 ----
# vivo V2131A 实测（竖屏 1080×2408，密度 480；设置→关于手机→屏幕分辨率）
# 设备随时可能切换方向，建议用 wm size 实时校准
SCREEN_W = 1080
SCREEN_H = 2408

# ---- 输出通道：USB HID（默认）还是 BLE HID（2026-08-19 加）----
# 背景：vivo V2131A OTG 严格 CC 检测，普通线不切 host、不供电，USB 路线
# 在手机上失效；老板拍板试 B 方案：开发板外部供电 + 蓝牙连接。
# True  = 启动 BLE HID（需单独供电；手机蓝牙配对后识别为鼠标+键盘）
# False = 启动 USB 复合 HID（荣耀平板等 OTG 友好的设备用）
BLE_MODE = True

# ---- BLE HID 配置 ----
BLE_NAME = "AI Phone Hand"     # 广播名（手机蓝牙里显示；必要时可伪装常见外设名）
BLE_KB_REPEAT_MS = 20          # BLE 键盘按键间最小间隔（ms）

# ---- HID（USB 路线）----
# 伪装成普通 Logitech 鼠标身份（2026-08-18 实测：荣耀平板 ROM 拒绝注册
# Espressif 303A:4002 "AI Phone Hand" 设备——内核/拔插/重启全量扫描均无效，
# EventHub 始终不注册。伪装成常见鼠标后系统按普通 Pointer 处理）。
# 说明：HID 报告描述符保持绝对定位鼠标不变，Agent 端 tap/swipe 零改动。
HID_VID = 0x046D               # Logitech VID（伪装）
HID_PID = 0xC077               # Logitech USB Optical Mouse（伪装）
HID_MANUFACTURER = "Logitech"
HID_PRODUCT = "USB Optical Mouse"
HID_SERIAL = "20260818A"
HID_INTERVAL_MS = 8            # 上报间隔，与 C 固件一致
HID_KB_REPEAT_MS = 15          # 键盘按键间最小间隔（ms），太快可能丢键
