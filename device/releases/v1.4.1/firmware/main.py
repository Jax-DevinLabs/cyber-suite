# -*- coding: utf-8 -*-
# ============================================================
#  Cyber Suite 通用固件引导程序  (MicroPython / ESP32-S3 N16R8)
#
#  这个文件不画任何东西。它只做四件事：
#    1. 建画布 + 屏幕
#    2. 读配置，加载主题插件
#    3. 跑主循环：收指令 → 主题.update → 主题.draw → 刷屏
#    4. 收到切主题指令时热切换（不重启）
#
#  换主题 = 换 themes/ 下的目录。改本文件 = 改框架，改主题 = 改 themes/xxx/theme.py。
#
#  烧录：把 firmware/ 下所有内容（main.py、core/、themes/、cfg.json 可选）传到板子根目录
#  预览：双击 device/PREVIEW.bat
# ============================================================

import time
import gc
import select

from core.canvas import Canvas
from core.display import Display
from core import themes as TH
from core import config as CFG
from core import bridge as BR

W, H = 240, 240
FPS = 30
DEFAULT_THEME = "fireworks"

# 固件所在目录（电脑上是绝对路径，板子上通常是空串）
try:
    _HERE = __file__.replace("\\", "/").rsplit("/", 1)[0]
except Exception:
    _HERE = ""


class Api:
    """给主题的能力集合：画布、参数、事件上报、日志。主题只能用这些。"""

    def __init__(self, cv, bridge, meta, disp=None):
        self.cv = cv
        self.w = cv.w
        self.h = cv.h
        self.disp = disp
        self.bridge = bridge
        self.meta = meta
        self.params = {}

    def emit(self, name, data=None):
        try:
            self.bridge.emit(name, data)
        except Exception:
            pass

    def log(self, msg):
        try:
            print("[theme]", msg)
        except Exception:
            pass

    def param(self, key, default=None):
        return self.params.get(key, default)


def merge_params(meta, saved):
    """主题 schema 给默认值，配置文件覆盖。主题永远拿到完整参数表。"""
    p = {}
    for spec in (meta.get("params") or []):
        k = spec.get("k")
        if k is None:
            continue
        p[k] = (saved or {}).get(k, spec.get("def"))
    return p


