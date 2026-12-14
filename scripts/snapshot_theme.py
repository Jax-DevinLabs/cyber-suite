# -*- coding: utf-8 -*-
"""
scripts/snapshot_theme.py —— 主题抓帧 / 出 GIF（官网主题格子的素材生成器）

原理：mock 掉 ESP32 硬件，让固件原样在电脑 Python 里跑，截获 SPI 送出的帧缓冲。

用法（在仓库根目录）：
  python scripts/snapshot_theme.py --theme fireworks --frames 80
  python scripts/snapshot_theme.py --theme winter --frames 80 --gif public/winter.gif

输出默认存到 out/(仓库根，已在 .gitignore)，可直接拖进官网素材目录。
"""
import os
import sys
import types
import time as rt
import argparse
import importlib.util


def parse():
    p = argparse.ArgumentParser()
    p.add_argument("--project", default="device", help="设备项目目录（默认 device）")
    p.add_argument("--theme", default="", help="主题 id（默认用固件里的默认主题）")
    p.add_argument("--frames", type=int, default=60, help="抓多少帧")
    p.add_argument("--skip", type=int, default=10, help="开头跳过多少帧（避开初始化/空场景）")
    p.add_argument("--gif", default="", help="输出 gif 路径")
    p.add_argument("--png", default="", help="额外输出单帧 png（取中间帧）")
    p.add_argument("--fps", type=int, default=25, help="gif 帧率")
    return p.parse_args()


ARGS = parse()
PROJECT = os.path.abspath(ARGS.project)
FPATH = os.path.join(PROJECT, "firmware", "main.py")
if not os.path.isfile(FPATH):
    FPATH = os.path.join(PROJECT, "src", "main.py")
if not os.path.isfile(FPATH):
    FPATH = os.path.join(PROJECT, "main.py")
if not os.path.isfile(FPATH):
    print("[错误] 找不到 main.py:", PROJECT)
    sys.exit(1)
SRC_DIR = os.path.dirname(FPATH)

W, H = 240, 240
frames = []


class _Stop(BaseException):
    # 必须是 BaseException：固件主循环现在会把主题每帧的 Exception 吞掉
    # （防止主题崩一帧就被回退默认主题），如果用 Exception 派生，
    # 抓够帧数时的退出信号会被当成"主题报错"吞掉 → 脚本永远跑不完。
    pass


# ---------- mock machine ----------
machine = types.ModuleType("machine")


class Pin:
    OUT = 1

    def __init__(self, *a, **k):
        self.v = k.get("value", 0)

    def value(self, v=None):
        if v is not None:
            self.v = v
        return self.v


class SPI:
    def __init__(self, *a, **k):
        pass

    def write(self, b):
        if len(b) == W * H * 2:
            frames.append(bytes(b))
            if len(frames) >= ARGS.frames + ARGS.skip:
                raise _Stop()


machine.Pin = Pin
machine.SPI = SPI
sys.modules["machine"] = machine

# ---------- mock time ----------
tm = types.ModuleType("time")
for _a in dir(rt):
    if not _a.startswith("__"):
        setattr(tm, _a, getattr(rt, _a))
tm.ticks_ms = lambda: int(rt.time() * 1000)
tm.ticks_diff = lambda a, b: a - b
tm.sleep_ms = lambda ms: rt.sleep(max(0, ms) / 1000.0)
sys.modules["time"] = tm

# ---------- 夹具：把主循环跑起来 ----------
sys.path.insert(0, SRC_DIR)
spec = importlib.util.spec_from_file_location("_fw", FPATH)
fw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fw)
if ARGS.theme:
    fw.SIM_THEME = ARGS.theme
if isinstance(getattr(fw, "W", None), int):
    W, H = fw.W, fw.H

t0 = rt.time()
try:
    fw.main()
except _Stop:
    pass
except Exception as e:
    print("[固件异常] %s: %s" % (type(e).__name__, e))
    raise
el = rt.time() - t0

frames = frames[-ARGS.frames:] if len(frames) > ARGS.frames else frames
if not frames:
    print("[错误] 没抓到帧")
    sys.exit(2)
print("抓到 %d 帧，用时 %.2fs（约 %.1f fps）" % (len(frames), el, len(frames) / max(el, 0.001)))

# ---------- RGB565 → Image ----------
try:
    from PIL import Image
except ImportError:
    print("[错误] 需要 Pillow：pip install pillow")
    sys.exit(3)


def to_image(buf):
    sw = bytearray(len(buf))
    sw[0::2] = buf[1::2]
    sw[1::2] = buf[0::2]
    return Image.frombuffer("RGB", (W, H), bytes(sw), "raw", "BGR;16", 0, 1)


imgs = [to_image(f) for f in frames]

os.makedirs("out", exist_ok=True)
tag = ARGS.theme or "default"
if ARGS.png:
    out = ARGS.png
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    imgs[len(imgs) // 2].save(out)
    print("PNG →", out)

if ARGS.gif:
    out = ARGS.gif
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    imgs[0].save(out, save_all=True, append_images=imgs[1:],
                 duration=int(1000 / ARGS.fps), loop=0, optimize=True)
    print("GIF →", out, "(%d 帧)" % len(imgs))

if not ARGS.gif and not ARGS.png:
    out = os.path.join("out", "%s.png" % tag)
    imgs[len(imgs) // 2].save(out)
    print("PNG →", out, "（想看更多帧请加 --gif）")
