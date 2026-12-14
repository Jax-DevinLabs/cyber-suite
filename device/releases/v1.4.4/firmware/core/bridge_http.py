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


PAGE = """HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n<!DOCTYPE html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>赛博设备 · 控制台</title><style>
body{margin:0;background:#05080f;color:#cfd8e3;font-family:system-ui;text-align:center;padding:20px 12px}
h1{font-size:19px;color:#5ecfeb;letter-spacing:2px;margin:6px 0 16px}
.lbl{color:#5a6a7c;font-size:12px;text-align:left;max-width:340px;margin:14px auto 6px;letter-spacing:1px}
.btn{display:inline-block;margin:5px;padding:12px 18px;border:1px solid #2a4a66;border-radius:10px;background:#0b1522;color:#9fe3f2;font-size:16px;cursor:pointer;user-select:none;transition:background .08s,transform .08s}
.btn:active{background:#1d4066;transform:scale(.95)}
.btn.on{background:#123a5c;border-color:#3d7fbf;color:#bfe8ff}
.primary{background:#2a1d10;border-color:#8a5a1a;color:#d8a05e;font-size:20px;padding:16px 44px}
.primary:active{background:#4a3210}
.danger{background:#1a0f0f;border-color:#5a2626;color:#ff9a9a}
#st{color:#6a7a8c;font-size:13px;margin-top:16px}
#msg{color:#5ecfeb;font-size:12px;height:16px;margin-top:6px}
</style></head><body>
<h1>赛博设备 · 控制台</h1>
<div class="lbl">主题</div>
<div id="themes"></div>
<div class="lbl">操作</div>
<div id="acts"></div>
<div id="st">连接中…</div>
<div id="msg"></div>
<script>
var st=document.getElementById('st'),msg=document.getElementById('msg');
var all=[],cur='',want='',wantTs=0,lastKey='',ticks=0,seenSeq=-1,bootId=-1;
function upd(s){st.textContent='生物 '+s.count+'   珊瑚 '+s.coral+'   食物 '+s.food+'   信号 '+s.rssi+'dBm'}
function flash(t){msg.textContent=t;setTimeout(function(){msg.textContent=''},900)}
function refresh(){fetch('/api/state?_='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(upd).catch(function(){})}
function tap(el,u,tip){
  if(el._busy)return; el._busy=1;
  el.style.opacity='0.55';
  if(tip)flash(tip);
  fetch(u+'&_='+Date.now(),{method:'POST',cache:'no-store'}).then(function(r){return r.json()}).then(function(){refresh()}).catch(function(){}).then(function(){setTimeout(function(){el._busy=0;el.style.opacity='1'},140)})
}
// 状态序号判定：板子每次切主题 seq+1，页面只认"不小于已见"的那份。
// 读请求就算抢在写请求前面到板子，带回的旧 seq 也会被这里丢掉 —— 竞态被消除，
// 不再依赖两条连接的先后顺序。
function adoptVer(d){
  if(typeof d.boot=='number'){
    if(d.boot!=bootId){ bootId=d.boot; seenSeq=-1; }   // 板子重启过，序号归零，页面跟着重置
  }
  var sq=(typeof d.seq=='number')?d.seq:-1;
  if(sq>=0&&sq<seenSeq) return false;                  // 过期响应：整份丢弃
  if(sq>=0) seenSeq=sq;
  return true;
}
function renderActs(){
  var t=null;
  for(var i=0;i<all.length;i++){if(all[i].id==cur){t=all[i];break}}
  if(!t){document.getElementById('acts').innerHTML='';return}
  var h='';
  for(var i=0;i<t.actions.length;i++){
    var a=t.actions[i];
    h+='<div class="btn '+(a.style||'')+'" onclick="tap(this,\\''+a.url+'\\',\\''+a.label+'\\')">'+a.label+'</div>';
  }
  document.getElementById('acts').innerHTML=h||'<span style="color:#5a6a7c;font-size:13px">该主题无操作</span>';
}
function applyUI(){
  var h='';
  for(var i=0;i<all.length;i++){
    var t=all[i];
    h+='<div class="btn'+(t.id==cur?' on':'')+'" onclick="setTheme(\\''+t.id+'\\')">'+t.name+'</div>';
  }
  document.getElementById('themes').innerHTML=h;
  renderActs();
}
function loadThemes(){
  fetch('/api/themes?_='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(!adoptVer(d)) return;             // 比已见状态旧 → 丢掉，不覆盖界面
    all=d.themes||[];
    if(want){
      if(d.cur==want||(Date.now()-wantTs)>5000){ want=''; cur=d.cur; }
      else { cur=want; }                 // 板子还没切完，界面保持刚点的主题
    } else {
      cur=d.cur||'';
    }
    var key=cur+'|'+all.length+'|'+(all.length?JSON.stringify(all):'');
    if(key!=lastKey){ lastKey=key; applyUI(); }
  }).catch(function(){});
}
function setTheme(id){
  if(id==cur)return;
  want=id; wantTs=Date.now(); cur=id;
  applyUI();          // all 里本来就有每个主题的 actions → 点完立刻就是该主题的操作界面
  flash('切换到 '+id+'…');
  // 写请求的响应直接带回 cur+seq：用它定稿，不再补发 GET /api/themes
  fetch('/api/theme?id='+id,{method:'POST',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(!d||!d.cur||!adoptVer(d)) return;
    if(d.cur==id){ want=''; cur=id; applyUI(); }
  }).catch(function(){});
}
loadThemes();
(function loop(){
  if(!document.hidden){
    refresh();
    ticks++;
    if(ticks%2==0) loadThemes();   // 每 1.8s 对一次账，切错了也能自愈
  }
  setTimeout(loop,900)
})()
</script></body></html>"""

