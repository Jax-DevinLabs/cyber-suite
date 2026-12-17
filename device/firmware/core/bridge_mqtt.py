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
try:
    import ssl
    _HAS_SSL = True
except ImportError:
    _HAS_SSL = False

from core.bridge import Bridge

try:
    import network
    _HAS_WIFI = True
except ImportError:
    _HAS_WIFI = False

_HAS_MQTT = True   # MQTTClient 已内联在本文件，不依赖外部模块


class MQTTClient:
    def __init__(self, client_id, server, port=1883, user=None, password=None,
                 tls=False, keepalive=60):
        self.client_id = client_id
        self.server = server
        self.port = int(port)
        self.user = user
        self.password = password
        self.tls = bool(tls)
        self.keepalive = int(keepalive)
        self.sock = None
        self.cb = None

    # ---------- MQTT 报文编码 ----------
    def _encode_len(self, length):
        buf = bytearray()
        while True:
            d = length & 0x7F
            length >>= 7
            if length:
                buf.append(d | 0x80)
            else:
                buf.append(d)
                break
        return buf

    def _decode_len(self):
        length = 0
        shift = 0
        while True:
            b = self.sock.recv(1)
            if not b:
                raise OSError("EOF")
            b = b[0]
            length |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
            if shift > 4:
                raise OSError("bad length")
        return length

    def _recv_exact(self, n):
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise OSError("EOF")
            data += chunk
        return data

    def set_callback(self, f):
        self.cb = f

    # ---------- 连接 ----------
    def connect(self):
        addr = socket.getaddrinfo(self.server, self.port)[0][-1]
        s = socket.socket()
        s.connect(addr)
        if self.tls:
            if not _HAS_SSL:
                s.close()
                raise OSError("TLS requested but ssl module unavailable")
            # MicroPython 的 ssl 不校验证书链（嵌入式常规做法），只做加密
            s = ssl.wrap_socket(s, server_hostname=self.server)
        self.sock = s
        cid = self.client_id.encode()
        var = b"\x00\x04MQTT\x04\x02" + bytes([self.keepalive >> 8, self.keepalive & 0xFF])
        flags = 0
        if self.user:
            flags |= 0x80
            if self.password:
                flags |= 0x40
        var = var[:7] + bytes([flags]) + var[8:]
        var += bytes([len(cid) >> 8, len(cid) & 0xFF]) + cid
        if self.user:
            u = self.user.encode()
            var += bytes([len(u) >> 8, len(u) & 0xFF]) + u
            if self.password:
                p = self.password.encode()
                var += bytes([len(p) >> 8, len(p) & 0xFF]) + p
        pkt = b"\x10" + self._encode_len(len(var)) + var
        self.sock.send(pkt)
        resp = self._recv_exact(4)
        if resp[0] != 0x20 or resp[3] != 0:
            raise OSError("connect fail code %d" % resp[3])

    # ---------- 收发 ----------
    def publish(self, topic, msg, qos=0):
        t = topic.encode()
        m = str(msg).encode() if not isinstance(msg, (bytes, bytearray)) else bytes(msg)
        var = bytes([len(t) >> 8, len(t) & 0xFF]) + t
        if qos:
            var += b"\x00\x01"
        var += m
        pkt = b"\x30" + self._encode_len(len(var)) + var
        mv = memoryview(pkt)
        sent = 0
        total = len(pkt)
        while sent < total:
            k = self.sock.send(mv[sent:])
            if not k:
                raise OSError("publish send fail")
            sent += k

    def subscribe(self, topic, qos=0):
        t = topic.encode()
        var = b"\x00\x01"
        var += bytes([len(t) >> 8, len(t) & 0xFF]) + t + bytes([qos])
        pkt = b"\x82" + self._encode_len(len(var)) + var
        self.sock.send(pkt)
        # SSLSocket 不支持 settimeout，用非阻塞轮询读 SUBACK
        self.sock.setblocking(False)
        try:
            for _ in range(20):
                fixed = self.sock.recv(1)
                if fixed and fixed[0] == 0x90:
                    self._recv_exact(self._decode_len())
                    break
                if not fixed:
                    time.sleep(0.05)
        except Exception:
            pass
        finally:
            self.sock.setblocking(True)

    def ping(self):
        self.sock.send(b"\xc0\x00")

    def check_msg(self):
        try:
            self.sock.setblocking(False)
        except Exception:
            pass
        try:
            b = self.sock.recv(1)
        except Exception:
            return
        finally:
            try:
                self.sock.setblocking(True)
            except Exception:
                pass
        if not b:
            return
        op = b[0]
        if op == 0x30:                     # PUBLISH
            rl = self._decode_len()
            tl = (self.sock.recv(1)[0] << 8) | self.sock.recv(1)[0]
            topic = self._recv_exact(tl).decode()
            msg_len = rl - 2 - tl
            msg = self._recv_exact(msg_len).decode()
            if self.cb:
                self.cb(topic, msg)
        elif op == 0xD0:                   # PINGRESP（忽略）

            pass

    def disconnect(self):
        if self.sock:
            try:
                self.sock.send(b"\xE0\x00")
            except Exception:
                pass
            self.sock.close()
            self.sock = None


