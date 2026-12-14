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


# 注意：PAGE 只是 HTML 正文，不要再把 HTTP 响应头写进来。
# 原来这里带着 "HTTP/1.1 200 OK..." 前缀，_resp() 又加了一次头，
# 浏览器就把第一段头当成正文显示（页面上能看到 "HTTP/1.1 200 OK ..." 一行）。
PAGE = """<!DOCTYPE html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>赛博设备 · 控制台</title><style>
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
function ok2(){st.style.color='#6a7a8c';st.onclick=null}
function bad(t){st.style.color='#ff8a8a';st.textContent=t+' · 点这里重试';st.onclick=function(){location.reload()}}
function refresh(){fetch('/api/state?_='+Date.now(),{cache:'no-store'}).then(function(r){return r.json()}).then(function(s){ok2();upd(s)}).catch(function(){bad('连不上板子')})}
function tap(el,u,tip){
  if(el._busy)return; el._busy=1;
  el.style.opacity='0.55';
  if(tip)flash(tip);
  fetch(u+'&_='+Date.now(),{method:'POST',cache:'no-store'}).then(function(r){return r.json()}).then(function(){refresh();loadThemes()}).catch(function(){}).then(function(){setTimeout(function(){el._busy=0;el.style.opacity='1'},140)})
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
    if(!all.length) bad('主题列表是空的(板子返回0个主题)');
  }).catch(function(){bad('连不上板子')});
}
function setTheme(id){
  if(id==cur)return;
  want=id; wantTs=Date.now(); cur=id;
  applyUI();          // all 里本来就有每个主题的 actions → 点完立刻就是该主题的操作界面
  flash('切换到 '+id+'…');
  postTheme(id, 2);
}
// 写请求的响应直接带回 cur+seq：用它定稿，不再补发 GET /api/themes。
// 失败就重试（板子偶尔会因为 WiFi 抖动丢掉一个连接，读请求靠轮询自愈，
// 写请求不能丢，否则就是"点了没反应"）。同 id 重复提交是幂等的，安全。
function postTheme(id, tries){
  fetch('/api/theme?id='+id,{method:'POST',cache:'no-store'}).then(function(r){return r.json()}).then(function(d){
    if(!d||!d.cur||!adoptVer(d)) return;
    if(d.cur==id){ want=''; cur=id; applyUI(); }
  }).catch(function(){
    if(tries>0) setTimeout(function(){ postTheme(id,tries-1); },250);
  });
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

# ---------------- 响应头 ----------------
# 必须带 Content-Length。原来只靠 "Connection: close" 让浏览器读到 EOF 来界定 body，
# 而 lwIP 在 send 之后立刻 close 时有可能发 RST（尤其最后一段还没被 ACK），
# 浏览器会把已经收到的内容判为不完整直接丢弃 —— 表现就是页面框架出来了、但
# /api/themes 和 /api/state 全部失败、状态永远停在"连接中…"。
# curl 对这种响应很宽容，手机 Safari 不宽容，所以是"电脑上好的、手机上坏的"。
HDR_200 = b'HTTP/1.1 200 OK\r\nCache-Control: no-store\r\nConnection: close\r\n'
HDR_404 = b'HTTP/1.1 404 Not Found\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'

_PAGE_B = PAGE.encode()

try:
    _sleep_ms = time.sleep_ms          # 板子上有
except AttributeError:
    def _sleep_ms(ms):                 # PC 上跑测试时用
        time.sleep(ms / 1000.0)


def _resp(ctype, payload):
    """拼一个带 Content-Length 的完整响应"""
    return (HDR_200 + b'Content-Type: ' + ctype + b'\r\nContent-Length: ' +
            str(len(payload)).encode() + b'\r\n\r\n' + payload)


def _send_all(c, data):
    """send 可能只写出一部分（lwIP 缓冲满时返回已写字节数），必须循环写全。
    原来只调一次 c.send(body)，大一点的响应（页面 ~1.9KB）有可能被截断。"""
    n = len(data)
    off = 0
    while off < n:
        try:
            k = c.send(data[off:])
        except OSError:
            return False
        if not k or k < 0:
            return False
        off += k
    return True


def _send_all_mv(c, data):
    """整帧推送用：memoryview 分块发送，避免 data[off:] 每轮复制 115KB"""
    try:
        mv = memoryview(data)
    except Exception:
        mv = data
    n = len(mv)
    off = 0
    while off < n:
        end = off + 8192
        if end > n:
            end = n
        try:
            k = c.send(mv[off:end])
        except OSError:
            return False
        if not k or k < 0:
            return False
        off += k
    return True


class HttpBridge(Bridge):
    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.wl = None
        self.sock = None
        self.ip = "0.0.0.0"
        self.rssi = 0
        self._last_srv = -1000
        # 状态版本号：每次主题变化 +1。页面只接受"序号不小于已见"的响应，
        # 读请求就算抢在写请求前面到达，它带回的旧序号也会被页面丢掉，
        # 竞态从"靠时序运气"变成"可判定"。boot 用于板子重启后序号归零时重置页面。
        self.seq = 0
        try:
            import random
            self.boot = random.getrandbits(30)
        except Exception:
            self.boot = 12345
        # 诊断计数器（/api/diag）：排查"页面卡住"时用来区分是"请求没到"还是"回包失败"
        self.d_acc = 0      # 接受的连接数
        self.d_ok = 0       # 成功回包数
        self.d_empty = 0    # 连上了但没发请求（浏览器预连接 / 被丢）
        self.d_err = 0      # 处理中出异常
        self.stat_fn = None        # 主题 state 回调（main 注入）
        self.act_fn = None         # 当前主题的 actions() 回调（拿不到就用 theme.json 的静态列表）
        self.frame_fn = None       # 当前帧缓冲回调（预览台 /api/frame 拉帧；main 注入）
        self.fps = 0               # 最近一帧耗时 ms（main 每帧写入，/api/state 带出）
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
            s.listen(12)         # 浏览器首屏能开 6 条并发 + 轮询 + 点击，8 有时不够（SYN 被丢→重试/重置）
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
        # 监听 socket 掉了就重建（原来只在 __init__ 建一次，一旦出错管理页永久失联）
        if self.sock is None:
            if now_ms - self._last_srv < 2000:
                return
            self._last_srv = now_ms
            self._serve()
            return
        # 20ms 节流 + 每轮最多处理 4 个连接
        # （浏览器会同时开 /api/state 轮询 + 点击 POST + 首屏；原来每帧只处理 1 个 → 排队卡顿）
        if now_ms - self._last_srv < 20:
            return
        self._last_srv = now_ms
        for _slot in range(4):
            try:
                r, _, _ = select.select([self.sock], [], [], 0)
            except Exception:
                return
            if not r:
                return
            try:
                c, _addr = self.sock.accept()
                self.d_acc += 1
            except OSError:
                return
            try:
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except Exception:
                pass
            try:
                c.settimeout(0.04)      # 40ms 等首包（20ms 在 WiFi 抖动下偶尔不够）
                req = c.recv(768)
            except Exception:
                req = None
            if not req:
                # 拿不到请求头就关掉。浏览器发来的"预连接"（只建连不发数据）也走这里，
                # 所以不能挂起来等 —— 那样会占住连接槽（上一版就是这么把页面搞卡的）。
                self.d_empty += 1
                try:
                    c.close()
                except Exception:
                    pass
                continue
            self._handle(c, req)

    def _handle(self, c, req):
        """解析一条请求并回包（带回 Content-Length，写全，再关）"""
        stream = None
        try:
            line = req.split(b"\r\n", 1)[0].decode()
            parts = line.split(" ")
            uri = parts[1] if len(parts) > 1 else "/"
            # 先拆 query 再匹配路径。网页里所有请求都带 ?_=时间戳 做缓存穿透，
            # 原来用 path == "/api/themes" 精确匹配，一带 ? 就落到 404（空 body）
            # → 页面 fetch 拿不到 JSON → 永远停在"连接中…"。必须按"路径"匹配。
            if "?" in uri:
                path, qs = uri.split("?", 1)
            else:
                path, qs = uri, ""
            args = {}
            if qs:
                for kv in qs.split("&"):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        args[k] = v
            body = b""
            if path == "/":
                body = _resp(b"text/html; charset=utf-8", _PAGE_B)
            elif path == "/api/themes":
                body = _resp(b"application/json", self._themes_json())
            elif path == "/api/theme":
                tid = args.get("id", "")
                if tid:
                    # 唯一入口：改 cur + 递增 seq（页面用它判定响应新鲜度）
                    self._set_cur(tid)
                    self.push({"t": "theme", "id": tid})
                    # 写请求的响应直接把权威状态带回去：页面用这一个响应定稿，
                    # 不用再补发 GET /api/themes —— 那条"读"才是竞态来源。
                    body = _resp(b"application/json",
                                 ('{"ok":1,%s}' % self._ver()).encode())
                else:
                    body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/cmd":
                cmd = {"t": args.get("k", "")}
                for k in args:
                    if k != "k":
                        cmd[k] = args[k]
                if cmd["t"]:
                    self.push(cmd)
                body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/state":
                body = _resp(b"application/json", self._state_json())
            elif path == "/api/feed":
                self.push({"t": "feed"})
                body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/add":
                self.push({"t": "add", "kind": args.get("kind", "fish")})
                body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/reset":
                self.push({"t": "reset"})
                body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/snap":
                self.push({"t": "snap"})
                body = _resp(b"application/json", b'{"ok":1}')
            elif path == "/api/frame":
                # 预览台拉整帧：直接返回当前帧缓冲（RGB565 大端，240*240*2 字节）
                fn = getattr(self, "frame_fn", None)
                if fn is not None:
                    try:
                        stream = fn()
                    except Exception:
                        stream = None
                if not stream:
                    body = HDR_404
            elif path == "/api/diag":
                body = _resp(b"application/json",
                             ('{"acc":%d,"ok":%d,"empty":%d,"err":%d,"seq":%d,"cur":"%s"}'
                              % (self.d_acc, self.d_ok, self.d_empty, self.d_err,
                                 self.seq, getattr(self, "cur_theme", ""))).encode())
            else:
                body = HDR_404
            if stream:
                head = (HDR_200 + b'Content-Type: application/octet-stream\r\nContent-Length: ' +
                        str(len(stream)).encode() + b'\r\n\r\n')
                _send_all(c, head)
                _send_all_mv(c, stream)
            else:
                _send_all(c, body)
            # 关之前必须把接收缓冲读空：socket 里还有未读数据就 close，
            # 协议栈会发 RST（"远程主机强迫关闭了一个现有的连接"），
            # 浏览器会把已经收到的响应判为中断 → fetch 失败、页面卡在"连接中…"。
            # 请求头有时会分两个 TCP 段到达，我们只读了第一段就回包，剩下的就会触发 RST。
            try:
                c.setblocking(False)
                for _ in range(4):
                    if not c.recv(512):
                        break
            except Exception:
                pass
            _sleep_ms(2)        # 给 lwIP 一点时间发完最后一段 FIN
            self.d_ok += 1
        except Exception:
            self.d_err += 1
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
            return cache[1]
        root = getattr(self, "themes_root", None)
        items = []
        if root:
            try:
                from core import themes as TH
                for m in TH.list_all(root):
                    acts = []
                    src_acts = m.get("actions") or []
                    # 当前主题可以按自己的状态返回动态按钮（如「召唤/送走圣诞老人」二选一）
                    if m["id"] == cur:
                        _fn = getattr(self, "act_fn", None)
                        if _fn is not None:
                            try:
                                src_acts = _fn()
                            except Exception:
                                pass
                    for a in src_acts:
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
        return enc

    def _state_json(self):
        st = {"count": 0, "food": 0, "coral": 0, "rssi": self.rssi}
        if self.stat_fn is not None:
            try:
                d = self.stat_fn()
                st.update(d or {})
            except Exception:
                pass
        return ('{"count":%d,"coral":%d,"food":%d,"rssi":%d,"fps":%d}' %
                (st.get("count", 0), st.get("coral", 0),
                 st.get("food", 0), self.rssi, getattr(self, "fps", 0))).encode()
