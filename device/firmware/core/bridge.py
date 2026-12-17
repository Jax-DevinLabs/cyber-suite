# -*- coding: utf-8 -*-
# core/bridge.py —— 设备 ↔ 网页 的唯一出入口
#
# 主题不知道指令从哪来（HTTP？MQTT？串口？），只知道 command(cmd) 被调用；
# 也不知道事件往哪去，只调 api.emit()。传输层全在这一层替换。
#
# 现在：NullBridge（离线空实现，模拟器和"没配网"时用）
# 下一步：LocalBridge（板子自起 HTTP，局域网）→ MqttBridge（公网）
#
# 指令格式（与 docs/02-设备与网页通讯协议.md 一致）：
#   {"t":"theme","id":"winter"}      切主题
#   {"t":"cfg","p":{"fish":16}}     改参数
#   {"t":"feed"} / {"t":"cast"} / {"t":"reel"}   主题自定义动作


class Bridge:
    """基类：定义契约。子类只需实现 poll / emit。"""

    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self._queue = []

    # ---- 下行：网页 → 设备 ----
    def poll(self):
        """返回本帧收到的指令列表（非阻塞，必须立刻返回）。"""
        q = self._queue
        self._queue = []
        return q

    def push(self, cmd):
        """内部用：把指令塞进队列（传输层收到数据后调用）。"""
        if len(self._queue) < 8:
            self._queue.append(cmd)

    # ---- 上行：设备 → 网页 ----
    def emit(self, name, data=None):
        """发事件。离线实现直接丢弃。"""
        return None

    def connected(self):
        return False

    def loop(self, now_ms):
        """传输层心跳/重连，主循环每帧调一次。必须非阻塞。"""
        return None


class NullBridge(Bridge):
    """离线：什么都不做。模拟器和第一版板子都能直接跑。"""
    pass


def _fwd_prop(name):
    """生成一个转发属性：本对象存一份，同时写值时广播给所有子桥。"""
    def _get(self):
        return self._vals.get(name)
    def _set(self, value):
        self._vals[name] = value
        self._fanout(name, value)
    return property(_get, _set)


class MultiBridge(Bridge):
    """组合多条传输：板载 HTTP 管理后台 + 公网 MQTT 同时在线（cfg bridge='both'）。

    主循环只认一个 bridge 对象，所以这里把契约方法广播给每条子桥：
      - poll()：合并所有子桥收到的指令（去重靠 main 的"最后一条"语义）
      - push()/emit()/loop()：逐条转发
      - _set_cur()/属性赋值（cur_theme/_tc_json/stat_fn/...）：同步给所有子桥，
        否则 HTTP 管理页会停在旧主题、MQTT state 会报旧主题。
    """

    # main.py 会往 bridge 上写这些业务属性——显式转发（不用 __setattr__ 魔法，
    # 因为 MicroPython 的 object.__getattribute__ 行为与 CPython 不同，会静默失败）
    _FWD = ("themes_root", "cur_theme", "_tc_json", "stat_fn", "frame_fn",
            "act_fn", "fps", "seq", "ip", "bridge")

    def __init__(self, cfg=None, bridges=None):
        super().__init__(cfg)
        self._bridges = bridges or []
        self._last_poll = []
        self._vals = {}

    # 显式转发属性（CPython/MicroPython 都可靠；__setattr__ 魔法在板上静默失败）
    themes_root = _fwd_prop("themes_root")
    cur_theme = _fwd_prop("cur_theme")
    _tc_json = _fwd_prop("_tc_json")
    stat_fn = _fwd_prop("stat_fn")
    frame_fn = _fwd_prop("frame_fn")
    act_fn = _fwd_prop("act_fn")
    fps = _fwd_prop("fps")

    def _fanout(self, key, value):
        for b in self._bridges:
            try:
                setattr(b, key, value)
            except Exception:
                pass

    def poll(self):
        out = []
        for b in self._bridges:
            try:
                q = b.poll()
                if q:
                    out.extend(q)
            except Exception:
                pass
        return out[:8]

    def push(self, cmd):
        for b in self._bridges:
            try:
                b.push(cmd)
            except Exception:
                pass

    def emit(self, name, data=None):
        for b in self._bridges:
            try:
                b.emit(name, data)
            except Exception:
                pass

    def connected(self):
        for b in self._bridges:
            try:
                if b.connected():
                    return True
            except Exception:
                pass
        return False

    def loop(self, now_ms):
        for b in self._bridges:
            try:
                b.loop(now_ms)
            except Exception:
                pass

    def queue_snap(self, data):
        """抓帧回传：只转发给支持它的子桥（MQTT 有，HTTP 没有）。"""
        for b in self._bridges:
            try:
                fn = getattr(b, "queue_snap", None)
                if fn is not None:
                    fn(data)
            except Exception:
                pass

    def pub_state_now(self):
        """立即上报一帧 state：只转发给支持它的子桥（MQTT）。"""
        for b in self._bridges:
            try:
                fn = getattr(b, "pub_state_now", None)
                if fn is not None:
                    fn()
            except Exception:
                pass

    def _set_cur(self, tid):
        for b in self._bridges:
            try:
                fn = getattr(b, "_set_cur", None)
                if fn is not None:
                    fn(tid)
                else:
                    b.cur_theme = tid
                    b._tc_json = None
            except Exception:
                pass


def create(cfg):
    """根据配置挑一个传输实现。both = 板载 HTTP + 公网 MQTT 双桥。"""
    mode = (cfg or {}).get("bridge", "null")
    if mode in ("both", "dual", "http+mqtt"):
        subs = []
        for name in ("http", "mqtt"):
            try:
                b = create(dict(cfg, bridge=name))
                if not isinstance(b, NullBridge):
                    subs.append(b)
            except Exception:
                pass
        if subs:
            return MultiBridge(cfg, subs)
        return NullBridge(cfg)
    if mode == "http":
        try:
            from core.bridge_http import HttpBridge
            return HttpBridge(cfg)
        except Exception:
            return NullBridge(cfg)
    if mode == "mqtt":
        try:
            from core.bridge_mqtt import MqttBridge
            return MqttBridge(cfg)
        except Exception:
            return NullBridge(cfg)
    return NullBridge(cfg)
