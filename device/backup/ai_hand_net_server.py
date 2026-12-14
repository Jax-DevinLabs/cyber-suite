# -*- coding: utf-8 -*-
"""网络层：WiFi 连接 + TCP:9000 行缓冲服务。

行为（与 C 固件一致）：
    1. 优先连路由器（STA），超时 STA_TIMEOUT_S 秒转 SoftAP 兜底；
    2. 同时启动 TCP 监听 0.0.0.0:9000；
    3. 每行一条 JSON 指令，收到即执行并回 JSON 响应（\n 结尾）。

SoftAP 兜底时：热点名 AI-Phone-Hand，密码 12345678，开发板 IP 192.168.4.1。
"""
import asyncio
import network
import time

import ai_hand.config as cfg
from ai_hand.cmd_proto import CmdProto


class NetServer:
    def __init__(self, proto):
        self.proto = proto          # CmdProto 实例
        self.ip = None

    # ---- WiFi ----
    def _connect_sta(self):
        sta = network.WLAN(network.STA_IF)
        sta.active(True)
        if not sta.isconnected():
            print("[ai_hand] connecting to %s ..." % cfg.WIFI_SSID)
            sta.connect(cfg.WIFI_SSID, cfg.WIFI_PASS)
            for _ in range(cfg.STA_TIMEOUT_S * 2):   # 每 500ms 查一次
                if sta.isconnected():
                    break
                time.sleep(0.5)
        if sta.isconnected():
            self.ip = sta.ifconfig()[0]
            print("[ai_hand] STA connected, ip=%s" % self.ip)
            return True
        print("[ai_hand] STA connect failed (status=%d), fallback to AP"
              % sta.status())
        return False

    def _start_ap(self):
        # 必须先 active(True) 切到 AP 模式，再 config（否则 Wifi Invalid Mode）
        ap = network.WLAN(network.AP_IF)
        ap.active(True)
        ap.config(essid=cfg.AP_SSID, password=cfg.AP_PASS, max_clients=4)
        self.ip = ap.ifconfig()[0]
        print("[ai_hand] SoftAP started, ssid=%s ip=%s" % (cfg.AP_SSID, self.ip))
        return True

    def connect_wifi(self):
        """STA 优先，失败转 SoftAP。返回 (mode, ip)。"""
        if self._connect_sta():
            return "STA", self.ip
        self._start_ap()
        return "AP", self.ip

    # ---- TCP ----
    async def _handle_client(self, reader, writer):
        """行缓冲：逐行读取 JSON 指令 -> 执行 -> 回响应。"""
        try:
            while True:
                line = await reader.readline()
                if not line:                      # 对端关闭
                    break
                line = line.strip()
                if not line:
                    continue
                resp = self.proto.handle(line.decode("utf-8", "ignore"))
                writer.write(resp.encode("utf-8") + b"\n")
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def _tcp_loop(self):
        server = await asyncio.start_server(
            self._handle_client, "0.0.0.0", cfg.TCP_PORT)
        # MicroPython asyncio 的 Server 无 serve_forever()；
        # 只要 server 对象被引用服务即运行，用永不触发的 Event 挂起本协程
        await asyncio.Event().wait()

    async def start(self):
        mode, ip = self.connect_wifi()
        print("[ai_hand] WiFi mode=%s ip=%s" % (mode, ip))
        print("[ai_hand] TCP listening :%d" % cfg.TCP_PORT)
        await self._tcp_loop()
