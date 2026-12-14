# -*- coding: utf-8 -*-
"""
ESP32 MicroPython 通用桌面模拟器 (一处维护，所有赛博风格项目共用)
================================================================
原理：mock 掉 ESP32 硬件 (machine.Pin/SPI)，让任意项目的 main.py 原封不动
在电脑 Python 上运行；捕获 SPI.write 送出的 RGB565 帧缓冲，用 Tk 窗口实时显示。
电脑上看到的 = 烧到板子上的效果（逻辑一致，仅细微色彩差）。

用法：
  python esp32_sim.py --project "D:/projeck_work/esp32-cyber-aquarium"
  python esp32_sim.py                      # 默认当前目录
  python esp32_sim.py --project <dir> --scale 3   # 放大倍数

项目约定（满足即可被本工具模拟）：
  - main.py 里有 W, H 变量定义屏宽高
  - main.py 里 main() 函数含无限循环，通过 SPI.write(framebuffer) 刷屏
  - 帧缓冲是 RGB565 字节流，长度 = W*H*2
  - main.py 在根目录或 src/ 子目录

依赖：tkinter (Python 自带)、Pillow (pip install pillow)
"""
import sys, os, time as real_time, threading, types, argparse, importlib.util

# 先加载 PIL/tk 依赖链，避免 mock time 后 logging 报错
try:
    from PIL import Image as _PILImage, ImageTk as _PILImageTk
    import tkinter as _tk
    _DEPS_OK = True
except Exception as _e:
    _DEPS_OK = False
    _DEPS_ERR = str(_e)

# ---------- 参数解析 ----------
def parse_args():
    p = argparse.ArgumentParser(description="ESP32 MicroPython 通用桌面模拟器")
    p.add_argument("--project", default=os.getcwd(), help="项目根目录（含 main.py / firmware/main.py / src/main.py）")
    p.add_argument("--scale", type=int, default=2, help="画面放大倍数，默认2")
    p.add_argument("--fps", type=int, default=30, help="UI 刷新帧率，默认30")
    p.add_argument("--theme", default="", help="（可选）强制指定主题 id，传给固件的 SIM_THEME")
    return p.parse_args()

# ---------- 定位项目 main.py ----------
def find_main(project):
    project = os.path.abspath(project)
    for rel in ("firmware", "src", ""):
        path = os.path.join(project, rel, "main.py") if rel else os.path.join(project, "main.py")
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(
        f"在项目 {project} 下找不到 main.py（找过 firmware/main.py、src/main.py、main.py）")

ARGS = parse_args()
try:
    MAIN_PATH = find_main(ARGS.project)
except FileNotFoundError as e:
    print("[错误]", e)
    sys.exit(1)
SRC_DIR = os.path.dirname(MAIN_PATH)
PROJECT_NAME = os.path.basename(os.path.abspath(ARGS.project))

# 帧缓冲尺寸：先给默认，加载 main.py 后会用它的 W/H 覆盖
_frame = {"buf": None, "count": 0, "w": 240, "h": 240}

# ---------- mock machine ----------
machine = types.ModuleType("machine")

class Pin:
    OUT = 1
    def __init__(self, *a, **k): self.v = k.get("value", 0)
    def value(self, v=None):
        if v is not None: self.v = v
        return self.v

class SPI:
    def __init__(self, *a, **k): pass
    def write(self, b):
        # 只捕获整帧（长度 == w*h*2），跳过命令字节
        need = _frame["w"] * _frame["h"] * 2
        if len(b) == need:
            _frame["buf"] = bytes(b)
            _frame["count"] += 1

machine.Pin = Pin
machine.SPI = SPI
sys.modules["machine"] = machine

# ---------- mock time（转发真实 time，补 MicroPython 特有函数）----------
tm = types.ModuleType("time")
for _attr in dir(real_time):
    if not _attr.startswith("__"):
        setattr(tm, _attr, getattr(real_time, _attr))
tm.ticks_ms = lambda: int(real_time.time() * 1000)
tm.ticks_diff = lambda a, b: a - b
tm.sleep_ms = lambda ms: real_time.sleep(max(0, ms) / 1000.0)
sys.modules["time"] = tm

