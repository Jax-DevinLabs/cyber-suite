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


def create(cfg):
    """根据配置挑一个传输实现。以后加 MQTT 就在这加分支。"""
    mode = (cfg or {}).get("bridge", "null")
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