def run_theme(cv, disp, bridge, root, tid, saved, fps=FPS):
    """跑一个主题直到收到切主题指令；返回要切去的主题 id（或 None 表示异常退出）。"""
    meta, TClass = TH.load(root, tid)
    params = merge_params(meta, saved)
    api = Api(cv, bridge, meta, disp)
    api.params = params
    print("[boot] theme create")
    theme = TClass(api)
    print("[boot] setup start")
    theme.setup(params)
    print("[boot] setup done")
    try:
        bridge.stat_fn = theme.state
    except Exception:
        pass

    period = max(1, int(1000 // fps))
    last = time.ticks_ms()
    frame = 0
    _snap_pending = [False]   # 抓快照标记（stdin 'P' 触发）

    while True:
        t0 = time.ticks_ms()
        dt = time.ticks_diff(t0, last)
        last = t0
        if dt > 200:            # 掉帧保护：卡顿后不要把 dt 算成 2 秒
            dt = 200

        # ---- 1. 收指令（非阻塞，主题自己决定怎么响应）----
        for cmd in bridge.poll():
            t = cmd.get("t")
            if t == "theme":
                nid = cmd.get("id")
                if nid and nid != tid:
                    try:
                        theme.teardown()
                    except Exception:
                        pass
                    del theme
                    gc.collect()
                    # 切换瞬间先推一帧全黑：旧主题（尤其 custom_show 的 neon）的
                    # 画面/窗口状态残留在屏上，新主题 setup 慢时会看到半旧半新=花屏。
                    # show() 会重设全屏窗口，顺手把 show_fast 的窗口状态也复位。
                    try:
                        cv.clear(0)
                        disp.show(cv.buf)          # show() 重设全屏窗口
                        disp._win_ready = False    # 让 show_fast 下次也重设窗口
                    except Exception:
                        pass
                    return nid
            elif t == "cfg":
                changes = cmd.get("p") or {}
                touched = False
                for k in changes:
                    if k in params:
                        params[k] = changes[k]
                        touched = True
                if touched:
                    try:
                        theme.setup(params)     # 参数变化重新初始化（主题自己决定要不要重建）
                    except Exception:
                        pass
            elif t == "snap":
                # 抓快照：开 MIRROR，下一帧累积后存档并关闭
                try:
                    if _DISPM2 is not None:
                        _DISPM2.MIRROR_ENABLED = True
                        _snap_pending[0] = True
                except Exception:
                    pass
            else:
                try:
                    theme.command(cmd)
                except Exception:
                    pass

        # ---- 1.5 stdin 单字符命令通道（USB 串口 → PC 控制台，规避 REPL 吞 JSON）----
        if frame % 2 == 0:
            try:
                r, _, _ = select.select([sys.stdin], [], [], 0)
                if r:
                    ch = sys.stdin.read(1)
                    if ch:
                        ch = ch.upper() if isinstance(ch, str) else ''
                        if ch == 'F':
                            bridge.push({"t": "feed"})
                        elif ch == 'J':
                            bridge.push({"t": "add", "kind": "jelly"})
                        elif ch == 'C':
                            bridge.push({"t": "add", "kind": "crab"})
                        elif ch == 'S':
                            bridge.push({"t": "add", "kind": "star"})
                        elif ch == 'H':
                            bridge.push({"t": "add", "kind": "seahorse"})
                        elif ch == 'Y':
                            bridge.push({"t": "add", "kind": "fish"})
                        elif ch == 'R':
                            bridge.push({"t": "reset"})
                        elif ch == 'P':
                            # 抓快照：下一帧临时打开 MIRROR 累积并存盘
                            try:
                                _DISPM2.MIRROR_ENABLED = True
                                _snap_pending[0] = True
                            except Exception:
                                pass
            except Exception:
                pass
        # ---- 2. 逻辑推进 ----
        theme.update(dt)

        # ---- 3. 绘制 ----
        if not getattr(theme, "custom_show", False):
            cv.clear()          # 自管推屏的主题（neon）不需要 cv.buf，跳过清屏省时省内存
        theme.draw(cv)

        # ---- 4. 刷屏（主题可声明自己推屏）----
        if not getattr(theme, "custom_show", False):
            disp.show(cv.buf)
        # 快照：本帧 MIRROR 已累积，存档后立即关闭（平时关闭避免泄漏/GC尖峰）
        if _snap_pending[0]:
            try:
                if _DISPM2 is not None and _DISPM2.MIRROR is not None:
                    f = open('/frame_snap.bin', 'wb')
                    f.write(bytes(_DISPM2.MIRROR))
                    f.close()
                    print('[snap] saved')
            except Exception:
                pass
            _snap_pending[0] = False
            if _DISPM2 is not None:
                _DISPM2.MIRROR_ENABLED = False
        bridge.loop(t0)
        frame += 1

        # ---- 5. 帧率对齐 ----
        cost = time.ticks_diff(time.ticks_ms(), t0)
        if frame % 30 == 0:
            print("[fps] %dms/frame" % cost)
        if cost < period:
            time.sleep_ms(period - cost)

        # ---- 6. 定期把"配置有没有变"落盘 ----
        if frame % 25 == 0:
            CFG.save(now_ms=time.ticks_ms())


try:
    import core.display as _DISPM2
except Exception:
    _DISPM2 = None


def main():
    cfg = CFG.load()
    root = TH.find_root(_HERE)
    ids = TH.list_ids(root)
    if not ids:
        raise ValueError("themes 目录里没有主题，检查 " + root)

    tid = cfg.get("theme")
    if tid not in ids:
        tid = DEFAULT_THEME if DEFAULT_THEME in ids else ids[0]
    # 模拟器可通过 --theme 强指定（板子上没有这个变量，走配置）
    try:
        tid = SIM_THEME or tid
    except NameError:
        pass
    saved_all = cfg.get("params") or {}

    cv = Canvas(W, H)
    # 屏幕全貌镜像（show+push_rect 累积 = 屏幕真实内容，供 snap 工具拉取）
    if _DISPM2 is None:
        print("[mirror] module not bound")
    else:
        try:
            _DISPM2.MIRROR = bytearray(W * H * 2)
            print("[mirror] ready", len(_DISPM2.MIRROR))
        except Exception as e:
            print("[mirror] fail", repr(e))
    disp = Display(W, H)
    bridge = BR.create(cfg)
    # 把主题目录和当前主题交给 bridge：管理端据此列出主题、按 actions 渲染按钮
    try:
        bridge.themes_root = root
        bridge.cur_theme = tid
    except Exception:
        pass

    while True:
        saved = saved_all.get(tid) or {}
        try:
            nxt = run_theme(cv, disp, bridge, root, tid, saved)
        except Exception as e:
            # 主题启动/运行失败：回退默认主题，绝不让主循环死掉（否则管理端切什么都是死的）
            print("[theme] fail", tid, repr(e))
            if tid != DEFAULT_THEME and DEFAULT_THEME in ids:
                tid = DEFAULT_THEME
                cfg["theme"] = tid
                try:
                    bridge.cur_theme = tid
                except Exception:
                    pass
                CFG.save(force=True, now_ms=time.ticks_ms())
                continue
            raise
        if not nxt:
            break
        tid = nxt
        cfg["theme"] = tid
        try:
            bridge.cur_theme = tid
        except Exception:
            pass
        CFG.save(force=True, now_ms=time.ticks_ms())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        # Ctrl-C 中断时自动存档屏幕镜像
        try:
            import core.display as _D
            if _D.MIRROR is not None:
                f = open('/frame_snap.bin', 'wb')
                f.write(bytes(_D.MIRROR))
                f.close()
                print('[snap] saved')
        except Exception:
            pass
