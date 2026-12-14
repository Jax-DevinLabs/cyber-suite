# -*- coding: utf-8 -*-
"""device/preview_studio.py —— 本地实时预览台（浏览器窗口）

为什么有这个：
  以前改主题只能「改代码 → 同步板子 → 等重启 → 盯屏幕」，一轮 30~60 秒；
  板子闪存也有寿命。这个工具在电脑上跑同一套 core/canvas.py + themes/<id>/theme.py，
  浏览器里 30fps 实时看画面、直接点主题操作按钮、存盘自动热重载，还能录 PNG/GIF；
  需要确认真机真实色彩/帧耗时/按钮联动时，顶部切「真机画面」，直接从板子拉帧
  （固件 GET /api/frame + /api/state 带 fps），并可一键同步重启板子。

用法（在 cyber-suite 根目录或 device/ 下）：
    python device/preview_studio.py                 # 打开浏览器 http://127.0.0.1:8765
    python device/preview_studio.py --theme winter  # 指定起始主题
    python device/preview_studio.py --port 8770 --board 192.168.31.248 --com COM5
"""
import argparse
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from urllib.parse import unquote
except Exception:
    from urllib import unquote

DEV = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(DEV)
FW = os.path.join(DEV, "firmware")
THEMES_DIR = os.path.join(FW, "themes")
REFS_DIR = os.path.join(DEV, "docs", "refs")
SHOTS_DIR = os.path.join(ROOT, "out", "studio_shots")
W = H = 240

if FW not in sys.path:
    sys.path.insert(0, FW)

from core.canvas import Canvas            # noqa: E402
from core import themes as TH             # noqa: E402

try:
    from PIL import Image
    _PIL_OK = True
except Exception:
    _PIL_OK = False


# ---------------------------------------------------------------- 画布计数
class CountCanvas(Canvas):
    """统计每帧绘制原语调用次数，用来估板子端耗时（开发时先卡预算）"""
    KEYS = ("line", "px", "hline", "vline", "circle", "disc", "glow", "tint", "rect", "blit")

    def __init__(self, w, h):
        Canvas.__init__(self, w, h)
        self.cnt = dict.fromkeys(self.KEYS, 0)

    def reset_cnt(self):
        c = self.cnt
        for k in self.KEYS:
            c[k] = 0

    def px(self, x, y, c):
        self.cnt["px"] += 1
        Canvas.px(self, x, y, c)

    def line(self, x0, y0, x1, y1, c):
        self.cnt["line"] += 1
        Canvas.line(self, x0, y0, x1, y1, c)

    def hline(self, x, y, n, c):
        self.cnt["hline"] += 1
        Canvas.hline(self, x, y, n, c)

    def vline(self, x, y, n, c):
        self.cnt["vline"] += 1
        Canvas.vline(self, x, y, n, c)

    def circle(self, cx, cy, r, c):
        self.cnt["circle"] += 1
        Canvas.circle(self, cx, cy, r, c)

    def disc(self, cx, cy, r, c):
        self.cnt["disc"] += 1
        Canvas.disc(self, cx, cy, r, c)

    def glow(self, x, y, c, h):
        self.cnt["glow"] += 1
        Canvas.glow(self, x, y, c, h)

    def tint(self, c, f):
        self.cnt["tint"] += 1
        return Canvas.tint(self, c, f)

    def rect(self, x, y, w, h, c):
        self.cnt["rect"] += 1
        Canvas.rect(self, x, y, w, h, c)

    def blit_key(self, dx, dy, src, sw, sh, key=0):
        self.cnt["blit"] += 1
        Canvas.blit_key(self, dx, dy, src, sw, sh, key)


# 原语单价（ms，按板子实测基准 bench_board.py 折算）：只用于开发期估算，不是精确值
UNIT_MS = {"line": 0.06, "px": 0.03, "hline": 0.14, "vline": 0.05,
           "circle": 0.55, "disc": 1.2, "glow": 0.05, "tint": 0.04, "rect": 0.15,
           "blit": 0.35}
SHOW_MS = 12.5          # 整帧 SPI 推屏（80MHz）


def est_ms(cnt):
    return sum(cnt.get(k, 0) * UNIT_MS[k] for k in UNIT_MS) + SHOW_MS


