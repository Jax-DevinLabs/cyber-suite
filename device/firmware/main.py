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


def set_cur(bridge, tid):
    """改当前主题 —— 走 bridge 的唯一入口 _set_cur。

    必须走这里而不是直接赋 bridge.cur_theme：只有 _set_cur 会同时递增状态序号
    seq，网页靠 seq 判定响应新鲜度（读请求抢在写请求前面到达时，旧 seq 会被
    页面丢弃）。绕过去就会出现"界面和板子不同步"。
    """
    try:
        bridge._set_cur(tid)
        return
    except Exception:
        pass
    try:
        bridge.cur_theme = tid
        bridge._tc_json = None
    except Exception:
        pass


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
    # 新主题第一帧必定重新编程显存窗口：切主题时上个主题可能把窗口改成过非整屏，
    # 整帧数据塞进小窗口就会花屏。这行成本为 0（只置一个标志）。
    try:
        disp._win_ready = False
    except Exception:
        pass
    try:
        bridge.stat_fn = theme.state
    except Exception:
        pass
    # 预览台拉帧：优先用主题自己的整帧缓冲（neon 等 custom_show 主题已有 fb），
    # 否则用通用 cv.buf；都拿不到才给 None。不额外分配内存。
    try:
        _fb = getattr(theme, "fb", None)
        if _fb is not None:
            bridge.frame_fn = lambda: _fb
        else:
            bridge.frame_fn = None if getattr(theme, "custom_show", False) else (lambda: cv.buf)
    except Exception:
        pass
    # 主题可选的 actions()：管理页按钮跟着主题状态变（如「召唤」↔「送走」）
    try:
        bridge.act_fn = getattr(theme, "actions", None)
    except Exception:
        pass
    try:
        bridge._tc_json = None
    except Exception:
        pass

    period = max(1, int(1000 // fps))
    last = time.ticks_ms()
    frame = 0
    _snap_pending = [False]   # 抓快照标记（stdin 'P' 触发）
    _err = [0]                # 本主题累计的每帧异常数（只用于限流打印）

    while True:
        t0 = time.ticks_ms()
        dt = time.ticks_diff(t0, last)
        last = t0
        if dt > 200:            # 掉帧保护：卡顿后不要把 dt 算成 2 秒
            dt = 200

        # ---- 1. 收指令（非阻塞，主题自己决定怎么响应）----
        # 切主题只认"最后一条"：连点几下时前面的请求已经过期。原来边遍历边
        # return，会把队列里后面的指令整条丢掉 → 板子停在前一个主题，网页
        # 按板子回报的主题高亮，看起来就是"自己乱切 / 又跳回去"。
        nid = None
        _cmd_done = False
        for cmd in bridge.poll():
            t = cmd.get("t")
            if t == "ping":
                # H5 一连上就发 ping，让板子立即回一帧 state（含当前主题）
                # → 首屏不再先闪鱼缸再等 5s 心跳跳到真实主题
                try:
                    bridge.pub_state_now()
                except Exception:
                    pass
                continue
            if t == "theme":
                if cmd.get("id"):
                    nid = cmd.get("id")         # 覆盖式记录，只有最后一跳算数
                continue
            _cmd_done = True
            if t == "cfg":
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
        if _cmd_done:
            # 指令可能改变了操作按钮（召唤/送走），让主题列表缓存失效、下次请求重算
            try:
                bridge._tc_json = None
            except Exception:
                pass

        if nid and nid != tid:
            try:
                theme.teardown()
            except Exception:
                pass
            try:
                bridge.act_fn = None
            except Exception:
                pass
            del theme
            gc.collect()
            # 切换瞬间先推一帧全黑：旧主题（尤其 custom_show 的 neon）的
            # 画面/窗口状态残留在屏上，新主题 setup 慢时会看到半旧半新=花屏。
            # show() 内部一定重设全屏窗口（并把 _win_ready 置 True），
            # 保证下一帧不管走 show 还是 show_fast 都是整屏窗口。
            try:
                cv.clear(0)
                disp.show(cv.buf)
            except Exception:
                pass
            return nid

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
        # 主题自己的每帧代码必须被兜住：原来 update/draw 裸奔，主题某一帧抛一次
        # 异常就会冲出主循环 → 外层 except 回退 DEFAULT_THEME 并写盘 →
        # 老板看到的就是"切到万圣节，过一会自己变回默认主题"。
        # 这里改成：这一帧出错就跳过（并限流打印），主题继续跑，绝不自动换主题。
        try:
            _t1 = time.ticks_ms()
            theme.update(dt)
            _t_upd = time.ticks_diff(time.ticks_ms(), _t1)

            # ---- 3. 绘制 ----
            # custom_show（neon）自管推屏，不需要 cv.buf；
            # no_clear（halloween：每帧整帧还原预渲染背景缓冲）自己会覆盖全屏，省一次 8ms 清屏
            if not getattr(theme, "custom_show", False) and not getattr(theme, "no_clear", False):
                cv.clear()
            theme.draw(cv)
            _err[0] = 0         # 连续错误计数清零（偶发错一帧不算坏）
        except Exception as e:
            _err[0] += 1
            if _err[0] <= 3 or (_err[0] % 300) == 0:
                print("[theme] frame err", tid, _err[0], repr(e))
            try:
                cv.clear(0)     # 出错帧别把半张图推上去
            except Exception:
                pass
            if _err[0] >= 120:
                # 连错 4 秒以上 = 这个主题真坏了，才允许换走（偶发一两帧不算）
                print("[theme] give up", tid, _err[0])
                try:
                    theme.teardown()
                except Exception:
                    pass
                del theme
                gc.collect()
                # 用 raise 而不是 return 默认主题 id：return 会走"正常切主题"分支把
                # 默认主题写进配置（老板选的主题就永久丢了）。raise 走外层兜底，
                # 只在内存里退到默认，配置不动。
                raise

        # ---- 4. 刷屏（主题可声明自己推屏）----
        _t2 = time.ticks_ms()
        if not getattr(theme, "custom_show", False):
            disp.show(cv.buf)
        _t_show = time.ticks_diff(time.ticks_ms(), _t2)
        if frame == 0:
            # 第一帧完整推完再开背光：避免开机/切主题时把 ST7789 显存里的
            # 随机数据（雪花）显示出来。display.__init__ 里背光是关的。
            try:
                disp.backlight(True)
            except Exception:
                pass
        # 快照：本帧 MIRROR 已累积，存档后立即关闭（平时关闭避免泄漏/GC尖峰）
        if _snap_pending[0]:
            try:
                if _DISPM2 is not None and _DISPM2.MIRROR is not None:
                    f = open('/frame_snap.bin', 'wb')
                    f.write(bytes(_DISPM2.MIRROR))
                    f.close()
                    print('[snap] saved')
                    # MQTT 版桥：把抓到的帧分块发回 H5（HTTP 版无 queue_snap，跳过）
                    try:
                        _q = getattr(bridge, 'queue_snap', None)
                        if _q is not None:
                            _q(bytes(_DISPM2.MIRROR))
                    except Exception:
                        pass
            except Exception:
                pass
            _snap_pending[0] = False
            if _DISPM2 is not None:
                _DISPM2.MIRROR_ENABLED = False
        # 网络层任何意外都不能把主题带走（bridge.loop 里有一堆 socket 操作，
        # 一旦抛出来就会冲出主循环 → 回退默认主题，老板看到的就是"自己乱切"）
        _t3 = time.ticks_ms()
        try:
            bridge.loop(t0)
        except Exception as e:
            print("[http] loop err", repr(e))
        _t_br = time.ticks_diff(time.ticks_ms(), _t3)
        frame += 1

        # ---- 5. 帧率对齐 ----
        cost = time.ticks_diff(time.ticks_ms(), t0)
        try:
            bridge.fps = cost
        except Exception:
            pass
        if frame % 30 == 0:
            print("[fps] %dms/frame (upd=%d show=%d bridge=%d)" % (cost, _t_upd, _t_show, _t_br))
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
        set_cur(bridge, tid)
    except Exception:
        pass

    while True:
        saved = saved_all.get(tid) or {}
        try:
            nxt = run_theme(cv, disp, bridge, root, tid, saved)
        except Exception as e:
            # 主题启动失败（setup 抛异常，通常是内存不够）：只在本次运行里退回默认主题，
            # 绝不写盘——写盘会把老板选的主题永久改成烟花，表现就是"自己变回默认"。
            # 不写盘的话，重启还会回到他选的那个主题。
            print("[theme] fail", tid, repr(e))
            if tid != DEFAULT_THEME and DEFAULT_THEME in ids:
                tid = DEFAULT_THEME
                try:
                    set_cur(bridge, tid)
                except Exception:
                    pass
                try:
                    cv.clear(0)
                    disp.show(cv.buf)
                except Exception:
                    pass
                continue
            raise
        if not nxt:
            break
        tid = nxt
        cfg["theme"] = tid
        try:
            set_cur(bridge, tid)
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
