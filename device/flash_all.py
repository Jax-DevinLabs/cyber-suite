# -*- coding: utf-8 -*-
"""flash_all.py —— 一键刷 SPIRAM 固件 + 传全部代码（老板按住 BOOT 后运行）

用法：
  1. 按住板子上的 BOOT 键不放，短按一次 RST，松开 BOOT（板子进下载模式）
  2. 运行本脚本：python flash_all.py
  3. 全自动完成：刷 SPIRAM 固件 → 等板子重启 → 传全部代码 → 软复位
"""
import os
import subprocess
import sys
import time

COM = "COM4"
PY = sys.executable
ROOT = os.path.dirname(os.path.abspath(__file__))

print("=== 1/4 刷 SPIRAM 固件（v1.28 OPI，启用 8MB PSRAM）===")
r = subprocess.run([PY, "-m", "esptool", "--chip", "esp32s3", "--port", COM,
                    "--baud", "460800", "write_flash", "0x0",
                    "tools/mpy/s3spiram.bin"], capture_output=True, text=True)
tail = (r.stdout + r.stderr).strip().split("\n")[-3:]
print("\n".join(tail))
if "error" in (r.stdout + r.stderr).lower() or "failed" in (r.stdout + r.stderr).lower():
    print("刷机失败——确认 BOOT 键操作后重试")
    sys.exit(1)

print("=== 2/4 等板子重启进入 REPL ===")
time.sleep(4)
r = subprocess.run([PY, "-m", "mpremote", "connect", COM, "exec",
                    "import sys; print(sys.implementation)"],
                   capture_output=True, text=True, timeout=60)
print(r.stdout.strip() or r.stderr.strip())
if "micropython" not in (r.stdout + r.stderr).lower():
    print("板子没响应，再按一次 RST 后重跑本脚本（从第 2 步开始）")
    sys.exit(1)

print("=== 3/4 传全部代码 ===")
files = [
    ("firmware/main.py", ":main.py"),
    ("firmware/cfg.json", ":cfg.json"),
]
for f in os.listdir("firmware/core"):
    if f.endswith(".py"):
        files.append(("firmware/core/" + f, ":core/" + f))
for d in ("neon", "fireworks", "winter", "fishbench", "fishpreview", "aquarium"):
    files.append(("#mkdir#", ":themes/" + d))
    dd = os.path.join("firmware", "themes", d)
    for f in os.listdir(dd):
        if f.endswith((".py", ".json", ".bin", ".gif")):
            files.append((dd + "/" + f, ":themes/" + d + "/" + f))
for src, dst in files:
    if src == "#mkdir#":
        subprocess.run([PY, "-m", "mpremote", "connect", COM, "fs", "mkdir", dst],
                       capture_output=True, text=True)
        print("mkdir", dst)
    else:
        r = subprocess.run([PY, "-m", "mpremote", "connect", COM, "fs", "cp", src, dst],
                           capture_output=True, text=True)
        ok = "cp" in (r.stdout + r.stderr) or "Up to date" in (r.stdout + r.stderr)
        print(("OK " if ok else "FAIL ") + dst)

print("=== 4/4 软复位启动 ===")
time.sleep(1)
subprocess.run([PY, "-m", "mpremote", "connect", COM, "exec",
                "import machine; machine.reset()"], capture_output=True, text=True)
print("完成！屏幕应显示霓虹简笔鱼缸。")
