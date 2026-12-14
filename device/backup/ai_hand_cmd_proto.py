# -*- coding: utf-8 -*-
"""协议层：JSON 指令解析与分发。

协议与 C 固件完全兼容：
    输入  {"type":"tap","x":540,"y":1200,"hold_ms":60}
    输出  {"ok":true}
          {"ok":false,"msg":"..."}

支持指令：
    ping            连通性探测      -> {"ok":true,"msg":"pong"}
    set_res  w,h    切换分辨率      -> {"ok":true,"w":..,"h":..}
    tap      x,y[,hold_ms]         点击（默认 hold_ms=60）
    longpress x,y[,ms]             长按（默认 ms=1500）
    swipe    from[x,y],to[x,y][,dur_ms]  滑动（默认 dur_ms=400）
    type     text    —— HID 键盘输入 ASCII 文本（复合设备接口1）
"""
import json


class CmdProto:
    def __init__(self, touch, keyboard=None):
        self.touch = touch
        self.keyboard = keyboard

    def handle(self, line):
        """解析一行 JSON 指令，执行并返回 JSON 响应（str）。"""
        try:
            d = json.loads(line)
        except ValueError:
            return '{"ok":false,"msg":"bad json"}'
        if not isinstance(d, dict):
            return '{"ok":false,"msg":"expect object"}'

        t = d.get("type")
        try:
            if t == "ping":
                return '{"ok":true,"msg":"pong"}'

            elif t == "set_res":
                w, h = int(d["w"]), int(d["h"])
                self.touch.set_res(w, h)
                return json.dumps({"ok": True, "w": w, "h": h})

            elif t == "tap":
                x, y = int(d["x"]), int(d["y"])
                hold = int(d.get("hold_ms", 60))
                self.touch.tap(x, y, hold)
                return '{"ok":true}'

            elif t == "longpress":
                x, y = int(d["x"]), int(d["y"])
                ms = int(d.get("ms", 1500))
                self.touch.longpress(x, y, ms)
                return '{"ok":true}'

            elif t == "swipe":
                f = d["from"]
                to = d["to"]
                dur = int(d.get("dur_ms", 400))
                self.touch.swipe(int(f["x"]), int(f["y"]),
                                 int(to["x"]), int(to["y"]), dur)
                return '{"ok":true}'

            elif t == "type":
                # HID 键盘（复合设备接口1）输入 ASCII 文本；中文等不可达字符跳过
                if self.keyboard is None:
                    return '{"ok":false,"msg":"keyboard not initialized"}'
                text = str(d.get("text", ""))
                n = self.keyboard.type_text(text)
                if n == len(text):
                    return '{"ok":true,"chars":%d}' % n
                return json.dumps({"ok": True, "chars": n,
                                   "msg": "unsupported chars skipped: %d/%d"
                                          % (n, len(text))})

            else:
                return json.dumps({"ok": False, "msg": "unknown type: %s" % t})
        except (KeyError, ValueError, TypeError):
            return '{"ok":false,"msg":"bad params"}'
