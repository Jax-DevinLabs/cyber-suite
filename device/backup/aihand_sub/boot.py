# -*- coding: utf-8 -*-
"""启动编排：HID 触摸屏 → WiFi → TCP 服务。

调用入口（开发板自启）：
    from ai_hand.boot import run; run()

启动流程：
    1. 注册 USB HID 触摸屏（插入手机后手机识别为外接触摸屏）
    2. WiFi 连路由器（SoftAP 兜底）
    3. asyncio 跑 TCP:9000 指令服务

串口日志（115200）会打印 IP；调试可 Ctrl+C 中断。
"""
import asyncio

import ai_hand.config as cfg
from ai_hand.hid_touch import HidTouch
from ai_hand.cmd_proto import CmdProto
from ai_hand.net_server import NetServer


def run():
    # 1. HID 触摸屏
    touch = HidTouch(cfg.SCREEN_W, cfg.SCREEN_H,
                     vid=cfg.HID_VID, pid=cfg.HID_PID,
                     interval_ms=cfg.HID_INTERVAL_MS)
    touch.init()
    print("[ai_hand] HID touchscreen ready (VID=%04X PID=%04X)"
          % (cfg.HID_VID, cfg.HID_PID))

    # 2/3. 网络 + 协议
    proto = CmdProto(touch)
    server = NetServer(proto)

    # 串口打印 IP 提示
    asyncio.run(server.start())
