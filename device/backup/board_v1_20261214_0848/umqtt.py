import socket

class MQTTClient:
    def __init__(self, client_id, server, port=1883):
        self.client_id = client_id
        self.server = server
        self.port = port
        self.sock = None
        self.cb = None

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
        return length

    def _recv_exact(self, n):
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise OSError("EOF")
            data += chunk
        return data

    def connect(self):
        self.sock = socket.socket()
        self.sock.connect(socket.getaddrinfo(self.server, self.port)[0][-1])
        cid = self.client_id.encode()
        var = b"\x00\x04MQTT\x04\x02\x00\x3C"
        var += bytes([len(cid) >> 8, len(cid) & 0xFF]) + cid
        pkt = b"\x10" + self._encode_len(len(var)) + var
        self.sock.send(pkt)
        resp = self._recv_exact(4)
        if resp[3] != 0:
            raise OSError("connect fail")

    def publish(self, topic, msg):
        t = topic.encode()
        m = str(msg).encode()
        var = bytes([len(t) >> 8, len(t) & 0xFF]) + t + m
        pkt = b"\x30" + self._encode_len(len(var)) + var
        self.sock.send(pkt)

    def subscribe(self, topic):
        t = topic.encode()
        var = b"\x00\x01"
        var += bytes([len(t) >> 8, len(t) & 0xFF]) + t + b"\x00"
        pkt = b"\x82" + self._encode_len(len(var)) + var
        self.sock.send(pkt)
        # ← 关键！读取 SUBACK，否则会干扰后续收消息
        self.sock.settimeout(3)
        try:
            fixed = self.sock.recv(1)
            if fixed and fixed[0] == 0x90:
                rl = self._decode_len()
                self._recv_exact(rl)
        except:
            pass
        self.sock.settimeout(None)

    def set_callback(self, f):
        self.cb = f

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

    def disconnect(self):
        if self.sock:
            self.sock.send(b"\xE0\x00")
            self.sock.close()
            self.sock = None
