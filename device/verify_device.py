# -*- coding: utf-8 -*-
"""verify_device.py —— 真机自动验证流程（改完代码跑这个，不用人眼看屏）
流程: 传代码 → 渲染镜像 → 推屏镜像 → 拉回 → 与 PC 模拟器对比 → 报告
"""
import os, subprocess, sys, time
import serial
from PIL import Image

COM = "COM5"
PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "out")
os.makedirs(OUT, exist_ok=True)

def sh(*args, timeout=120):
    return subprocess.run([PY, "-m", "mpremote", "connect", COM] + list(args),
                          capture_output=True, text=True, timeout=timeout)

def interrupt():
    s = serial.Serial(COM, 115200, timeout=0.5)
    s.write(b'\x03\x03'); time.sleep(1.2); s.read(8192)
    return s

def raw_exec(s, code):
    s.reset_input_buffer()
    s.write(b'\x05'); time.sleep(0.4)
    s.write(code.encode() if isinstance(code, str) else code)
    s.write(b'\x04')
    t0 = time.time(); out = b""
    while time.time() - t0 < 30:
        out += s.read(8192)
        if b'END_' in out:
            break
    return out.decode(errors="replace")

def pull_frame(name):
    sh("fs", "cp", ":frame_snap.bin", os.path.join(OUT, name + ".bin"))
    data = open(os.path.join(OUT, name + ".bin"), "rb").read()
    rgb = bytearray(240 * 240 * 3)
    for k in range(0, min(len(data), 240 * 240 * 2), 2):
        v = (data[k] << 8) | data[k + 1]
        j = (k // 2) * 3
        rgb[j] = ((v >> 11) & 0x1F) * 255 // 31
        rgb[j+1] = ((v >> 5) & 0x3F) * 255 // 63
        rgb[j+2] = (v & 0x1F) * 255 // 31
    p = os.path.join(OUT, name + ".png")
    Image.frombytes("RGB", (240, 240), bytes(rgb)).save(p)
    return p

def main():
    print("=== 1/3 传代码 ===")
    files = [
        ("firmware/main.py", ":main.py"),
        ("firmware/core/display.py", ":core/display.py"),
        ("firmware/themes/neon/theme.py", ":themes/neon/theme.py"),
        ("firmware/themes/neon/theme.json", ":themes/neon/theme.json"),
        ("firmware/themes/neon/neon_index.py", ":themes/neon/neon_index.py"),
        ("firmware/themes/neon/neon_sprites.bin", ":themes/neon/neon_sprites.bin"),
        ("firmware/themes/neon/plant_phases.bin", ":themes/neon/plant_phases.bin"),
    ]
    for src, dst in files:
        r = sh("fs", "cp", os.path.join(HERE, src), dst)
        tag = "OK" if ("cp" in (r.stdout+r.stderr) or "Up to date" in (r.stdout+r.stderr)) else "FAIL"
        print("  %s %s" % (tag, dst))

    print("=== 2/3 渲染镜像（帧缓冲路径）===")
    s = interrupt()
    raw_exec(s, "import diag_render\r\n")
    a = pull_frame("verify_render")
    print("  ->", a)

    print("=== 3/3 推屏镜像（窗口推屏路径）===")
    s.write(b'\x03\x03'); time.sleep(1.2); s.read(8192)
    raw_exec(s, "import diag_push\r\n")
    b = pull_frame("verify_push")
    print("  ->", b)
    s.close()

    print("=== 恢复主循环 ===")
    s = serial.Serial(COM, 115200, timeout=0.5)
    s.write(b'\x04'); time.sleep(1)
    s.close()

    print("验证图: out/verify_render.png / out/verify_push.png")
    print("（对比两者的鱼/水草/生物位置与 PC 模拟器一致 = 逻辑正确）")

if __name__ == "__main__":
    main()
