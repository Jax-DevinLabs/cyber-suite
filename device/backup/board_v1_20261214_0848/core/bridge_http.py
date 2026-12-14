# -*- coding: utf-8 -*-
# core/bridge_http.py —— WiFi + HTTP 局域网桥（手机浏览器控制台）
#
# 板子连 WiFi → 起 HTTP 服务 → 手机/PC 浏览器打开控制台：
#   GET  /               控制页（投喂/加生物/重置）
#   GET  /api/state      状态 JSON
#   POST /api/feed       投喂
#   POST /api/add?kind=fish  加生物
#   POST /api/reset      重置生物
#
# 非阻塞：主循环每帧调 loop()，用 select 检测 socket。

import socket
import select
import time
import gc

from core.bridge import Bridge

try:
    import network
    _HAS_WIFI = True
except ImportError:
    _HAS_WIFI = False


PAGE = """HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n<!DOCTYPE html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>霓虹鱼缸</title><style>
body{margin:0;background:#05080f;color:#cfd8e3;font-family:system-ui;text-align:center;padding:24px 12px}
h1{font-size:20px;color:#5ecfeb;letter-spacing:3px;margin:8px 0 20px}
.btn{display:inline-block;margin:6px;padding:14px 22px;border:1px solid #2a4a66;border-radius:10px;background:#0b1522;color:#9fe3f2;font-size:18px;cursor:pointer;user-select:none}
.btn:active{background:#12283f}
.feed{background:#2a2410;border-color:#8a6a1a;color:#ffd45e;font-size:22px;padding:18px 48px}
.reset{background:#1a0f0f;border-color:#5a2626;color:#ff9a9a}
.row{margin-top:22px}
#st{color:#6a7a8c;font-size:13px;margin-top:16px}
</style></head><body>
<h1>霓虹鱼缸 · 控制台</h1>
<div class="row">
<div class="btn" onclick="add('fish')">🐠 鱼</div>
<div class="btn" onclick="add('jelly')">🪼 水母</div>
<div class="btn" onclick="add('crab')">🦀 螃蟹</div>
<div class="btn" onclick="add('star')">⭐ 海星</div>
<div class="btn" onclick="add('seahorse')">🐴 海马</div>
</div>
<div class="row">
<div class="btn feed" onclick="post('/api/feed')">投喂 🍤</div>
</div>
<div class="row">
<div class="btn reset" onclick="post('/api/reset')">重置生物</div>
</div>
<div id="st">连接中…</div>
<script>
function post(u){fetch(u,{method:'POST'}).then(r=>r.json()).then(upd)}
function add(k){fetch('/api/add?kind='+k,{method:'POST'}).then(r=>r.json()).then(upd)}
function upd(s){document.getElementById('st').textContent='生物 '+s.count+'   食物 '+s.food+'   信号 '+s.rssi+'dBm'}
(function loop(){fetch('/api/state').then(r=>r.json()).then(upd).catch(()=>{});setTimeout(loop,2000)})()
</script></body></html>"""

STAT_JSON = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n'
OK_JSON = STAT_JSON
NOTFOUND = b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n"


class HttpBridge(Bridge):
    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.wl = None
        self.sock = None
        self.ip = "0.0.0.0"
        self.rssi = 0
        self._last_srv = -1000
        self.stat_fn = None        # 主题 state 回调（main 注入）
        wc = (cfg or {}).get("wifi") or {}
        ssid = wc.get("ssid", "")
        pwd = wc.get("pass", "")
        if _HAS_WIFI and ssid:
            self._wifi(ssid, pwd)
        if self.wl is not None:
            self._serve()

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
                try:
                    self.rssi = wl.status("rssi")
                except Exception:
                    pass
                print("[http] wifi ok:", self.ip)
            else:
                print("[http] wifi fail")
        except Exception as e:
            print("[http] wifi err", repr(e))

    # ---------- HTTP ----------
    def _serve(self):
        try:
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", 80))
            s.listen(2)
            s.setblocking(False)
            self.sock = s
            print("[http] listening :80")
        except Exception as e:
            print("[http] listen err", repr(e))
            self.sock = None

    def connected(self):
        return self.sock is not None

    def loop(self, now_ms):
        if self.sock is None:
            return
        # 节流：每 60ms 最多处理一次（防手机 keep-alive 每帧卡 recv）
        if now_ms - self._last_srv < 60:
            return
        self._last_srv = now_ms
        try:
            r, _, _ = select.select([self.sock], [], [], 0)
        except Exception:
            return
        if not r:
            return
        try:
            c, _addr = self.sock.accept()
        except OSError:
            return
        try:
            c.settimeout(0.05)
            req = c.recv(768)
            if not req:
                c.close()
                return
            line = req.split(b"\r\n", 1)[0].decode()
            parts = line.split(" ")
            method = parts[0] if parts else ""
            path = parts[1] if len(parts) > 1 else "/"
            body = b""
            if path == "/":
                body = PAGE.encode()
            elif path == "/api/state":
                body = self._state_json()
            elif path == "/api/feed":
                self.push({"t": "feed"})
                body = OK_JSON + b'{"ok":1}'
            elif path.startswith("/api/add"):
                kind = "fish"
                if "=" in path:
                    kind = path.split("=", 1)[1]
                self.push({"t": "add", "kind": kind})
                body = OK_JSON + b'{"ok":1}'
            elif path == "/api/reset":
                self.push({"t": "reset"})
                body = OK_JSON + b'{"ok":1}'
            else:
                body = NOTFOUND.encode()
            if isinstance(body, str):
                body = body.encode()
            c.send(body)
        except Exception:
            pass
        finally:
            try:
                c.close()
            except Exception:
                pass

    def _state_json(self):
        st = {"count": 0, "food": 0, "rssi": self.rssi}
        if self.stat_fn is not None:
            try:
                d = self.stat_fn()
                st.update(d or {})
            except Exception:
                pass
        return STAT_JSON + ('{"count":%d,"food":%d,"rssi":%d}' %
                            (st.get("count", 0), st.get("food", 0), self.rssi)).encode()