# ---------------------------------------------------------------- 颜色转换
def rgb565_to_rgb(buf):
    """RGB565(大端) → RGB888 bytes。优先走 Pillow C 路径（~2ms），否则纯 Python"""
    n = W * H * 2
    if len(buf) < n:
        buf = bytes(buf) + bytes(n - len(buf))
    if _PIL_OK:
        sw = bytearray(n)
        sw[0::2] = buf[1:n:2]
        sw[1::2] = buf[0:n:2]
        im = Image.frombuffer("RGB", (W, H), bytes(sw), "raw", "BGR;16", 0, 1)
        return im.tobytes()
    out = bytearray(W * H * 3)
    j = 0
    for k in range(0, n, 2):
        v = (buf[k] << 8) | buf[k + 1]
        out[j] = ((v >> 11) & 0x1F) * 255 // 31
        out[j + 1] = ((v >> 5) & 0x3F) * 255 // 63
        out[j + 2] = (v & 0x1F) * 255 // 31
        j += 3
    return bytes(out)


def list_themes():
    out = []
    for m in TH.list_all(THEMES_DIR):
        out.append({"id": m["id"], "name": m.get("name", m["id"])})
    return out


def find_ref(tid):
    """主题参考图（device/docs/refs/<id>/ 下第一张图）"""
    d = os.path.join(REFS_DIR, tid)
    try:
        for fn in sorted(os.listdir(d)):
            if os.path.splitext(fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp"):
                return os.path.join(d, fn)
    except OSError:
        pass
    return None


# ---------------------------------------------------------------- 渲染引擎
class Api(object):
    """和固件 main.py 里的 Api 同契约，主题代码不用改"""
    def __init__(self, cv, meta, params):
        self.cv = cv
        self.w, self.h = cv.w, cv.h
        self.disp = None
        self.bridge = None
        self.meta = meta
        self.params = params

    def emit(self, *a, **k):
        pass

    def log(self, *a):
        pass

    def param(self, k, d=None):
        return self.params.get(k, d)


class Engine(object):
    def __init__(self, tid):
        self.lock = threading.RLock()
        self.cv = CountCanvas(W, H)
        self.tid = tid
        self.name = tid
        self.meta = {}
        self.params = {}
        self.params_def = []
        self.actions = []
        self.state = {}
        self.counters = dict.fromkeys(CountCanvas.KEYS, 0)
        self.payload = bytes(W * H * 3)
        self.err = ""
        self.paused = False
        self.speed = 1.0
        self.frames = 0
        self.fps = 0.0
        self._theme = None
        self._json_actions = []
        self._gen = 0
        self._mt = (0.0, 0.0)
        self._reload = False
        self._stop = False
        self.load()
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    # ---- 加载/热重载 ----
    def load(self):
        meta, TClass = TH.load(THEMES_DIR, self.tid)
        self.meta = meta
        self.name = meta.get("name", self.tid)
        pdef = meta.get("params") or []
        self.params_def = pdef
        params = {}
        for p in pdef:
            params[p["k"]] = p.get("def")
        self.params = params
        self._json_actions = meta.get("actions") or []
        self._gen += 1
        api = Api(self.cv, meta, params)
        th = TClass(api)
        th.setup(params)
        self._theme = th
        tdir = os.path.join(THEMES_DIR, self.tid)
        try:
            self._mt = (os.path.getmtime(os.path.join(tdir, "theme.py")),
                        os.path.getmtime(os.path.join(tdir, "theme.json")))
        except OSError:
            self._mt = (0.0, 0.0)
        self.err = ""
        self.refresh_actions()

    def request_reload(self):
        with self.lock:
            self._reload = True

    def set_theme(self, tid):
        with self.lock:
            if tid == self.tid:
                return
            self.tid = tid
            self.cv = CountCanvas(W, H)
            try:
                self.load()
            except Exception as e:
                self.err = "load: %r" % (e,)

    def refresh_actions(self):
        acts = None
        th = self._theme
        if th is not None and hasattr(th, "actions"):
            try:
                acts = th.actions()
            except Exception:
                acts = None
        if acts is None:
            acts = self._json_actions
        out = []
        for a in acts:
            if not isinstance(a, dict):
                continue
            out.append({"k": a.get("k", ""), "label": a.get("label", ""),
                        "style": a.get("style", ""),
                        "args": a.get("args") or {}})
        self.actions = out

    def command(self, cmd):
        with self.lock:
            th = self._theme
            if th is None:
                return
            try:
                if cmd.get("t") == "cfg":
                    changes = cmd.get("p") or {}
                    for k, v in changes.items():
                        if k in self.params:
                            try:
                                self.params[k] = int(v) if isinstance(self.params[k], int) else v
                            except Exception:
                                self.params[k] = v
                    th.setup(self.params)
                else:
                    th.command(cmd)
                self.refresh_actions()
            except Exception as e:
                self.err = "cmd: %r" % (e,)

    def _watch_files(self):
        tdir = os.path.join(THEMES_DIR, self.tid)
        try:
            mt = (os.path.getmtime(os.path.join(tdir, "theme.py")),
                  os.path.getmtime(os.path.join(tdir, "theme.json")))
        except OSError:
            return
        if mt != self._mt:
            self._mt = mt
            self._reload = True

    # ---- 单帧 ----
    def step(self, dt=40.0):
        th = self._theme
        cv = self.cv
        th.update(dt)
        if not (getattr(th, "custom_show", False) or getattr(th, "no_clear", False)):
            cv.clear()
        cv.reset_cnt()
        th.draw(cv)
        return cv

    def _run(self):
        tick = 0
        fps_t = time.time()
        fps_n = 0
        while not self._stop:
            t0 = time.time()
            with self.lock:
                tick += 1
                if self._reload:
                    self._reload = False
                    try:
                        self.load()
                    except Exception as e:
                        self.err = "reload: %r" % (e,)
                elif tick % 15 == 0:
                    self._watch_files()
                if not self.paused and self._theme is not None:
                    try:
                        cv = self.step(40.0 * self.speed)
                        buf = bytes(cv.buf)
                        self.counters = dict(cv.cnt)
                        self.payload = rgb565_to_rgb(buf)
                        try:
                            self.state = self._theme.state()
                        except Exception:
                            self.state = {}
                        if tick % 10 == 0:
                            self.refresh_actions()
                        self.frames += 1
                        self.err = ""
                    except Exception as e:
                        self.err = "frame: %r" % (e,)
                        time.sleep(0.15)
            fps_n += 1
            now = time.time()
            if now - fps_t >= 1.0:
                self.fps = fps_n / (now - fps_t)
                fps_t = now
                fps_n = 0
            cost = now - t0
            time.sleep(max(0.0, 1.0 / 30.0 - cost))

    # ---- 导出 ----
    def shot_png(self):
        with self.lock:
            data = self.payload
        if _PIL_OK:
            im = Image.frombytes("RGB", (W, H), data)
            im = im.resize((W * 3, H * 3), Image.NEAREST)
            bio = io.BytesIO()
            im.save(bio, "PNG")
            return bio.getvalue()
        return b""

    def shot_gif(self, frames=44):
        if not _PIL_OK:
            return b""
        with self.lock:
            imgs = []
            for i in range(frames):
                try:
                    cv = self.step(40.0)
                    imgs.append(Image.frombytes("RGB", (W, H), rgb565_to_rgb(bytes(cv.buf))).convert(
                        "P", palette=Image.ADAPTIVE, colors=32))
                except Exception:
                    break
            if not imgs:
                return b""
            bio = io.BytesIO()
            imgs[0].save(bio, "GIF", save_all=True, append_images=imgs[1:],
                         duration=50, loop=0, optimize=True)
            return bio.getvalue()


# ---------------------------------------------------------------- 板子 HTTP
BOARD = {"ip": "192.168.31.248", "com": "COM5"}


def board_req(path, method="GET", timeout=6.0, max_recv=4096):
    """直连板子（绕开系统 HTTP_PROXY，和 fps_probe 一致）"""
    s = socket.create_connection((BOARD["ip"], 80), timeout=timeout)
    try:
        s.sendall(("%s %s HTTP/1.1\r\nHost: x\r\nConnection: close\r\n"
                   "Content-Length: 0\r\n\r\n" % (method, path)).encode())
        chunks = []
        total = 0
        while True:
            b = s.recv(16384)
            if not b:
                break
            chunks.append(b)
            total += len(b)
            if total > max_recv * 1024:
                break
        raw = b"".join(chunks)
    finally:
        s.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    return head, body


def board_json(path, method="GET"):
    head, body = board_req(path, method)
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except Exception:
        return {"ok": 0, "raw": body[:120].decode("utf-8", "replace")}


def board_nudge():
    """同步脚本做完 mpremote soft-reset 后，板子有时停在 REPL 不回 main.py；
    补一个 Ctrl-D 软重启，无害且能立刻拉起主循环"""
    try:
        import serial
        s = serial.Serial(BOARD["com"], 115200, timeout=0.2)
        s.write(b"\x04")
        time.sleep(0.1)
        s.close()
    except Exception:
        pass


# ---------------------------------------------------------------- 页面
PAGE = r"""<!DOCTYPE html><html><head><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>赛博设备 · 预览台</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#070b12;color:#cfd8e3;font-family:system-ui,"Segoe UI",sans-serif}
header{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 18px;border-bottom:1px solid #1b2a3c;background:#0a111c}
h1{font-size:16px;margin:0 10px 0 0;color:#6fd6f0;letter-spacing:2px;font-weight:600}
.pill{padding:7px 12px;border:1px solid #22384f;border-radius:999px;background:#0d1826;color:#9fb6ca;font-size:13px;cursor:pointer;user-select:none;white-space:nowrap}
.pill:hover{border-color:#3d6a94;color:#d8ecf8}
.pill.on{background:#12334d;border-color:#3fa3d8;color:#cfeeff}
.pill.warn{border-color:#7a4a1e;color:#e6b276}
.grow{flex:1}
.wrap{display:flex;gap:18px;padding:16px 18px;align-items:flex-start;flex-wrap:wrap}
.left{flex:0 0 auto}
.screen-box{position:relative;border:1px solid #1c3046;border-radius:12px;background:#000;padding:6px;box-shadow:0 0 0 1px #0c1622 inset}
canvas#screen{width:480px;height:480px;display:block;image-rendering:pixelated;border-radius:8px}
@media (max-width:560px){canvas#screen{width:92vw;height:92vw}}
.badge{position:absolute;top:12px;left:12px;font-size:11px;padding:3px 8px;border-radius:6px;background:rgba(8,16,28,.82);color:#7fa7c4;border:1px solid #1e3347}
.acts{margin-top:12px;max-width:492px}
.act{display:inline-block;margin:4px 6px 4px 0;padding:10px 16px;border:1px solid #27435f;border-radius:10px;background:#0c1826;color:#a8e3f4;font-size:14px;cursor:pointer;user-select:none}
.act:hover{background:#12283c}
.act:active{transform:scale(.96);background:#1b3d5c}
.act.danger{border-color:#6a2a2a;color:#ffa0a0;background:#190d0d}
.act.primary{border-color:#8a6a1e;color:#ffd58a;background:#1d1508}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:10px}
.stat{font-size:12px;color:#6a859a;margin-top:8px;min-height:18px}
.err{color:#ff8a8a}
.right{flex:1 1 320px;min-width:300px;max-width:520px;display:flex;flex-direction:column;gap:12px}
.card{border:1px solid #1a2c40;border-radius:12px;background:#0a121d;padding:12px 14px}
.card h2{font-size:12px;letter-spacing:1.5px;color:#5f819b;margin:0 0 8px;font-weight:600}
.kv{display:flex;justify-content:space-between;font-size:13px;padding:3px 0;color:#b7c8d8}
.kv b{font-weight:500;color:#8fe0f5}
.bar{height:8px;background:#111d2c;border-radius:4px;overflow:hidden;margin:6px 0 4px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2d9b6a,#d8b23c,#d85a5a);width:0%}
.tiny{font-size:11px;color:#5c778d}
#refimg{width:100%;border-radius:8px;display:none;border:1px solid #1b2e42}
.log{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:#7e97ab;white-space:pre-wrap;max-height:130px;overflow:auto}
.themebar{display:flex;gap:8px;flex-wrap:wrap}
.pure header,.pure .right,.pure .acts,.pure .row,.pure .stat{display:none!important}
.pure .wrap{display:block;text-align:center}
.pure .screen-box{border:0;box-shadow:none;background:#000;padding:0;display:inline-block}
.pure canvas#screen{width:min(92vmin,900px);height:min(92vmin,900px);border-radius:0}
.pure .badge{top:8px;left:8px;font-size:14px;padding:6px 12px}
.exitpure{display:none;position:fixed;top:12px;right:12px;z-index:9}
.pure .exitpure{display:inline-block}
</style></head><body>
<span class="pill warn exitpure" onclick="pureView()">退出纯净画面 (Esc)</span>
<header>
  <h1>赛博设备 · 预览台</h1>
  <div class="themebar" id="themes"></div>
  <div class="grow"></div>
  <span class="pill on" id="m_local" onclick="setMode('local')">本地渲染</span>
  <span class="pill" id="m_board" onclick="setMode('board')">真机画面</span>
  <span class="pill" onclick="reloadTheme()">热重载</span>
  <span class="pill" onclick="savePng()">存 PNG</span>
  <span class="pill" onclick="saveGif()">录 GIF</span>
  <span class="pill" id="recsq" onclick="startRec(1080,1080,false)">录屏 1:1</span>
  <span class="pill" id="recvs" onclick="startRec(1080,1920,true)">录屏 9:16</span>
  <span class="pill" onclick="pureView()">纯净画面</span>
  <span class="pill warn" id="syncbtn" onclick="syncBoard()">同步到板子</span>
</header>
<div class="wrap">
  <div class="left">
    <div class="screen-box">
      <canvas id="screen" width="240" height="240"></canvas>
      <span class="badge" id="badge">本地 · 30fps</span>
    </div>
    <div class="acts" id="acts"></div>
    <div class="row" id="pauses"></div>
    <div class="stat" id="stat">连接预览台…</div>
  </div>
  <div class="right">
    <div class="card">
      <h2>绘制预算（板子端估算）</h2>
      <div class="kv"><span>预估整帧</span><b id="b_est">-</b></div>
      <div class="bar"><i id="b_bar"></i></div>
      <div class="tiny" id="b_cnt">-</div>
    </div>
    <div class="card">
      <h2>真机状态</h2>
      <div class="kv"><span>当前主题 / 帧耗时</span><b id="d_cur">-</b></div>
      <div class="kv"><span>状态</span><b id="d_state">-</b></div>
      <div class="log" id="d_log">点「同步到板子」可把当前 firmware/ 全量推到板子并重启</div>
    </div>
    <div class="card" id="refcard" style="display:none">
      <h2>参考景</h2>
      <img id="refimg" alt="reference">
    </div>
  </div>
</div>
<script>
var mode='local';
var cv=document.getElementById('screen'), ctx=cv.getContext('2d');
var img=ctx.createImageData(240,240), px=img.data;
var busy=false, lastStatus=null, lastActsKey='', lastThemesKey='';
function drawRGB(bytes){
  for(var i=0,j=0;i<172800;i+=3){px[j++]=bytes[i];px[j++]=bytes[i+1];px[j++]=bytes[i+2];px[j++]=255;}
  ctx.putImageData(img,0,0);
}
function draw565(u8){
  for(var p=0,j=0;p<57600;p++){
    var v=(u8[p*2]<<8)|u8[p*2+1];
    px[j++]=(v>>11)&31; px[j]=px[j]*255/31|0; j++;
    px[j++]=(v>>5)&63; px[j]=px[j]*255/63|0; j++;
    px[j++]=(v&31); px[j]=px[j]*255/31|0; j++;
    px[j++]=255;
  }
  ctx.putImageData(img,0,0);
}
async function frameLoop(){
  if(!busy){
    if(mode=='local'){
      busy=true;
      try{var r=await fetch('/frame?t='+Date.now(),{cache:'no-store'}); if(r.ok){drawRGB(new Uint8Array(await r.arrayBuffer()));}}catch(e){}
      busy=false;
    } else {
      busy=true;
      try{var r=await fetch('/board/frame?t='+Date.now(),{cache:'no-store'}); if(r.ok){draw565(new Uint8Array(await r.arrayBuffer()));}else{badge('真机画面不可用（该主题自管推屏）')}}catch(e){badge('真机连不上')}
      busy=false;
    }
  }
  setTimeout(frameLoop, mode=='local'?28:30);
}
function badge(t){document.getElementById('badge').textContent=t;}
function setMode(m){
  mode=m;
  document.getElementById('m_local').className='pill'+(m=='local'?' on':'');
  document.getElementById('m_board').className='pill'+(m=='board'?' on':'');
  badge(m=='local'?'本地 · 实时':'真机 · WiFi 拉帧');
  lastActsKey=''; lastThemesKey='';
  poll();
}
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');}
function renderThemes(list, cur){
  var key=JSON.stringify(list)+'|'+cur;
  if(key==lastThemesKey) return; lastThemesKey=key;
  var h='';
  for(var i=0;i<list.length;i++){
    var t=list[i];
    h+='<span class="pill'+(t.id==cur?' on':'')+'" onclick="pickTheme(\''+t.id+'\')">'+esc(t.name)+'</span>';
  }
  document.getElementById('themes').innerHTML=h;
}
function renderActs(acts){
  var key=JSON.stringify(acts);
  if(key==lastActsKey) return; lastActsKey=key;
  var h='';
  for(var i=0;i<acts.length;i++){
    var a=acts[i];
    var cls='act'+(a.style=='danger'?' danger':(a.style=='primary'?' primary':''));
    var q='k='+encodeURIComponent(a.k);
    for(var kk in (a.args||{})) q+='&'+encodeURIComponent(kk)+'='+encodeURIComponent(a.args[kk]);
    h+='<button class="'+cls+'" onclick="doAct(\''+q+'\')">'+esc(a.label)+'</button>';
  }
  document.getElementById('acts').innerHTML=h||'<span class="tiny">该主题无操作</span>';
}
function renderParams(pdef, params){
  var key=JSON.stringify([pdef,params]);
  if(key==window._pk) return; window._pk=key;
  var h='';
  for(var i=0;i<(pdef||[]).length;i++){
    var p=pdef[i];
    if(p.type=='int'){
      h+='<label class="tiny">'+esc(p.label)+' <input type="range" min="'+p.min+'" max="'+p.max+'" value="'+params[p.k]+'" oninput="setParam(\''+p.k+'\',this.value)"> <b>'+params[p.k]+'</b></label>';
    }
  }
  document.getElementById('pauses').innerHTML=h;
}
function pickTheme(id){
  if(mode=='local'){ fetch('/theme?id='+id,{method:'POST'}).then(poll); }
  else { fetch('/board/theme?id='+id,{method:'POST'}).then(function(){setTimeout(poll,400)}); }
  lastThemesKey='';
}
function doAct(q){
  if(mode=='local'){ fetch('/cmd?'+q,{method:'POST'}).then(poll); }
  else { fetch('/board/cmd?'+q,{method:'POST'}).then(function(){setTimeout(poll,300)}); }
}
function setParam(k,v){
  var body={}; body[k]=parseInt(v,10);
  fetch('/param',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).then(poll);
}
function reloadTheme(){ fetch('/reload',{method:'POST'}).then(poll); }
function savePng(){ window.open('/shot.png?t='+Date.now(),'_blank'); }
function saveGif(){ badge('录制中…'); fetch('/shot.gif?t='+Date.now()).then(function(r){if(!r.ok)throw 0; return r.blob()}).then(function(b){badge('本地 · 实时'); var u=URL.createObjectURL(b); var a=document.createElement('a'); a.href=u; a.download='preview.gif'; a.click(); setTimeout(function(){URL.revokeObjectURL(u)},4000)}).catch(function(){badge('录制失败')}); }
var rec=null, recChunks=[], recOut=null, recCtx=null, recPumpId=0, recT0=0, recTimer=null;
function pureView(){ document.body.classList.toggle('pure'); }
document.addEventListener('keydown',function(e){ if(e.key=='Escape' && document.body.classList.contains('pure')) pureView(); });
function pad2(n){ return n<10?'0'+n:''+n; }
function startRec(w,h,vertical){
  if(rec){ rec.stop(); return; }
  if(!window.MediaRecorder || !cv.captureStream){ badge('浏览器不支持录屏，请用 Chrome/Edge'); return; }
  recOut=document.createElement('canvas'); recOut.width=w; recOut.height=h;
  recCtx=recOut.getContext('2d'); recCtx.imageSmoothingEnabled=false;
  recCtx.fillStyle='#05080f'; recCtx.fillRect(0,0,w,h);
  function drawFrame(){
    if(!rec) return;
    var y=vertical?((h-w)>>1):0;
    recCtx.fillStyle='#05080f'; recCtx.fillRect(0,y,w,w);
    recCtx.imageSmoothingEnabled=false;
    recCtx.drawImage(cv,0,0,240,240,0,y,w,w);
    recPumpId=requestAnimationFrame(drawFrame);
  }
  var mime='video/webm';
  if(MediaRecorder.isTypeSupported('video/webm;codecs=vp9')) mime='video/webm;codecs=vp9';
  else if(MediaRecorder.isTypeSupported('video/webm;codecs=vp8')) mime='video/webm;codecs=vp8';
  rec=new MediaRecorder(recOut.captureStream(30),{mimeType:mime,videoBitsPerSecond:6000000});
  recChunks=[];
  rec.ondataavailable=function(e){ if(e.data.size>0) recChunks.push(e.data); };
  rec.onstop=function(){
    cancelAnimationFrame(recPumpId);
    clearInterval(recTimer);
    document.getElementById('recsq').textContent='录屏 1:1';
    document.getElementById('recvs').textContent='录屏 9:16';
    if(!recChunks.length){ badge('录制失败'); return; }
    var b=new Blob(recChunks,{type:'video/webm'});
    var u=URL.createObjectURL(b), a=document.createElement('a');
    var d=new Date();
    a.href=u; a.download='fireworks_'+d.getFullYear()+pad2(d.getMonth()+1)+pad2(d.getDate())+'_'+pad2(d.getHours())+pad2(d.getMinutes())+pad2(d.getSeconds())+'.webm';
    a.click(); setTimeout(function(){URL.revokeObjectURL(u)},8000);
    badge('已保存 '+Math.round(b.size/1024)+'KB · 用脚本转 MP4');
    rec=null;
  };
  rec.start(200);
  drawFrame();
  recT0=Date.now();
  recTimer=setInterval(function(){
    if(!rec) return;
    var s=Math.floor((Date.now()-recT0)/1000);
    var t='停止 '+pad2(Math.floor(s/60))+':'+pad2(s%60);
    document.getElementById('recsq').textContent=t;
    document.getElementById('recvs').textContent=t;
  },500);
  badge('录制中 · '+(vertical?'1080×1920 竖屏':'1080×1080')+' · 点停止保存');
}
function syncBoard(){
  var b=document.getElementById('syncbtn'); if(b.dataset.busy) return; b.dataset.busy='1';
  var log=document.getElementById('d_log'); log.textContent='同步中（约 1~2 分钟，请勿断电）…';
  fetch('/board/sync',{method:'POST'}).then(function(r){return r.json()}).then(function(d){
    log.textContent=(d.ok?'同步完成，板子已重启\n':'同步失败\n')+(d.log||'').slice(-1200);
    b.dataset.busy='';
  }).catch(function(){ log.textContent='同步请求失败'; b.dataset.busy=''; });
}
async function poll(){
  try{
    if(mode=='local'){
      var d=await (await fetch('/api/status?t='+Date.now(),{cache:'no-store'})).json();
      lastStatus=d;
      renderThemes(d.themes||[], d.theme);
      renderActs(d.actions||[]);
      renderParams(d.params_def||[], d.params||{});
      document.getElementById('stat').innerHTML=(d.err?'<span class="err">'+esc(d.err)+'</span> · ':'')+'状态 '+esc(JSON.stringify(d.state||{}))+' · 渲染 '+Math.round(d.fps||0)+' fps · '+esc(d.name||'');
      document.getElementById('b_est').textContent=Math.round(d.est_ms)+' ms';
      document.getElementById('b_bar').style.width=Math.min(100, (d.est_ms/55)*100)+'%';
      var c=d.counters||{};
      document.getElementById('b_cnt').textContent='line '+c.line+' · px '+c.px+' · hline '+c.hline+' · vline '+c.vline+' · circle '+c.circle+' · disc '+c.disc+' · glow '+c.glow+' · tint '+c.tint+'   （预算线 55ms）';
      var rc=document.getElementById('refcard');
      if(d.ref){ rc.style.display=''; var ri=document.getElementById('refimg'); var u='/ref?theme='+encodeURIComponent(d.theme)+'&t='+d.ref_ts; if(ri.dataset.u!=u){ri.dataset.u=u; ri.src=u;} }
      else rc.style.display='none';
    } else {
      var th=await (await fetch('/board/themes?t='+Date.now(),{cache:'no-store'})).json();
      var st=await (await fetch('/board/state?t='+Date.now(),{cache:'no-store'})).json();
      renderThemes(th.themes||[], th.cur);
      var acts=[]; for(var i=0;i<(th.themes||[]).length;i++){ if(th.themes[i].id==th.cur) acts=th.themes[i].actions||[]; }
      renderActs(acts.map(function(a){var q=(a.url||'').split('?')[1]||''; var p={}; q.split('&').forEach(function(kv){var z=kv.split('='); if(z.length==2)p[decodeURIComponent(z[0])]=decodeURIComponent(z[1]);}); return {k:p.k||'', label:a.label, style:a.style, args:p};}));
      document.getElementById('pauses').innerHTML='';
      document.getElementById('stat').textContent='真机当前：'+th.cur+' · 帧耗时 '+(st.fps||'?')+' ms · 状态 '+JSON.stringify(st);
      document.getElementById('b_est').textContent='真机 '+(st.fps||'?')+' ms';
      document.getElementById('b_bar').style.width=Math.min(100, ((st.fps||0)/55)*100)+'%';
      document.getElementById('b_cnt').textContent='来自板子 /api/state 的实时帧耗时（30fps 预算 33ms，项目线 55ms）';
      document.getElementById('d_cur').textContent=(th.cur||'-')+' / '+(st.fps||'?')+'ms';
      document.getElementById('d_state').textContent=JSON.stringify(st);
    }
    if(mode=='local'){
      var st2=await (await fetch('/board/state?t='+Date.now(),{cache:'no-store'})).json();
      document.getElementById('d_cur').textContent=(lastStatus?lastStatus.theme:'-')+'（本地预览） · 真机 '+(st2.fps||'?')+'ms';
      document.getElementById('d_state').textContent='count '+(st2.count!=null?st2.count:'?')+' · rssi '+(st2.rssi!=null?st2.rssi:'?')+'dBm';
    }
  }catch(e){ document.getElementById('stat').textContent='预览台服务未响应：'+e; }
  setTimeout(poll, 800);
}
frameLoop(); poll();
</script></body></html>"""


# ---------------------------------------------------------------- HTTP 服务
ENGINE = [None]


def make_handler():
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, ctype, data, extra=None):
            if isinstance(data, str):
                data = data.encode("utf-8")
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                if extra:
                    for k, v in extra.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)
            except Exception:
                pass

        def _json(self, obj):
            self._send(200, "application/json; charset=utf-8",
                       json.dumps(obj, ensure_ascii=False))

        def _query(self):
            if "?" in self.path:
                path, qs = self.path.split("?", 1)
            else:
                path, qs = self.path, ""
            args = {}
            if qs:
                for kv in qs.split("&"):
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        args[unquote(k)] = unquote(v)
            return path, args

        def _body_json(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0:
                    return {}
                raw = self.rfile.read(n)
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {}

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        def _route(self, method):
            path, args = self._query()
            eng = ENGINE[0]
            try:
                if path == "/" or path == "/index.html":
                    return self._send(200, "text/html; charset=utf-8", PAGE)
                if path == "/frame":
                    with eng.lock:
                        data = eng.payload
                    return self._send(200, "application/octet-stream", data)
                if path == "/api/status":
                    with eng.lock:
                        meta = eng.meta
                        d = {
                            "theme": eng.tid, "name": eng.name,
                            "themes": list_themes(),
                            "actions": eng.actions,
                            "state": eng.state,
                            "params": eng.params,
                            "params_def": eng.params_def,
                            "counters": eng.counters,
                            "est_ms": round(est_ms(eng.counters), 1),
                            "fps": round(eng.fps, 1),
                            "err": eng.err,
                            "ref": bool(find_ref(eng.tid)),
                            "ref_ts": int(os.path.getmtime(find_ref(eng.tid)) * 1000) if find_ref(eng.tid) else 0,
                        }
                    return self._json(d)
                if path == "/theme":
                    tid = args.get("id", "")
                    if tid:
                        eng.set_theme(tid)
                    return self._json({"ok": 1, "cur": eng.tid})
                if path == "/cmd":
                    cmd = {"t": args.get("k", "")}
                    for k in args:
                        if k != "k":
                            cmd[k] = args[k]
                    if cmd["t"]:
                        eng.command(cmd)
                    return self._json({"ok": 1})
                if path == "/param":
                    body = self._body_json() if method == "POST" else {}
                    if body:
                        eng.command({"t": "cfg", "p": body})
                    return self._json({"ok": 1})
                if path == "/reload":
                    eng.request_reload()
                    return self._json({"ok": 1})
                if path == "/shot.png":
                    data = eng.shot_png()
                    return self._send(200, "image/png", data,
                                      {"Content-Disposition": 'inline; filename="preview.png"'})
                if path == "/shot.gif":
                    data = eng.shot_gif()
                    return self._send(200, "image/gif", data,
                                      {"Content-Disposition": 'inline; filename="preview.gif"'})
                if path == "/ref":
                    p = find_ref(args.get("theme", eng.tid))
                    if not p:
                        return self._send(404, "text/plain", "no ref")
                    with open(p, "rb") as f:
                        data = f.read()
                    ct = "image/png" if p.lower().endswith(".png") else "image/jpeg"
                    return self._send(200, ct, data)
                # ---- 板子代理 ----
                if path == "/board/frame":
                    try:
                        head, body = board_req("/api/frame", "GET", timeout=6.0, max_recv=300)
                        if b" 200 " in head:
                            return self._send(200, "application/octet-stream", body)
                    except Exception:
                        pass
                    return self._send(503, "text/plain", "board frame unavailable")
                if path == "/board/state":
                    return self._json(board_json("/api/state"))
                if path == "/board/themes":
                    return self._json(board_json("/api/themes"))
                if path == "/board/theme":
                    return self._json(board_json("/api/theme?id=" + args.get("id", ""), "POST"))
                if path == "/board/cmd":
                    q = ["k=" + args.get("k", "")]
                    for k in args:
                        if k != "k":
                            q.append("%s=%s" % (k, args[k]))
                    return self._json(board_json("/api/cmd?" + "&".join(q), "POST"))
                if path == "/board/sync":
                    out = ""
                    ok = False
                    try:
                        r = subprocess.run([sys.executable, os.path.join(DEV, "sync_board.py")],
                                           capture_output=True, text=True, errors="replace",
                                           timeout=600)
                        out = (r.stdout or "") + (r.stderr or "")
                        ok = (r.returncode == 0)
                    except Exception as e:
                        out = repr(e)
                    board_nudge()
                    return self._json({"ok": 1 if ok else 0, "log": out})
                return self._send(404, "text/plain", "not found")
            except Exception as e:
                try:
                    return self._send(500, "text/plain", "studio err: %r" % (e,))
                except Exception:
                    pass

    return H


def main():
    ap = argparse.ArgumentParser(description="赛博设备 · 本地实时预览台")
    ap.add_argument("--theme", default="")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--board", default="192.168.31.248")
    ap.add_argument("--com", default="COM5")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    BOARD["ip"] = a.board
    BOARD["com"] = a.com
    try:
        os.makedirs(SHOTS_DIR, exist_ok=True)
    except OSError:
        pass
    ids = [m["id"] for m in TH.list_all(THEMES_DIR)]
    if not ids:
        print("themes/ 里没有可用主题")
        return 1
    tid = a.theme if a.theme in ids else ids[0]
    ENGINE[0] = Engine(tid)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler())
    url = "http://%s:%d/" % (a.host, a.port)
    print("预览台: %s  (起始主题 %s，Ctrl+C 退出)" % (url, tid))
    if not a.no_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            ENGINE[0]._stop = True
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
