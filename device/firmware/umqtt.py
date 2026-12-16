# -*- coding: utf-8 -*-
# umqtt.py —— 极简 MQTT 客户端（ESP32 MicroPython）
# 基于项目原有实现，新增 TLS 支持（EMQX Cloud / HiveMQ Cloud 需要 8883 加密）
#
# 用法：
#   c = MQTTClient(id, host, 8883, user="u", password="p", tls=True)
#   c.set_callback(fn); c.connect(); c.subscribe(topic)
#   loop(): c.check_msg() + 定期发 PINGREQ + publish

import socket

try:
    import ssl
    _HAS_SSL = True
except ImportError:
    _HAS_SSL = False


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
        self.sock.send(pkt)

    def subscribe(self, topic, qos=0):
        t = topic.encode()
        var = b"\x00\x01"
        var += bytes([len(t) >> 8, len(t) & 0xFF]) + t + bytes([qos])
        pkt = b"\x82" + self._encode_len(len(var)) + var
        self.sock.send(pkt)
        self.sock.settimeout(3)
        try:
            fixed = self.sock.recv(1)
            if fixed and fixed[0] == 0x90:
                self._recv_exact(self._decode_len())
        except Exception:
            pass
        self.sock.settimeout(None)

    def ping(self):
        self.sock.send(b"\xc0\x00")

    def check_msg(self):
        self.sock.setblocking(False)
        try:
            b = self.sock.recv(1)
        except OSError:
            return
        finally:
            self.sock.setblocking(True)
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