STAT_JSON = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n'
OK_JSON = STAT_JSON
NOTFOUND = b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n"


def _read_more(c, buf, block_ms=0):
    """读一次 socket，追加到 buf。

    block_ms > 0：最多阻塞等这么久（新连接的首包，通常数据已在缓冲区）
    block_ms = 0：非阻塞（续读，没数据就下一帧再来）
    返回 (累积字节, 对端是否已关闭)
    """
    try:
        c.settimeout(block_ms / 1000.0 if block_ms > 0 else 0)
    except Exception:
        return buf, True
    try:
        d = c.recv(768)
    except OSError:
        return buf, False          # 还没数据（EAGAIN / 超时）：不算断开
    except Exception:
        return buf, True
    if not d:
        return buf, True           # 对端主动关闭
    return buf + d, False


class HttpBridge(Bridge):
    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.wl = None
        self.sock = None
        self.ip = "0.0.0.0"
        self.rssi = 0
        self._last_srv = -1000
        self._pend = []            # 还没收全请求的连接 [(socket, 截止ms, 已收字节)]
        # 状态版本号：每次主题变化 +1。页面只接受"序号不小于已见"的响应，
        # 读请求就算抢在写请求前面到达，它带回的旧序号也会被页面丢掉，
        # 竞态从"靠时序运气"变成"可判定"。boot 用于板子重启后序号归零时重置页面。
        self.seq = 0
        try:
            import random
            self.boot = random.getrandbits(30)
        except Exception:
            self.boot = 12345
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
            try:
                wl.config(pm=0)          # connect 前就设：连接过程本身也会重置省电策略
                wl.config(listen_interval=1)
            except Exception:
                pass
            if not wl.isconnected():
                wl.connect(ssid, pwd)
                for _ in range(80):
                    if wl.isconnected():
                        break
                    time.sleep(0.1)
            if wl.isconnected():
                # 关 WiFi 省电（modem sleep）：否则每个数据包要等 DTIM，HTTP 响应慢 300ms+
                try:
                    wl.config(pm=0)      # 0 = PM_NONE
                except Exception:
                    pass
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
            try:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # 关 Nagle：小响应不再等 200ms
            except Exception:
                pass
            s.bind(("", 80))
            s.listen(8)          # 原 2：并发 5 个连接就排队（手机轮询+点击+首屏资源）
            s.setblocking(False)
            self.sock = s
            print("[http] listening :80")
        except Exception as e:
            print("[http] listen err", repr(e))
            self.sock = None

    def connected(self):
        return self.sock is not None

    def _set_cur(self, tid):
        """改当前主题（唯一入口）。变了才 +1 序号并让主题列表缓存失效。

        main.py 切完主题也要走这里，否则页面看到的 seq 和 cur 会不同步。
        """
        if not tid:
            return
        if tid != getattr(self, "cur_theme", ""):
            self.cur_theme = tid
            self.seq = getattr(self, "seq", 0) + 1
            self._tc_json = None
        else:
            self.cur_theme = tid

    def _ver(self):
        """版本片段，拼进所有和"主题状态"有关的响应"""
        return '"cur":"%s","seq":%d,"boot":%d' % (
            getattr(self, "cur_theme", ""), getattr(self, "seq", 0),
            getattr(self, "boot", 0))

    def loop(self, now_ms):
        # 监听 socket 掉了就重建：原来只在 __init__ 里建一次，
        # 一旦 bind/accept 出问题整个管理页就永久失联，只能复位板子。
        if self.sock is None:
            if now_ms - self._last_srv < 2000:
                return
            self._last_srv = now_ms
            self._serve()
            return
        # 20ms 节流 + 一次最多处理 4 个并发连接
        # （浏览器会同时开 /api/state 轮询 + 点击 POST + 首屏资源；原来每帧只处理 1 个 → 明显排队卡顿）
        if now_ms - self._last_srv < 20:
            return
        self._last_srv = now_ms

        # ---- 1. 续读上一帧没收全的连接 ----
        # 原来 recv 20ms 拿不到完整请求就当"空请求"直接 close，客户端收到
        # "connection closed without response"，浏览器 fetch 直接失败、被页面
        # 的 .catch 静默吞掉 → 表现就是"点了切主题没反应 / 界面不动"。
        # 现在给 300ms 续读窗口，慢握手/分片到达也能回包。
        keep = []
        reqs = []
        pend = self._pend
        self._pend = []
        for item in pend:
            c = item[0]
            dl = item[1]
            buf = item[2]
            buf, dead = _read_more(c, buf)
            if b"\r\n" in buf:
                reqs.append((c, buf))
            elif dead or now_ms > dl:
                try:
                    c.close()
                except Exception:
                    pass
            else:
                keep.append((c, dl, buf))

        # ---- 2. 接受新连接 ----
        for _slot in range(4):
            try:
                r, _, _ = select.select([self.sock], [], [], 0)
            except Exception:
                break
            if not r:
                break
            try:
                c, _addr = self.sock.accept()
            except OSError:
                break
            try:
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            buf, dead = _read_more(c, b"", 20)      # 首包最多等 20ms
            if b"\r\n" in buf:
                reqs.append((c, buf))
            elif dead:
                try:
                    c.close()
                except Exception:
                    pass
            elif len(keep) < 6:
                keep.append((c, now_ms + 300, buf))  # 留到下一帧接着收
            else:
                try:
                    c.close()
                except Exception:
                    pass
        self._pend = keep

        # ---- 3. 回包 ----
        for c, req in reqs:
            try:
                line = req.split(b"\r\n", 1)[0].decode()
                parts = line.split(" ")
                method = parts[0] if parts else ""
                path = parts[1] if len(parts) > 1 else "/"
                body = b""
                if path == "/":
                    body = PAGE.encode()
                elif path == "/api/themes":
                    body = self._themes_json()
                elif path.startswith("/api/theme?"):
                    tid = ""
                    if "id=" in path:
                        tid = path.split("id=", 1)[1].split("&")[0]
                    if tid:
                        # 唯一入口：改 cur + 递增 seq（页面用它判定响应新鲜度）
                        self._set_cur(tid)
                        self.push({"t": "theme", "id": tid})
                        # 写请求的响应直接把权威状态带回去：页面用这一个响应定稿，
                        # 不用再补发 GET /api/themes —— 那条"读"才是竞态来源。
                        body = OK_JSON + ('{"ok":1,%s}' % self._ver()).encode()
                    else:
                        body = OK_JSON + b'{"ok":1}'
                elif path.startswith("/api/cmd"):
                    cmd = {"t": ""}
                    if "?" in path:
                        for kv in path.split("?", 1)[1].split("&"):
                            if "=" in kv:
                                k, v = kv.split("=", 1)
                                if k == "k":
                                    cmd["t"] = v
                                else:
                                    cmd[k] = v
                    if cmd["t"]:
                        self.push(cmd)
                    body = OK_JSON + b'{"ok":1}'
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
                elif path == "/api/snap":
                    self.push({"t": "snap"})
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

    def _themes_json(self):
        """返回主题列表 + 当前主题 + 每个主题的 actions（预拼好 /api/cmd URL，页面直接 post）

        缓存：原来每次请求都扫目录 + 解析 5 个 theme.json（文件 IO 很慢，首屏/切主题明显卡）。
        以当前主题 id 为 key 缓存，切主题时由 loop() 置空失效。
        """
        cur = getattr(self, "cur_theme", "")
        cache = getattr(self, "_tc_json", None)
        key = (cur, getattr(self, "seq", 0), getattr(self, "boot", 0))
        if cache is not None and cache[0] == key:
            return STAT_JSON + cache[1]
        root = getattr(self, "themes_root", None)
        items = []
        if root:
            try:
                from core import themes as TH
                for m in TH.list_all(root):
                    acts = []
                    for a in (m.get("actions") or []):
                        q = "k=" + str(a.get("k", ""))
                        args = a.get("args") or {}
                        for kk in args:
                            q += "&" + str(kk) + "=" + str(args[kk])
                        acts.append({"label": a.get("label", ""),
                                     "url": "/api/cmd?" + q,
                                     "style": a.get("style", "")})
                    items.append({"id": m["id"], "name": m.get("name", m["id"]),
                                  "actions": acts})
            except Exception:
                pass
        # 手拼 JSON（避免依赖 ujson 的对象序列化细节）
        parts = []
        for it in items:
            as_ = []
            for a in it["actions"]:
                as_.append('{"label":"%s","url":"%s","style":"%s"}' %
                           (a["label"], a["url"], a["style"]))
            parts.append('{"id":"%s","name":"%s","actions":[%s]}' %
                         (it["id"], it["name"], ",".join(as_)))
        js = '{%s,"themes":[%s]}' % (self._ver(), ",".join(parts))
        enc = js.encode()
        self._tc_json = (key, enc)
        return STAT_JSON + enc

    def _state_json(self):
        st = {"count": 0, "food": 0, "coral": 0, "rssi": self.rssi}
        if self.stat_fn is not None:
            try:
                d = self.stat_fn()
                st.update(d or {})
            except Exception:
                pass
        return STAT_JSON + ('{"count":%d,"coral":%d,"food":%d,"rssi":%d}' %
                            (st.get("count", 0), st.get("coral", 0),
                             st.get("food", 0), self.rssi)).encode()
