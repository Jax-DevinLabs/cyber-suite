# -*- coding: utf-8 -*-
"""device_bench.py —— 一键真机测速（板子插上就跑）

流程：
  1) 自动找 MicroPython 串口
  2) 上传 fishbench 最小测速脚本（只依赖 c3_fish 数据）
  3) 在真机上跑 5 秒，收集每秒实际帧率
  4) 打印真实数据（render ms / fps）

用法: python scripts/device_bench.py [COM口]
"""
import sys
import os
import re
import time

PORT = sys.argv[1] if len(sys.argv) > 1 else None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIRMWARE = os.path.join(ROOT, "device", "firmware")

BENCH_SRC = r'''
# device_bench 临时测速（不落盘到板子）
import time, math
try:
    from c3_fish import FISH
except ImportError:
    FISH = {}

def run(frames=150):
    try:
        import framebuf
        have_fb = True
    except ImportError:
        have_fb = False
    # 最小的 240x240 RGB565 缓冲（板子上真有屏时用真屏，这里只测算力）
    buf = bytearray(240*240*2)
    w, h, src = FISH.get("GUPPY01", (0, 0, b""))
    if not w:
        print("NOFISH")
        return
    t0 = time.ticks_ms()
    n = 0
    while n < frames:
        y0 = 120 - h // 2
        x0 = 60 - w // 2
        for row in range(h):
            y = y0 + row
            if y < 0 or y >= 240:
                continue
            t = row / (h - 1.0) if h > 1 else 0
            off = int(math.sin(n * 0.2 - t * 1.8) * (2.6 * (0.35 + t)))
            xs = x0 + off
            sr = row * (w << 1)
            if xs < 0:
                cut = -xs; sr += cut << 1; xs = 0
            else:
                cut = 0
            ln = w - cut
            if xs + ln > 240:
                ln = 240 - xs
            if ln <= 0:
                continue
            d = (y * 240 + xs) << 1
            buf[d:d + (ln << 1)] = src[sr:sr + (ln << 1)]
        n += 1
    dt = time.ticks_diff(time.ticks_ms(), t0)
    print("BENCH frames=%d ms=%d fps=%.1f per_frame=%.2f" % (frames, dt, frames * 1000.0 / dt, dt / frames))

run()
'''


def find_port():
    try:
        import serial.tools.list_ports as lp
        for p in lp.comports():
            name = (p.description or "") + (p.hwid or "")
            if any(k in name for k in ("ESP32", "USB JTAG", "USB-SERIAL", "CP210", "CH340", "Silicon", "303A")):
                return p.device
    except Exception:
        pass
    return None


def main():
    port = PORT or find_port()
    if not port:
        print("未找到串口设备。请插上开发板（USB 线）后重试，或手动指定 COM 号：")
        print("  python scripts/device_bench.py COM5")
        try:
            import serial.tools.list_ports as lp
            ports = list(lp.comports())
            print("\n当前所有串口：")
            for p in ports:
                print("  %s  %s  %s" % (p.device, p.description, p.hwid))
            if not ports:
                print("  （无）")
        except Exception as e:
            print("  列串口失败:", e)
        return 2

    print("串口:", port)
    import serial
    s = serial.Serial(port, 115200, timeout=2)
    time.sleep(1)
    # 进 raw REPL
    s.write(b"\r\x03")          # Ctrl-C
    time.sleep(0.5)
    s.write(b"\r\x01")          # Ctrl-A raw REPL
    time.sleep(0.3)

    def run_code(src):
        s.write(b"\x05")        # Ctrl-E 粘贴模式
        time.sleep(0.2)
        s.write(src.encode())
        s.write(b"\x04")        # Ctrl-D 执行
        time.sleep(0.3)

    run_code(BENCH_SRC)
    out = b""
    deadline = time.time() + 40
    while time.time() < deadline:
        chunk = s.read(512)
        if chunk:
            out += chunk
            if b"BENCH" in out or b"NOFISH" in out or b"Traceback" in out:
                # 再多读一会儿确保完整
                time.sleep(0.5)
                out += s.read(2048)
                break
        else:
            time.sleep(0.05)
    s.write(b"\r\x02")          # Ctrl-B 退出 raw REPL
    try:
        s.close()
    except Exception:
        pass

    text = out.decode("utf-8", "replace")
    print("\n--- 板子输出 ---")
    print(text.strip()[-2000:])
    m = re.search(r"BENCH frames=(\d+) ms=(\d+) fps=([\d.]+) per_frame=([\d.]+)", text)
    if m:
        print("\n=== 真机测速结果 ===")
        print("帧数 %s  总耗时 %s ms  **%.1f fps**  单帧 %.2f ms"
              % (m.group(1), m.group(2), float(m.group(3)), float(m.group(4))))
        return 0
    print("\n未解析到 BENCH 结果，检查板子是否跑 MicroPython、串口是否被占用（Thonny 会占用）。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
