# -*- coding: utf-8 -*-
"""启动编排：HID 输出通道 → WiFi → TCP 服务。

输出通道（cfg.BLE_MODE 切换，2026-08-19）：
    BLE_MODE=True  -> BLE HID（开发板外部供电，手机蓝牙配对；
                     适用于 vivo 等 OTG 严格 CC 检测不供电的手机）
    BLE_MODE=False -> USB 复合 HID（鼠标+键盘，OTG 友好设备如荣耀平板）

启动流程：
    1. 注册 HID 输出通道
    2. WiFi 连路由器（SoftAP 兜底）
    3. asyncio 跑 TCP:9000 指令服务

串口日志（115200）会打印 IP；调试可 Ctrl+C 中断。
"""
import asyncio

import ai_hand.config as cfg
from ai_hand.cmd_proto import CmdProto
from ai_hand.net_server import NetServer


def run():
    # 1. HID 输出通道：BLE 或 USB
    if cfg.BLE_MODE:
        from ai_hand.ble_hid import BLEHID
        hand = BLEHID(cfg.SCREEN_W, cfg.SCREEN_H,
                      name=cfg.BLE_NAME, interval_ms=cfg.BLE_KB_REPEAT_MS)
        hand.start()
        touch = hand
        kb = hand
        print("[ai_hand] BLE HID ready, waiting for phone pairing...")
    else:
        import usb.device
        from ai_hand.hid_mouse import HidMouse
        from ai_hand.hid_keyboard import HidKeyboard
        mouse = HidMouse(cfg.SCREEN_W, cfg.SCREEN_H,
                         vid=cfg.HID_VID, pid=cfg.HID_PID,
                         interval_ms=cfg.HID_INTERVAL_MS,
                         manufacturer=cfg.HID_MANUFACTURER,
                         product=cfg.HID_PRODUCT,
                         serial=cfg.HID_SERIAL)
        kb = HidKeyboard(interval_ms=cfg.HID_INTERVAL_MS,
                         repeat_ms=cfg.HID_KB_REPEAT_MS)
        usb.device.get().init(
            mouse.get_interface(),
            kb.get_interface(),
            manufacturer_str=cfg.HID_MANUFACTURER,
            product_str=cfg.HID_PRODUCT,
            serial_str=cfg.HID_SERIAL,
            id_vendor=cfg.HID_VID,
            id_product=cfg.HID_PID,
            bcd_device=0x0100,
        )
        touch = mouse
        print("[ai_hand] USB Composite HID ready: Mouse + Keyboard "
              "(VID=%04X PID=%04X)" % (cfg.HID_VID, cfg.HID_PID))

    # 2/3. 网络 + 协议
    proto = CmdProto(touch, kb)
    server = NetServer(proto)

    # 串口打印 IP 提示
    asyncio.run(server.start())
