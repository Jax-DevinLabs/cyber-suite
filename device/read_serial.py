# -*- coding: utf-8 -*-
"""device/read_serial.py —— 只听不写，读几秒板子的串口输出（看启动日志/报错/fps）"""
import sys
import time

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM5"
SEC = float(sys.argv[2]) if len(sys.argv) > 2 else 6.0
s = serial.Serial(PORT, 115200, timeout=0.2)
t0 = time.time()
buf = b""
while time.time() - t0 < SEC:
    b = s.read(4096)
    if b:
        buf += b
        sys.stdout.write(b.decode("utf-8", "replace"))
        sys.stdout.flush()
s.close()
print("\n--- %d bytes in %.1fs ---" % (len(buf), SEC))