# ---------- 加载项目 main.py（按文件路径加载，避开 import 缓存冲突）----------
def load_firmware(path):
    # 让固件能 import 同目录模块（如 sprites_data）
    if SRC_DIR not in sys.path:
        sys.path.insert(0, SRC_DIR)
    spec = importlib.util.spec_from_file_location("_fw_main", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

_fw = None
_fw_err = None

def run_firmware():
    global _fw, _fw_err
    try:
        _fw = load_firmware(MAIN_PATH)
        # 用固件自己定义的分辨率覆盖
        w = getattr(_fw, "W", None)
        h = getattr(_fw, "H", None)
        if isinstance(w, int) and isinstance(h, int):
            _frame["w"], _frame["h"] = w, h
        # 可选：把 --theme 传给固件（固件里用 try: SIM_THEME 读取）
        if ARGS.theme:
            setattr(_fw, "SIM_THEME", ARGS.theme)
        if hasattr(_fw, "main"):
            _fw.main()
        else:
            _fw_err = "main.py 里没有 main() 函数"
    except Exception as e:
        _fw_err = f"{type(e).__name__}: {e}"
        print("[固件线程异常]", _fw_err)


def rgb565_to_rgb_bytes(buf, w, h):
    out = bytearray(w * h * 3)
    j = 0
    for i in range(0, len(buf), 2):
        c = (buf[i] << 8) | buf[i + 1]
        r = (c >> 11) & 0x1F
        g = (c >> 5) & 0x3F
        b = c & 0x1F
        out[j] = (r * 255) // 31
        out[j + 1] = (g * 255) // 63
        out[j + 2] = (b * 255) // 31
        j += 3
    return bytes(out)


def rgb565_to_image(buf, w, h, Image):
    """RGB565(大端) → RGB Image。走 Pillow 原生解码，约 0.3ms/帧（纯 Python 循环约 40ms）。"""
    try:
        sw = bytearray(len(buf))
        sw[0::2] = buf[1::2]          # 切片赋值是 C 速度
        sw[1::2] = buf[0::2]
        return Image.frombuffer("RGB", (w, h), bytes(sw), "raw", "BGR;16", 0, 1)
    except Exception:
        return Image.frombytes("RGB", (w, h), rgb565_to_rgb_bytes(buf, w, h))


def main():
    if not _DEPS_OK:
        print("缺少依赖 tkinter/Pillow：", _DEPS_ERR, " 请先 pip install pillow")
        return

    Image, ImageTk, tk = _PILImage, _PILImageTk, _tk
    threading.Thread(target=run_firmware, daemon=True).start()

    # 等首帧（固件加载 + 初始化可能要几百 ms）
    for _ in range(200):
        if _frame["buf"] is not None or _fw_err:
            break
        real_time.sleep(0.02)

    if _fw_err:
        print("[固件加载失败]", _fw_err)
        return
    if _frame["buf"] is None:
        print("[警告] 未捕获到帧；请确认固件里通过 SPI.write 刷屏")
        return

    w, h = _frame["w"], _frame["h"]
    scale = ARGS.scale
    root = tk.Tk()
    root.title(f"ESP32 模拟器 · {PROJECT_NAME} · {w}x{h}")
    canvas = tk.Canvas(root, width=w * scale, height=h * scale, bg="black")
    canvas.pack(padx=10, pady=10)
    tip = tk.Label(root,
                   text=f"跑的是 {os.path.basename(MAIN_PATH)} 原代码 · 关窗口退出 · 项目: {ARGS.project}",
                   font=("Consolas", 9), fg="#7d93ab")
    tip.pack()

    last_count = -1
    photo_ref = None
    interval = max(16, int(1000 / ARGS.fps))

    def tick():
        nonlocal last_count, photo_ref
        if _frame["buf"] is not None and _frame["count"] != last_count:
            last_count = _frame["count"]
            img = rgb565_to_image(_frame["buf"], w, h, Image)
            if scale != 1:
                img = img.resize((w * scale, h * scale), Image.NEAREST)
            photo_ref = ImageTk.PhotoImage(img)
            canvas.create_image(0, 0, anchor="nw", image=photo_ref)
            root.title(f"ESP32 模拟器 · {PROJECT_NAME} · 帧 {_frame['count']}")
        root.after(interval, tick)

    tick()
    root.mainloop()


if __name__ == "__main__":
    main()