class MqttBridge(Bridge):
    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.client = None
        self.wl = None
        self.ip = "0.0.0.0"
        self.stat_fn = None
        self._last_ping = time.ticks_ms()
        self._last_state = 0
        self._snap_buf = None    # 待回传的抓帧（RGB565 大端 240*240*2）
        self._snap_idx = 0       # 下一块序号
        self._snap_total = 0     # 总块数（每块 1500 字节原始=BASE64 2000 字符）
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

    def queue_snap(self, data):
        """抓帧回传：把整帧 RGB565 存下来，loop 里每帧发一块（base64，走 state topic）"""
        self._snap_buf = bytes(data)
        self._snap_idx = 0
        self._snap_total = (len(self._snap_buf) + 5999) // 6000

    def connected(self):
        return self.client is not None

    def pub_state_now(self):
        """立即上报一帧 state（H5 连上后发 ping 触发，避免等 5s 心跳、首屏闪鱼缸）"""
        c = self.client
        if c is None:
            return
        try:
            st = {"count": 0, "food": 0}
            if self.stat_fn is not None:
                st.update(self.stat_fn() or {})
            out = {"count": st.get("count", 0), "food": st.get("food", 0), "ip": self.ip}
            for k in ("theme", "fps", "rssi", "coral", "fishSpeed", "plantSpeed"):
                if k in st:
                    out[k] = st[k]
            ct = getattr(self, "cur_theme", None)
            if ct:
                out["theme"] = ct
            c.publish(self.topic_state, json.dumps(out).encode())
            self._last_state = time.ticks_ms()
        except Exception:
            self.client = None

    def loop(self, now_ms):
        c = self.client
        # 状态上报：每 5 秒（放在 check_msg 之前，避免收消息异常影响）
        if c is not None and time.ticks_diff(now_ms, self._last_state) > 5000:
            self.pub_state_now()
            if c is None:
                return
        # 抓帧回传：每轮发一块，不阻塞渲染；发完清空
        if c is not None and self._snap_buf is not None:
            try:
                import binascii
                off = self._snap_idx * 6000
                chunk = self._snap_buf[off:off + 6000]
                b64 = binascii.b2a_base64(chunk).decode().strip()
                msg = '{"i":%d,"n":%d,"d":"%s"}' % (self._snap_idx, self._snap_total, b64)
                c.publish(self.topic_state, msg.encode())
                self._snap_idx += 1
                if self._snap_idx >= self._snap_total:
                    self._snap_buf = None
            except Exception:
                self._snap_buf = None
                self.client = None   # 大块发送失败多半是流坏了，重连
        if c is None:
            # 掉线重连（每 10 秒最多一次）
            if self.wl is not None and _HAS_MQTT and time.ticks_diff(now_ms, self._last_ping) > 10000:
                self._last_ping = now_ms
                mc = (self.cfg or {}).get("mqtt") or {}
                self._mqtt_connect(mc.get("id", "dev1"), mc.get("user", ""), mc.get("pass", ""),
                                   bool(mc.get("tls", self.port == 8883)))
            return
        try:
            c.check_msg()   # 内部非阻塞，无数据立即返回
            # keepalive ping（极简 umqtt 不发 PINGREQ，broker 90s 会断）
            if time.ticks_diff(now_ms, self._last_ping) > 45000:
                self._last_ping = now_ms
                try:
                    c.ping()
                except Exception:
                    pass
        except Exception:
            # 收消息异常先不判死：连续多次失败才重连（避免 SSL 非阻塞误判）
            self._err_cnt = getattr(self, '_err_cnt', 0) + 1
            if self._err_cnt >= 5:
                self._err_cnt = 0
                self.client = None
            return
