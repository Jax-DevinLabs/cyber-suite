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
# 荣耀平板 GT 实测（横屏 2800×1840，取自设置→关于平板→屏幕分辨率）
# 设备随时可能切换方向，建议用 wm size 实时校准
SCREEN_W = 2800
SCREEN_H = 1840

# ---- HID ----
HID_VID = 0x303A               # Espressif VID（与 C 固件一致）
HID_PID = 0x4002               # PID（与 C 固件一致）
HID_INTERVAL_MS = 8            # 上报间隔，与 C 固件一致
