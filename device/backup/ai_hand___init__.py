"""AI Phone Hand — MicroPython 固件包。

目录结构（拷贝到开发板）：
    /main.py            自启入口：from ai_hand.boot import run; run()
    /ai_hand/           本包
        boot.py         启动编排（WiFi → HID → TCP）
        config.py       SSID/密码/端口/分辨率配置
        hid_mouse.py    USB HID 绝对定位鼠标（Android 点击/滑动，接口0）
        hid_keyboard.py USB HID 标准键盘（Android 文本输入，接口1）
        net_server.py   WiFi STA + SoftAP 兜底 + TCP:9000 行缓冲
        cmd_proto.py    JSON 指令解析与分发
    /usb/device/        micropython-lib usb-device 依赖（core.py/hid.py）
"""
