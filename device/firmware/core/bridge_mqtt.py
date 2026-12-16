# -*- coding: utf-8 -*-
# core/bridge_mqtt.py —— MQTT 云端桥（WiFi 通了直接启用）
#
# 板子连 WiFi → MQTT 连 broker → 订阅 <prefix>/<id>/cmd
# 手机/PC 任意网络发布 {"t":"feed"} / {"t":"add","kind":"jelly"} 即可
#
# 使用：cfg.json 里 "bridge":"mqtt" + "mqtt":{...}
#   {"broker":"broker.emqx.io","port":1883,"id":"zjh1",
#    "user":"","pass":"","prefix":"neon"}
# 订阅命令 topic:  neon/zjh1/cmd
# 上报状态 topic:  neon/zjh1/state

import time
import json
import socket

from core.bridge import Bridge

try:
    import network
    _HAS_WIFI = True
except ImportError:
    _HAS_WIFI = False

try:
    from umqtt import MQTTClient
    _HAS_MQTT = True
except ImportError:
    _HAS_MQTT = False


class MqttBridge(Bridge):
    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.client = None
        self.wl = None
        self.ip = "0.0.0.0"
        self.stat_fn = None
        self._last_ping = time.ticks_ms()
        self._last_state = 0
        mc = (cfg or {}).get("mqtt") or {}
        wc = (cfg or {}).get("wifi") or {}
        self.broker = mc.get("broker", "broker.emqx.io")
        self.port = int(mc.get("port", 1883))
        mid = mc.get("id", "dev1")
        prefix = mc.get("prefix", "neon")
        self.topic_cmd = "%s/%s/cmd" % (prefix, mid)
        self.topic_state = "%s/%s/state" % (prefix, mid)
        if _HAS_WIFI and wc.get("ssid"):
            self._wifi(wc.get("ssid"), wc.get("pass", ""))
        if self.wl is not None and _HAS_MQTT:
            self._mqtt_connect(mid, mc.get("user", ""), mc.get("pass", ""))

    # ---------- WiFi ----------
    def _wifi(self, ssid, pwd):
        try:
            wl = network.WLAN(network.STA_IF)
            wl.active(True)
            if not wl.isconnected():
                wl.connect(ssid, pwd)
                for _ in range(80):
                    if wl.isconnected():
                        break
                    time.sleep(0.1)
            if wl.isconnected():
                self.wl = wl
                self.ip = wl.ifconfig()[0]
                print("[mqtt] wifi ok:", self.ip)
            else:
                print("[mqtt] wifi fail")
        except Exception as e:
            print("[mqtt] wifi err", repr(e))

    # ---------- MQTT ----------
    def _mqtt_connect(self, mid, user, pwd):
        try:
            mc = (self.cfg or {}).get("mqtt") or {}
            tls = bool(mc.get("tls", self.port == 8883))
            c = MQTTClient(mid, self.broker, self.port,
                           user=user or None, password=pwd or None, tls=tls)
            c.set_callback(self._on_msg)
            c.connect()
            c.subscribe(self.topic_cmd)
            self.client = c
            print("[mqtt] connected", self.broker, self.topic_cmd)
        except Exception as e:
            print("[mqtt] connect err", repr(e))
            self.client = None

    def _on_msg(self, topic, msg):
        try:
            if not isinstance(msg, str):
                msg = msg.decode()
            cmd = json.loads(msg)
        except Exception:
            return
        if isinstance(cmd, dict):
            self.push(cmd)

    def connected(self):
        return self.client is not None

    def loop(self, now_ms):
        c = self.client
        if c is None:
            # 掉线重连（每 10 秒最多一次）
            if self.wl is not None and _HAS_MQTT and time.ticks_diff(now_ms, self._last_ping) > 10000:
                self._last_ping = now_ms
                mc = (self.cfg or {}).get("mqtt") or {}
                self._mqtt_connect(mc.get("id", "dev1"), mc.get("user", ""), mc.get("pass", ""))
            return
        try:
            c.check_msg()   # 内部非阻塞，无数据立即返回
            # keepalive ping（极简 umqtt 不发 PINGREQ，broker 90s 会断）
            if time.ticks_diff(now_ms, self._last_ping) > 45000:
                self._last_ping = now_ms
                c.ping()
        except Exception:
            self.client = None
            return
        # 状态上报：每 5 秒
        if time.ticks_diff(now_ms, self._last_state) > 5000:
            self._last_state = now_ms
            try:
                st = {"count": 0, "food": 0}
                if self.stat_fn is not None:
                    st.update(self.stat_fn() or {})
                out = {"count": st.get("count", 0),
                       "food": st.get("food", 0),
                       "ip": self.ip}
                # H5 状态卡字段：theme / fps / rssi 有多少带多少（主题自带）
                for k in ("theme", "fps", "rssi", "coral"):
                    if k in st:
                        out[k] = st[k]
                c.publish(self.topic_state, json.dumps(out).encode())
            except Exception:
                self.client = None
