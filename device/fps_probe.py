# -*- coding: utf-8 -*-
"""device/fps_probe.py —— 切到指定主题，从串口读 [fps] 行，报告板子真实帧耗时

用法： python device/fps_probe.py halloween [秒数]
"""
import re
import socket
import sys
import time

import serial

IP = "192.168.31.248"
COM = "COM5"


def post(path):
    s = socket.create_connection((IP, 80), timeout=5)
    s.sendall(("POST %s HTTP/1.1\r\nHost: x\r\nConnection: close\r\n"
               "Content-Length: 0\r\n\r\n" % path).encode())
    d = b""
    while True:
        b = s.recv(4096)
        if not b:
            break
        d += b
    s.close()
    return d.split(b"\r\n\r\n", 1)[-1]


def main():
    tid = sys.argv[1] if len(sys.argv) > 1 else "winter"
    secs = float(sys.argv[2]) if len(sys.argv) > 2 else 5.0
    # 注意：绝不能往串口写 Ctrl-C —— 那会把板子上的 main.py 打断，HTTP 也一起停。
    # 这里只"听"串口：先 HTTP 切主题，再被动读 4 秒的 [fps] 行。
    try:
        print(post("/api/theme?id=" + tid).decode()[:80])
    except Exception as e:
        print("switch warn:", repr(e))
    ser = serial.Serial(COM, 115200, timeout=0.2)
    time.sleep(0.6)          # 等主题 setup 完，丢掉切主题前的几行
    ser.read(8192)
    t0 = time.time()
    buf = b""
    while time.time() - t0 < secs:
        b = ser.read(4096)
        if b:
            buf += b
    ser.close()
    txt = buf.decode("utf-8", "replace")
    ms = [int(m) for m in re.findall(r"\[fps\] (\d+)ms/frame", txt)]
    print("theme=%s  samples=%s" % (tid, ms))
    if ms:
        core = sorted(ms)[len(ms) // 2:]
        print("  median~max: %d~%d ms/frame  (30fps 预算 33ms)" % (core[0], core[-1]))
    errs = [l for l in txt.splitlines() if "err" in l.lower() or "Traceback" in l or "fail" in l.lower()]
    for l in errs[:6]:
        print("  !", l[:120])


if __name__ == "__main__":
    main()
